"""Representative subprocess smoke tests of the actual Windows runtime."""

from __future__ import annotations

import csv
import json
import queue
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def csv_has_data(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return len(list(csv.reader(stream))) >= 2


@contextmanager
def process_events(args, work, label, env):
    events = queue.Queue()
    with (work / f"{label}.stderr.txt").open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(
            [str(arg) for arg in args], cwd=work, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
            text=True, encoding="utf-8", errors="replace",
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
    require(parsed.scheme == "http" and parsed.hostname == "127.0.0.1"
            and parsed.port and not parsed.username and not parsed.password,
            "Expected a loopback HTTP URL")
    return url


def request(url, payload=None, *, raw=False):
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        local_url(url), data=body,
        headers={"Content-Type": "application/json"} if body is not None else {},
    )
    # No ambient HTTP proxy or redirects for local subprocess control.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=5) as response:
        data = response.read()
        return data if raw else json.loads(data)


def worker_smoke(cli, work, env):
    artifacts = work / "worker-artifacts"
    args = [cli, "worker", "--mode", "simulate", "--control-port", "0",
            "--artifact-mode", "files", "--artifacts-dir", artifacts]
    with process_events(args, work, "worker", env) as (process, event):
        ready = event("ready")
        run_id = ready.get("run_id")
        require(ready.get("schema_version") == 3 and run_id, "Worker ready contract")
        status = request(ready["status_url"])
        require(status.get("schema_version") == 3 and status.get("run_id") == run_id
                and status.get("worker_state") == "running", "Worker status correlation")
        accepted = request(ready["command_url"], {
            "schema_version": 3, "command": "log",
            "arguments": {"channels": [1], "interval_sec": 0.01, "samples": 2},
            "context": {"mode": "simulate", "planning_model_id": "keysight-e36312a"},
        })
        job_id = accepted.get("worker_job_id")
        require(accepted.get("status") == "accepted" and accepted.get("run_id") == run_id
                and job_id, "Worker command not accepted")
        terminal = event("job_finished")
        require(terminal.get("schema_version") == 3 and terminal.get("run_id") == run_id
                and terminal.get("worker_job_id") == job_id
                and terminal.get("state") == "succeeded" and terminal.get("ok") is True,
                "Worker simulator job failed")
        last = request(ready["status_url"])["last_job"]
        require(last["worker_job_id"] == job_id and last["state"] == "succeeded",
                "Worker terminal status mismatch")
        job = artifacts / "jobs" / job_id
        result = json.loads((job / "result.json").read_text(encoding="utf-8"))
        require(result["schema_version"] == 2 and result["ok"] is True
                and result["worker_job_id"] == job_id
                and result["data"]["samples_written"] == 2
                and csv_has_data(job / "telemetry.csv"), "Worker result/telemetry mismatch")
        stop = request(ready["stop_url"], {"schema_version": 3, "reason": "release smoke"})
        require(stop["status"] == "accepted" and stop["run_id"] == run_id,
                "Worker stop acknowledgement mismatch")
        summary = event("summary")
        require(summary.get("run_id") == run_id and summary.get("ok") is True
                and summary.get("exit_code") == 0 and summary.get("fatal_error") is None
                and not any(item["status"] == "failed" for item in summary["cleanup"]),
                "Worker shutdown/cleanup failed")
        require(process.wait(timeout=30) == 0, "Worker did not exit successfully")
    # Check that the worker-owned data can be reopened after shutdown.
    require(csv_has_data(job / "telemetry.csv"), "Worker telemetry unavailable after shutdown")


def host_smoke(host_args, work, version, env):
    with process_events(host_args, work, "host", env) as (process, event):
        url = local_url(event("ready")["url"]).rstrip("/")
        health = request(url + "/api/health")
        require(health["status"] == "ok" and health["package"] == "powers-tool-webui"
                and health["version"] == version and health["active_job"] is None,
                "Desktop Host health mismatch")
        require(bool(request(url + "/", raw=True)), "Desktop Host static resources")
        # The catalog is for visible UI controls, not every admitted job.
        # Read-only measure is intentionally hidden but still directly submittable.
        commands = request(url + "/api/commands")["commands"]
        require(isinstance(commands, dict) and "identify" in commands
                and commands["identify"]["category"] == "discovery"
                and "measure" not in commands, "Desktop Host command catalog mismatch")
        job = request(url + "/api/jobs", {
            "command": "measure",
            "runtime": {"simulate": True, "resource": "USB0::SIM::E36312A::INSTR"},
            "parameters": {"channel": 1},
        })
        require(job.get("ok") is True and job.get("job_id"), "Host simulator job not accepted")
        deadline = time.monotonic() + 30
        while True:
            result = request(url + "/api/jobs/" + job["job_id"])
            if result["status"] in {"finished", "failed", "cancelled"}:
                break
            require(time.monotonic() < deadline, "Host simulator job timed out")
            time.sleep(0.1)
        require(result["status"] == "finished" and result.get("job_id") == job["job_id"]
                and result.get("command") == "measure"
                and result.get("runtime", {}).get("simulate") is True
                and result.get("error") is None and isinstance(result.get("result"), dict),
                "Host simulator measurement failed")
        measurement = result["result"]
        require(measurement.get("channel") == 1
                and measurement.get("resource", {}).get("simulated") is True
                and all(type(measurement.get("measurements", {}).get(key)) in (int, float)
                        for key in ("voltage", "current")),
                "Host simulator measurement result mismatch")
        process.stdin.write('{"command":"shutdown"}\n')
        process.stdin.flush()
        require(process.wait(timeout=30) == 0, "Desktop Host shutdown failed")


def smoke(bundle, work, version, invoke, env, *, basic=False, report=None):
    work.mkdir(parents=True, exist_ok=False)
    cli = bundle / "powers-tool.exe"
    launcher = bundle / "powers-tool-webui-launcher.exe"
    host = bundle / "powers-tool-webui-host.exe"
    for path in (cli, launcher, host):
        require(path.is_file(), f"Missing {path.name}")
    checks = report["standalone_checks"] if report is not None else []
    stages = report["runtime_checks"] if report is not None else {}
    def check(name, operation):
        print(f"[start] runtime-{name}", flush=True)
        try:
            operation()
        except Exception:
            stages[name] = "FAIL"
            print(f"[failed] runtime-{name}", file=sys.stderr, flush=True)
            raise
        stages[name] = "PASS"
        print(f"[passed] runtime-{name}", flush=True)

    def cli_smoke():
        passed = (invoke("packaged-cli-version", cli, "--version", cwd=work).strip()
                  == f"powers-tool {version}")
        checks.append({"name": "CLI --version", "passed": passed, "detail": version})
        require(passed, "Packaged CLI version mismatch")
        require("usage:" in invoke("packaged-cli-help", cli, "--help", cwd=work).lower(),
                "Missing packaged CLI usage")
        invoke("packaged-cli-user-guide", sys.executable, ROOT / "scripts/smoke_cli_user_guide.py",
               "--exe", cli, "--help-root", bundle / "_internal/powers_tool_cli/help",
               "--language-option=--language", cwd=work)
        identity = json.loads(invoke("packaged-simulator-identify", cli, "identify",
                                     "--simulate", "--json", "--resource",
                                     "USB0::SIM::E36312A::INSTR", cwd=work))
        require(identity["ok"] is True, "Packaged simulator identify failed")
        if not basic:
            data = json.loads(invoke("packaged-cli-manifest", cli, "manifest", "--json", cwd=work))
            require(data["event"] == "tool_manifest" and data["schema_version"] == 2
                    and data["tool_id"] == "powers" and data["tool_version"] == version
                    and data["worker_protocol"]["compatibility_policy"] == "v3-only"
                    and data["worker_protocol"]["schema_versions"] == [3], "Manifest mismatch")

    def launcher_smoke():
        # This existing windowed Tk executable may not expose stdout on Windows.
        output = invoke("packaged-webui-launcher-version", launcher, "--version", cwd=work,
                        timeout=30).strip()
        passed = not output or output == f"powers-tool-webui-launcher {version}"
        checks.append({"name": "WebUI --version", "passed": passed,
                       "detail": version if output else "Windowed process exited successfully"})
        require(passed, "Packaged Launcher version mismatch")

    check("cli", cli_smoke)
    check("launcher", launcher_smoke)
    for name in ("index.html", "styles.css", "app.js", "help/webui.html",
                 "help/webui.zh-TW.html", "help/supported-models.html",
                 "help/supported-models.zh-TW.html", "help/help.css"):
        require((bundle / "_internal/powers_tool_webui/static" / name).is_file(),
                f"Missing packaged WebUI asset: {name}")
    if not basic:
        check("worker", lambda: worker_smoke(cli, work, env))
        check("host", lambda: host_smoke([host], work, version, env))
