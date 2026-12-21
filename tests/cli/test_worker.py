from __future__ import annotations

import csv
import json
import time
import urllib.request
import urllib.error
import threading
from pathlib import Path
from unittest.mock import Mock
import pytest

import powers_tool_cli.worker_config as worker_config_mod
import powers_tool_cli.worker_execution as worker_execution_mod
import powers_tool_cli.cli as cli
from powers_tool_cli.worker import (
    WorkerHTTPHandler,
    WorkerHTTPServer,
    WorkerState,
    load_worker_config,
    run_worker,
)
from powers_tool_cli.worker_execution import _run_job_impl
from powers_tool_cli.worker_io import _write_json_artifact_atomic
from powers_tool_cli.worker_protocol import (
    FORBIDDEN_CONTEXT_ARGUMENTS,
    _validate_command_body,
)
from powers_tool_cli.cli import build_parser
from powers_tool_core.command_runner import run_core_command
from powers_tool_core.core import OperationRequest, RuntimeOptions
from powers_tool_core.errors import VisaConnectionError
from powers_tool_core.telemetry import TELEMETRY_ROW_FIELDS

SIMULATE_CONTEXT = {
    "mode": "simulate",
    "planning_model_id": "keysight-e36312a",
}
DRY_RUN_CONTEXT = {
    "mode": "dry_run",
    "planning_model_id": "keysight-e36312a",
}
LIVE_CONTEXT = {"mode": "live"}


def _worker_validation_state(tmp_path: Path, *, mode: str = "simulate") -> WorkerState:
    return WorkerState(
        {
            "id": "test",
            "type": "power",
            "enabled": True,
            "mode": mode,
            "control_host": "127.0.0.1",
            "control_port": 0,
            "artifacts_dir": str(tmp_path),
            "events_jsonl": None,
            "settings": {},
        },
        0,
    )


def _worker_snapshot_document() -> dict:
    return run_core_command(
        OperationRequest(
            "snapshot",
            RuntimeOptions(
                simulate=True,
                resource="USB0::SIM::E36312A::INSTR",
            ),
        )
    )


@pytest.mark.parametrize("schema_version", [None, 1, 2, "3", 3.0, True, False])
def test_worker_command_requires_exact_integer_schema_3(tmp_path: Path, schema_version: object) -> None:
    state = _worker_validation_state(tmp_path)
    body = {"command": "read-status", "arguments": {}}
    if schema_version is not None:
        body["schema_version"] = schema_version

    status, payload = _validate_command_body(body, state)

    assert status == 400
    assert payload["schema_version"] == 3
    assert payload["error"]["code"] == "unsupported_schema_version"
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


@pytest.mark.parametrize(
    ("startup_mode", "context", "simulate", "dry_run"),
    [
        ("live", {"mode": "live", "expected_model_id": "keysight-e36312a"}, False, False),
        ("simulate", SIMULATE_CONTEXT, True, False),
        ("live", DRY_RUN_CONTEXT, False, True),
        (
            "simulate",
            {"mode": "dry_run", "planning_profile_id": "generic-scpi"},
            False,
            True,
        ),
    ],
    ids=("live", "simulate", "dry-run-physical", "dry-run-generic"),
)
def test_worker_context_matrix(
    tmp_path: Path,
    startup_mode: str,
    context: dict[str, str],
    simulate: bool,
    dry_run: bool,
) -> None:
    state = _worker_validation_state(tmp_path, mode=startup_mode)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "read-status",
            "arguments": {},
            "context": context,
        },
        state,
    )

    assert status == 202
    admitted = payload["_admitted_request"]
    assert admitted.runtime.simulate is simulate
    assert admitted.runtime.dry_run is dry_run
    assert admitted.runtime.planning_model_id == context.get("planning_model_id")
    assert admitted.runtime.expected_model_id == context.get("expected_model_id")
    assert admitted.runtime.planning_profile_id == context.get("planning_profile_id")


@pytest.mark.parametrize(
    ("startup_mode", "context"),
    [
        ("simulate", None),
        ("simulate", []),
        ("simulate", {"mode": "simulate"}),
        (
            "simulate",
            {
                "mode": "dry_run",
                "planning_model_id": "keysight-e36312a",
                "planning_profile_id": "generic-scpi",
            },
        ),
        ("live", {"mode": "live", "planning_model_id": "keysight-e36312a"}),
        (
            "simulate",
            {"mode": "dry_run", "planning_profile_id": "unsupported"},
        ),
        ("live", SIMULATE_CONTEXT),
    ],
    ids=(
        "missing",
        "non-object",
        "simulate-missing-model",
        "dry-run-two-identities",
        "live-planning-identity",
        "unsupported-profile",
        "startup-conflict",
    ),
)
def test_worker_rejects_invalid_context_before_admission(
    tmp_path: Path,
    startup_mode: str,
    context: object,
) -> None:
    state = _worker_validation_state(tmp_path, mode=startup_mode)
    body = {
        "schema_version": 3,
        "command": "read-status",
        "arguments": {},
    }
    if context is not None:
        body["context"] = context

    status, payload = _validate_command_body(body, state)

    assert status == 400
    assert payload["error"]["code"] == "argument_error"
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


@pytest.mark.parametrize("value", ["false", "true", 0, 1, 0.0, 1.0, None, [], {}])
def test_worker_rejects_malformed_restore_boolean_before_artifacts(
    tmp_path: Path,
    value: object,
) -> None:
    state = _worker_validation_state(tmp_path)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "restore-from-snapshot",
            "context": SIMULATE_CONTEXT,
            "arguments": {
                "document": _worker_snapshot_document(),
                "channel": 1,
                "restore_output_state": value,
            },
        },
        state,
    )

    assert status == 400
    assert payload["schema_version"] == 3
    assert payload["error"]["code"] == "argument_error"
    assert "restore_output_state must be a boolean" in payload["error"]["message"]
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


def test_worker_rejects_malformed_snapshot_boolean_before_artifacts(tmp_path: Path) -> None:
    state = _worker_validation_state(tmp_path)
    snapshot = _worker_snapshot_document()
    snapshot["outputs"][0]["enabled"] = "false"

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "restore-from-snapshot",
            "context": SIMULATE_CONTEXT,
            "arguments": {"document": snapshot, "channel": 1},
        },
        state,
    )

    assert status == 400
    assert payload["schema_version"] == 3
    assert "outputs[].enabled must be a boolean" in payload["error"]["message"]
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


@pytest.mark.parametrize("channel", [True, False, 1.0, 1.9, 0.0, "1", " 1 ", None, [], {}])
def test_worker_rejects_coercible_channel_before_artifacts(
    tmp_path: Path,
    channel: object,
) -> None:
    state = _worker_validation_state(tmp_path)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "set",
            "context": SIMULATE_CONTEXT,
            "arguments": {"channel": channel, "voltage": 1.0},
        },
        state,
    )

    assert status == 400
    assert payload["schema_version"] == 3
    assert payload["error"]["code"] == "argument_error"
    assert "channel must be a positive integer" in payload["error"]["message"]
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


@pytest.mark.parametrize(
    ("command", "arguments"),
    [
        ("protection-set", {"all": False, "ocp": "on"}),
        ("protection-status", {"all": False}),
        ("clear-protection", {"all": False}),
    ],
)
def test_worker_rejects_false_protection_all_before_artifacts(
    tmp_path: Path,
    command: str,
    arguments: dict[str, object],
) -> None:
    state = _worker_validation_state(tmp_path)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": command,
            "arguments": arguments,
            "context": SIMULATE_CONTEXT,
        },
        state,
    )

    assert status == 400
    assert "all=false" in payload["error"]["message"]
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


def test_worker_restore_requires_channel_before_artifacts(tmp_path: Path) -> None:
    state = _worker_validation_state(tmp_path)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "restore-from-snapshot",
            "context": SIMULATE_CONTEXT,
            "arguments": {"document": _worker_snapshot_document()},
        },
        state,
    )

    assert status == 400
    assert "restore-from-snapshot requires channel" in payload["error"]["message"]
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


def test_worker_queues_restore_admitted_runtime(tmp_path: Path) -> None:
    state = _worker_validation_state(tmp_path)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "restore-from-snapshot",
            "context": SIMULATE_CONTEXT,
            "arguments": {"document": _worker_snapshot_document(), "channel": "all"},
        },
        state,
    )

    assert status == 202
    admitted = payload["_admitted_request"]
    assert admitted.runtime.planning_model_id == "keysight-e36312a"
    assert admitted.parameters["channel"] == "all"


def test_worker_uses_core_admission_for_multi_channel_ramp(tmp_path: Path) -> None:
    state = _worker_validation_state(tmp_path)
    body = {
        "schema_version": 3,
        "command": "ramp",
        "context": DRY_RUN_CONTEXT,
        "arguments": {
            "channels": [3, 1],
            "start_voltage": 0,
            "stop_voltage": 1,
            "step_voltage": 1,
            "current": 0.1,
        },
    }

    status, payload = _validate_command_body(body, state)

    assert status == 202
    assert payload["_admitted_request"].parameters["channels"] == (1, 3)

    body["arguments"]["channel"] = 1
    status, payload = _validate_command_body(body, state)
    assert status == 400
    assert "requires exactly one of" in payload["error"]["message"]


@pytest.mark.parametrize("pulse_channel", [True, "2", None, 4])
def test_worker_rejects_invalid_completion_pulse_channel_before_artifacts(
    tmp_path: Path,
    pulse_channel: object,
) -> None:
    state = _worker_validation_state(tmp_path)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "ramp",
            "context": DRY_RUN_CONTEXT,
            "arguments": {
                "channel": 1,
                "start_voltage": 0,
                "stop_voltage": 1,
                "step_voltage": 1,
                "current": 0.1,
                "completion_pulse_pins": [1],
                "completion_pulse_channel": pulse_channel,
            },
        },
        state,
    )

    assert status == 400
    assert payload["error"]["code"] == "argument_error"
    assert "completion_pulse_channel must be an integer from 1 to 3" in payload["error"]["message"]
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


def test_worker_uses_core_contract_for_inapplicable_parameter(tmp_path: Path) -> None:
    state = _worker_validation_state(tmp_path)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "set",
            "context": SIMULATE_CONTEXT,
            "arguments": {"channel": 1, "voltage": 1.0, "duration_ms": 1},
        },
        state,
    )

    assert status == 400
    assert "inapplicable" in payload["error"]["message"]
    assert payload["error"]["code"] == "argument_error"
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


