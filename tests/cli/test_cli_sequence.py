import json
import signal

import pytest

import powers_tool_cli.cli as cli
import powers_tool_cli.cli_runtime as cli_runtime
from powers_tool_core.errors import VisaConnectionError

from tests.cli.cli_test_helpers import (
    FakeSession,
    SERIAL_TERMINATION_ARGS,
)

def test_sequence_dry_run_does_not_open_resource(monkeypatch, capsys) -> None:
    def fail_open_resource(*args, **kwargs):
        raise AssertionError("VISA resource should not be opened for sequence dry-run")

    monkeypatch.setattr(cli_runtime, "open_resource", fail_open_resource)

    assert (
        cli.main(
            [
                "sequence",
                "--dry-run",
                "--json",
                "--resource",
                "USB0::SIM::EDU36311A::INSTR",
                "--file",
                "examples/sequence-readonly.yaml",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["data"]["status"] == "planned"
    assert [step["action"] for step in payload["data"]["plan"]["steps"]] == [
        "log",
        "measure",
        "readback",
        "output-state",
        "wait",
        "safe-off",
    ]

def test_sequence_v1_file_loop_override_upgrades_to_v2(tmp_path, capsys) -> None:
    sequence_file = tmp_path / "sequence.json"
    sequence_file.write_text(
        json.dumps({"version": 1, "steps": [{"action": "wait", "seconds": 0}]}),
        encoding="utf-8",
    )

    assert cli.main([
        "sequence", "--dry-run", "--json", "--file", str(sequence_file), "--loop-count", "2",
    ]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["data"]["plan"]["version"] == 2
    assert payload["data"]["plan"]["loop_count"] == 2

def test_sequence_lint_parses_bundled_yaml(capsys) -> None:
    assert (
        cli.main(
            [
                "sequence",
                "--lint",
                "--json",
                "--resource",
                "USB0::SIM::E36312A::INSTR",
                "--file",
                "examples/sequence-readonly.yaml",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["data"]["status"] == "valid"
    assert payload["data"]["sequence_version"] == 2
    assert payload["data"]["loop_count"] == 1
    assert payload["data"]["step_count"] == 6

def test_sequence_simulate_executes_read_only_steps(capsys) -> None:
    assert (
        cli.main(
            [
                "sequence",
                "--simulate",
                "--json",
                "--resource",
                "USB0::SIM::EDU36311A::INSTR",
                "--file",
                "examples/sequence-readonly.yaml",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["data"]["status"] == "completed"
    assert payload["data"]["completed_steps"] == 6
    assert payload["data"]["results"][1]["measurements"] == {"voltage": 0.0, "current": 0.0}

def test_sequence_real_forwards_serial_options_to_opener(monkeypatch, tmp_path, capsys) -> None:
    sequence_file = tmp_path / "wait-sequence.json"
    sequence_file.write_text(
        json.dumps({"version": 1, "steps": [{"action": "wait", "seconds": 0}]}),
        encoding="utf-8",
    )
    opened = []

    def fake_open_resource(resource, resource_manager=None, *, backend=None, timeout_ms=5000, **kwargs):
        opened.append(kwargs)
        return FakeSession(idn="KEYSIGHT,E3646A,SERIAL0000,1.0")

    monkeypatch.setattr(cli_runtime, "open_resource", fake_open_resource)

    assert (
        cli.main(
            [
                "sequence",
                "--json",
                "--resource",
                "ASRL1::INSTR",
                "--file",
                str(sequence_file),
                *SERIAL_TERMINATION_ARGS,
            ]
        )
        == 0
    )

    json.loads(capsys.readouterr().out)
    serial_options = opened[0]["serial_options"]
    assert serial_options.read_termination == "\r\n"
    assert serial_options.write_termination == "\n"
    assert opened[0]["serial_remote"] is True
    assert opened[0]["serial_local_on_close"] is True


def test_sequence_threshold_requires_explicit_confirmation_after_readback(tmp_path, monkeypatch, capsys):
    config = tmp_path / "safety.toml"
    config.write_text("[safety]\nconfirm_above_voltage = 1.0\n")
    document = tmp_path / "sequence.json"
    document.write_text(json.dumps({"version": 1, "steps": [
        {"action": "output-on", "channel": 1}, {"action": "output-off", "channel": 1}
    ]}))
    args = ["sequence", "--json", "--file", str(document), "--safety-config", str(config),
            "--resource", "USB0::FAKE::E36312A::INSTR"]
    for confirmed in (False, True):
        session = FakeSession(query_responses={"VOLT? (@1)": "2", "CURR? (@1)": "0.1"})
        monkeypatch.setattr(cli_runtime, "open_resource", lambda *a, **kw: session)
        code = cli.main(args + (["--confirm"] if confirmed else []))
        result = json.loads(capsys.readouterr().out)
        assert code == (0 if confirmed else 2), result
        assert result["execution"]["hardware_touched"] is True and session.closed
        if not confirmed:
            assert result["error"]["code"] == "confirmation_required"
            assert not session.writes


def test_sequence_cycle_disconnect_reports_failed_without_more_io(monkeypatch, tmp_path, capsys):
    class Session(FakeSession):
        def write(self, command):
            super().write(command)
            if command == "OUTP ON,(@3)":
                raise VisaConnectionError("lost connection")

    session = Session(query_responses={
        f"{field}? (@{channel})": value
        for channel in (1, 2, 3) for field, value in (("VOLT", "1"), ("CURR", "0.1"))
    })
    monkeypatch.setattr(cli_runtime, "open_resource", lambda *args, **kwargs: session)
    document = tmp_path / "cycle.json"
    document.write_text(json.dumps({"version": 1, "steps": [
        {"action": "cycle-output", "channel": "all", "duration_ms": 1}
    ]}))
    assert cli.main(["sequence", "--json", "--file", str(document),
                     "--resource", "USB0::FAKE::E36312A::INSTR", "--confirm"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["data"]["failed_step"]["code"] == "step_failed"
    assert "lost connection" in result["data"]["failed_step"]["message"]
    assert result["data"]["status"] == "failed"
    assert result["data"]["cleanup"]["skipped_reason"]
    assert result["data"]["failed_step"]["partial_result"]["output_off_confirmed"] is None
    assert session.events[-1] == "write:OUTP ON,(@3)"
    assert session.closed


@pytest.mark.parametrize("failure,close_failed", [
    (None, False), (ValueError, False), (VisaConnectionError, False), (VisaConnectionError, True),
])
def test_sequence_cancel_during_cycle_preserves_off_result(monkeypatch, tmp_path, capsys, failure, close_failed):
    class Session(FakeSession):
        def write(self, command):
            super().write(command)
            if command == "OUTP ON,(@3)":
                signal.raise_signal(signal.SIGINT)
            if failure and command == "OUTP OFF,(@2)" and self.writes.count(command) == 1:
                raise failure("CH2 OFF failed")

        def __exit__(self, *args):
            super().__exit__(*args)
            if close_failed:
                raise VisaConnectionError("close lost")

    session = Session(query_responses={
        f"{field}? (@{channel})": value
        for channel in (1, 2, 3) for field, value in (("VOLT", "1"), ("CURR", "0.1"), ("OUTP", "0"))
    })
    monkeypatch.setattr(cli_runtime, "open_resource", lambda *args, **kwargs: session)
    document = tmp_path / "cycle.json"
    document.write_text(json.dumps({"version": 1, "steps": [
        {"action": "log", "message": "start"},
        {"action": "cycle-output", "channel": "all", "duration_ms": 100},
    ]}))
    code = cli.main(["sequence", "--json", "--file", str(document),
                     "--resource", "USB0::FAKE::E36312A::INSTR", "--confirm"])
    result = json.loads(capsys.readouterr().out)
    assert code == 3 and result["ok"] is False and result["status"] == "error"
    assert result["error"]["code"] == ("cleanup_failed" if failure else "cancelled")
    data = result["data"]
    assert data["original_reason"] == "user_cancelled"
    partial = data["partial_result"]
    assert partial["completed_steps"] == 1 and partial["results"][0]["action"] == "log"
    assert partial["failed_step"]["code"] == "interrupted"
    if failure:
        assert "CH2 OFF failed" in partial["failed_step"]["message"]
        assert partial["failed_step"]["partial_result"]["output_off_confirmed"] is None
    if failure is VisaConnectionError:
        assert session.events[-1] == "write:OUTP OFF,(@2)"
    if close_failed:
        assert any("close lost" in item["message"] for item in data["cleanup"])
    assert session.closed
