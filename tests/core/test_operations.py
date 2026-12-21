import pytest

from powers_tool_core.core import (
    CommandCancelled,
    ConfirmationRequiredError,
    CoreExecutionError,
    CoreValidationError,
    OperationRequest,
    RuntimeOptions,
    SequenceRequest,
    UnsupportedModelError,
)
from powers_tool_core.errors import VisaConnectionError
from powers_tool_core.operations import output_plan, run_operation
from powers_tool_core.command_runner import run_core_command, validate_request_admission
from powers_tool_core.support_policy import LiveSupportPolicyError


class FakeSession:
    def __init__(self, idn: str = "KEYSIGHT,E36312A,SERIAL0000,1.0", responses: dict[str, str] | None = None) -> None:
        self.idn = idn
        self.responses = responses or {}
        self.writes: list[str] = []
        self.queries: list[str] = []
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.closed = True

    def write(self, command: str) -> None:
        self.writes.append(command)

    def query(self, command: str) -> str:
        self.queries.append(command)
        responses = {
            "*IDN?": self.idn,
            "SYST:ERR?": '0,"No error"',
            "VOLT? (@1)": "1.0",
            "CURR? (@1)": "0.1",
            "VOLT? (@2)": "1.0",
            "CURR? (@2)": "0.1",
            "VOLT? (@3)": "1.0",
            "CURR? (@3)": "0.1",
            "OUTP? (@1)": "0",
            "MEAS:VOLT? (@1)": "1.0",
            "MEAS:CURR? (@1)": "0.1",
        }
        responses.update(self.responses)
        return responses.get(command, '0,"No error"')


class OutputStateSession(FakeSession):
    def __init__(
        self, *, idn: str, output_enabled: bool, responses: dict[str, str] | None = None
    ) -> None:
        super().__init__(idn=idn, responses=responses)
        self.output_enabled = output_enabled
        self.events: list[str] = []

    def write(self, command: str) -> None:
        self.events.append(f"W:{command}")
        super().write(command)
        if command.startswith("OUTP ON"):
            self.output_enabled = True
        elif command.startswith("OUTP OFF"):
            self.output_enabled = False

    def query(self, command: str) -> str:
        self.events.append(f"Q:{command}")
        if command.startswith("OUTP?"):
            self.queries.append(command)
            return "1" if self.output_enabled else "0"
        return super().query(command)


def request(command: str, **parameters):
    return OperationRequest(
        command=command,
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", dry_run=True),
        parameters={
            "channel": 1,
            "voltage": 1.0,
            "current": 0.1,
            "duration_ms": 1,
            "settle_ms": 0,
            "verify_after_write": False,
            **parameters,
        },
    )


def general_pulse_parameters(command: str, *, no_output: bool = False) -> dict:
    parameters = {
        "channel": 1,
        "completion_pulse_pins": (1,),
        "completion_pulse_polarity": "positive",
        "settle_ms": 10,
        "verify_after_write": True,
        "setpoint_voltage_tolerance": 0.001,
        "setpoint_current_tolerance": 0.001,
    }
    if command == "set":
        parameters.update(voltage=1.0, current=0.1)
    elif command == "apply":
        parameters.update(voltage=1.0, current=0.1, no_output=no_output)
    elif command == "cycle-output":
        parameters["duration_ms"] = 10
    elif command == "ramp":
        parameters.update(
            start_voltage=0.0,
            stop_voltage=1.0,
            step_voltage=0.5,
            current=0.1,
            delay_ms=10,
            completion_pulse_timing="segment",
        )
    elif command == "smoke-output":
        parameters.update(voltage=1.0, current=0.1, duration_ms=10)
    return parameters


def test_operations_dry_run_does_not_open_visa() -> None:
    opened = False

    def opener(*args, **kwargs):
        nonlocal opened
        opened = True
        return FakeSession()

    data = run_operation(request("set"), opener=opener)

    assert opened is False
    assert data["operation"] == {"name": "set"}
    assert [step["action"] for step in data["steps"]] == ["set_current_limit", "set_voltage"]


@pytest.mark.parametrize(
    "command",
    [
        "set",
        "apply",
        "output-on",
        "output-off",
        "safe-off",
        "cycle-output",
        "ramp",
        "smoke-output",
    ],
)
@pytest.mark.parametrize(
    "planning_model_id",
    ["keysight-edu36311a", "keysight-e3646a"],
)
def test_general_completion_pulse_dry_run_rejects_non_e36312a_without_opening(
    command: str,
    planning_model_id: str,
) -> None:
    opened = False

    def opener(*args, **kwargs):
        nonlocal opened
        opened = True
        raise AssertionError("dry-run must not open VISA")

    with pytest.raises(CoreValidationError, match="require planning_model_id 'keysight-e36312a'"):
        run_operation(
            OperationRequest(
                command=command,
                runtime=RuntimeOptions(
                    dry_run=True,
                    planning_model_id=planning_model_id,
                ),
                parameters=general_pulse_parameters(command),
            ),
            opener=opener,
        )

    assert opened is False


@pytest.mark.parametrize(
    ("runtime_kwargs", "message"),
    [
        (
            {"simulate": True, "resource": "USB0::SIM::EDU36311A::INSTR"},
            "require planning_model_id 'keysight-e36312a'",
        ),
        (
            {"simulate": True, "resource": "ASRL1::SIM::E3646A::INSTR"},
            "require planning_model_id 'keysight-e36312a'",
        ),
        (
            {"dry_run": True, "planning_profile_id": "generic-scpi"},
            "received 'generic-scpi'",
        ),
        (
            {"dry_run": True},
            "planning require planning_model_id, planning_profile_id",
        ),
        (
            {"dry_run": True, "planning_model_id": "unknown"},
            "invalid planning_model_id",
        ),
    ],
)
def test_general_completion_pulse_no_hardware_planning_fails_closed(
    runtime_kwargs: dict,
    message: str,
) -> None:
    opened = False

    def opener(*args, **kwargs):
        nonlocal opened
        opened = True
        raise AssertionError("no-hardware planning must not open VISA")

    with pytest.raises(CoreValidationError, match=message):
        run_operation(
            OperationRequest(
                command="apply",
                runtime=RuntimeOptions(**runtime_kwargs),
                parameters=general_pulse_parameters("apply"),
            ),
            opener=opener,
        )

    assert opened is False


@pytest.mark.parametrize(
    "command",
    [
        "set",
        "apply",
        "output-on",
        "output-off",
        "safe-off",
        "cycle-output",
        "ramp",
        "smoke-output",
    ],
)
def test_general_completion_pulse_e36312a_plan_shape_is_unchanged(command: str) -> None:
    pulse_parameters = general_pulse_parameters(command)
    plain_parameters = {
        key: value
        for key, value in pulse_parameters.items()
        if not key.startswith("completion_pulse_")
    }
    runtime = RuntimeOptions(dry_run=True, planning_model_id="keysight-e36312a")

    pulse_plan = run_operation(
        OperationRequest(command=command, runtime=runtime, parameters=pulse_parameters)
    )
    plain_plan = run_operation(
        OperationRequest(command=command, runtime=runtime, parameters=plain_parameters)
    )

    if command == "ramp":
        pulse_steps = [step for step in pulse_plan["steps"] if step["action"] == "completion_pulse"]
        assert len(pulse_steps) == 1
        assert pulse_steps[0]["parameters"]["timing"] == "segment"
        pulse_plan = {
            **pulse_plan,
            "steps": [step for step in pulse_plan["steps"] if step["action"] != "completion_pulse"],
        }
    assert pulse_plan == plain_plan


@pytest.mark.parametrize(
    "planning_model_id",
    ["keysight-edu36311a", "keysight-e3646a"],
)
def test_general_no_pulse_plan_for_other_models_is_unchanged(
    planning_model_id: str,
) -> None:
    parameters = general_pulse_parameters("apply")
    parameters.pop("completion_pulse_pins")
    parameters.pop("completion_pulse_polarity")

    plan = run_operation(
        OperationRequest(
            command="apply",
            runtime=RuntimeOptions(
                dry_run=True,
                planning_model_id=planning_model_id,
            ),
            parameters=parameters,
        )
    )

    assert plan["hardware_touched"] is False
    actions = [step["action"] for step in plan["steps"]]
    assert "output_on" in actions
    assert "completion_pulse" not in actions


