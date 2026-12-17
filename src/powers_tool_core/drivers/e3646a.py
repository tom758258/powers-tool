"""Keysight E3646A driver foundation."""

from __future__ import annotations

from powers_tool_core.drivers.base import Channel, DriverCapabilities
from powers_tool_core.drivers.generic_scpi import (
    ChannelStrategy,
    GenericScpiPowerSupply,
    _format_number,
)
from powers_tool_core.electrical_ratings import E3646A_ELECTRICAL_RATINGS
from powers_tool_core.safety import SafetyLimits, SafetyValidationError
from powers_tool_core.setpoint_ranges import E3646A_SETPOINT_RANGES
from powers_tool_core.transport import SessionLike


class E3646APowerSupply(GenericScpiPowerSupply):
    """E3646A SCPI driver using INST:NSEL channel preselection."""

    capabilities = DriverCapabilities(
        channels=(1, 2),
        simulated_measure_channels=(1, 2),
        real_measure_channels=(1, 2),
        electrical_ratings=E3646A_ELECTRICAL_RATINGS,
    )

    def __init__(
        self,
        session: SessionLike,
        *,
        channel_strategy: ChannelStrategy | None = None,
        safety_limits: SafetyLimits | None = None,
    ) -> None:
        super().__init__(
            session,
            channel_strategy=channel_strategy,
            safety_limits=safety_limits,
        )

    def output_range(self, *, channel: Channel) -> str:
        selected_channel = _e3646a_channel(channel)
        response = self._query("VOLT:RANG?", channel=selected_channel).upper()
        for operating_range in E3646A_SETPOINT_RANGES.channels[selected_channel].ranges:
            if response in (operating_range.name, *operating_range.aliases):
                return operating_range.name
        raise SafetyValidationError(
            f"unrecognized E3646A output range response for channel {selected_channel}: {response!r}"
        )

    def set_voltage(self, *, channel: Channel = None, voltage: float) -> None:
        selected_channel = _e3646a_channel(channel)
        self._validate_driver_setpoint(channel=selected_channel, voltage=voltage)
        previous_channel = self._selected_channel()
        try:
            self._session.write(f"INST:NSEL {selected_channel}")
            self._session.write(f"VOLT {_format_number(voltage)}")
        finally:
            if previous_channel in (1, 2):
                try:
                    self._session.write(f"INST:NSEL {previous_channel}")
                except Exception:
                    pass

    def set_current_limit(self, *, channel: Channel = None, current: float) -> None:
        selected_channel = _e3646a_channel(channel)
        self._validate_driver_setpoint(channel=selected_channel, current=current)
        previous_channel = self._selected_channel()
        try:
            self._session.write(f"INST:NSEL {selected_channel}")
            self._session.write(f"CURR {_format_number(current)}")
        finally:
            if previous_channel in (1, 2):
                try:
                    self._session.write(f"INST:NSEL {previous_channel}")
                except Exception:
                    pass

    def output_on(self, *, channel: Channel = None) -> None:
        selected_channel = _e3646a_channel(channel)
        previous_channel = self._selected_channel()
        try:
            self._session.write(f"INST:NSEL {selected_channel}")
            self._session.write("OUTP ON")
        finally:
            if previous_channel in (1, 2):
                try:
                    self._session.write(f"INST:NSEL {previous_channel}")
                except Exception:
                    pass

    def output_off(self, *, channel: Channel = None) -> None:
        selected_channel = _e3646a_channel(channel)
        previous_channel = self._selected_channel()
        try:
            self._session.write(f"INST:NSEL {selected_channel}")
            self._session.write("OUTP OFF")
        finally:
            if previous_channel in (1, 2):
                try:
                    self._session.write(f"INST:NSEL {previous_channel}")
                except Exception:
                    pass

    def _query(self, command: str, *, channel: Channel) -> str:
        selected_channel = _e3646a_channel(channel)
        previous_channel = self._selected_channel()
        try:
            self._session.write(f"INST:NSEL {selected_channel}")
            return self._session.query(command).strip()
        finally:
            if previous_channel in (1, 2):
                try:
                    self._session.write(f"INST:NSEL {previous_channel}")
                except Exception:
                    pass

    def _selected_channel(self) -> int | None:
        try:
            response = self._session.query("INST:NSEL?").strip()
            return int(float(response))
        except Exception:
            return None


def _e3646a_channel(channel: Channel) -> int:
    if channel in (1, "1"):
        return 1
    if channel in (2, "2"):
        return 2
    raise ValueError("E3646A channel must be 1 or 2")
