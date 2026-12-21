from __future__ import annotations

import pytest

from powers_tool_core.core import CoreIoError, CoreValidationError, OperationRequest, RuntimeOptions
from powers_tool_core.errors import VisaConnectionError
from powers_tool_core.protection import run_protection


class FakeSession:
    def __init__(self, idn: str, responses: dict[str, str]) -> None:
        self.idn = idn
        self.responses = responses
        self.queries: list[str] = []

    def __enter__(self) -> "FakeSession":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        pass

    def query(self, command: str) -> str:
        self.queries.append(command)
        if command == "*IDN?":
            return self.idn
        return self.responses[command]

    def write(self, command: str) -> None:
        raise AssertionError(f"protection-status must not write {command!r}")

    def close(self) -> None:
        pass


@pytest.mark.parametrize("model", ["E36312A", "EDU36311A"])
def test_protection_status_reads_and_aggregates_trip_flags_by_channel(model: str) -> None:
    session = FakeSession(
        f"KEYSIGHT,{model},SERIAL0000,1.0",
        {
            "VOLT:PROT:TRIP? (@1)": "0",
            "CURR:PROT:TRIP? (@1)": "0",
            "VOLT:PROT:TRIP? (@2)": "1",
            "CURR:PROT:TRIP? (@2)": "0",
            "VOLT:PROT:TRIP? (@3)": "0",
            "CURR:PROT:TRIP? (@3)": "1",
            "OUTP? (@1)": "OFF",
            "OUTP? (@2)": "ON",
            "OUTP? (@3)": "OFF",
        },
    )
    request = OperationRequest(
        command="protection-status",
        runtime=RuntimeOptions(resource=f"USB0::FAKE::{model}::INSTR"),
        parameters={"all": True},
    )

    result = run_protection(request, opener=lambda *args, **kwargs: session)

    assert result["protection"] == {
        "over_voltage_tripped": True,
        "over_current_tripped": True,
    }
    assert result["protection_by_channel"] == [
        {
            "channel": 1,
            "protection": {
                "over_voltage_tripped": False,
                "over_current_tripped": False,
            },
        },
        {
            "channel": 2,
            "protection": {
                "over_voltage_tripped": True,
                "over_current_tripped": False,
            },
        },
        {
            "channel": 3,
            "protection": {
                "over_voltage_tripped": False,
                "over_current_tripped": True,
            },
        },
    ]
    assert result["outputs"] == [
        {"channel": 1, "enabled": False, "disabled_with_protection": False},
        {"channel": 2, "enabled": True, "disabled_with_protection": False},
        {"channel": 3, "enabled": False, "disabled_with_protection": True},
    ]
    assert session.queries == [
        "*IDN?",
        "VOLT:PROT:TRIP? (@1)",
        "CURR:PROT:TRIP? (@1)",
        "VOLT:PROT:TRIP? (@2)",
        "CURR:PROT:TRIP? (@2)",
        "VOLT:PROT:TRIP? (@3)",
        "CURR:PROT:TRIP? (@3)",
        "OUTP? (@1)",
        "OUTP? (@2)",
        "OUTP? (@3)",
    ]


def test_psm2010_simulated_protection_status_uses_single_output_scpi() -> None:
    result = run_protection(
        OperationRequest(
            "protection-status",
            RuntimeOptions(
                simulate=True,
                resource="ASRL1::SIM::PSM2010::INSTR",
            ),
            {"all": True},
        )
    )

    assert result["protection_by_channel"] == [
        {
            "channel": 1,
            "protection": {
                "over_voltage_tripped": False,
                "over_current_tripped": False,
            },
        }
    ]


def test_psm2010_protection_plan_rejects_delay_trigger_before_open() -> None:
    opened = False

    def opener(*_args, **_kwargs):
        nonlocal opened
        opened = True
        raise AssertionError("opener must not run")

    with pytest.raises(CoreValidationError, match="does not support the ocp_delay_trigger"):
        run_protection(
            OperationRequest(
                "protection-set",
                RuntimeOptions(
                    dry_run=True,
                    planning_model_id="gw-instek-psm-2010",
                ),
                {
                    "channel": 1,
                    "ocp_delay_trigger": "setting-change",
                },
            ),
            opener=opener,
        )

    assert opened is False


@pytest.mark.parametrize(
    ("parameters", "message"),
    [
        ({"ocp_delay_trigger": "setting-change"}, "does not support the ocp_delay_trigger"),
        ({"ocp_delay": 0.1}, "does not support the ocp_delay protection option"),
        ({"ocp_delay": 10.0}, "does not support the ocp_delay protection option"),
    ],
)
def test_psm2010_expected_model_prevalidates_protection_before_open(
    parameters: dict[str, object],
    message: str,
) -> None:
    opened = False

    def opener(*_args, **_kwargs):
        nonlocal opened
        opened = True
        raise AssertionError("opener must not run")

    with pytest.raises(CoreValidationError, match=message):
        run_protection(
            OperationRequest(
                "protection-set",
                RuntimeOptions(
                    resource="ASRL1::fixture::INSTR",
                    expected_model_id="gw-instek-psm-2010",
                    confirm=True,
                ),
                {"channel": 1, **parameters},
            ),
            opener=opener,
        )

    assert opened is False