def test_worker_rejects_completion_pulse_channel_without_pins_before_artifacts(tmp_path: Path) -> None:
    state = _worker_validation_state(tmp_path)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "ramp",
            "context": DRY_RUN_CONTEXT,
            "arguments": {
                "channel": 1,
                "start_voltage": 0,
                "stop_voltage": 1,
                "step_voltage": 1,
                "current": 0.1,
                "completion_pulse_channel": 2,
            },
        },
        state,
    )

    assert status == 400
    assert "completion_pulse_channel requires completion_pulse_pins" in payload["error"]["message"]
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


@pytest.mark.parametrize("pulse_channel", [1, 3])
def test_worker_accepts_valid_completion_pulse_channel(
    tmp_path: Path,
    pulse_channel: int,
) -> None:
    state = _worker_validation_state(tmp_path)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "ramp",
            "context": DRY_RUN_CONTEXT,
            "arguments": {
                "channel": 1,
                "start_voltage": 0,
                "stop_voltage": 1,
                "step_voltage": 1,
                "current": 0.1,
                "completion_pulse_pins": [1],
                "completion_pulse_channel": pulse_channel,
            },
        },
        state,
    )

    assert status == 202
    assert payload["arguments"]["completion_pulse_channel"] == pulse_channel
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


def test_worker_rejects_incomplete_protection_inventory_before_artifacts(tmp_path: Path) -> None:
    state = _worker_validation_state(tmp_path)
    snapshot = _worker_snapshot_document()
    snapshot["protection_settings"] = snapshot["protection_settings"][1:]

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "restore-from-snapshot",
            "context": SIMULATE_CONTEXT,
            "arguments": {"document": snapshot, "channel": "all"},
        },
        state,
    )

    assert status == 400
    assert payload["schema_version"] == 3
    assert "protection_settings does not contain channel 1" in payload["error"]["message"]
    assert state.next_job is None
    assert not (tmp_path / "jobs").exists()


@pytest.mark.parametrize("field", ["support_policy_mode", "validation_allow_pending_live_support"])
def test_worker_rejects_validation_mode_request_arguments(field: str) -> None:
    state = WorkerState(
        {
            "id": "test",
            "type": "power",
            "enabled": True,
            "mode": "live",
            "control_host": "127.0.0.1",
            "control_port": 0,
            "artifacts_dir": ".tmp_tests/worker",
            "events_jsonl": None,
            "settings": {"resource": "USB0::FAKE::E36312A::INSTR"},
        },
        0,
    )
    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "measure",
            "arguments": {"channel": 1, field: "validation"},
            "context": LIVE_CONTEXT,
        },
        state,
    )
    assert status == 400
    assert payload["error"]["code"] == "argument_error"


@pytest.mark.parametrize("field", ["support_policy_mode", "validation_allow_pending_live_support"])
def test_worker_rejects_validation_mode_setting(field: str) -> None:
    config = {
        "id": "test",
        "type": "power",
        "enabled": True,
        "mode": "live",
        "control_host": "127.0.0.1",
        "control_port": 0,
        "artifacts_dir": ".tmp_tests/worker",
        "events_jsonl": None,
        "settings": {"resource": "USB0::FAKE::E36312A::INSTR", field: "validation"},
    }
    with pytest.raises(ValueError, match="validation support policy mode"):
        worker_config_mod._validate_worker_config(config)


@pytest.mark.parametrize(
    "field",
    ["model_profile", "model", "planning_model_id", "expected_model_id", "planning_profile_id"],
)
def test_worker_rejects_identity_settings(field: str) -> None:
    config = {
        "id": "test",
        "type": "power",
        "enabled": True,
        "mode": "live",
        "control_host": "127.0.0.1",
        "control_port": 0,
        "artifacts_dir": ".tmp_tests/worker",
        "events_jsonl": None,
        "settings": {"resource": "USB0::FAKE::E36312A::INSTR", field: "keysight-e36312a"},
    }
    with pytest.raises(ValueError, match="identity selection belongs to each request"):
        worker_config_mod._validate_worker_config(config)


@pytest.mark.parametrize(
    "field",
    [
        "dry_run",
        "simulate",
        "live",
        "planning_model_id",
        "expected_model_id",
        "planning_profile_id",
        "model",
        "model_profile",
        "profile",
    ],
)
def test_worker_rejects_context_arguments_before_queue_mutation(
    tmp_path: Path,
    field: str,
) -> None:
    state = WorkerState(
        {
            "id": "test",
            "type": "power",
            "enabled": True,
            "mode": "live",
            "control_host": "127.0.0.1",
            "control_port": 0,
            "artifacts_dir": str(tmp_path),
            "events_jsonl": None,
            "settings": {"resource": "USB0::FAKE::E36312A::INSTR"},
        },
        0,
    )

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "measure",
            "arguments": {"channel": 1, field: "E36312A"},
            "context": LIVE_CONTEXT,
        },
        state,
    )

    assert status == 400
    assert payload["error"]["code"] == "argument_error"
    assert state.next_job is None
    assert state.status == "ready"
    assert not (tmp_path / "jobs").exists()


def _wait_for_json_file(path: Path, timeout: float = 3.0) -> dict:
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                last_error = exc
        time.sleep(0.05)
    if last_error is not None:
        raise AssertionError(f"{path} did not contain parseable JSON within {timeout}s") from last_error
    raise AssertionError(f"{path} was not created within {timeout}s")


def _last_stdout_json(capsys) -> dict:
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    return json.loads(lines[-1])


