"""Representative subprocess smoke tests of the actual Windows runtime.

Runs the executables extracted from the release ZIP of this acceptance run:
CLI version/Help/User Guide, Manifest, a representative simulator command,
the Launcher version, the simulate Worker contract and the Desktop Host
loopback contract.  No hardware is touched.
"""

from __future__ import annotations

import json
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIM_RESOURCE = "USB0::SIM::E36312A::INSTR"
SIM_MODEL_ID = "keysight-e36312a"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read_json_lines(text):
    return [json.loads(line) for line in text.splitlines() if line.strip()]


@contextmanager
def process_events(args, work, label, env):
    events = queue.Queue()
    with (work / f"{label}.stderr.txt").open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(
            [str(arg) for arg in args],
            cwd=work,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        def reader():
            with (work / f"{label}.stdout.txt").open("w", encoding="utf-8") as log:
                for line in process.stdout:
                    log.write(line)
                    log.flush()
                    events.put(line)
            events.put(None)

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()

        def event(name, timeout=30):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    line = events.get(timeout=max(0.01, deadline - time.monotonic()))
                except queue.Empty:
                    break
                if line is None:
                    break
                payload = json.loads(line)
                if payload.get("event") == name:
                    return payload
                if payload.get("event") in {"error", "shutdown_incomplete"}:
                    raise RuntimeError(f"{label} reported an error")
            raise RuntimeError(f"{label} did not emit {name}")

        try:
            yield process, event
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            thread.join(timeout=5)
            process.stdin.close()
            process.stdout.close()


def local_url(url):
    parsed = urllib.parse.urlsplit(url)
    require(
        parsed.scheme == "http"
        and parsed.hostname == "127.0.0.1"
        and parsed.port
        and not parsed.username
        and not parsed.password,
        "Expected a loopback HTTP URL",
    )
    return url


def request(url, payload=None, *, raw=False):
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        local_url(url),
        data=body,
        headers={"Content-Type": "application/json"} if body is not None else {},
        method="POST" if body is not None else "GET",
    )

    # No ambient HTTP proxy or redirects for local subprocess control.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=5) as response:
            data = response.read()
            return response.status, data if raw else json.loads(data)
    except urllib.error.HTTPError as exc:
        data = exc.read()
        return exc.code, data if raw else json.loads(data)


def worker_smoke(cli, work, env):
    """Exercise the simulate Worker ready/status/command/stop contract."""
    args = [
        cli,
        "worker",
        "--mode",
        "simulate",
        "--artifact-mode",
        "memory",
        "--control-port",
        "0",
    ]
    with process_events(args, work, "worker", env) as (process, event):
        ready = event("ready")
        run_id = ready.get("run_id")
        require(
            ready.get("schema_version") == 3 and run_id,
            "Worker ready contract mismatch",
        )
        for field in ("status_url", "command_url", "stop_url", "cancel_url"):
            local_url(ready[field])

        code, status = request(ready["status_url"])
        require(
            code == 200
            and status.get("schema_version") == 3
            and status.get("service") == "powers-tool"
            and status.get("run_id") == run_id
            and status.get("status") == "ready"
            and status.get("worker_state") == "running",
            "Worker status contract mismatch",
        )

        code, accepted = request(
            ready["command_url"],
            {
                "schema_version": 3,
                "command": "identify",
                "job_id": "release-acceptance-identify",
                "context": {"mode": "simulate", "planning_model_id": SIM_MODEL_ID},
            },
        )
        require(
            code == 202
            and accepted.get("schema_version") == 3
            and accepted.get("status") == "accepted"
            and accepted.get("run_id") == run_id
            and accepted.get("worker_job_id")
            and accepted.get("error") is None,
            "Worker did not accept the read-only simulate command",
        )
        worker_job_id = accepted["worker_job_id"]

        deadline = time.monotonic() + 30
        while True:
            code, status = request(ready["status_url"])
            last_job = status.get("last_job") or {}
            if (
                code == 200
                and last_job.get("worker_job_id") == worker_job_id
                and status.get("active_job") is None
            ):
                break
            require(time.monotonic() < deadline, "Worker command did not finish")
            time.sleep(0.1)
        result = last_job.get("result") or {}
        require(
            status.get("run_id") == run_id
            and last_job.get("state") == "succeeded"
            and last_job.get("ok") is True
            and result.get("run_id") == run_id
            and result.get("worker_job_id") == worker_job_id
            and result.get("ok") is True,
            "Worker read-only command did not succeed",
        )

        code, stopped = request(ready["stop_url"], {})
        require(
            code == 200
            and stopped.get("schema_version") == 3
            and stopped.get("status") == "accepted"
            and stopped.get("run_id") == run_id
            and stopped.get("error") is None,
            "Worker stop was not accepted",
        )
        summary = event("summary")
        require(
            summary.get("schema_version") == 3
            and summary.get("run_id") == run_id
            and summary.get("ok") is True
            and summary.get("exit_code") == 0,
            "Worker final summary mismatch",
        )
        require(process.wait(timeout=30) == 0, "Worker did not exit successfully")