@pytest.mark.parametrize("ocp_delay", [0.1, 10.0])
@pytest.mark.parametrize("mode", ["dry_run", "simulate"])
def test_psm2010_planning_model_rejects_ocp_delay_before_open(
    ocp_delay: float,
    mode: str,
) -> None:
    opened = False

    def opener(*_args, **_kwargs):
        nonlocal opened
        opened = True
        raise AssertionError("opener must not run")

    runtime = RuntimeOptions(
        resource="ASRL1::SIM::PSM2010::INSTR" if mode == "simulate" else None,
        planning_model_id="gw-instek-psm-2010",
        **{mode: True},
    )
    with pytest.raises(CoreValidationError, match="does not support the ocp_delay protection option"):
        run_protection(
            OperationRequest(
                "protection-set",
                runtime,
                {"channel": 1, "ocp_delay": ocp_delay},
            ),
            opener=opener,
        )

    assert opened is False


def test_psm2010_protection_plan_keeps_ovp_and_ocp_supported() -> None:
    result = run_protection(
        OperationRequest(
            "protection-set",
            RuntimeOptions(
                dry_run=True,
                planning_model_id="gw-instek-psm-2010",
            ),
            {"channel": 1, "ovp_voltage": 5.0, "ocp": "on"},
        )
    )

    assert [step["command"] for step in result["plan"]["steps"]] == [
        "VOLT:PROT 5",
        "CURR:PROT:STAT ON",
    ]


def test_psm2010_detected_model_rejects_ocp_delay_before_write() -> None:
    session = FakeSession("GW.Inc,PSM-2010,SIM000006,FW1.06", {})

    with pytest.raises(CoreValidationError, match="does not support the ocp_delay protection option"):
        run_protection(
            OperationRequest(
                "protection-set",
                RuntimeOptions(
                    resource="ASRL1::INSTR",
                    confirm=True,
                    support_policy_mode="validation",
                ),
                {"channel": 1, "ocp_delay": 1.0},
            ),
            opener=lambda *_args, **_kwargs: session,
        )

    assert session.queries == ["*IDN?"]


@pytest.mark.parametrize("model, high", [("keysight-e36312a", 27.5), ("keysight-edu36311a", 33)])
@pytest.mark.parametrize("channel", [1, 2, 3, "all"])
def test_independent_ovp_limits_before_any_write(model, high, channel):
    limit = 6.6 if channel in (1, "all") else high
    for dry_run in (False, True):
        runtime = RuntimeOptions(planning_model_id=model, dry_run=dry_run, simulate=not dry_run)
        params = {"channel": channel, "ovp_voltage": limit}
        run_protection(OperationRequest("protection-set", runtime, params))
        with pytest.raises(CoreValidationError, match="OVP"):
            run_protection(OperationRequest("protection-set", runtime, {**params, "ovp_voltage": limit + 0.001}))


def test_ovp_all_rejected_on_detected_model_before_writes():
    session = FakeSession("KEYSIGHT,E36312A,FAKE,1.0", {})
    runtime = RuntimeOptions(resource="USB0::FAKE::E36312A::INSTR", confirm=True)
    with pytest.raises(CoreValidationError, match="OVP"):
        run_protection(OperationRequest("protection-set", runtime, {"channel": "all", "ovp_voltage": 7}),
                       opener=lambda *a, **kw: session)


def test_user_limit_can_be_stricter_than_ovp_rating(tmp_path):
    config = tmp_path / "limits.toml"
    config.write_text("[models.E36312A]\nmax_voltage = 5.0\n")
    runtime = RuntimeOptions(planning_model_id="keysight-e36312a", dry_run=True, safety_config=str(config))
    with pytest.raises(CoreValidationError, match="voltage"):
        run_protection(OperationRequest("protection-set", runtime, {"channel": 1, "ovp_voltage": 6.6}))


@pytest.mark.parametrize("command", ["protection-set", "protection-status", "clear-protection"])
def test_protection_closes_session_on_identification_failure(command):
    class Session(FakeSession):
        closed = False

        def query(self, command):
            assert command == "*IDN?"
            raise VisaConnectionError("timeout")

        def __exit__(self, *args):
            self.closed = True

    session = Session("", {})
    runtime = RuntimeOptions(resource="USB0::FAKE::E36312A::INSTR", confirm=True)
    parameters = {"channel": 1}
    if command == "protection-set":
        parameters["ovp_voltage"] = 1.0
    with pytest.raises(CoreIoError) as error:
        run_protection(OperationRequest(command, runtime, parameters), opener=lambda *args, **kwargs: session)
    assert error.value.opened and session.closed


@pytest.mark.parametrize("setting", [{"ocp": "on"}, {"ocp_delay": 0.1}])
def test_detected_model_channel_limits_apply_without_ovp(tmp_path, setting):
    config = tmp_path / "limits.toml"
    config.write_text("[models.E36312A]\nallowed_channels = [1]\n")
    runtime = RuntimeOptions(resource="USB0::FAKE::E36312A::INSTR", confirm=True, safety_config=str(config))
    session = FakeSession("KEYSIGHT,E36312A,FAKE,1.0", {})
    with pytest.raises(CoreValidationError, match="channel"):
        run_protection(OperationRequest("protection-set", runtime, {"channel": 2, **setting}),
                       opener=lambda *args, **kwargs: session)
    assert session.queries == ["*IDN?"]