def _wait_for_terminal_last_job(port: int, worker_job_id: str, timeout: float = 3.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/status") as response:
            status = json.loads(response.read().decode("utf-8"))
        last_job = status["last_job"]
        if last_job is not None and last_job.get("worker_job_id") == worker_job_id:
            return last_job
        time.sleep(0.05)
    raise AssertionError(f"job {worker_job_id} never reached a terminal last_job within {timeout}s")


def _collect_memory_events(capsys, collected: list[str], *event_names: str, timeout: float = 2.0) -> list[dict]:
    deadline = time.monotonic() + timeout
    while True:
        collected.extend(
            line for line in capsys.readouterr().out.splitlines() if line.strip()
        )
        events = [json.loads(line) for line in collected]
        if any(event.get("event") in event_names for event in events):
            return events
        if time.monotonic() > deadline:
            raise AssertionError(f"stdout stream never contained {event_names} within {timeout}s")
        time.sleep(0.05)


def _run_worker_job_for_test(
    tmp_path: Path,
    *,
    command: str,
    arguments: dict,
    config: dict | None = None,
    context: dict[str, str] | None = None,
) -> dict:
    job_dir = tmp_path / f"job_{command.replace('-', '_')}_{len(list(tmp_path.iterdir()))}"
    job_dir.mkdir()
    state = WorkerState(
        config
        or {
            "id": "test",
            "type": "power",
            "enabled": True,
            "mode": "live",
            "control_host": "127.0.0.1",
            "control_port": 0,
            "artifacts_dir": str(tmp_path),
            "events_jsonl": None,
            "settings": {"resource": "USB0::FAKE::E36312A::INSTR"},
        },
        0,
    )
    if context is None:
        context = (
            SIMULATE_CONTEXT
            if state.config["mode"] == "simulate"
            else LIVE_CONTEXT
        )
    _run_job_impl(
        state,
        {
            "job_id": None,
            "worker_job_id": job_dir.name,
            "command": command,
            "arguments": arguments,
            "context": context,
            "dir": job_dir,
        },
    )
    return json.loads((job_dir / "result.json").read_text(encoding="utf-8"))


class FakeWorkerLiveSession:
    def __init__(self) -> None:
        self.queries: list[str] = []
        self.writes: list[str] = []
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.closed = True

    def query(self, command: str) -> str:
        self.queries.append(command)
        return {
            "*IDN?": "KEYSIGHT,E36312A,SERIAL0000,1.0",
            "MEAS:VOLT?": "1.0",
            "MEAS:CURR?": "0.05",
            "MEAS:VOLT? (@1)": "1.0",
            "MEAS:CURR? (@1)": "0.05",
            "MEAS:VOLT? (@2)": "2.0",
            "MEAS:CURR? (@2)": "0.10",
            "MEAS:VOLT? (@3)": "3.0",
            "MEAS:CURR? (@3)": "0.15",
        }[command]

    def write(self, command: str) -> None:
        self.writes.append(command)


@pytest.mark.parametrize("command", ["safe-off", "output-off"])
@pytest.mark.parametrize("failure", [
    "queue", "queue-close", "readback-close", "close", "diagnostic-close",
    "stop-close", "stop-on-close", "stop-diagnostic-close",
])
def test_worker_off_failure_keeps_readbacks_in_partial_result(tmp_path, monkeypatch, command, failure):
    diagnostic = '-100,"Command error"'

    class QueueFailureSession(FakeWorkerLiveSession):
        pending_error = failure.endswith("diagnostic-close")
        stopping = failure.startswith("stop-")

        def __exit__(self, *args):
            super().__exit__(*args)
            if failure.endswith("close"):
                raise VisaConnectionError("close lost")

        def query(self, command: str) -> str:
            if self.stopping and command == "OUTP? (@2)":
                state.stop_event.set()
                return "1" if failure == "stop-on-close" else "0"
            if failure == "readback-close" and command == "OUTP? (@2)":
                raise VisaConnectionError("readback lost")
            if command.startswith("OUTP? "):
                return "0"
            if command == "SYST:ERR?":
                if failure.startswith("queue"):
                    raise VisaConnectionError("Error Queue unavailable")
                if self.pending_error:
                    self.pending_error = False
                    return diagnostic
                return '0,"No error"'
            return super().query(command)

    session = QueueFailureSession()
    monkeypatch.setattr(worker_execution_mod, "open_resource", lambda *args, **kwargs: session)
    state = _worker_validation_state(tmp_path, mode="live")
    state.config.update(artifact_mode="memory", settings={"resource": "USB0::FAKE::E36312A::INSTR"})

    _run_job_impl(state, {
        "worker_job_id": "safe-off-test",
        "command": command,
        "arguments": {"channel": "all", **({"verify_after_write": True} if command == "output-off" else {})},
        "context": LIVE_CONTEXT,
        "dir": None,
    })

    terminal = state.last_job
    assert terminal["state"] == "failed"
    assert terminal["result"]["execution"]["hardware_touched"] is True
    assert terminal["error"]["details"]["domain_error"]["code"] == (
        "cleanup_failed" if session.stopping else "io_failed"
    )
    partial = terminal["error"]["details"]["partial_result"]
    message = terminal["error"]["details"]["domain_error"]["message"]
    still_on = failure == "stop-on-close"
    if session.stopping:
        assert partial["original_reason"] == "user_cancelled"
        assert any(item["operation"] == "close_session" and item["status"] == "failed"
                   and "close lost" in item["message"] for item in partial["cleanup"])
        if still_on or (failure == "stop-diagnostic-close" and command == "output-off"):
            assert partial["original_error"]
    read_failed = failure == "readback-close"
    if read_failed:
        assert "readback lost" in message
    if failure.startswith("queue"):
        assert "Error Queue unavailable" in message
    if not session.stopping:
        assert ("close lost" in message) == failure.endswith("close")
    assert partial["output_off_confirmed"] is (None if read_failed else not still_on)
    channels = (1,) if read_failed else (1, 2, 3)
    assert partial["outputs"] == [{"channel": channel, "enabled": still_on and channel == 2} for channel in channels]
    expected = {"close": [], "diagnostic-close": [diagnostic]}.get(failure.removeprefix("stop-"))
    if still_on and command == "safe-off":
        expected = []
    assert partial["instrument_errors"] == expected
    assert session.closed


def test_worker_live_requests_use_core_exact_scope_and_policy_error_code(tmp_path, monkeypatch):
    accepted_session = FakeWorkerLiveSession()
    monkeypatch.setattr(worker_execution_mod, "open_resource", lambda *args, **kwargs: accepted_session)

    accepted = _run_worker_job_for_test(
        tmp_path,
        command="measure",
        arguments={"channel": 1},
    )

    assert accepted["ok"] is True
    assert accepted_session.queries == ["*IDN?", "MEAS:VOLT?", "MEAS:CURR?"]
    assert accepted_session.closed is True

    promoted_session = FakeWorkerLiveSession()
    monkeypatch.setattr(worker_execution_mod, "open_resource", lambda *args, **kwargs: promoted_session)

    promoted = _run_worker_job_for_test(
        tmp_path,
        command="measure-all",
        arguments={},
    )

    assert promoted["ok"] is True
    assert len(promoted["data"]["channels"]) == 3
    assert promoted_session.queries[0] == "*IDN?"
    assert promoted_session.closed is True

    rejected_session = FakeWorkerLiveSession()
    monkeypatch.setattr(worker_execution_mod, "open_resource", lambda *args, **kwargs: rejected_session)
    rejected = _run_worker_job_for_test(
        tmp_path,
        command="measure-all",
        arguments={},
        config={
            "id": "test",
            "type": "power",
            "enabled": True,
            "mode": "live",
            "control_host": "127.0.0.1",
            "control_port": 0,
            "artifacts_dir": str(tmp_path),
            "events_jsonl": None,
            "settings": {"resource": "ASRL1::INSTR"},
        },
    )

    assert rejected["ok"] is False
    assert rejected["error"]["type"] == "validation"
    assert rejected["error"]["code"] == "unsupported_live_scope"
    assert rejected_session.queries == ["*IDN?"]
    assert rejected_session.writes == []
    assert rejected_session.closed is True


def test_write_json_artifact_atomic_publishes_complete_json_and_cleans_temp(tmp_path):
    result_path = tmp_path / "result.json"
    payload = {"ok": True, "data": {"value": 1}}

    _write_json_artifact_atomic(result_path, payload)

    assert json.loads(result_path.read_text(encoding="utf-8")) == payload
    assert not list(tmp_path.glob(".result.json.*.tmp"))

def test_worker_config_overrides():
    # Test that explicit CLI arguments override config file values
    parser = build_parser()
    args = parser.parse_args(["worker", "--id", "custom_id", "--mode", "live", "--control-port", "9999"])
    config = load_worker_config(args)
    assert config["id"] == "custom_id"
    assert config["mode"] == "live"
    assert config["control_port"] == 9999
    assert config["control_host"] == "127.0.0.1"


def test_worker_parser_artifact_mode_choices():
    parser = build_parser()

    assert parser.parse_args(["worker"]).artifact_mode is None
    assert (
        parser.parse_args(["worker", "--artifact-mode", "memory"]).artifact_mode
        == "memory"
    )
    assert (
        parser.parse_args(["worker", "--artifact-mode", "files"]).artifact_mode
        == "files"
    )
    with pytest.raises(SystemExit):
        parser.parse_args(["worker", "--artifact-mode", "bogus"])


def test_worker_config_artifact_mode_precedence(tmp_path):
    config_path = tmp_path / "worker.json"
    config_path.write_text(
        json.dumps({"artifact_mode": "memory"}),
        encoding="utf-8",
    )
    parser = build_parser()

    args = parser.parse_args(["worker", "--config", str(config_path)])
    config = load_worker_config(args)
    assert config["artifact_mode"] == "memory"
    assert config["events_jsonl"] is None

    args = parser.parse_args(["worker"])
    assert load_worker_config(args)["artifact_mode"] == "files"


def test_worker_config_rejects_memory_mode_with_events_file(tmp_path):
    config_path = tmp_path / "worker.json"
    config_path.write_text(
        json.dumps(
            {
                "artifact_mode": "memory",
                "events_jsonl": str(tmp_path / "events.jsonl"),
            }
        ),
        encoding="utf-8",
    )
    parser = build_parser()
    args = parser.parse_args(["worker", "--config", str(config_path)])

    with pytest.raises(ValueError, match="events.jsonl"):
        load_worker_config(args)


def test_worker_serial_settings_pass_through_to_runtime(tmp_path, monkeypatch):
    config = {
        "id": "power_1",
        "type": "power",
        "enabled": True,
        "mode": "live",
        "control_host": "127.0.0.1",
        "control_port": 0,
        "artifacts_dir": str(tmp_path),
        "events_jsonl": None,
        "settings": {
            "resource": "ASRL1::INSTR",
            "backend": None,
            "timeout_ms": 5000,
            "serial_options": {
                "baud_rate": 9600,
                "data_bits": 8,
                "read_termination": "CRLF",
                "write_termination": "LF",
            },
            "serial_remote": True,
            "serial_local_on_close": True,
            "safety_config": None,
            "allow_output_writes": False,
        },
    }
    state = WorkerState(config, 0)
    captured = {}

    def fake_run_core_command(request, **kwargs):
        captured["runtime"] = request.runtime
        return {"ok": True}

    monkeypatch.setattr(worker_execution_mod, "run_core_command", fake_run_core_command)

    _run_job_impl(
        state,
        {
            "job_id": None,
            "worker_job_id": "job_serial",
            "command": "identify",
            "arguments": {},
            "context": LIVE_CONTEXT,
            "dir": tmp_path,
        },
    )

    runtime = captured["runtime"]
    assert runtime.serial_options.baud_rate == 9600
    assert runtime.serial_options.data_bits == 8
    assert runtime.serial_options.read_termination == "\r\n"
    assert runtime.serial_options.write_termination == "\n"
    assert runtime.serial_remote is True
    assert runtime.serial_local_on_close is True


@pytest.fixture
def running_worker(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    events_jsonl = tmp_path / "events.jsonl"
    
    parser = build_parser()
    args = parser.parse_args([
        "worker",
        "--id", "test_worker_1",
        "--mode", "simulate",
        "--resource", "USB0::SIM::E36312A::INSTR",
        "--control-port", "0",
        "--artifacts-dir", str(artifacts_dir),
        "--events-jsonl", str(events_jsonl)
    ])
    
    worker_thread = threading.Thread(target=run_worker, args=(args,), daemon=True)
    worker_thread.start()
    
    actual_port = None
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if events_jsonl.exists():
            lines = events_jsonl.read_text(encoding="utf-8").splitlines()
            for line in lines:
                try:
                    data = json.loads(line)
                    if data.get("event") == "ready":
                        status_url = data.get("status_url")
                        actual_port = int(status_url.split(":")[-1].split("/")[0])
                        break
                except Exception:
                    pass
        if actual_port is not None:
            break
        time.sleep(0.05)
        
    if actual_port is None:
        raise RuntimeError("Worker failed to start or did not emit ready event within timeout")
        
    yield {
        "port": actual_port,
        "artifacts_dir": artifacts_dir,
        "events_jsonl": events_jsonl,
        "thread": worker_thread,
    }
    
    # Graceful stop
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{actual_port}/stop",
            data=b"{}",
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=1.0) as res:
            res.read()
    except Exception:
        pass
    worker_thread.join(timeout=1.5)


@pytest.fixture
def running_memory_worker(tmp_path, capsys):
    parser = build_parser()
    args = parser.parse_args([
        "worker",
        "--id", "test_memory_worker",
        "--mode", "simulate",
        "--resource", "USB0::SIM::E36312A::INSTR",
        "--control-port", "0",
        "--artifact-mode", "memory",
    ])

    worker_thread = threading.Thread(target=run_worker, args=(args,), daemon=True)
    worker_thread.start()

    stdout_lines: list[str] = []
    ready = None
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and ready is None:
        stdout_lines.extend(
            line for line in capsys.readouterr().out.splitlines() if line.strip()
        )
        for line in stdout_lines:
            data = json.loads(line)
            if data.get("event") == "ready":
                ready = data
                break
        if ready is None:
            time.sleep(0.05)

    if ready is None:
        raise RuntimeError("memory Worker failed to start or did not emit ready event within timeout")

    assert ready["artifact_mode"] == "memory"
    assert "artifacts_dir" not in ready
    port = int(ready["status_url"].split(":")[-1].split("/")[0])

    yield {
        "port": port,
        "tmp_path": tmp_path,
        "run_id": ready["run_id"],
        "stdout_lines": stdout_lines,
    }

    # Graceful stop
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/stop",
            data=b"{}",
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=1.0) as res:
            res.read()
    except Exception:
        pass
    worker_thread.join(timeout=1.5)