def host_smoke(host, work, env):
    """Exercise the Desktop Host loopback health/static/stdin contract."""
    with process_events([host], work, "host", env) as (process, event):
        url = local_url(event("ready")["url"]).rstrip("/")
        code, health = request(url + "/api/health")
        require(
            code == 200
            and health.get("status") == "ok"
            and health.get("package") == "powers-tool-webui",
            "Desktop Host health contract mismatch",
        )
        code, index = request(url + "/", raw=True)
        require(code == 200 and bool(index), "Desktop Host static index missing")
        code, script = request(url + "/static/app.js", raw=True)
        require(code == 200 and bool(script), "Desktop Host static resources missing")
        process.stdin.write('{"command":"shutdown"}\n')
        process.stdin.flush()
        require(process.wait(timeout=30) == 0, "Desktop Host shutdown failed")


def smoke(bundle, work, version, invoke, env, *, checks=None):
    """Run the packaged runtime smoke; record standalone checks if given."""
    bundle = Path(bundle)
    work = Path(work)
    work.mkdir(parents=True, exist_ok=False)
    cli = bundle / "powers-tool.exe"
    launcher = bundle / "powers-tool-webui-launcher.exe"
    host = bundle / "powers-tool-webui-host.exe"
    for path in (cli, launcher, host):
        require(path.is_file(), f"Missing {path.name}")

    def record(name, passed, detail=""):
        if checks is not None:
            checks.append({"name": name, "passed": bool(passed), "detail": detail})
        require(passed, f"Packaged smoke check failed: {name}")

    cli_version = invoke(
        "packaged-cli-version", cli, "--version", cwd=work, timeout=30
    ).strip()
    record("CLI --version", cli_version == f"powers-tool {version}", cli_version)

    cli_help = invoke("packaged-cli-help", cli, "--help", cwd=work, timeout=30)
    record(
        "CLI --help",
        bool(cli_help.strip())
        and re.search(r"(?im)^usage:\s*", cli_help) is not None
        and "powers-tool" in cli_help,
        "Non-empty usage output for powers-tool",
    )

    invoke(
        "packaged-cli-user-guide",
        sys.executable,
        ROOT / "scripts/smoke_cli_user_guide.py",
        "--exe",
        cli,
        "--help-root",
        bundle / "_internal/powers_tool_cli/help",
        "--language-option=--language",
        cwd=work,
        timeout=120,
        python=True,
    )
    record("CLI User Guide", True, "Bundled en/zh-TW User Guide")

    manifest_lines = read_json_lines(
        invoke("packaged-cli-manifest", cli, "manifest", "--json", cwd=work, timeout=30)
    )
    require(len(manifest_lines) == 1, "Expected one manifest JSON object")
    manifest = manifest_lines[0]
    record(
        "Manifest",
        manifest.get("event") == "tool_manifest"
        and manifest.get("schema_version") == 2
        and manifest.get("tool_id") == "powers"
        and manifest.get("tool_version") == version
        and manifest.get("worker_protocol", {}).get("compatibility_policy") == "v3-only"
        and manifest.get("worker_protocol", {}).get("schema_versions") == [3],
        "Manifest v2 declares Worker v3",
    )

    simulate = read_json_lines(
        invoke(
            "packaged-cli-simulate",
            cli,
            "identify",
            "--simulate",
            "--json",
            "--resource",
            SIM_RESOURCE,
            cwd=work,
            timeout=60,
        )
    )
    record(
        "SIM identify",
        len(simulate) == 1 and simulate[0].get("ok") is True,
        "Representative simulator identify",
    )

    launcher_version = invoke(
        "packaged-webui-launcher-version",
        launcher,
        "--version",
        cwd=work,
        timeout=30,
    ).strip()
    # The windowed Launcher may exit cleanly without stdout; a printed
    # version must match exactly.
    record(
        "WebUI --version",
        not launcher_version
        or launcher_version == f"powers-tool-webui-launcher {version}",
        launcher_version or "clean exit; no windowed stdout",
    )

    worker_smoke(cli, work, env)
    record("Worker simulate", True, "ready/status/command/stop with one run_id")

    host_smoke(host, work, env)
    record("Desktop Host", True, "loopback health, static resources, stdin shutdown")