def test_output_plan_set_accepts_voltage_only() -> None:
    params = request("set").parameters
    params.pop("current")

    plan = output_plan(OperationRequest(command="set", runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", dry_run=True), parameters=params))

    assert [step["action"] for step in plan["steps"]] == ["set_voltage"]
    assert plan["steps"][0]["parameters"] == {"channel": 1, "voltage": 1.0}


def test_output_plan_set_accepts_current_only() -> None:
    params = request("set").parameters
    params.pop("voltage")

    plan = output_plan(OperationRequest(command="set", runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", dry_run=True), parameters=params))

    assert [step["action"] for step in plan["steps"]] == ["set_current_limit"]
    assert plan["steps"][0]["parameters"] == {"channel": 1, "current": 0.1}


def test_output_plan_set_requires_one_setpoint() -> None:
    params = request("set").parameters
    params.pop("voltage")
    params.pop("current")

    with pytest.raises(CoreValidationError, match="set requires voltage, current, or both"):
        output_plan(OperationRequest(command="set", runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", dry_run=True), parameters=params))


def test_e3646a_output_state_all_is_read_only_real_operation() -> None:
    session = FakeSession(
        idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
        responses={
            "INST:NSEL?": "1",
            "OUTP?": "0",
        },
    )
    core_request = OperationRequest(
        command="output-state",
        runtime=RuntimeOptions(resource="ASRL1::SIM::E3646A::INSTR"),
        parameters={"channel": "all"},
    )

    data = run_operation(core_request, opener=lambda *args, **kwargs: session)

    assert data["channel"] == "all"
    assert data["outputs"] == [{"channel": 1, "enabled": False}, {"channel": 2, "enabled": False}]
    assert "output_enabled" not in data
    assert session.writes == ["INST:NSEL 1", "INST:NSEL 1", "INST:NSEL 2", "INST:NSEL 1"]


def test_e36312a_output_state_single_returns_only_output_enabled() -> None:
    session = FakeSession(responses={"OUTP? (@2)": "1"})
    core_request = OperationRequest(
        command="output-state",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR"),
        parameters={"channel": 2},
    )

    data = run_operation(core_request, opener=lambda *args, **kwargs: session)

    assert data["channel"] == 2
    assert data["output_enabled"] is True
    assert "outputs" not in data
    assert session.queries == ["*IDN?", "OUTP? (@2)"]
    assert session.writes == []


def test_real_set_voltage_only_writes_only_voltage() -> None:
    session = FakeSession()
    params = request("set").parameters
    params.pop("current")
    core_request = OperationRequest(
        command="set",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=params,
    )

    data = run_operation(core_request, opener=lambda *args, **kwargs: session, sleep=lambda seconds: None)

    assert "CURR 0.1,(@1)" not in session.writes
    assert session.writes == ["VOLT 1,(@1)"]
    assert data["updated_setpoints"] == {"voltage": 1.0}
    assert "current" not in data


def test_real_set_current_only_writes_only_current() -> None:
    session = FakeSession()
    params = request("set").parameters
    params.pop("voltage")
    core_request = OperationRequest(
        command="set",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=params,
    )

    data = run_operation(core_request, opener=lambda *args, **kwargs: session, sleep=lambda seconds: None)

    assert session.writes == ["CURR 0.1,(@1)"]
    assert data["updated_setpoints"] == {"current": 0.1}
    assert "voltage" not in data


def test_real_set_verify_after_write_checks_only_written_field() -> None:
    session = FakeSession(responses={"VOLT? (@1)": "1.0", "CURR? (@1)": "999"})
    params = request("set", verify_after_write=True).parameters
    params.pop("current")
    core_request = OperationRequest(
        command="set",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=params,
    )

    data = run_operation(core_request, opener=lambda *args, **kwargs: session, sleep=lambda seconds: None)

    assert "CURR? (@1)" not in session.queries
    assert data["verification"]["checks"] == [
        {
            "channel": 1,
            "expected": {"voltage": 1.0},
            "actual": {"voltage": 1.0},
            "tolerances": {"voltage": 0.001, "current": 0.001},
        }
    ]


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("set", ["CURR 0.1,(@1)", "VOLT 1,(@1)"]),
        ("apply", ["CURR 0.1,(@1)", "VOLT 1,(@1)", "OUTP ON,(@1)"]),
        ("output-off", ["OUTP OFF,(@1)"]),
        ("safe-off", ["OUTP OFF,(@1)"]),
        ("smoke-output", ["CURR 0.1,(@1)", "VOLT 1,(@1)", "OUTP ON,(@1)", "OUTP OFF,(@1)"]),
    ],
)
def test_output_real_scpi_order(command: str, expected: list[str]) -> None:
    session = FakeSession()
    params = request(command, no_output=False).parameters
    core_request = OperationRequest(
        command=command,
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=params,
    )

    run_operation(core_request, opener=lambda *args, **kwargs: session, sleep=lambda seconds: None)

    write_positions = [session.writes.index(command_text) for command_text in expected]
    assert write_positions == sorted(write_positions)


@pytest.mark.parametrize(
    ("model_id", "idn", "resource", "error_type", "message"),
    [
        (
            "keysight-edu36311a",
            "KEYSIGHT,EDU36311A,SERIAL0000,1.0",
            "USB0::FAKE::EDU36311A::INSTR",
            CoreValidationError,
            "EDU36311A real execution does not support completion-pulse options",
        ),
        (
            "keysight-e3646a",
            "KEYSIGHT,E3646A,SERIAL0000,1.0",
            "ASRL1::INSTR",
            UnsupportedModelError,
            "completion-pulse options require E36312A",
        ),
    ],
)
@pytest.mark.parametrize(
    "command",
    ["set", "apply", "output-on", "cycle-output", "smoke-output"],
)
def test_unsupported_general_completion_pulse_rejects_after_idn_before_command_io(
    model_id: str,
    idn: str,
    resource: str,
    error_type: type[Exception],
    message: str,
    command: str,
) -> None:
    session = FakeSession(idn=idn)
    sleeps: list[float] = []
    core_request = OperationRequest(
        command=command,
        runtime=RuntimeOptions(resource=resource, confirm=True),
        parameters=general_pulse_parameters(command),
    )

    with pytest.raises(error_type, match=message):
        run_operation(
            core_request,
            opener=lambda *args, **kwargs: session,
            sleep=sleeps.append,
        )

    assert model_id in {"keysight-edu36311a", "keysight-e3646a"}
    assert session.queries == ["*IDN?"]
    assert session.writes == []
    assert sleeps == []
    assert session.closed is True


@pytest.mark.parametrize(
    ("idn", "resource", "expected_model_id", "error_type", "message"),
    [
        (
            "KEYSIGHT,EDU36311A,SERIAL0000,1.0",
            "USB0::FAKE::EDU36311A::INSTR",
            "keysight-e36312a",
            CoreValidationError,
            "Expected model_id keysight-e36312a",
        ),
        (
            "KEYSIGHT,UNKNOWN,SERIAL0000,1.0",
            "USB0::FAKE::UNKNOWN::INSTR",
            None,
            LiveSupportPolicyError,
            "unknown live support-policy model_id",
        ),
        (
            "KEYSIGHT,E36312A,SERIAL0000,1.0",
            "ASRL1::INSTR",
            None,
            LiveSupportPolicyError,
            "no exact transport/backend scope is registered",
        ),
    ],
)
def test_general_completion_pulse_identity_and_policy_gates_remain_idn_only(
    idn: str,
    resource: str,
    expected_model_id: str | None,
    error_type: type[Exception],
    message: str,
) -> None:
    session = FakeSession(idn=idn)

    with pytest.raises(error_type, match=message):
        run_operation(
            OperationRequest(
                command="apply",
                runtime=RuntimeOptions(
                    resource=resource,
                    expected_model_id=expected_model_id,
                    confirm=True,
                ),
                parameters=general_pulse_parameters("apply"),
            ),
            opener=lambda *args, **kwargs: session,
        )

    assert session.queries == ["*IDN?"]
    assert session.writes == []


@pytest.mark.parametrize(
    ("idn", "resource", "error_type", "message"),
    [
        (
            "KEYSIGHT,EDU36311A,SERIAL0000,1.0",
            "USB0::FAKE::EDU36311A::INSTR",
            CoreValidationError,
            "EDU36311A real execution does not support completion-pulse options",
        ),
        (
            "KEYSIGHT,E3646A,SERIAL0000,1.0",
            "ASRL1::INSTR",
            UnsupportedModelError,
            "completion-pulse options require E36312A",
        ),
    ],
)
def test_apply_no_output_completion_pulse_rejects_before_setpoint_write(
    idn: str,
    resource: str,
    error_type: type[Exception],
    message: str,
) -> None:
    session = FakeSession(idn=idn)

    with pytest.raises(error_type, match=message):
        run_operation(
            OperationRequest(
                command="apply",
                runtime=RuntimeOptions(resource=resource, confirm=True),
                parameters=general_pulse_parameters("apply", no_output=True),
            ),
            opener=lambda *args, **kwargs: session,
        )

    assert session.queries == ["*IDN?"]
    assert session.writes == []


@pytest.mark.parametrize(
    ("idn", "resource", "error_type", "message"),
    [
        (
            "KEYSIGHT,EDU36311A,SERIAL0000,1.0",
            "USB0::FAKE::EDU36311A::INSTR",
            CoreValidationError,
            "EDU36311A real execution does not support completion-pulse options",
        ),
        (
            "KEYSIGHT,E3646A,SERIAL0000,1.0",
            "ASRL1::INSTR",
            UnsupportedModelError,
            "completion-pulse options require E36312A",
        ),
    ],
)
def test_ramp_unsupported_completion_pulse_still_rejects_before_write(
    idn: str,
    resource: str,
    error_type: type[Exception],
    message: str,
) -> None:
    session = FakeSession(idn=idn)

    with pytest.raises(error_type, match=message):
        run_operation(
            OperationRequest(
                command="ramp",
                runtime=RuntimeOptions(resource=resource, confirm=True),
                parameters=general_pulse_parameters("ramp"),
            ),
            opener=lambda *args, **kwargs: session,
        )

    assert session.queries == ["*IDN?"]
    assert session.writes == []


@pytest.mark.parametrize(
    ("idn", "resource", "error_type", "message"),
    [
        (
            "KEYSIGHT,EDU36311A,SERIAL0000,1.0",
            "USB0::FAKE::EDU36311A::INSTR",
            CoreValidationError,
            "EDU36311A real execution does not support completion-pulse options",
        ),
        (
            "KEYSIGHT,E3646A,SERIAL0000,1.0",
            "ASRL1::INSTR",
            UnsupportedModelError,
            "completion-pulse options require E36312A",
        ),
    ],
)
@pytest.mark.parametrize("command", ["output-off", "safe-off"])
def test_unsupported_completion_pulse_preserves_safety_first_output_off_order(
    idn: str,
    resource: str,
    error_type: type[Exception],
    message: str,
    command: str,
) -> None:
    session = OutputStateSession(idn=idn, output_enabled=True)
    sleeps: list[float] = []

    with pytest.raises(error_type, match=message):
        run_operation(
            OperationRequest(
                command=command,
                runtime=RuntimeOptions(resource=resource, confirm=True),
                parameters=general_pulse_parameters(command),
            ),
            opener=lambda *args, **kwargs: session,
            sleep=sleeps.append,
        )

    output_off_index = next(
        index for index, event in enumerate(session.events) if event.startswith("W:OUTP OFF")
    )
    output_state_index = next(
        index for index, event in enumerate(session.events) if event.startswith("Q:OUTP?")
    )
    assert output_off_index < output_state_index
    assert session.output_enabled is False
    assert "SYST:ERR?" not in session.queries
    assert sleeps == ([0.01] if command == "output-off" else [])


@pytest.mark.parametrize(
    ("channel_two", "errors", "confirmed"),
    [("0", [], True), ("0", ['-222,"Data out of range"'], True),
     ("1", ['-222,"Data out of range"'], False), ("invalid", None, None)],
)
def test_safe_off_reports_readback_separately_from_instrument_errors(
    channel_two, errors, confirmed
) -> None:
    class SafeOffSession(FakeSession):
        def query(self, command: str) -> str:
            if command == "SYST:ERR?" and pending_errors:
                self.queries.append(command)
                return pending_errors.pop(0)
            return super().query(command)

    pending_errors = list(errors or [])
    session = SafeOffSession(responses={"OUTP? (@2)": channel_two, "OUTP? (@3)": "0"})

    def safe_off():
        return run_operation(
            OperationRequest(
                command="safe-off",
                runtime=RuntimeOptions(resource="USB0::FAKE::E36312A::INSTR"),
                parameters={"channel": "all"},
            ),
            opener=lambda *args, **kwargs: session,
        )

    if confirmed is True:
        data = safe_off()
    else:
        with pytest.raises(CoreExecutionError) as failure:
            safe_off()
        data = failure.value.data

    assert data["output_off_confirmed"] is confirmed
    assert data["instrument_errors"] == errors
    expected = [{"channel": 1, "enabled": False}]
    if confirmed is not None:
        expected.append({"channel": 2, "enabled": channel_two == "1"})
    expected.append({"channel": 3, "enabled": False})
    assert data["outputs"] == expected
    assert session.closed


@pytest.mark.parametrize(
    "command",
    [
        "set",
        "apply",
        "output-on",
        "output-off",
        "safe-off",
        "cycle-output",
        "ramp",
        "smoke-output",
    ],
)
def test_e36312a_general_completion_pulse_emission_remains_post_action(
    monkeypatch,
    command: str,
) -> None:
    session = OutputStateSession(
        idn="KEYSIGHT,E36312A,SERIAL0000,1.0",
        output_enabled=command in {"output-off", "safe-off"},
    )
    pulse_payload = {"completed": True, "restored": True}

    def pulse(*args, **kwargs):
        session.events.append("PULSE")
        return pulse_payload

    monkeypatch.setattr("powers_tool_core.operations.run_post_action_completion_pulse", pulse)
    data = run_operation(
        OperationRequest(
            command=command,
            runtime=RuntimeOptions(resource="USB0::FAKE::E36312A::INSTR", confirm=True),
            parameters=general_pulse_parameters(command),
        ),
        opener=lambda *args, **kwargs: session,
        sleep=lambda seconds: None,
    )

    pulse_index = session.events.index("PULSE")
    if command in {"output-off", "safe-off", "smoke-output"}:
        post_action_index = max(
            index for index, event in enumerate(session.events) if event.startswith("Q:OUTP?")
        )
    elif command in {"apply", "output-on"}:
        post_action_index = max(
            index for index, event in enumerate(session.events) if event.startswith("W:OUTP ON")
        )
    elif command == "cycle-output":
        post_action_index = max(
            index for index, event in enumerate(session.events) if event.startswith("W:OUTP OFF")
        )
    else:
        post_action_index = max(
            index for index, event in enumerate(session.events) if event.startswith("W:VOLT ")
        )
    error_queue_index = session.events.index("Q:SYST:ERR?")
    assert post_action_index < pulse_index < error_queue_index
    assert data["trigger"] == pulse_payload


def test_cycle_output_cancellation_preserves_output_off_cleanup() -> None:
    session = FakeSession()
    cancelled = False

    def sleep(_seconds: float) -> None:
        nonlocal cancelled
        cancelled = True

    core_request = OperationRequest(
        command="cycle-output",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=request("cycle-output", duration_ms=500).parameters,
    )

    with pytest.raises(CommandCancelled):
        run_operation(
            core_request,
            opener=lambda *args, **kwargs: session,
            sleep=sleep,
            stop_requested=lambda: cancelled,
        )

    assert session.writes == ["OUTP ON,(@1)", "OUTP OFF,(@1)"]


def test_real_output_affecting_operation_requires_confirm_above_config_threshold(tmp_path) -> None:
    safety_config = tmp_path / "safety.toml"
    safety_config.write_text(
        "[safety]\nconfirm_above_voltage = 0.5\nconfirm_above_current = 0.05\n",
        encoding="utf-8",
    )
    core_request = OperationRequest(
        command="output-on",
        runtime=RuntimeOptions(
            resource="USB0::SIM::E36312A::INSTR",
            safety_config=str(safety_config),
            confirm=False,
        ),
        parameters=request("set").parameters,
    )

    with pytest.raises(ConfirmationRequiredError, match="output-on"):
        run_operation(core_request, opener=lambda *args, **kwargs: FakeSession())


def test_output_plan_apply_shape_unchanged() -> None:
    plan = output_plan(request("apply", channel="all", no_output=False))

    assert plan["operation"] == {"name": "apply"}
    assert plan["target"]["channel"] == "all"
    assert [step["parameters"]["channel"] for step in plan["steps"] if "channel" in step["parameters"]] == [
        1,
        1,
        2,
        2,
        3,
        3,
        1,
        2,
        3,
    ]


def test_output_plan_all_channel_output_commands_expand_once() -> None:
    assert [step["action"] for step in output_plan(request("output-on", channel="all"))["steps"]] == [
        "output_on",
        "output_on",
        "output_on",
    ]
    assert [step["action"] for step in output_plan(request("output-off", channel="all"))["steps"]] == [
        "output_off",
        "output_off",
        "output_off",
    ]
    assert [step["action"] for step in output_plan(request("output-state", channel="all"))["steps"]] == [
        "output_state",
        "output_state",
        "output_state",
    ]
    cycle_steps = output_plan(request("cycle-output", channel="all", duration_ms=250))["steps"]
    assert [step["action"] for step in cycle_steps] == [
        "output_on",
        "output_on",
        "output_on",
        "sleep",
        "output_off",
        "output_off",
        "output_off",
    ]
    assert cycle_steps[3]["parameters"] == {"duration_ms": 250}


def test_output_on_with_exact_evidence_executes_all_channels() -> None:
    session = FakeSession(
        responses={
            "VOLT? (@1)": "1.0",
            "CURR? (@1)": "0.1",
            "VOLT? (@2)": "2.0",
            "CURR? (@2)": "0.2",
            "VOLT? (@3)": "3.0",
            "CURR? (@3)": "0.3",
        }
    )
    core_request = OperationRequest(
        command="output-on",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=request("output-on", channel="all").parameters,
    )

    run_operation(core_request, opener=lambda *args, **kwargs: session, sleep=lambda seconds: None)
    assert session.queries[0] == "*IDN?"
    assert {"VOLT? (@1)", "CURR? (@1)", "VOLT? (@2)", "CURR? (@2)", "VOLT? (@3)", "CURR? (@3)"}.issubset(session.queries)
    assert session.writes == ["OUTP ON,(@1)", "OUTP ON,(@2)", "OUTP ON,(@3)"]


def test_cycle_output_all_turns_on_all_then_sleeps_once_then_off() -> None:
    session = FakeSession()
    sleeps: list[float] = []
    core_request = OperationRequest(
        command="cycle-output",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=request("cycle-output", channel="all", duration_ms=250).parameters,
    )

    data = run_operation(core_request, opener=lambda *args, **kwargs: session, sleep=sleeps.append)

    assert session.writes == [
        "OUTP ON,(@1)",
        "OUTP ON,(@2)",
        "OUTP ON,(@3)",
        "OUTP OFF,(@1)",
        "OUTP OFF,(@2)",
        "OUTP OFF,(@3)",
    ]
    assert sleeps == [0.25]
    assert data["outputs"] == [
        {"channel": 1, "cycled": True, "final_enabled": False},
        {"channel": 2, "cycled": True, "final_enabled": False},
        {"channel": 3, "cycled": True, "final_enabled": False},
    ]


def test_cycle_output_completion_pulse_runs_after_all_outputs_are_off(monkeypatch) -> None:
    session = FakeSession()
    writes_at_pulse: list[str] = []

    def pulse(*args, **kwargs):
        writes_at_pulse.extend(session.writes)
        return {"completed": True}

    monkeypatch.setattr("powers_tool_core.operations.run_post_action_completion_pulse", pulse)
    core_request = OperationRequest(
        command="cycle-output",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=request("cycle-output", channel="all", completion_pulse_pins=(1,)).parameters,
    )

    run_operation(core_request, opener=lambda *args, **kwargs: session, sleep=lambda seconds: None)

    assert writes_at_pulse[-3:] == ["OUTP OFF,(@1)", "OUTP OFF,(@2)", "OUTP OFF,(@3)"]


@pytest.mark.parametrize("step_voltage", [0.02, 0.01, 0.005])
def test_ramp_real_always_uses_software_voltage_writes(step_voltage: float) -> None:
    session = FakeSession()
    params = request(
        "ramp",
        start_voltage=0.0,
        stop_voltage=1.0,
        step_voltage=step_voltage,
        current=0.05,
        delay_ms=0,
    ).parameters
    core_request = OperationRequest(
        command="ramp",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=params,
    )

    data = run_operation(core_request, opener=lambda *args, **kwargs: session, sleep=lambda seconds: None)

    assert session.writes[0] == "CURR 0.05,(@1)"
    assert session.writes[1] == "VOLT 0,(@1)"
    assert session.writes[-1] == "VOLT 1,(@1)"
    assert not any(command.startswith("LIST:") for command in session.writes)
    assert data["steps"] in {51, 101, 201}
    assert data["enable_output"] is False
    assert data["output_enable_executed"] is False
    assert not any(command.startswith("OUTP ON") for command in session.writes)
    assert not any(command.startswith("OUTP?") for command in session.queries)


def test_ramp_enable_output_orders_first_setpoint_before_on_and_rechecks_final_state() -> None:
    session = OutputStateSession(
        idn="KEYSIGHT,E36312A,SERIAL0000,1.0",
        output_enabled=False,
    )
    params = request(
        "ramp",
        start_voltage=0.0,
        stop_voltage=1.0,
        step_voltage=0.5,
        current=0.05,
        delay_ms=0,
        enable_output=True,
    ).parameters

    data = run_operation(
        OperationRequest(
            command="ramp",
            runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
            parameters=params,
        ),
        opener=lambda *args, **kwargs: session,
        sleep=lambda seconds: None,
    )

    workflow_events = [
        event for event in session.events
        if event.startswith(("W:CURR", "W:VOLT", "W:OUTP", "Q:OUTP"))
    ]
    assert workflow_events == [
        "W:CURR 0.05,(@1)",
        "W:VOLT 0,(@1)",
        "W:OUTP ON,(@1)",
        "Q:OUTP? (@1)",
        "W:VOLT 0.5,(@1)",
        "W:VOLT 1,(@1)",
        "Q:OUTP? (@1)",
    ]
    assert data["enable_output"] is True
    assert data["output_enable_executed"] is True
    assert data["enabled_channels"] == [1]
    assert data["final_output_states"] == [{
        "channel": 1,
        "enabled": True,
        "verified": True,
        "unchanged_by_workflow": False,
    }]


def test_ramp_enable_output_dry_run_shows_safe_order() -> None:
    plan = output_plan(
        request(
            "ramp",
            start_voltage=0,
            stop_voltage=1,
            step_voltage=1,
            current=0.1,
            enable_output=True,
        )
    )

    assert [step["action"] for step in plan["steps"][:6]] == [
        "set_current_limit",
        "set_voltage",
        "output_on",
        "output_state",
        "set_voltage",
        "output_state",
    ]


def test_multi_channel_ramp_runs_lockstep_and_reports_logical_progress() -> None:
    session = FakeSession()
    progress: list[dict] = []
    parameters = request(
        "ramp",
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        current=0.1,
        verify_after_write=True,
    ).parameters
    parameters.pop("channel")
    parameters["channels"] = (2, 1)

    data = run_operation(
        OperationRequest(
            command="ramp",
            runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
            parameters=parameters,
        ),
        opener=lambda *args, **kwargs: session,
        sleep=lambda seconds: None,
        progress_reporter=progress.append,
    )

    workflow_writes = [write for write in session.writes if write.startswith(("CURR", "VOLT"))]
    assert workflow_writes == [
        "CURR 0.1,(@1)",
        "CURR 0.1,(@2)",
        "VOLT 0,(@1)",
        "VOLT 0,(@2)",
        "VOLT 1,(@1)",
        "VOLT 1,(@2)",
    ]
    assert [entry["completed_units"] for entry in progress] == [1, 2]
    assert data["channels"] == [1, 2]
    assert data["completed_step_executions"] == 2
    assert [check["channel"] for check in data["verification"]["checks"]] == [1, 2]
    assert [state["channel"] for state in data["final_output_states"]] == [1, 2]


def test_multi_channel_ramp_validates_every_channel_before_writing() -> None:
    session = FakeSession()
    parameters = request(
        "ramp",
        start_voltage=10,
        stop_voltage=10,
        step_voltage=1,
        current=0.1,
    ).parameters
    parameters.pop("channel")
    parameters["channels"] = (2, 1)

    with pytest.raises(CoreValidationError, match="channel 1"):
        run_operation(
            OperationRequest(
                command="ramp",
                runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
                parameters=parameters,
            ),
            opener=lambda *args, **kwargs: session,
            sleep=lambda seconds: None,
        )

    assert session.writes == []


def test_multi_channel_ramp_failed_second_channel_does_not_complete_logical_step() -> None:
    class FailingSession(FakeSession):
        def write(self, command: str) -> None:
            if command == "VOLT 1,(@2)":
                raise ValueError("injected write failure")
            super().write(command)

    session = FailingSession()
    parameters = request(
        "ramp",
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        current=0.1,
    ).parameters
    parameters.pop("channel")
    parameters["channels"] = (1, 2)

    with pytest.raises(CoreExecutionError) as captured:
        run_operation(
            OperationRequest(
                command="ramp",
                runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
                parameters=parameters,
            ),
            opener=lambda *args, **kwargs: session,
            sleep=lambda seconds: None,
        )

    assert captured.value.data["completed_step_executions"] == 1
    assert captured.value.data["channels"] == [1, 2]
    assert captured.value.data["failed_channel"] == 2
    assert captured.value.data["failed_step"]["completed_channels"] == [1]


def test_multi_channel_ramp_dry_run_orders_actions_and_pulses_once_per_step() -> None:
    parameters = request(
        "ramp",
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        current=0.1,
        completion_pulse_pins=(1,),
        completion_pulse_timing="step",
    ).parameters
    parameters.pop("channel")
    parameters["channels"] = (3, 1)

    plan = output_plan(
        OperationRequest(
            command="ramp",
            runtime=RuntimeOptions(dry_run=True, planning_model_id="keysight-e36312a"),
            parameters=parameters,
        )
    )

    driver_actions = [
        (step["action"], step["parameters"].get("channel"))
        for step in plan["steps"]
        if step["action"] in {"set_current_limit", "set_voltage", "completion_pulse"}
    ]
    assert driver_actions == [
        ("set_current_limit", 1),
        ("set_current_limit", 3),
        ("set_voltage", 1),
        ("set_voltage", 3),
        ("completion_pulse", 1),
        ("set_voltage", 1),
        ("set_voltage", 3),
        ("completion_pulse", 1),
    ]
    assert plan["target"]["channels"] == [1, 3]
    assert plan["execution_units"] == 2


def test_e3646a_multi_channel_ramp_enables_global_output_once() -> None:
    session = OutputStateSession(
        idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
        output_enabled=False,
        responses={"INST:NSEL?": "1", "VOLT:RANG?": "P8V", "VOLT?": "1.0", "CURR?": "0.1"},
    )
    parameters = request(
        "ramp",
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        current=0.1,
        enable_output=True,
    ).parameters
    parameters.pop("channel")
    parameters["channels"] = (2, 1)

    data = run_operation(
        OperationRequest(
            command="ramp",
            runtime=RuntimeOptions(resource="ASRL1::SIM::E3646A::INSTR", confirm=True),
            parameters=parameters,
        ),
        opener=lambda *args, **kwargs: session,
        sleep=lambda seconds: None,
    )

    assert session.writes.count("OUTP ON") == 1
    assert data["channels"] == [1, 2]
    assert data["enabled_channels"] == [1, 2]
    assert [state["enabled"] for state in data["final_output_states"]] == [True, True]


@pytest.mark.parametrize("enable_output", [False, True])
@pytest.mark.parametrize(("timing", "expected_pulses"), [("step", 2), ("segment", 1), ("loop", 1)])
def test_ramp_dry_run_completion_pulse_plan_is_independent_of_output_enable(
    enable_output: bool,
    timing: str,
    expected_pulses: int,
) -> None:
    plan = output_plan(request(
        "ramp",
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        loop_count=2,
        enable_output=enable_output,
        verify_after_write=True,
        completion_pulse_pins=(1,),
        completion_pulse_timing=timing,
    ))
    steps = plan["steps"]
    pulses = [step for step in steps if step["action"] == "completion_pulse"]

    assert len(pulses) == expected_pulses
    assert {pulse["parameters"]["timing"] for pulse in pulses} == {timing}
    assert plan["voltage_steps_scope"] == "one_iteration"
    assert plan["loop_count"] == 2
    if timing == "step":
        voltage_indices = [index for index, step in enumerate(steps) if step["action"] == "set_voltage"]
        pulse_indices = [index for index, step in enumerate(steps) if step["action"] == "completion_pulse"]
        assert all(pulse_index > voltage_index for pulse_index, voltage_index in zip(pulse_indices, voltage_indices))
    elif timing == "segment":
        pulse_index = steps.index(pulses[0])
        assert pulse_index > next(index for index, step in enumerate(steps) if step["action"] == "programmed_current")
        if enable_output:
            assert pulse_index < next(index for index, step in enumerate(steps) if step["parameters"].get("final"))
    else:
        assert pulses[0]["parameters"]["scope"] == "workflow"
        assert steps[-1] == pulses[0]


@pytest.mark.parametrize("timing", ["step", "segment", "loop"])
@pytest.mark.parametrize(("pulse_channel", "expected_channel"), [(None, 1), (1, 1), (2, 2), (3, 3)])
def test_ramp_dry_run_and_execution_use_same_completion_pulse_anchor(
    monkeypatch,
    timing: str,
    pulse_channel: int | None,
    expected_channel: int,
) -> None:
    pulse_channels: list[int] = []

    def pulse(_power_supply, *, channel, **kwargs):
        pulse_channels.append(channel)
        return {"requested": True, "attempted": True, "fired": True, "completed": True}

    monkeypatch.setattr("powers_tool_core.operations.run_post_action_completion_pulse", pulse)
    parameters = request(
        "ramp",
        channel=1,
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        loop_count=2,
        completion_pulse_pins=(1,),
        completion_pulse_timing=timing,
        **({"completion_pulse_channel": pulse_channel} if pulse_channel is not None else {}),
    ).parameters
    plan = output_plan(OperationRequest(
        command="ramp",
        runtime=RuntimeOptions(dry_run=True, planning_model_id="keysight-e36312a"),
        parameters=parameters,
    ))
    planned_channels = [
        step["parameters"]["channel"]
        for step in plan["steps"]
        if step["action"] == "completion_pulse"
    ]

    run_operation(
        OperationRequest(
            command="ramp",
            runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
            parameters=parameters,
        ),
        opener=lambda *args, **kwargs: FakeSession(),
        sleep=lambda seconds: None,
    )

    assert planned_channels
    assert set(planned_channels) == {expected_channel}
    assert pulse_channels
    assert set(pulse_channels) == {expected_channel}


@pytest.mark.parametrize("pulse_channel", [True, 1.5, "2", None, 0, -1, 4])
def test_completion_pulse_channel_is_strict_in_all_core_admission_modes(pulse_channel: object) -> None:
    parameters = {
        "channel": 1,
        "current": 0.1,
        "start_voltage": 0,
        "stop_voltage": 1,
        "step_voltage": 1,
        "completion_pulse_pins": (1,),
        "completion_pulse_channel": pulse_channel,
    }
    dry_request = OperationRequest(
        command="ramp",
        runtime=RuntimeOptions(dry_run=True, planning_model_id="keysight-e36312a"),
        parameters=parameters,
    )
    simulate_request = OperationRequest(
        command="ramp",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", simulate=True),
        parameters=parameters,
    )
    real_request = OperationRequest(
        command="ramp",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=parameters,
    )
    opened = False

    def opener(*args, **kwargs):
        nonlocal opened
        opened = True
        raise AssertionError("invalid pulse channel must fail before VISA open")

    for action in (
        lambda: validate_request_admission(dry_request),
        lambda: output_plan(dry_request),
        lambda: run_operation(simulate_request),
        lambda: run_operation(real_request, opener=opener),
    ):
        with pytest.raises(CoreValidationError, match="completion_pulse_channel must be an integer from 1 to 3"):
            action()
    assert opened is False


def test_completion_pulse_channel_requires_pulse_pins_in_all_core_admission_modes() -> None:
    parameters = {
        "channel": 1,
        "current": 0.1,
        "start_voltage": 0,
        "stop_voltage": 1,
        "step_voltage": 1,
        "completion_pulse_channel": 2,
    }
    requests = (
        OperationRequest(
            command="ramp",
            runtime=RuntimeOptions(dry_run=True, planning_model_id="keysight-e36312a"),
            parameters=parameters,
        ),
        OperationRequest(
            command="ramp",
            runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", simulate=True),
            parameters=parameters,
        ),
        OperationRequest(
            command="ramp",
            runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
            parameters=parameters,
        ),
    )
    opened = False

    def opener(*args, **kwargs):
        nonlocal opened
        opened = True
        raise AssertionError("inapplicable pulse channel must fail before VISA open")

    actions = (
        lambda: validate_request_admission(requests[0]),
        lambda: output_plan(requests[0]),
        lambda: run_operation(requests[1]),
        lambda: run_operation(requests[2], opener=opener),
    )
    for action in actions:
        with pytest.raises(CoreValidationError, match="completion_pulse_channel requires completion_pulse_pins"):
            action()
    assert opened is False


@pytest.mark.parametrize("field", ["completion_pulse_mode", "completion_pulse_dwell_ms", "wait_timeout_ms", "poll_ms"])
def test_ramp_removed_native_fields_reject_before_io(field: str) -> None:
    session = FakeSession()
    params = {
        "channel": 1,
        "current": 0.05,
        "start_voltage": 0.0,
        "stop_voltage": 1.0,
        "step_voltage": 0.5,
        field: 10 if field != "completion_pulse_mode" else "native",
    }
    core_request = OperationRequest(
        command="ramp",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=params,
    )

    with pytest.raises(CoreValidationError, match=field):
        run_core_command(core_request, opener=lambda *args, **kwargs: session, sleep=lambda seconds: None)

    assert session.queries == []
    assert session.writes == []


def test_ramp_step_completion_pulses_after_every_write_including_last(monkeypatch) -> None:
    session = FakeSession()
    pulse_write_snapshots: list[list[str]] = []

    def pulse(*args, **kwargs):
        pulse_write_snapshots.append(list(session.writes))
        return {"completed": True}

    monkeypatch.setattr("powers_tool_core.operations.run_post_action_completion_pulse", pulse)
    params = request(
        "ramp",
        start_voltage=0.0,
        stop_voltage=1.0,
        step_voltage=0.5,
        current=0.05,
        delay_ms=5001,
        completion_pulse_pins=(1,),
        completion_pulse_timing="step",
    ).parameters

    data = run_operation(
        OperationRequest(command="ramp", runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True), parameters=params),
        opener=lambda *args, **kwargs: session,
        sleep=lambda seconds: None,
    )

    assert len(data["triggers"]) == 3
    assert [item["voltage"] for item in data["triggers"]] == [0.0, 0.5, 1.0]
    assert [snapshot[-1] for snapshot in pulse_write_snapshots] == ["VOLT 0,(@1)", "VOLT 0.5,(@1)", "VOLT 1,(@1)"]


@pytest.mark.parametrize("delay_ms", [0, 5000])
def test_ramp_step_completion_pulse_accepts_nonnegative_delay(delay_ms) -> None:
    plan = output_plan(
        request(
            "ramp",
            start_voltage=0,
            stop_voltage=1,
            step_voltage=1,
            delay_ms=delay_ms,
            completion_pulse_pins=(1,),
            completion_pulse_timing="step",
        )
    )

    assert len([step for step in plan["steps"] if step["action"] == "completion_pulse"]) == 2


@pytest.mark.parametrize("loop_count", [0, -1, 10_001, True, 1.0, "2", None])
def test_ramp_loop_count_requires_strict_integer_1_to_10000(loop_count: object) -> None:
    with pytest.raises(CoreValidationError, match="loop_count must be an integer from 1 to 10,000"):
        output_plan(request(
            "ramp",
            start_voltage=0,
            stop_voltage=1,
            step_voltage=1,
            loop_count=loop_count,
        ))


def test_ramp_execution_units_accept_contract_boundaries() -> None:
    plan = output_plan(request(
        "ramp",
        start_voltage=0,
        stop_voltage=4.995,
        step_voltage=0.005,
        loop_count=1_000,
    ))

    assert plan["execution_units"] == 1_000_000
    assert output_plan(request(
        "ramp",
        start_voltage=0,
        stop_voltage=0,
        step_voltage=1,
        loop_count=10_000,
    ))["loop_count"] == 10_000


def test_ramp_two_loops_reuse_session_and_repeat_only_voltage_path() -> None:
    session = OutputStateSession(idn="KEYSIGHT,E36312A,SERIAL0000,1.0", output_enabled=False)
    opener_calls = 0

    def opener(*args, **kwargs):
        nonlocal opener_calls
        opener_calls += 1
        return session

    params = request(
        "ramp",
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        current=0.05,
        enable_output=True,
        loop_count=2,
    ).parameters
    data = run_operation(
        OperationRequest(
            command="ramp",
            runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
            parameters=params,
        ),
        opener=opener,
        sleep=lambda seconds: None,
    )

    assert opener_calls == 1
    assert session.writes.count("CURR 0.05,(@1)") == 1
    assert session.writes.count("OUTP ON,(@1)") == 1
    assert [item for item in session.writes if item.startswith("VOLT ")] == [
        "VOLT 0,(@1)", "VOLT 1,(@1)", "VOLT 0,(@1)", "VOLT 1,(@1)",
    ]
    assert data["loop_count"] == data["completed_loops"] == 2
    assert data["completed_step_executions"] == 4


@pytest.mark.parametrize(("timing", "expected_calls"), [("segment", 2), ("loop", 1)])
def test_ramp_completion_pulse_boundaries(monkeypatch, timing: str, expected_calls: int) -> None:
    calls: list[int] = []

    def pulse(_power_supply, *, channel, **kwargs):
        calls.append(channel)
        return {"requested": True, "attempted": True, "fired": True, "completed": True}

    monkeypatch.setattr("powers_tool_core.operations.run_post_action_completion_pulse", pulse)
    params = request(
        "ramp",
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        loop_count=2,
        completion_pulse_timing=timing,
        completion_pulse_pins=(1,),
    ).parameters
    data = run_operation(
        OperationRequest(
            command="ramp",
            runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
            parameters=params,
        ),
        opener=lambda *args, **kwargs: FakeSession(),
        sleep=lambda seconds: None,
    )

    assert calls == [1] * expected_calls
    assert data["completed_loops"] == 2
    if timing == "loop":
        assert data["trigger"]["attempted"] is True
    else:
        assert [item["loop_index"] for item in data["triggers"]] == [1, 2]


def test_ramp_cancellation_during_setpoint_verification_prevents_ramp_complete_pulse(monkeypatch) -> None:
    session = OutputStateSession(idn="KEYSIGHT,E36312A,SERIAL0000,1.0", output_enabled=False)
    pulse_calls = 0

    def pulse(*args, **kwargs):
        nonlocal pulse_calls
        pulse_calls += 1
        return {"attempted": True}

    monkeypatch.setattr("powers_tool_core.operations.run_post_action_completion_pulse", pulse)
    parameters = request(
        "ramp",
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        verify_after_write=True,
        completion_pulse_timing="segment",
        completion_pulse_pins=(1,),
    ).parameters

    with pytest.raises(CommandCancelled) as raised:
        run_operation(
            OperationRequest(
                command="ramp",
                runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
                parameters=parameters,
            ),
            opener=lambda *args, **kwargs: session,
            sleep=lambda seconds: None,
            stop_requested=lambda: "CURR? (@1)" in session.queries,
        )

    assert pulse_calls == 0
    assert raised.value.data["partial_result"]["completed_loops"] == 0


def test_ramp_loop_pulse_failure_keeps_completed_loop_count(monkeypatch) -> None:
    trigger = {
        "requested": True,
        "attempted": True,
        "fired": False,
        "completed": False,
        "restored": True,
        "restore_errors": [],
        "post_pulse_errors": [],
    }

    def pulse(*args, **kwargs):
        raise CoreExecutionError("pulse command failed", trigger=trigger)

    monkeypatch.setattr("powers_tool_core.operations.run_post_action_completion_pulse", pulse)
    params = request(
        "ramp",
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        loop_count=2,
        completion_pulse_timing="loop",
        completion_pulse_pins=(1,),
    ).parameters
    with pytest.raises(CoreExecutionError) as raised:
        run_operation(
            OperationRequest(
                command="ramp",
                runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
                parameters=params,
            ),
            opener=lambda *args, **kwargs: FakeSession(),
            sleep=lambda seconds: None,
        )

    assert raised.value.data["completed_loops"] == 2
    assert raised.value.trigger == trigger


@pytest.mark.parametrize("failure_stage", ["setpoint", "output_state", "instrument_error", "cancellation"])
def test_ramp_pre_loop_pulse_failure_never_attempts_pulse(monkeypatch, failure_stage: str) -> None:
    class FinalFailureSession(OutputStateSession):
        def __init__(self) -> None:
            super().__init__(idn="KEYSIGHT,E36312A,SERIAL0000,1.0", output_enabled=False)
            self.output_queries = 0

        def query(self, command: str) -> str:
            if failure_stage == "setpoint" and command == "VOLT? (@1)":
                self.queries.append(command)
                return "0"
            if failure_stage == "output_state" and command == "OUTP? (@1)":
                self.output_queries += 1
                self.queries.append(command)
                return "1" if self.output_queries == 1 else "0"
            if failure_stage == "instrument_error" and command == "SYST:ERR?":
                self.queries.append(command)
                return '-200,"Execution error"'
            return super().query(command)

    pulse_calls = 0

    def pulse(*args, **kwargs):
        nonlocal pulse_calls
        pulse_calls += 1
        return {"attempted": True}

    monkeypatch.setattr("powers_tool_core.operations.run_post_action_completion_pulse", pulse)
    session = FinalFailureSession()
    parameters = request(
        "ramp",
        start_voltage=0,
        stop_voltage=1,
        step_voltage=1,
        loop_count=2,
        completion_pulse_timing="loop",
        completion_pulse_pins=(1,),
        enable_output=failure_stage == "output_state",
        verify_after_write=failure_stage in {"setpoint", "output_state"},
    ).parameters
    core_request = OperationRequest(
        command="ramp",
        runtime=RuntimeOptions(resource="USB0::SIM::E36312A::INSTR", confirm=True),
        parameters=parameters,
    )
    stop_requested = (
        (lambda: "SYST:ERR?" in session.queries)
        if failure_stage == "cancellation"
        else None
    )

    with pytest.raises((CoreExecutionError, CommandCancelled)) as raised:
        run_operation(
            core_request,
            opener=lambda *args, **kwargs: session,
            sleep=lambda seconds: None,
            stop_requested=stop_requested,
        )

    assert pulse_calls == 0
    if isinstance(raised.value, CommandCancelled):
        trigger = raised.value.data["partial_result"]["trigger"]
    else:
        trigger = raised.value.trigger
    assert trigger["requested"] is True
    assert trigger["attempted"] is False
    assert trigger["fired"] is False


def _trigger_snapshot_responses() -> dict[str, str]:
    return {
        "DIG:PIN1:FUNC?": "TOUT",
        "DIG:PIN1:POL?": "POS",
        "DIG:PIN2:FUNC?": "TOUT",
        "DIG:PIN2:POL?": "POS",
        "DIG:PIN3:FUNC?": "DIO",
        "DIG:PIN3:POL?": "POS",
        "DIG:TOUT:BUS?": "0",
        "TRIG:SOUR? (@1)": "BUS",
        "TRIG:DEL? (@1)": "+0.00000000E+00",
        "VOLT:MODE? (@1)": "FIX",
        "CURR:MODE? (@1)": "FIX",
        "VOLT:TRIG? (@1)": "+0.00000000E+00",
        "CURR:TRIG? (@1)": "+2.00000000E-03",
        "LIST:VOLT? (@1)": "+0.00000000E+00",
        "LIST:CURR? (@1)": "+2.00000000E-03",
        "LIST:DWEL? (@1)": "+1.00000000E-02",
        "LIST:TOUT:BOST? (@1)": "0",
        "LIST:TOUT:EOST? (@1)": "0",
        "LIST:COUN? (@1)": "+1",
        "LIST:STEP? (@1)": "AUTO",
        "LIST:TERM:LAST? (@1)": "0",
        "*ESR?": "+1",
    }


def test_e3646a_operations_fake_execution() -> None:
    idn = "KEYSIGHT,E3646A,MY12345678,1.0"
    responses = {
        "*IDN?": idn,
        "SYST:ERR?": '0,"No error"',
        "INST:NSEL?": "1",
        "VOLT:RANG?": "P8V",
        "VOLT?": "1.0",
        "CURR?": "0.1",
        "OUTP?": "0",
        "MEAS:VOLT?": "1.0",
        "MEAS:CURR?": "0.1",
    }

    req_set = OperationRequest(
        command="set",
        parameters={"channel": 2, "voltage": 1.5, "current": 0.05, "confirm": True},
        runtime=RuntimeOptions(resource="ASRL1::INSTR", dry_run=False, simulate=False)
    )
    session_set = FakeSession(idn=idn, responses=responses)
    run_operation(req_set, opener=lambda *args, **kwargs: session_set)
    assert "INST:NSEL 2" in session_set.writes
    assert "VOLT 1.5" in session_set.writes
    assert "CURR 0.05" in session_set.writes
    assert not any("(@" in w for w in session_set.writes)

    req_off = OperationRequest(
        command="output-off",
        parameters={"channel": 1, "confirm": True},
        runtime=RuntimeOptions(resource="ASRL1::INSTR", dry_run=False, simulate=False)
    )
    session_off = FakeSession(idn=idn, responses=responses)
    run_operation(req_off, opener=lambda *args, **kwargs: session_off)
    assert "OUTP OFF" in session_off.writes

    req_safe_all = OperationRequest(
        command="safe-off",
        parameters={"channel": "all", "confirm": True},
        runtime=RuntimeOptions(resource="ASRL1::INSTR", dry_run=False, simulate=False)
    )
    session_safe_all = FakeSession(idn=idn, responses=responses)
    run_operation(req_safe_all, opener=lambda *args, **kwargs: session_safe_all)
    assert session_safe_all.writes.count("OUTP OFF") == 2

    req_on = OperationRequest(
        command="output-on",
        parameters={"channel": 2, "confirm": True},
        runtime=RuntimeOptions(resource="ASRL1::INSTR", dry_run=False, simulate=False)
    )
    session_on = FakeSession(idn=idn, responses=responses)
    run_operation(req_on, opener=lambda *args, **kwargs: session_on)
    assert session_on.queries[0] == "*IDN?"
    assert {"INST:NSEL?", "VOLT?", "CURR?"}.issubset(session_on.queries)
    assert "OUTP ON" in session_on.writes

    req_apply_all = OperationRequest(
        command="apply",
        parameters={"channel": "all", "voltage": 1.2, "current": 0.04, "no_output": True, "confirm": True},
        runtime=RuntimeOptions(resource="ASRL1::INSTR", dry_run=False, simulate=False)
    )
    session_apply_all = FakeSession(idn=idn, responses=responses)
    run_operation(req_apply_all, opener=lambda *args, **kwargs: session_apply_all)
    assert session_apply_all.writes.count("VOLT 1.2") == 2
    assert session_apply_all.writes.count("CURR 0.04") == 2
    assert "OUTP ON" not in session_apply_all.writes

    req_cycle = OperationRequest(
        command="cycle-output",
        parameters={"channel": 2, "duration_ms": 10, "confirm": True},
        runtime=RuntimeOptions(resource="ASRL1::INSTR", dry_run=False, simulate=False)
    )
    session_cycle = FakeSession(idn=idn, responses=responses)
    run_operation(req_cycle, opener=lambda *args, **kwargs: session_cycle)
    assert "OUTP ON" in session_cycle.writes
    assert "OUTP OFF" in session_cycle.writes

    req_smoke = OperationRequest(
        command="smoke-output",
        parameters={"channel": 1, "voltage": 1.1, "current": 0.05, "confirm": True},
        runtime=RuntimeOptions(resource="ASRL1::INSTR", dry_run=False, simulate=False)
    )
    session_smoke = FakeSession(idn=idn, responses=responses)
    run_operation(req_smoke, opener=lambda *args, **kwargs: session_smoke)
    assert "VOLT 1.1" in session_smoke.writes
    assert "CURR 0.05" in session_smoke.writes
    assert "OUTP ON" in session_smoke.writes
    assert "OUTP OFF" in session_smoke.writes

    req_ramp = OperationRequest(
        command="ramp",
        parameters={"channel": 1, "start_voltage": 0.5, "stop_voltage": 1.5, "step_voltage": 0.5, "current": 0.05, "delay_ms": 1, "confirm": True},
        runtime=RuntimeOptions(resource="ASRL1::INSTR", dry_run=False, simulate=False)
    )
    session_ramp = FakeSession(idn=idn, responses=responses)
    run_operation(req_ramp, opener=lambda *args, **kwargs: session_ramp)
    assert "CURR 0.05" in session_ramp.writes
    assert "VOLT 0.5" in session_ramp.writes
    assert "VOLT 1" in session_ramp.writes
    assert "VOLT 1.5" in session_ramp.writes


@pytest.mark.parametrize(
    ("active_range", "setpoints", "stored_current", "error"),
    [
        ("P8V", {"voltage": 8.0, "current": 3.0}, "0.1", None),
        ("P20V", {"voltage": 20.0, "current": 1.5}, "0.1", None),
        ("P8V", {"voltage": 8.01, "current": 1.0}, "0.1", "LOW range"),
        ("P20V", {"voltage": 1.0, "current": 1.51}, "0.1", "HIGH range"),
        ("P20V", {"voltage": 1.0}, "2.0", "HIGH range"),
        ("", {"voltage": 1.0, "current": 0.1}, "0.1", "unrecognized E3646A output range"),
        ("P35V", {"voltage": 1.0, "current": 0.1}, "0.1", "unrecognized E3646A output range"),
    ],
)
def test_e3646a_live_set_uses_selected_range(active_range, setpoints, stored_current, error) -> None:
    session = FakeSession(
        idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
        responses={"INST:NSEL?": "1", "VOLT:RANG?": active_range, "CURR?": stored_current},
    )
    operation = OperationRequest(
        "set", RuntimeOptions(resource="ASRL1::INSTR"), {"channel": 2, **setpoints},
    )
    if error is None:
        assert run_operation(operation, opener=lambda *args, **kwargs: session)["updated_setpoints"] == setpoints
    else:
        with pytest.raises(CoreValidationError, match=error):
            run_operation(operation, opener=lambda *args, **kwargs: session)

    setpoint_writes = [write for write in session.writes if write.startswith(("VOLT ", "CURR "))]
    if error is None:
        assert setpoint_writes == [f"CURR {setpoints['current']:g}", f"VOLT {setpoints['voltage']:g}"]
    else:
        assert not setpoint_writes


def test_e3646a_live_set_checks_safety_config_for_unchanged_value(tmp_path) -> None:
    config = tmp_path / "safety.toml"
    config.write_text("[safety]\nmax_current = 0.5\n", encoding="utf-8")
    session = FakeSession(
        idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
        responses={"INST:NSEL?": "1", "VOLT:RANG?": "P8V", "CURR?": "0.6"},
    )
    operation = OperationRequest(
        "set", RuntimeOptions(resource="ASRL1::INSTR", safety_config=str(config)), {"channel": 1, "voltage": 1.0},
    )

    with pytest.raises(CoreValidationError, match="0.6.*0.5"):
        run_operation(operation, opener=lambda *args, **kwargs: session)

    assert not any(write.startswith(("VOLT ", "CURR ")) for write in session.writes)


class E3646ADualChannelSession(OutputStateSession):
    def __init__(self, *, other_voltage: str = "1.0") -> None:
        super().__init__(
            idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
            output_enabled=False,
            responses={"VOLT:RANG?": "P8V", "CURR?": "0.1", "MEAS:VOLT?": "1", "MEAS:CURR?": "0.1"},
        )
        self.selected_channel = 1
        self.other_voltage = other_voltage

    def write(self, command: str) -> None:
        super().write(command)
        if command.startswith("INST:NSEL "):
            self.selected_channel = int(command.split()[1])

    def query(self, command: str) -> str:
        if command == "INST:NSEL?":
            return str(self.selected_channel)
        if command == "VOLT?":
            return "1.0" if self.selected_channel == 1 else self.other_voltage
        return super().query(command)


E3646A_GLOBAL_ENABLE_OPERATIONS = [
    ("output-on", {}),
    ("cycle-output", {"duration_ms": 1}),
    ("apply", {"voltage": 1.0, "current": 0.1}),
    ("smoke-output", {"voltage": 1.0, "current": 0.1, "duration_ms": 1}),
    ("ramp", {"start_voltage": 1.0, "stop_voltage": 2.0, "step_voltage": 1.0, "current": 0.1, "enable_output": True}),
]


@pytest.mark.parametrize(("command", "parameters"), E3646A_GLOBAL_ENABLE_OPERATIONS)
@pytest.mark.parametrize("other_voltage", ["8.1", "3.0"])
def test_e3646a_global_enable_validates_both_channels(tmp_path, command, parameters, other_voltage) -> None:
    config = tmp_path / "safety.toml"
    config.write_text("[safety]\nconfirm_above_voltage = 2.5\n", encoding="utf-8")
    session = E3646ADualChannelSession(other_voltage=other_voltage)
    runtime = RuntimeOptions(resource="ASRL1::INSTR", safety_config=str(config))
    if other_voltage == "8.1":
        expected_error = CoreValidationError
        message = "E3646A channel 2.*LOW range"
    else:
        expected_error = ConfirmationRequiredError
        message = "requires confirm"

    with pytest.raises(expected_error, match=message):
        run_operation(
            OperationRequest(command, runtime, {"channel": 1, **parameters}),
            opener=lambda *a, **kw: session,
        )

    assert "OUTP ON" not in session.writes


def test_e3646a_ramp_list_checks_confirmation_for_untouched_channel(tmp_path) -> None:
    config = tmp_path / "safety.toml"
    config.write_text("[safety]\nconfirm_above_voltage = 2.5\n", encoding="utf-8")
    session = E3646ADualChannelSession(other_voltage="3.0")
    runtime = RuntimeOptions(resource="ASRL1::INSTR", safety_config=str(config))
    document = {
        "kind": "powers-tool-ramp-list",
        "version": 3,
        "enable_output": True,
        "segments": [{
            "channel": 1, "current": 0.1, "start_voltage": 1.0, "stop_voltage": 2.0,
            "step_voltage": 1.0, "delay_ms": 0, "hold_ms": 0,
        }],
    }

    with pytest.raises(ConfirmationRequiredError, match="requires confirm"):
        run_core_command(
            OperationRequest("ramp-list", runtime, {"document": document}),
            opener=lambda *a, **kw: session,
        )

    assert "OUTP ON" not in session.writes


@pytest.mark.parametrize("action", ["output-on", "cycle-output", "apply"])
def test_e3646a_sequence_enable_rejects_other_channel_outside_range(action) -> None:
    session = E3646ADualChannelSession(other_voltage="8.1")
    runtime = RuntimeOptions(resource="ASRL1::INSTR", confirm=True)
    step = {"action": action, "channel": 1}
    if action == "apply":
        step.update(voltage=1.0, current=0.1)
    request = SequenceRequest(runtime=runtime, parameters={"document": {"version": 1, "steps": [step]}})

    result = run_core_command(request, opener=lambda *a, **kw: session)

    assert result["status"] == "failed"
    assert "E3646A channel 2" in result["failed_step"]["message"]
    assert "OUTP ON" not in session.writes
    assert result["cleanup"]["safe_off_attempted"] is True


@pytest.mark.parametrize("command", ["output-off", "safe-off"])
def test_e3646a_off_commands_do_not_require_the_range(command) -> None:
    session = E3646ADualChannelSession(other_voltage="8.1")
    session.responses["VOLT:RANG?"] = ""
    runtime = RuntimeOptions(resource="ASRL1::INSTR")

    data = run_operation(OperationRequest(command, runtime, {"channel": 1}), opener=lambda *a, **kw: session)

    assert "OUTP OFF" in session.writes
    if command == "safe-off":
        assert data["output_off_confirmed"] is True
    assert "VOLT:RANG?" not in session.queries


def test_e3646a_output_on_all_finishes_range_checks_before_enabling(tmp_path) -> None:
    class RangeReadSession(E3646ADualChannelSession):
        def query(self, command: str) -> str:
            if command == "VOLT:RANG?" and self.output_enabled:
                raise VisaConnectionError("range query failed after global output ON")
            return super().query(command)

    config = tmp_path / "safety.toml"
    config.write_text("[safety]\nconfirm_above_voltage = 2.5\n", encoding="utf-8")
    session = RangeReadSession(other_voltage="3.0")
    runtime = RuntimeOptions(resource="ASRL1::INSTR", safety_config=str(config), confirm=True)
    data = run_operation(
        OperationRequest("output-on", runtime, {"channel": "all"}), opener=lambda *a, **kw: session,
    )

    assert session.output_enabled
    assert [output["channel"] for output in data["outputs"]] == [1, 2]


@pytest.mark.parametrize("mode", ["dry_run", "simulate"])
def test_e3646a_no_hardware_set_validates_any_rated_range(mode) -> None:
    runtime = RuntimeOptions(planning_model_id="keysight-e3646a", **{mode: True})
    for voltage, current in ((8.0, 3.0), (20.0, 1.5)):
        run_operation(OperationRequest("set", runtime, {"channel": 1, "voltage": voltage, "current": current}))

    with pytest.raises(CoreValidationError, match="do not fit any official electrical operating range"):
        run_operation(OperationRequest("set", runtime, {"channel": 2, "voltage": 20.0, "current": 3.0}))


@pytest.mark.parametrize("command", ["ramp", "ramp-list", "sequence"])
def test_e3646a_workflows_reject_values_outside_active_range_before_writes(command) -> None:
    runtime = RuntimeOptions(resource="ASRL1::INSTR", confirm=True)
    session = FakeSession(
        idn="KEYSIGHT,E3646A,SERIAL0000,1.0",
        responses={"INST:NSEL?": "1", "VOLT:RANG?": "P8V"},
    )
    segment = {"channel": 1, "current": 0.1, "start_voltage": 7.0, "stop_voltage": 9.0, "step_voltage": 1.0}
    if command == "ramp":
        operation = OperationRequest(command, runtime, segment)
    elif command == "ramp-list":
        document = {
            "kind": "powers-tool-ramp-list",
            "version": 2,
            "segments": [{**segment, "delay_ms": 0, "hold_ms": 0}],
        }
        operation = OperationRequest(command, runtime, {"document": document})
    else:
        document = {"version": 1, "steps": [{"action": "set", "channel": 1, "voltage": 9.0, "current": 0.1}]}
        operation = SequenceRequest(runtime=runtime, parameters={"document": document})

    with pytest.raises(CoreValidationError, match="LOW range"):
        run_core_command(operation, opener=lambda *args, **kwargs: session)

    assert not any(write.startswith(("VOLT ", "CURR ", "OUTP ON")) for write in session.writes)


def test_psm2010_apply_switches_range_before_complete_pair_write() -> None:
    session = FakeSession(
        idn="GW.Inc,PSM-2010,SIM000006,FW1.00",
        responses={"VOLT:RANG?": "P8V", "OUTP?": "0"},
    )
    result = run_operation(
        OperationRequest(
            "apply",
            RuntimeOptions(
                resource="ASRL1::INSTR",
                support_policy_mode="validation",
            ),
            {
                "channel": 1,
                "voltage": 15.0,
                "current": 5.0,
                "no_output": True,
            },
        ),
        opener=lambda *args, **kwargs: session,
    )

    assert result["voltage"] == 15.0
    assert session.writes[:3] == ["VOLT:RANG HIGH", "CURR 5", "VOLT 15"]
    assert not any("(@" in command for command in session.writes)


def test_psm2010_ramp_rejects_cross_range_transition_while_output_is_on() -> None:
    session = FakeSession(
        idn="GW.Inc,PSM-2010,SIM000006,FW1.00",
        responses={"VOLT:RANG?": "P8V", "OUTP?": "1"},
    )

    with pytest.raises(CoreExecutionError, match="output is ON"):
        run_operation(
            OperationRequest(
                "ramp",
                RuntimeOptions(
                    resource="ASRL1::INSTR",
                    support_policy_mode="validation",
                ),
                {
                    "channel": 1,
                    "start_voltage": 15.0,
                    "stop_voltage": 15.0,
                    "step_voltage": 1.0,
                    "current": 5.0,
                    "delay_ms": 0,
                },
            ),
            opener=lambda *args, **kwargs: session,
        )

    assert not any(command.startswith(("VOLT ", "CURR ")) for command in session.writes)


@pytest.mark.parametrize("command", ["safe-off", "output-off", "cycle-output"])
@pytest.mark.parametrize("failures", [(1,), (2,), (1, 2)])
def test_off_continues_after_channel_rejection(command, failures):
    class RejectOff(FakeSession):
        def write(self, command):
            super().write(command)
            if command in {f"OUTP OFF,(@{ch})" for ch in failures}:
                raise ValueError("rejected")

    session = RejectOff(responses={"OUTP? (@2)": "0", "OUTP? (@3)": "0"})
    runtime = RuntimeOptions(resource="USB0::FAKE::E36312A::INSTR")
    params = {"channel": "all"}
    if command == "cycle-output":
        params["duration_ms"] = 1
    with pytest.raises(CoreExecutionError, match="rejected") as exc:
        run_operation(OperationRequest(command, runtime, params), opener=lambda *a, **kw: session)
    assert session.closed
    assert session.writes[-3:] == [f"OUTP OFF,(@{ch})" for ch in (1, 2, 3)]
    assert exc.value.data["output_off_confirmed"] is (True if command == "safe-off" else None)


def test_safe_off_timeout_retains_partial_evidence_and_stops_io():
    from powers_tool_core.core import CoreIoError

    class Timeout(FakeSession):
        def query(self, command):
            if command == "OUTP? (@2)":
                raise VisaConnectionError("timeout")
            return super().query(command)

    session = Timeout()
    runtime = RuntimeOptions(resource="USB0::FAKE::E36312A::INSTR")
    with pytest.raises(CoreIoError) as exc:
        run_operation(OperationRequest("safe-off", runtime, {"channel": "all"}), opener=lambda *a, **kw: session)
    assert exc.value.data["output_off_confirmed"] is None
    assert exc.value.data["outputs"] == [{"channel": 1, "enabled": False}]
    assert len(session.writes) == 2 and session.closed


def test_sequence_global_output_requires_confirmation_for_other_channel(tmp_path):
    config = tmp_path / "safety.toml"
    config.write_text("[safety]\nconfirm_above_voltage = 2.5\n")
    session = E3646ADualChannelSession(other_voltage="3")
    runtime = RuntimeOptions(resource="ASRL1::INSTR", safety_config=str(config))
    document = {"version": 1, "steps": [{"action": "output-on", "channel": 1}]}
    with pytest.raises(ConfirmationRequiredError):
        run_core_command(SequenceRequest(runtime=runtime, parameters={"document": document}),
                         opener=lambda *a, **kw: session)
    assert "OUTP ON" not in session.writes


def test_verified_off_preserves_other_readbacks_on_local_failure():
    session = FakeSession(responses={"OUTP? (@2)": "invalid", "OUTP? (@3)": "1"})
    runtime = RuntimeOptions(resource="USB0::FAKE::E36312A::INSTR")
    request = OperationRequest("output-off", runtime, {"channel": "all", "verify_after_write": True})
    with pytest.raises(CoreExecutionError, match="readback") as exc:
        run_operation(request, opener=lambda *a, **kw: session)
    assert exc.value.data["output_off_confirmed"] is False
    assert exc.value.data["outputs"] == [{"channel": 1, "enabled": False}, {"channel": 3, "enabled": True}]


def test_sequence_off_disconnect_retains_progress_without_more_writes():
    class Session(FakeSession):
        def write(self, command):
            super().write(command)
            if command == "OUTP OFF,(@2)":
                raise VisaConnectionError("connection lost")

    session = Session()
    steps = [
        {"action": "set", "channel": 1, "current": 0.1, "voltage": 1.0},
        {"action": "output-on", "channel": 1},
        {"action": "output-off", "channel": "all"},
    ]
    request = SequenceRequest(
        runtime=RuntimeOptions(resource="USB0::FAKE::E36312A::INSTR", confirm=True),
        parameters={"document": {"version": 1, "steps": steps}},
    )
    result = run_core_command(request, opener=lambda *args, **kwargs: session)
    assert result["status"] == "failed"
    assert result["completed_steps"] == 2
    assert result["failed_step"]["action"] == "output-off"
    assert "connection lost" in result["failed_step"]["message"]
    assert result["cleanup"]["safe_off_attempted"] is False
    assert result["cleanup"]["skipped_reason"]
    assert [cmd for cmd in session.writes if cmd.startswith("OUTP OFF")] == ["OUTP OFF,(@1)", "OUTP OFF,(@2)"]
    assert session.closed
