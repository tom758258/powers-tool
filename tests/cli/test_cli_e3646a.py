import json

import pytest

import powers_tool_cli.cli as cli
import powers_tool_cli.cli_runtime as cli_runtime

from tests.cli.cli_test_helpers import FakeSession


E3646A_FORBIDDEN_WRITE_PREFIXES = (
    "VOLT",
    "CURR",
    "OUTP",
    "APPL",
    "TRIG",
    "INIT",
    "ABOR",
    "*TRG",
    "LIST:",
    "DIG:",
)


def test_e3646a_dry_run_all_expands_two_channels_and_rejects_three(capsys) -> None:
    assert cli.main(["output-on", "--dry-run", "--json", "--model", "keysight-e3646a", "--channel", "all"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["data"]["plan"]["target"]["planning_model_id"] == "keysight-e3646a"
    assert [step["parameters"]["channel"] for step in payload["data"]["plan"]["steps"]] == [1, 2]

    assert cli.main(["output-on", "--dry-run", "--json", "--model", "keysight-e3646a", "--channel", "3"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert "channel 3" in payload["error"]["message"]

@pytest.mark.parametrize(
    ("command", "extra_args"),
    [
        ("apply", ["--channel", "1", "--voltage", "1", "--current", "0.05", "--confirm"]),
        ("output-off", ["--channel", "1"]),
        ("safe-off", ["--channel", "1"]),
        ("cycle-output", ["--channel", "1", "--duration-ms", "1", "--confirm"]),
        ("ramp", ["--channel", "1", "--start-voltage", "0", "--stop-voltage", "1", "--step-voltage", "1", "--current", "0.05"]),
        ("ramp-list", ["--segment", "1", "0.05", "0", "1", "1", "0", "0"]),
        ("smoke-output", ["--channel", "1", "--voltage", "1", "--current", "0.05", "--confirm"]),
    ],
)
def test_e3646a_real_output_affecting_commands_success(monkeypatch, capsys, command, extra_args) -> None:
    session = FakeSession(
        idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
        query_responses={
            "INST:NSEL?": "1",
            "VOLT:RANG?": "P8V",
            "VOLT?": "1.0",
            "CURR?": "0.05",
            "OUTP?": "0",
            "MEAS:VOLT?": "1.0",
            "MEAS:CURR?": "0.05",
        },
    )
    monkeypatch.setattr(cli_runtime, "open_resource", lambda *args, **kwargs: session)

    assert cli.main([command, "--json", "--resource", "ASRL1::INSTR", *extra_args]) == 0

@pytest.mark.parametrize("simulate", [False, True])
@pytest.mark.parametrize(
    ("setpoints", "writes"),
    [
        ({"voltage": 1.0}, ["VOLT 1"]),
        ({"current": 0.05}, ["CURR 0.05"]),
        ({"voltage": 1.0, "current": 0.05}, ["CURR 0.05", "VOLT 1"]),
    ],
)
def test_e3646a_set_reports_only_written_setpoints(monkeypatch, capsys, simulate, setpoints, writes) -> None:
    session = FakeSession(
        idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
        query_responses={"INST:NSEL?": "1", "VOLT:RANG?": "P8V", "VOLT?": "1.0", "CURR?": "0.05"},
    )
    monkeypatch.setattr(cli_runtime, "open_resource", lambda *args, **kwargs: session)
    mode = ["--simulate", "--model", "keysight-e3646a"] if simulate else ["--resource", "ASRL1::INSTR"]
    options = [token for name, value in setpoints.items() for token in (f"--{name}", str(value))]

    assert cli.main(["set", "--json", *mode, "--channel", "1", *options]) == 0

    captured = capsys.readouterr()
    data = json.loads(captured.out)["data"]
    assert data["setpoints"] == data["updated_setpoints"] == setpoints
    assert {key: data[key] for key in ("voltage", "current") if key in data} == (
        setpoints if len(setpoints) == 2 else {}
    )
    assert captured.err == ""
    if not simulate:
        assert [command for command in session.writes if command.startswith(("VOLT ", "CURR "))] == writes


def test_e3646a_set_range_query_failure_prevents_setpoint_writes(monkeypatch, capsys) -> None:
    session = FakeSession(
        idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
        query_responses={"INST:NSEL?": "1"},
    )
    monkeypatch.setattr(cli_runtime, "open_resource", lambda *args, **kwargs: session)

    assert cli.main([
        "set", "--json", "--resource", "ASRL1::INSTR", "--channel", "1", "--voltage", "1", "--current", "0.1",
    ]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["error"]["type"] == "connection"
    assert "VOLT:RANG?" in session.queries
    assert not any(command.startswith(("VOLT ", "CURR ")) for command in session.writes)


def test_e3646a_real_output_on_uses_promoted_asrl_product_scope(monkeypatch, capsys) -> None:
    session = FakeSession(
        idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
        query_responses={"INST:NSEL?": "1", "VOLT:RANG?": "P8V", "VOLT?": "1.0", "CURR?": "0.05"},
    )
    monkeypatch.setattr(cli_runtime, "open_resource", lambda *args, **kwargs: session)

    assert (
        cli.main(
            [
                "output-on",
                "--json",
                "--resource",
                "ASRL1::INSTR",
                "--channel",
                "1",
                "--confirm",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert "OUTP ON" in session.writes

@pytest.mark.parametrize(
    ("command", "extra_args"),
    [
        ("protection-set", ["--channel", "1", "--ovp-voltage", "5", "--confirm"]),
        ("clear-protection", ["--channel", "1", "--confirm"]),
    ],
)
def test_e3646a_real_protection_commands_remain_disabled(monkeypatch, capsys, command, extra_args) -> None:
    session = FakeSession(
        idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
        query_responses={
            "INST:NSEL?": "1",
            "VOLT?": "1.0",
            "CURR?": "0.05",
            "OUTP?": "0",
        },
    )
    monkeypatch.setattr(cli_runtime, "open_resource", lambda *args, **kwargs: session)

    assert cli.main([command, "--json", "--resource", "ASRL1::INSTR", *extra_args]) == 2

    payload = json.loads(capsys.readouterr().out)
    assert payload["error"]["type"] in {"validation", "unsupported_model"}
    assert payload["error"]["code"] != "connection_failed"
    assert not any(
        write.startswith(("VOLT:PROT", "CURR:PROT"))
        for write in session.writes
    )

@pytest.mark.parametrize(
    ("command", "extra_args"),
    [
        ("trigger-step", ["--channel", "1", "--source", "bus", "--fire"]),
        ("trigger-list", ["--channel", "1", "--voltage-list", "0,1", "--current-list", "0.05", "--dwell-list", "0.01", "--fire", "--wait-complete"]),
        ("trigger-fire", []),
        ("trigger-abort", ["--channel", "1"]),
    ],
)
def test_e3646a_real_trigger_write_workflows_remain_disabled(monkeypatch, capsys, command, extra_args) -> None:
    session = FakeSession(idn="KEYSIGHT,E3646A,SERIAL0000,1.0")
    monkeypatch.setattr(cli_runtime, "open_resource", lambda *args, **kwargs: session)

    assert cli.main([command, "--json", "--resource", "ASRL1::INSTR", *extra_args]) == 2

    payload = json.loads(capsys.readouterr().out)
    assert payload["error"]["type"] in {"validation", "unsupported_model"}
    assert not any(
        write.startswith(E3646A_FORBIDDEN_WRITE_PREFIXES)
        for write in session.writes
    )