def test_worker_status_endpoint(running_worker):
    port = running_worker["port"]
    url = f"http://127.0.0.1:{port}/status"
    with urllib.request.urlopen(url) as response:
        assert response.status == 200
        data = json.loads(response.read().decode("utf-8"))
        assert data["schema_version"] == 3
        assert data["service"] == "powers-tool"
        assert data["status"] == "ready"
        assert data["worker_state"] == "running"
        assert data["fatal_error"] is None
        assert data["run_id"]
        assert data["active_job"] is None and data["last_job"] is None
        assert data["features"]["common.async_jobs"] == {"contract_version": 1}
        assert data["features"]["common.job_cancel"] == {
            "contract_version": 1, "commands": ["ramp", "ramp-list", "sequence", "log"],
        }
        assert data["cancel_url"] == f"http://127.0.0.1:{port}/cancel"
        assert data["queue_size"] == 0
        assert "command_url" in data
        assert "trigger_url" not in data
        ready = json.loads(running_worker["events_jsonl"].read_text(encoding="utf-8").splitlines()[0])
        assert ready["event"] == "ready"
        assert all(ready[field] == data[field] for field in (
            "run_id", "features", "command_url", "status_url", "stop_url", "cancel_url",
        ))


def test_worker_command_execution(running_worker):
    port = running_worker["port"]
    artifacts_dir = running_worker["artifacts_dir"]
    events_jsonl = running_worker["events_jsonl"]
    
    url = f"http://127.0.0.1:{port}/command"
    payload = {
        "schema_version": 3,
        "command": "read-status",
        "arguments": {"channel": 1},
        "context": SIMULATE_CONTEXT,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    
    with urllib.request.urlopen(req) as response:
        assert response.status == 202
        data = json.loads(response.read().decode("utf-8"))
        assert data["schema_version"] == 3
        assert data["status"] == "accepted"
        job_id = data["worker_job_id"]
        assert Path(data["artifact_path"]).name == job_id
        assert not data["artifact_path"].endswith("result.json")
        
    result_file = artifacts_dir / "jobs" / job_id / "result.json"
    request_file = artifacts_dir / "jobs" / job_id / "request.json"
    
    assert request_file.exists()
    request_data = json.loads(request_file.read_text(encoding="utf-8"))
    assert request_data["schema_version"] == 2
    assert "job_id" not in request_data
    assert request_data["context"] == SIMULATE_CONTEXT
    assert request_data["arguments"]["channel"] == 1
    assert not (
        FORBIDDEN_CONTEXT_ARGUMENTS
        & set(request_data["arguments"])
    )
    result_data = _wait_for_json_file(result_file)
    assert result_data["schema_version"] == 2
    assert result_data["ok"] is True
    assert result_data["worker_job_id"] == job_id
    assert result_data["command"]["name"] == "read-status"
    assert result_data["status"] == "succeeded"
    events = [
        json.loads(line)
        for line in events_jsonl.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert events
    assert all(event["schema_version"] == 3 for event in events)
    assert all(event["run_id"] == result_data["run_id"] for event in events)


def test_worker_simulated_log_writes_worker_owned_telemetry(running_worker) -> None:
    port = running_worker["port"]
    artifacts_dir = running_worker["artifacts_dir"]
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/command",
        data=json.dumps(
            {
                "schema_version": 3,
                "command": "log",
                "arguments": {
                    "channels": [1, 3],
                    "interval_sec": 0.01,
                    "samples": 2,
                },
                "context": SIMULATE_CONTEXT,
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:
        accepted = json.loads(response.read().decode("utf-8"))

    job_dir = artifacts_dir / "jobs" / accepted["worker_job_id"]
    result = _wait_for_json_file(job_dir / "result.json")
    assert (job_dir / "request.json").exists()
    assert result["ok"] is True
    assert result["data"] == {
        "channels": [1, 3],
        "duration_sec": None,
        "interval_sec": 0.01,
        "samples_requested": 2,
        "samples_written": 2,
        "stop_reason": "completed",
    }

    with (job_dir / "telemetry.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert [int(row["channel"]) for row in rows] == [1, 3, 1, 3]
    events = [
        json.loads(line)
        for line in (job_dir / "telemetry.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [event["event"] for event in events] == [
        "sample",
        "sample",
        "sample",
        "sample",
        "summary",
    ]


def test_memory_worker_command_keeps_result_in_state_without_files(
    running_memory_worker, capsys
):
    handle = running_memory_worker
    request = urllib.request.Request(
        f"http://127.0.0.1:{handle['port']}/command",
        data=json.dumps(
            {
                "schema_version": 3,
                "command": "measure",
                "arguments": {"channel": 2},
                "context": SIMULATE_CONTEXT,
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:
        accepted = json.loads(response.read().decode("utf-8"))

    assert accepted["schema_version"] == 3
    assert accepted["status"] == "accepted"
    worker_job_id = accepted["worker_job_id"]
    assert worker_job_id
    assert "artifact_path" not in accepted

    last_job = _wait_for_terminal_last_job(handle["port"], worker_job_id)
    assert last_job["status"] == "succeeded"
    result = last_job["result"]
    assert result["schema_version"] == 2
    assert result["ok"] is True
    assert result["status"] == "succeeded"
    assert result["worker_job_id"] == worker_job_id
    assert result["command"] == {"name": "measure"}
    assert result["data"]["measurements"] == {"voltage": 0.0, "current": 0.0}

    events = _collect_memory_events(capsys, handle["stdout_lines"], "job_finished")
    finished = [event for event in events if event["event"] == "job_finished"]
    assert len(finished) == 1
    assert finished[0]["worker_job_id"] == worker_job_id
    assert finished[0]["result"]["data"] == result["data"]

    assert list(handle["tmp_path"].iterdir()) == []


def test_memory_worker_log_streams_samples_without_telemetry_files(
    running_memory_worker, capsys
):
    handle = running_memory_worker
    request = urllib.request.Request(
        f"http://127.0.0.1:{handle['port']}/command",
        data=json.dumps(
            {
                "schema_version": 3,
                "command": "log",
                "arguments": {"channels": [1], "interval_sec": 0.01, "samples": 2},
                "context": SIMULATE_CONTEXT,
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:
        accepted = json.loads(response.read().decode("utf-8"))

    assert "artifact_path" not in accepted
    worker_job_id = accepted["worker_job_id"]

    last_job = _wait_for_terminal_last_job(handle["port"], worker_job_id)
    assert last_job["status"] == "succeeded"
    assert last_job["result"]["data"] == {
        "channels": [1],
        "duration_sec": None,
        "interval_sec": 0.01,
        "samples_requested": 2,
        "samples_written": 2,
        "stop_reason": "completed",
    }

    events = _collect_memory_events(
        capsys, handle["stdout_lines"], "sample", "job_finished"
    )
    samples = [event for event in events if event["event"] == "sample"]
    assert [sample["sample"]["channel"] for sample in samples] == [1, 1]
    assert all(sample["worker_job_id"] == worker_job_id for sample in samples)
    assert all(sample["run_id"] == handle["run_id"] for sample in samples)
    assert all(set(sample["sample"]) == set(TELEMETRY_ROW_FIELDS) for sample in samples)

    assert list(handle["tmp_path"].iterdir()) == []


@pytest.mark.parametrize(
    ("arguments", "context"),
    [
        ({"channel": 1, "interval_sec": 1.0}, SIMULATE_CONTEXT),
        (
            {"channel": 1, "interval_sec": 1.0, "samples": 1, "csv": "x.csv"},
            SIMULATE_CONTEXT,
        ),
        (
            {"channel": 1, "interval_sec": 1.0, "samples": 1, "jsonl": "x.jsonl"},
            SIMULATE_CONTEXT,
        ),
        (
            {"channel": 1, "interval_sec": 1.0, "samples": 1, "append": True},
            SIMULATE_CONTEXT,
        ),
        (
            {"channel": 1, "interval_sec": 1.0, "samples": 1},
            DRY_RUN_CONTEXT,
        ),
    ],
)
def test_worker_rejects_invalid_log_before_artifacts(
    tmp_path: Path, arguments: dict, context: dict
) -> None:
    state = _worker_validation_state(tmp_path)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "log",
            "arguments": arguments,
            "context": context,
        },
        state,
    )

    assert status == 400
    assert payload["error"]["code"] == "argument_error"
    assert not (tmp_path / "jobs").exists()


def test_worker_log_cancel_preserves_complete_cycles_without_safe_off(
    running_worker,
) -> None:
    port = running_worker["port"]
    artifacts_dir = running_worker["artifacts_dir"]
    command_request = urllib.request.Request(
        f"http://127.0.0.1:{port}/command",
        data=json.dumps(
            {
                "schema_version": 3,
                "command": "log",
                "arguments": {
                    "channel": "all",
                    "interval_sec": 0.2,
                    "samples": 100,
                },
                "context": SIMULATE_CONTEXT,
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(command_request) as response:
        accepted = json.loads(response.read().decode("utf-8"))

    worker_job_id = accepted["worker_job_id"]
    job_dir = artifacts_dir / "jobs" / worker_job_id
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        telemetry_csv = job_dir / "telemetry.csv"
        if telemetry_csv.exists() and len(
            telemetry_csv.read_text(encoding="utf-8").splitlines()
        ) >= 4:
            break
        time.sleep(0.02)
    else:
        raise AssertionError("log did not write its first complete cycle")

    cancel_request = urllib.request.Request(
        f"http://127.0.0.1:{port}/cancel",
        data=json.dumps(
            {"schema_version": 3, "worker_job_id": worker_job_id}
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(cancel_request) as response:
        assert response.status == 202

    result = _wait_for_json_file(job_dir / "result.json")
    assert result["status"] == "cancelled"
    assert result["data"]["stop_reason"] == "cancelled"
    assert result["metadata"]["cleanup"] == []

    with (job_dir / "telemetry.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows
    assert len(rows) == result["data"]["samples_written"] * 3
    assert len(rows) % 3 == 0
    jsonl_events = [
        json.loads(line)
        for line in (job_dir / "telemetry.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert sum(event["event"] == "sample" for event in jsonl_events) == len(rows)
    assert jsonl_events[-1]["event"] == "summary"


def test_worker_trigger_endpoint_removed(running_worker):
    port = running_worker["port"]
    url = f"http://127.0.0.1:{port}/trigger"
    req = urllib.request.Request(
        url,
        data=b"{}",
        headers={"Content-Type": "application/json"}
    )
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)
    assert exc_info.value.code == 404


def test_worker_invalid_command(running_worker):
    port = running_worker["port"]
    url = f"http://127.0.0.1:{port}/command"
    payload = {
        "schema_version": 3,
        "command": "invalid_command_name"
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)
    assert exc_info.value.code == 400


@pytest.mark.parametrize("field", ["completion_pulse_mode", "completion_pulse_dwell_ms", "wait_timeout_ms", "poll_ms"])
def test_worker_rejects_removed_ramp_native_fields_before_artifact(running_worker, field):
    url = f"http://127.0.0.1:{running_worker['port']}/command"
    payload = {
        "schema_version": 3,
        "command": "ramp",
        "context": DRY_RUN_CONTEXT,
        "arguments": {
            "channel": 1,
            "start_voltage": 0,
            "stop_voltage": 1,
            "step_voltage": 0.5,
            "current": 0.1,
            field: "native" if field == "completion_pulse_mode" else 10,
        },
    }
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})

    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)

    assert exc_info.value.code == 400
    jobs_dir = running_worker["artifacts_dir"] / "jobs"
    assert not jobs_dir.exists() or not list(jobs_dir.iterdir())


@pytest.mark.parametrize("loop_count", [0, -1, 10_001, True, 1.5, "2", None])
def test_worker_rejects_invalid_ramp_loop_count_before_artifact(running_worker, loop_count):
    url = f"http://127.0.0.1:{running_worker['port']}/command"
    payload = {
        "schema_version": 3,
        "command": "ramp",
        "context": DRY_RUN_CONTEXT,
        "arguments": {
            "channel": 1,
            "start_voltage": 0,
            "stop_voltage": 1,
            "step_voltage": 0.5,
            "current": 0.1,
            "loop_count": loop_count,
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )

    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)

    assert exc_info.value.code == 400
    jobs_dir = running_worker["artifacts_dir"] / "jobs"
    assert not jobs_dir.exists() or not list(jobs_dir.iterdir())


@pytest.mark.parametrize(
    "resource",
    [
        "USB0::SIM::EDU36311A::INSTR",
        "ASRL1::SIM::E3646A::INSTR",
    ],
)
def test_worker_general_completion_pulse_execution_uses_core_model_gate(
    tmp_path: Path,
    resource: str,
) -> None:
    payload = _run_worker_job_for_test(
        tmp_path,
        command="apply",
        arguments={
            "channel": 1,
            "voltage": 1.0,
            "current": 0.05,
            "completion_pulse_pins": [1],
        },
        config={
            "id": "test",
            "type": "power",
            "enabled": True,
            "mode": "simulate",
            "control_host": "127.0.0.1",
            "control_port": 0,
            "artifacts_dir": str(tmp_path),
            "events_jsonl": None,
            "settings": {"resource": resource},
        },
        context={
            "mode": "simulate",
            "planning_model_id": (
                "keysight-edu36311a"
                if "EDU36311A" in resource
                else "keysight-e3646a"
            ),
        },
    )

    assert payload["ok"] is False
    assert payload["execution"] == {
        "mode": "simulate",
        "dry_run": False,
        "hardware_touched": False,
    }
    assert payload["error"]["code"] == "argument_error"
    assert "require planning_model_id 'keysight-e36312a'" in payload["error"]["message"]


def test_worker_general_completion_pulse_e36312a_execution_stays_supported(
    tmp_path: Path,
) -> None:
    payload = _run_worker_job_for_test(
        tmp_path,
        command="apply",
        arguments={
            "channel": 1,
            "voltage": 1.0,
            "current": 0.05,
            "completion_pulse_pins": [1],
        },
        config={
            "id": "test",
            "type": "power",
            "enabled": True,
            "mode": "simulate",
            "control_host": "127.0.0.1",
            "control_port": 0,
            "artifacts_dir": str(tmp_path),
            "events_jsonl": None,
            "settings": {"resource": "USB0::SIM::E36312A::INSTR"},
        },
    )

    assert payload["ok"] is True
    assert payload["execution"] == {
        "mode": "simulate",
        "dry_run": False,
        "hardware_touched": False,
    }
    assert payload["data"]["plan"]["operation"] == {"name": "apply"}
    assert payload["data"]["state_source"] == "simulate"
    assert payload["data"]["hardware_touched"] is False


def test_cli_send_command_dry_run_does_not_send_http(capsys):
    exit_code = cli.main([
        "send-command",
        "--command",
        "read-status",
        "--context-json",
        json.dumps(DRY_RUN_CONTEXT),
        "--dry-run",
        "--json",
    ])
    payload = _last_stdout_json(capsys)
    assert exit_code == 0
    assert payload["request"]["command"] == "read-status"
    assert payload["request"]["arguments"] == {}
    assert payload["request"]["context"] == DRY_RUN_CONTEXT


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("--context-json", "[]"),
        ("--context-json", '{"mode":"simulate"}'),
        ("--arguments-json", '{"planning_model_id":"keysight-e36312a"}'),
    ],
)
def test_cli_send_command_rejects_invalid_local_context(
    capsys,
    option: str,
    value: str,
) -> None:
    argv = [
        "send-command",
        "--command",
        "read-status",
        "--context-json",
        json.dumps(DRY_RUN_CONTEXT),
        option,
        value,
        "--json",
    ]

    assert cli.main(argv) == 2
    payload = _last_stdout_json(capsys)
    assert payload["error"]["code"] == "argument_error"


def test_cli_lifecycle_status_reads_worker(running_worker, capsys):
    port = str(running_worker["port"])
    exit_code = cli.main(["status", "--port", port, "--json"])
    payload = _last_stdout_json(capsys)
    assert exit_code == 0
    assert payload["service"] == "powers-tool"
    assert payload["status"] == "ready"
    assert "command_url" in payload
    assert "trigger_url" not in payload


def test_cli_send_command_accepts_and_reports_worker_artifact(running_worker, capsys):
    port = str(running_worker["port"])
    exit_code = cli.main([
        "send-command",
        "--port",
        port,
        "--command",
        "read-status",
        "--context-json",
        json.dumps(DRY_RUN_CONTEXT),
        "--json",
    ])
    payload = _last_stdout_json(capsys)
    assert exit_code == 0
    assert payload["status"] == "accepted"
    assert payload["command"] == "read-status"
    assert payload["job_id"] is None
    assert payload["worker_job_id"]
    assert not payload["artifact_path"].endswith("result.json")
    assert payload["ok"] is True
    assert payload["http_status"] == 202
    assert payload["request_sent"] is True


def test_worker_readonly_dry_run_does_not_open_live_resource(tmp_path, monkeypatch):
    from powers_tool_core import connection

    artifacts_dir = tmp_path / "artifacts"
    events_jsonl = tmp_path / "events.jsonl"

    fail_open_resource = Mock(side_effect=AssertionError("dry-run must not open VISA"))
    factory = Mock(side_effect=AssertionError("dry-run must not create a VISA manager"))
    monkeypatch.setattr(worker_execution_mod, "open_resource", fail_open_resource)
    monkeypatch.setattr(connection, "create_resource_manager", factory)
    parser = build_parser()
    args = parser.parse_args([
        "worker",
        "--id", "live_dry_run_worker",
        "--mode", "live",
        "--resource", "USB0::FAKE::E36312A::INSTR",
        "--control-port", "0",
        "--artifacts-dir", str(artifacts_dir),
        "--events-jsonl", str(events_jsonl),
    ])

    worker_thread = threading.Thread(target=run_worker, args=(args,), daemon=True)
    worker_thread.start()

    actual_port = None
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if events_jsonl.exists():
            for line in events_jsonl.read_text(encoding="utf-8").splitlines():
                data = json.loads(line)
                if data.get("event") == "ready":
                    actual_port = int(data["status_url"].split(":")[-1].split("/")[0])
                    break
        if actual_port is not None:
            break
        time.sleep(0.05)

    try:
        assert actual_port is not None
        jobs_before = set((artifacts_dir / "jobs").glob("*"))
        for command, arguments in (("identify", {}), ("error", {}), ("measure", {"channel": 1})):
            rejected = urllib.request.Request(
                f"http://127.0.0.1:{actual_port}/command",
                data=json.dumps({
                    "schema_version": 3,
                    "command": command,
                    "arguments": arguments,
                    "context": DRY_RUN_CONTEXT,
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with pytest.raises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(rejected)
            assert raised.value.code == 400
            rejection = json.loads(raised.value.read().decode("utf-8"))
            assert rejection["error"]["code"] == "argument_error"
            assert "dry-run" in rejection["error"]["message"]
            assert set((artifacts_dir / "jobs").glob("*")) == jobs_before
        fail_open_resource.assert_not_called()
        factory.assert_not_called()
        req = urllib.request.Request(
            f"http://127.0.0.1:{actual_port}/command",
            data=json.dumps({
                "schema_version": 3,
                "command": "read-status",
                "arguments": {},
                "context": DRY_RUN_CONTEXT,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req) as res:
            job_id = json.loads(res.read().decode("utf-8"))["worker_job_id"]

        result_file = artifacts_dir / "jobs" / job_id / "result.json"
        result_data = _wait_for_json_file(result_file)
        assert result_data["ok"] is True
        assert result_data["execution"]["mode"] == "live"
        assert result_data["execution"]["dry_run"] is True
        assert result_data["execution"]["hardware_touched"] is False
        assert result_data["data"]["plan"]["hardware_touched"] is False
        fail_open_resource.assert_not_called()
        factory.assert_not_called()
    finally:
        if actual_port is not None:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{actual_port}/stop", data=b"{}", timeout=1.0)
            except Exception:
                pass
        worker_thread.join(timeout=1.0)


def test_worker_measure_all_rejects_channel_filter(running_worker):
    port = running_worker["port"]
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/command",
        data=json.dumps({
            "schema_version": 3,
            "command": "measure-all",
            "arguments": {"channel": 1},
            "context": SIMULATE_CONTEXT,
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)
    assert exc_info.value.code == 400
    result_data = json.loads(exc_info.value.read().decode("utf-8"))
    assert result_data["error"]["code"] == "argument_error"
    assert "all channels" in result_data["error"]["message"]


@pytest.mark.parametrize("command", ["output-on", "output-off", "output-state", "cycle-output"])
def test_worker_output_commands_accept_all_channel_dry_run(running_worker, command):
    port = running_worker["port"]
    artifacts_dir = running_worker["artifacts_dir"]
    arguments = {"channel": "all"}
    if command == "cycle-output":
        arguments["duration_ms"] = 250
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/command",
        data=json.dumps({
            "schema_version": 3,
            "command": command,
            "arguments": arguments,
            "context": DRY_RUN_CONTEXT,
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )

    with urllib.request.urlopen(req) as res:
        assert res.status == 202
        job_id = json.loads(res.read().decode("utf-8"))["worker_job_id"]

    result_data = _wait_for_json_file(artifacts_dir / "jobs" / job_id / "result.json")
    assert result_data["ok"] is True
    assert result_data["request"]["arguments"]["channel"] == "all"
    assert "planning_model_id" not in result_data["request"]["arguments"]
    plan = result_data["data"].get("plan", result_data["data"])
    assert plan["target"]["channel"] == "all"
    assert plan["target"]["planning_model_id"] == "keysight-e36312a"


def test_worker_dry_run_explicit_e36312a_planning_model_id_still_works(tmp_path):
    result = _run_worker_job_for_test(
        tmp_path,
        command="output-on",
        arguments={"channel": 1},
        context=DRY_RUN_CONTEXT,
    )

    assert result["ok"] is True
    assert result["data"]["target"]["planning_model_id"] == "keysight-e36312a"
    assert result["data"]["target"]["channel"] == 1


def test_worker_dry_run_explicit_e3646a_uses_e3646a_channel_rules(tmp_path):
    result = _run_worker_job_for_test(
        tmp_path,
        command="output-on",
        arguments={"channel": 3},
        context={
            "mode": "dry_run",
            "planning_model_id": "keysight-e3646a",
        },
    )

    assert result["ok"] is False
    assert result["error"]["type"] == "validation"
    assert result["error"]["code"] == "argument_error"
    assert "channel 3 is not supported" in result["error"]["message"]
    assert "(1, 2)" in result["error"]["message"]


def test_worker_e3646a_over_rating_reports_validation_failure(tmp_path):
    result = _run_worker_job_for_test(
        tmp_path,
        command="set",
        arguments={"channel": 2, "voltage": 20.01},
        config={"id": "test", "mode": "simulate", "settings": {}, "artifacts_dir": str(tmp_path)},
        context={"mode": "simulate", "planning_model_id": "keysight-e3646a"},
    )

    assert result["ok"] is False
    assert result["execution"]["hardware_touched"] is False
    assert result["error"]["type"] == "validation"
    assert result["error"]["code"] == "argument_error"
    assert "official DC output rating" in result["error"]["message"]


def test_worker_simulate_planning_model_id_resource_mismatch_fails(tmp_path):
    config = {
        "id": "test",
        "type": "power",
        "enabled": True,
        "mode": "simulate",
        "control_host": "127.0.0.1",
        "control_port": 0,
        "artifacts_dir": str(tmp_path),
        "events_jsonl": None,
        "settings": {"resource": "USB0::SIM::E36312A::INSTR"},
    }
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "output-on",
            "arguments": {"channel": 1},
            "context": {
                "mode": "simulate",
                "planning_model_id": "keysight-e3646a",
            },
        },
        state,
    )

    assert status == 400
    assert payload["error"]["code"] == "argument_error"
    assert "does not match" in payload["error"]["message"]
    assert state.next_job is None


def test_worker_result_artifact_write_failure_reports_artifact_error_without_fake_path(tmp_path, monkeypatch):
    config = {
        "id": "artifact_worker",
        "type": "power",
        "enabled": True,
        "mode": "simulate",
        "control_host": "127.0.0.1",
        "control_port": 0,
        "artifacts_dir": str(tmp_path / "artifacts"),
        "events_jsonl": str(tmp_path / "events.jsonl"),
        "settings": {
            "resource": "USB0::SIM::E36312A::INSTR",
        },
    }
    state = WorkerState(config, 0)
    job_dir = tmp_path / "jobs" / "job_artifact_error"
    job_dir.mkdir(parents=True)
    job = {
        "job_id": None,
        "worker_job_id": "job_artifact_error",
        "command": "read-status",
        "arguments": {},
        "context": DRY_RUN_CONTEXT,
        "dir": job_dir,
    }

    def fail_artifact_write(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(worker_execution_mod, "_write_json_artifact_atomic", fail_artifact_write)

    _run_job_impl(state, job)

    assert state.last_job["status"] == "failed"
    assert state.last_job["error"]["code"] == "artifact_error"
    assert state.last_job["error"]["category"] == "worker"
    assert state.last_job["artifact_available"] is False
    assert "artifact_path" not in state.last_job
    assert state.last_job["artifact_error"]["code"] == "artifact_error"


def test_worker_rejects_invalid_config_mode(tmp_path):
    cfg = tmp_path / "worker.json"
    cfg.write_text(json.dumps({"mode": "preview"}), encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(["worker", "--config", str(cfg)])

    with pytest.raises(ValueError, match="Worker mode"):
        load_worker_config(args)


def test_worker_rejects_invalid_default_action(tmp_path):
    cfg = tmp_path / "worker.json"
    cfg.write_text(
        json.dumps({"settings": {"default_action": {"command": "sequence", "parameters": {}}}}),
        encoding="utf-8",
    )
    parser = build_parser()
    args = parser.parse_args(["worker", "--config", str(cfg)])

    with pytest.raises(ValueError, match="default_action is not supported"):
        load_worker_config(args)


def test_worker_live_output_sequence_validation(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    events_jsonl = tmp_path / "events.jsonl"
    
    parser = build_parser()
    args = parser.parse_args([
        "worker",
        "--id", "live_worker_1",
        "--mode", "live",
        "--resource", "USB0::SIM::E36312A::INSTR",
        "--control-port", "0",
        "--artifacts-dir", str(artifacts_dir),
        "--events-jsonl", str(events_jsonl)
    ])
    
    worker_thread = threading.Thread(target=run_worker, args=(args,), daemon=True)
    worker_thread.start()
    
    actual_port = None
    for _ in range(50):
        if events_jsonl.exists():
            lines = events_jsonl.read_text(encoding="utf-8").splitlines()
            for line in lines:
                data = json.loads(line)
                if data.get("event") == "ready":
                    actual_port = int(data.get("status_url").split(":")[-1].split("/")[0])
                    break
        if actual_port:
            break
        time.sleep(0.05)
        
    try:
        url = f"http://127.0.0.1:{actual_port}/command"
        payload = {
            "schema_version": 3,
            "command": "sequence",
            "context": LIVE_CONTEXT,
            "arguments": {
                "document": {
                    "version": 1,
                    "steps": [
                        {"index": 1, "action": "set", "channel": 1, "voltage": 2.0, "current": 0.1}
                    ]
                }
            }
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req)
        assert exc_info.value.code == 409
        result_data = json.loads(exc_info.value.read().decode("utf-8"))
        assert result_data["reason"] == "output_changes_not_allowed"
        
    finally:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{actual_port}/stop", data=b"{}", timeout=1.0)
        except Exception:
            pass
        worker_thread.join(timeout=1.0)


def test_worker_simulate_numeric_parity(running_worker):
    # Each new Worker starts with all simulated outputs off.
    port = running_worker["port"]
    artifacts_dir = running_worker["artifacts_dir"]
    
    url = f"http://127.0.0.1:{port}/command"
    payload = {
        "schema_version": 3,
        "command": "measure-all",
        "context": SIMULATE_CONTEXT,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req) as res:
        assert res.status == 202
        job_id = json.loads(res.read().decode("utf-8"))["worker_job_id"]
        
    result_file = artifacts_dir / "jobs" / job_id / "result.json"
    result_data = _wait_for_json_file(result_file)
    assert result_data["ok"] is True
    assert result_data["status"] == "succeeded"
    
    # Parity check: channel measurements match exactly the simulated responses of SimulatedResource
    channels = result_data["data"]["channels"]
    assert len(channels) == 3
    assert channels[0]["channel"] == 1
    assert channels[0]["measurements"]["voltage"] == 0.0
    assert channels[1]["channel"] == 2
    assert channels[1]["measurements"]["voltage"] == 0.0
    assert channels[2]["channel"] == 3
    assert channels[2]["measurements"]["voltage"] == 0.0


def test_worker_model_unsupported_error_mapping(running_worker):
    # Verify unsupported models correctly propagate validation/unsupported error rather than connection_failed
    # EDU36311A does not support measure-all command!
    # Let's change the worker config's resource dynamically, or start an EDU36311A simulated worker
    artifacts_dir = running_worker["artifacts_dir"]
    
    # Start separate worker for EDU36311A simulate
    parser = build_parser()
    edu_art_dir = artifacts_dir / "edu_art"
    args = parser.parse_args([
        "worker",
        "--id", "edu_worker",
        "--mode", "simulate",
        "--resource", "USB0::SIM::EDU36311A::INSTR",
        "--control-port", "0",
        "--artifacts-dir", str(edu_art_dir)
    ])
    
    edu_thread = threading.Thread(target=run_worker, args=(args,), daemon=True)
    edu_thread.start()
    
    # Find actual port of EDU worker
    edu_port = None
    deadline = time.monotonic() + 5.0
    edu_jsonl = edu_art_dir / "events.jsonl"
    while time.monotonic() < deadline:
        if edu_jsonl.exists():
            lines = edu_jsonl.read_text(encoding="utf-8").splitlines()
            for line in lines:
                try:
                    data = json.loads(line)
                    if data.get("event") == "ready":
                        edu_port = int(data.get("status_url").split(":")[-1].split("/")[0])
                        break
                except Exception:
                    pass
        if edu_port is not None:
            break
        time.sleep(0.05)
        
    try:
        url = f"http://127.0.0.1:{edu_port}/command"
        payload = {
            "schema_version": 3,
            "command": "measure-all",
            "context": {
                "mode": "simulate",
                "planning_model_id": "keysight-edu36311a",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req)
        assert exc_info.value.code == 400
        response = json.loads(exc_info.value.read().decode("utf-8"))
        assert response["schema_version"] == 3
        assert response["error"]["code"] == "argument_error"
        assert "not supported" in response["error"]["message"]
        assert not (edu_art_dir / "jobs").exists()
        
    finally:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{edu_port}/stop", data=b"{}", timeout=1.0)
        except Exception:
            pass
        edu_thread.join(timeout=1.0)


@pytest.mark.parametrize(
    ("status", "stop_request", "expected_code", "reason"),
    [
        ("ready", "none", 202, None),
        ("busy", "none", 409, "busy"),
        ("ready", "event", 409, "run_not_ready"),
        ("ready", "flag", 409, "run_not_ready"),
        ("busy", "event", 409, "run_not_ready"),
        ("busy", "flag", 409, "run_not_ready"),
        ("ready", "http", 409, "run_not_ready"),
    ],
)
def test_worker_command_admission_after_stop(
    tmp_path, monkeypatch, capsys, status, stop_request, expected_code, reason
):
    state = _worker_validation_state(tmp_path)
    state.status = status
    if status == "busy":
        state.active_job = {"worker_job_id": "existing", "command": "read-status"}
        state.next_job = {"worker_job_id": "existing"}
    active_job, next_job = state.active_job, state.next_job
    open_resource = Mock(side_effect=AssertionError("Unexpected device access"))
    run_command = Mock(side_effect=AssertionError("Unexpected command execution"))
    monkeypatch.setattr(worker_execution_mod, "open_resource", open_resource)
    monkeypatch.setattr(worker_execution_mod, "run_core_command", run_command)
    monkeypatch.setattr(state.sim_mgr, "open_resource", open_resource)

    server = WorkerHTTPServer(("127.0.0.1", 0), WorkerHTTPHandler)
    state.port = server.server_address[1]
    server.state = state
    # No runner: status cannot change between Stop acknowledgement and Command.
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def post(path, payload):
        request = urllib.request.Request(
            f"http://127.0.0.1:{state.port}{path}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            response = urllib.request.urlopen(request, timeout=2)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            return response.code, json.loads(response.read())

    try:
        if stop_request == "event":
            state.stop_event.set()
        elif stop_request == "flag":
            state.shutdown_flag = True
        elif stop_request == "http":
            for _ in range(2):
                assert post("/stop", {}) == (200, {
                    "schema_version": 3, "run_id": state.run_id,
                    "status": "accepted", "error": None,
                })
            assert state.status == "ready"
            assert state.stop_event.is_set() and state.shutdown_flag

        code, response = post("/command", {
            "schema_version": 3, "command": "read-status", "job_id": "client-next",
            "arguments": {"channel": 1}, "context": SIMULATE_CONTEXT,
        })
        assert code == expected_code
        assert type(response["schema_version"]) is int and response["schema_version"] == 3
        assert response["run_id"] == state.run_id
        assert response["command"] == "read-status" and response["job_id"] == "client-next"
        assert response["kind"] == "async_job"
        events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        if reason is not None:
            assert response["status"] == "rejected" and response["reason"] == reason
            assert response["worker_job_id"] is None
            assert response["error"]["category"] == "admission"
            assert response["error"]["code"] == reason
            assert response["error"]["message"]
            assert isinstance(response["error"]["details"], dict)
            assert state.active_job is active_job and state.next_job is next_job
            assert state.last_job is None and state.status == status
            assert list(tmp_path.iterdir()) == []
            assert not any(event["event"] == "job_accepted" for event in events)
        else:
            assert response["status"] == "accepted" and response["error"] is None
            assert response["worker_job_id"] == state.next_job["worker_job_id"]
            assert state.active_job["worker_job_id"] == response["worker_job_id"]
            assert len([event for event in events if event["event"] == "job_accepted"]) == 1
        if stop_request == "http":
            assert len([event for event in events if event["event"] == "stop_requested"]) == 1
        assert state.cleanup_results == []
        open_resource.assert_not_called()
        run_command.assert_not_called()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_worker_stop_shutdown_lifecycle(tmp_path):
    # Verify POST /stop terminates the server gracefully and shuts down the worker process
    artifacts_dir = tmp_path / "artifacts"
    events_jsonl = tmp_path / "events.jsonl"
    
    parser = build_parser()
    args = parser.parse_args([
        "worker",
        "--id", "lifecycle_worker",
        "--mode", "simulate",
        "--control-port", "0",
        "--artifacts-dir", str(artifacts_dir),
        "--events-jsonl", str(events_jsonl)
    ])
    
    worker_thread = threading.Thread(target=run_worker, args=(args,), daemon=True)
    worker_thread.start()
    
    actual_port = None
    for _ in range(50):
        if events_jsonl.exists():
            lines = events_jsonl.read_text(encoding="utf-8").splitlines()
            for line in lines:
                data = json.loads(line)
                if data.get("event") == "ready":
                    actual_port = int(data.get("status_url").split(":")[-1].split("/")[0])
                    break
        if actual_port:
            break
        time.sleep(0.05)
        
    # Query status (should work)
    url = f"http://127.0.0.1:{actual_port}/status"
    with urllib.request.urlopen(url) as res:
        assert res.status == 200
        
    # Send stop
    stop_url = f"http://127.0.0.1:{actual_port}/stop"
    req = urllib.request.Request(stop_url, data=b"{}", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as res:
        assert res.status == 200
        
    # Thread should join cleanly within a very short time
    worker_thread.join(timeout=2.0)
    assert not worker_thread.is_alive()

    events = [
        json.loads(line)
        for line in events_jsonl.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    cleanup_events = [event for event in events if event["event"] == "power_cleanup"]
    assert [(event["cleanup"]["operation"], event["cleanup"]["status"]) for event in cleanup_events] == [
        ("release_to_local", "not_applicable"),
        ("close_session", "not_applicable"),
        ("cleanup_release_to_local", "succeeded"),
    ]
    assert events[-1]["event"] == "summary"
    assert events[-1]["ok"] is True
    
    # Connection should now fail
    with pytest.raises(Exception):
        urllib.request.urlopen(url, timeout=0.1)


def test_worker_job_cancel_validates_identity_without_shutdown(tmp_path):
    config = {
        "id": "cancel-test",
        "mode": "simulate",
        "settings": {},
        "artifacts_dir": str(tmp_path),
        "events_jsonl": str(tmp_path / "events.jsonl"),
    }
    server = WorkerHTTPServer(("127.0.0.1", 0), WorkerHTTPHandler)
    state = WorkerState(config, server.server_address[1])
    server.state = state
    state.server = server
    state.status = "busy"
    state.active_job = {
        "job_id": "client-1",
        "worker_job_id": "worker-1",
        "command": "ramp",
        "status": "running",
        "state": "running",
        "timestamp_utc": "2026-10-23T00:00:00Z",
    }
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        cancel_url = f"http://127.0.0.1:{state.port}/cancel"
        wrong = urllib.request.Request(
            cancel_url,
            data=json.dumps({
                "schema_version": 3,
                "worker_job_id": "stale-worker-id",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(urllib.error.HTTPError) as raised:
            urllib.request.urlopen(wrong)
        assert raised.value.code == 409
        assert state.job_cancel_event.is_set() is False

        valid = urllib.request.Request(
            cancel_url,
            data=json.dumps({
                "schema_version": 3,
                "worker_job_id": "worker-1",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(valid) as response:
            payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 202
        assert payload["status"] == "accepted"
        assert state.job_cancel_event.is_set() is True
        assert state.active_job["status"] == "stopping"
        assert state.shutdown_flag is False
        events = [json.loads(line) for line in Path(config["events_jsonl"]).read_text(encoding="utf-8").splitlines()]
        status_event = next(event for event in events if event["event"] == "status")
        assert status_event["worker_state"] == "running"
        assert status_event["fatal_error"] is None
        assert status_event["run_id"] == state.run_id
        assert status_event["active_job"]["state"] == "running"
        assert status_event["active_job"]["timestamp_utc"] == "2026-10-23T00:00:00Z"
        assert status_event["last_job"] is None
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=1)


def test_sequence_stop_wait_interrupt(running_worker):
    # Verify sequence wait steps can be interrupted quickly by stop requests
    port = running_worker["port"]
    artifacts_dir = running_worker["artifacts_dir"]
    
    url = f"http://127.0.0.1:{port}/command"
    payload = {
        "schema_version": 3,
        "command": "sequence",
        "context": SIMULATE_CONTEXT,
        "arguments": {
            "document": {
                "version": 1,
                "steps": [
                    {"index": 1, "action": "wait", "seconds": 10.0} # Long 10s wait
                ]
            }
        }
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req) as res:
        job_id = json.loads(res.read().decode("utf-8"))["worker_job_id"]
        
    # Wait briefly for job to start
    time.sleep(0.2)
    
    # Trigger stop immediately
    stop_url = f"http://127.0.0.1:{port}/stop"
    stop_req = urllib.request.Request(stop_url, data=b"{}", headers={"Content-Type": "application/json"})
    start_time = time.perf_counter()
    with urllib.request.urlopen(stop_req, timeout=1.0) as res:
        assert res.status == 200
        
    result_file = artifacts_dir / "jobs" / job_id / "result.json"
    result_data = _wait_for_json_file(result_file)

    duration = time.perf_counter() - start_time
    # It must have stopped extremely quickly, way before the 10 seconds timeout!
    assert duration < 1.5
    
    assert result_data["ok"] is False
    assert result_data["status"] == "cancelled"
    assert result_data["error"]["code"] == "stopped"


def test_worker_ramp_list_requires_document_or_file():
    config = {"mode": "simulate", "settings": {}, "id": "test", "artifacts_dir": "."}
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "ramp-list",
            "arguments": {},
            "context": SIMULATE_CONTEXT,
        },
        state,
    )

    assert status == 400
    assert payload["error"]["code"] == "argument_error"


def test_worker_rejects_invalid_static_parameter_before_enqueue():
    config = {"mode": "simulate", "settings": {}, "id": "test", "artifacts_dir": "."}
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "set",
            "arguments": {"channel": 1, "voltage": -1, "current": 0.1},
            "context": SIMULATE_CONTEXT,
        },
        state,
    )

    assert status == 400
    assert "voltage" in payload["error"]["message"]
    assert state.next_job is None


def test_worker_accepts_partial_set_before_enqueue():
    config = {"mode": "simulate", "settings": {}, "id": "test", "artifacts_dir": "."}
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "set",
            "arguments": {"channel": 1, "voltage": 1.0},
            "context": DRY_RUN_CONTEXT,
        },
        state,
    )

    assert status == 202
    assert payload["arguments"]["voltage"] == 1.0
    assert "current" not in payload["arguments"]


def test_worker_rejects_empty_set_before_enqueue():
    config = {"mode": "simulate", "settings": {}, "id": "test", "artifacts_dir": "."}
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "set",
            "arguments": {"channel": 1},
            "context": DRY_RUN_CONTEXT,
        },
        state,
    )

    assert status == 400
    assert "set requires voltage, current, or both" in payload["error"]["message"]
    assert state.next_job is None


def test_worker_rejects_arm_only_trigger_list_before_enqueue():
    config = {"mode": "simulate", "settings": {}, "id": "test", "artifacts_dir": "."}
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "trigger-list",
            "arguments": {"channel": 1, "source": "bus"},
            "context": SIMULATE_CONTEXT,
        },
        state,
    )

    assert status == 400
    assert payload["error"]["code"] == "argument_error"
    assert "leave_trigger_configured=true" in payload["error"]["message"]
    assert state.next_job is None


@pytest.mark.parametrize(
    ("command", "arguments", "message"),
    [
        ("trigger-step", {"source": "immediate", "fire": True}, "does not accept fire=true"),
        ("trigger-list", {"source": "bus", "wait_complete": True}, "requires fire=true"),
        ("trigger-list", {"source": "immediate"}, "started without wait_complete=true"),
    ],
)
def test_worker_rejects_invalid_trigger_control_before_enqueue(command, arguments, message):
    config = {"mode": "simulate", "settings": {}, "id": "test", "artifacts_dir": "."}
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": command,
            "arguments": {"channel": 1, **arguments},
            "context": SIMULATE_CONTEXT,
        },
        state,
    )

    assert status == 400
    assert payload["error"]["code"] == "argument_error"
    assert message in payload["error"]["message"]
    assert state.next_job is None


def test_worker_rejects_trigger_fire_wait_without_abort_target_before_enqueue():
    config = {"mode": "simulate", "settings": {}, "id": "test", "artifacts_dir": "."}
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "trigger-fire",
            "arguments": {"wait_complete": True},
            "context": SIMULATE_CONTEXT,
        },
        state,
    )

    assert status == 400
    assert payload["error"]["code"] == "argument_error"
    assert "abort target" in payload["error"]["message"]
    assert state.next_job is None


def test_worker_rejects_trigger_list_pulse_without_output_pins_before_enqueue():
    config = {"mode": "simulate", "settings": {}, "id": "test", "artifacts_dir": "."}
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "trigger-list",
            "context": SIMULATE_CONTEXT,
            "arguments": {
                "channel": 1, "source": "immediate", "wait_complete": True,
                "voltage_list": [0, 1], "current_list": [0.05, 0.05], "dwell_list": [0.01, 0.01],
                "bost_list": [True, False], "eost_list": [False, False],
            },
        },
        state,
    )

    assert status == 400
    assert payload["error"]["code"] == "argument_error"
    assert "explicit trigger_output_pins" in payload["error"]["message"]
    assert state.next_job is None


def test_worker_ramp_list_rejects_invalid_document_before_enqueue():
    config = {
        "mode": "simulate",
        "settings": {"resource": "USB0::SIM::E36312A::INSTR"},
        "id": "test",
        "artifacts_dir": ".",
    }
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "ramp-list",
            "context": SIMULATE_CONTEXT,
            "arguments": {
                "document": {
                    "kind": "powers-tool-ramp-list",
                    "version": 1,
                    "segments": [],
                }
            },
        },
        state,
    )

    assert status == 400
    assert payload["error"]["code"] == "argument_error"
    assert "unsupported ramp-list version: 1" in payload["error"]["message"]
    assert state.next_job is None


def test_worker_ramp_list_v1_is_rejected_before_artifact_creation(running_worker):
    request = urllib.request.Request(
        f"http://127.0.0.1:{running_worker['port']}/command",
        data=json.dumps(
            {
                "schema_version": 3,
                "command": "ramp-list",
                "context": SIMULATE_CONTEXT,
                "arguments": {
                    "document": {
                        "kind": "powers-tool-ramp-list",
                        "version": 1,
                        "segments": [{
                            "channel": 1, "current": 0.1, "start_voltage": 0,
                            "stop_voltage": 1, "step_voltage": 0.5,
                            "delay_ms": 0, "hold_ms": 0,
                        }],
                    }
                },
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )

    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(request)

    assert exc_info.value.code == 400
    payload = json.loads(exc_info.value.read().decode("utf-8"))
    assert payload["schema_version"] == 3
    assert payload["error"]["code"] == "argument_error"
    assert "unsupported ramp-list version: 1" in payload["error"]["message"]
    jobs_dir = running_worker["artifacts_dir"] / "jobs"
    assert not jobs_dir.exists() or not list(jobs_dir.iterdir())


@pytest.mark.parametrize("version", ["2", True, False, 2.0, None])
def test_worker_ramp_list_rejects_invalid_version_type_before_enqueue(version):
    config = {
        "mode": "simulate",
        "settings": {"resource": "USB0::SIM::E36312A::INSTR"},
        "id": "test",
        "artifacts_dir": ".",
    }
    state = WorkerState(config, 0)

    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "ramp-list",
            "context": SIMULATE_CONTEXT,
            "arguments": {
                "document": {
                    "kind": "powers-tool-ramp-list",
                    "version": version,
                    "segments": [{
                        "channel": 1, "current": 0.1, "start_voltage": 0,
                        "stop_voltage": 1, "step_voltage": 0.5,
                        "delay_ms": 0, "hold_ms": 0,
                    }],
                }
            },
        },
        state,
    )

    assert status == 400
    assert payload["schema_version"] == 3
    assert payload["error"]["code"] == "argument_error"
    assert "unsupported ramp-list version" in payload["error"]["message"]
    assert state.next_job is None


def test_worker_live_ramp_list_requires_output_confirmation():
    config = {
        "mode": "live",
        "settings": {"allow_output_writes": True},
        "id": "test",
        "artifacts_dir": ".",
    }
    state = WorkerState(config, 0)
    status, payload = _validate_command_body(
        {
            "schema_version": 3,
            "command": "ramp-list",
            "context": LIVE_CONTEXT,
            "arguments": {
                "document": {
                    "kind": "powers-tool-ramp-list",
                    "version": 2,
                    "segments": [
                        {
                            "channel": 1,
                            "current": 0.1,
                            "start_voltage": 0,
                            "stop_voltage": 1,
                            "step_voltage": 0.5,
                            "delay_ms": 0,
                            "hold_ms": 0,
                        }
                    ],
                }
            },
        },
        state,
    )

    assert status == 409
    assert payload["schema_version"] == 3
    assert payload["reason"] == "output_confirmation_required"


def test_worker_simulate_ramp_list_document(running_worker):
    port = running_worker["port"]
    artifacts_dir = running_worker["artifacts_dir"]
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/command",
        data=json.dumps(
            {
                "schema_version": 3,
                "command": "ramp-list",
                "context": SIMULATE_CONTEXT,
                "arguments": {
                    "document": {
                        "kind": "powers-tool-ramp-list",
                        "version": 2,
                        "segments": [
                            {
                                "channel": 1,
                                "current": 0.1,
                                "start_voltage": 0,
                                "stop_voltage": 1,
                                "step_voltage": 0.5,
                                "delay_ms": 0,
                                "hold_ms": 0,
                            }
                        ],
                    }
                },
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:
        worker_job_id = json.loads(response.read().decode("utf-8"))["worker_job_id"]

    result = _wait_for_json_file(artifacts_dir / "jobs" / worker_job_id / "result.json")

    assert result["ok"] is True
    assert result["command"] == {"name": "ramp-list"}
    assert result["data"]["status"] == "completed"
    assert result["data"]["segment_count"] == 1


@pytest.mark.parametrize("command", ["ramp", "ramp-list", "sequence"])
@pytest.mark.parametrize("mode", ["simulate", "dry_run", "live"])
def test_worker_workflow_late_cancel_diagnostic(tmp_path, monkeypatch, command, mode):
    state = _worker_validation_state(tmp_path, mode="live" if mode != "simulate" else "simulate")
    context = {"simulate": SIMULATE_CONTEXT, "dry_run": DRY_RUN_CONTEXT, "live": LIVE_CONTEXT}[mode]

    arguments = (
        {"document": {"version": 1, "steps": [{"index": 1, "action": "wait", "seconds": 0.1}]}}
        if command == "sequence"
        else {}
    )
    execution_calls = []

    def finish_and_cancel(request, **kwargs):
        execution_calls.append(request)
        state.job_cancel_event.set()
        return {"status": "planned" if mode == "dry_run" else "completed"}

    monkeypatch.setattr(worker_execution_mod, "run_core_command", finish_and_cancel)
    _run_job_impl(state, {
        "job_id": None,
        "worker_job_id": "late-cancel",
        "command": command,
        "arguments": arguments,
        "context": context,
        "dir": tmp_path,
    })
    assert len(execution_calls) == 1
    terminal = state.last_job
    assert terminal["status"] == ("cancelled" if mode == "dry_run" else "failed")
    assert terminal["error"]["code"] == ("cancelled" if mode == "dry_run" else "cleanup_failed")
    if mode == "simulate":
        assert "simulated output-off cleanup was not confirmed" in terminal["error"]["message"]
        assert "VISA" not in terminal["result"]["cleanup"][0]["message"]
    elif mode == "live":
        assert terminal["error"]["message"] == "workflow cancellation cleanup failed"
        assert terminal["result"]["cleanup"][0]["message"] == "cancellation arrived after the VISA session had closed"


def test_worker_simulated_state_across_jobs_and_dry_run(running_worker):
    port = running_worker["port"]
    artifacts = running_worker["artifacts_dir"]

    def execute(command, arguments, context=SIMULATE_CONTEXT):
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/command",
            data=json.dumps({
                "schema_version": 3,
                "command": command,
                "context": context,
                "arguments": arguments,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request) as response:
            assert response.status == 202
            job_id = json.loads(response.read().decode("utf-8"))["worker_job_id"]
        result = _wait_for_json_file(artifacts / "jobs" / job_id / "result.json")
        _wait_for_terminal_last_job(port, job_id)
        assert result["ok"] is True, result
        assert result["execution"]["hardware_touched"] is False
        return result["data"]

    execute("set", {"channel": 1, "voltage": 4.0, "current": 0.5})
    execute("output-on", {"channel": 1})
    execute("set", {"channel": 1, "voltage": 2.0}, {**SIMULATE_CONTEXT, "mode": "dry_run"})
    measured = execute("measure", {"channel": 1})
    assert measured["measurements"] == {"voltage": 4.0, "current": 0.4}
    result = execute("safe-off", {"channel": 1})
    assert result["output_off_confirmed"] is None
    assert execute("measure", {"channel": 1})["measurements"] == {"voltage": 0.0, "current": 0.0}

    execute("protection-set", {"channel": 1, "ovp_voltage": 5.0})
    snapshot = execute("snapshot", {})
    assert snapshot["protection_settings"][0]["protection"]["ovp_voltage"] == 5.0
    assert execute("clear-protection", {"channel": 1})["cleared_channels"] == [1]
    status = execute("protection-status", {"channel": 1})
    assert status["protection"] == {
        "over_voltage_tripped": False,
        "over_current_tripped": False,
    }
    assert execute("snapshot", {})["protection_settings"][0] == snapshot["protection_settings"][0]
