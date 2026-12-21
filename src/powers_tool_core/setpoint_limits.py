"""Combine official electrical ratings with explicit safety configuration."""

from __future__ import annotations

from dataclasses import dataclass

from powers_tool_core.electrical_ratings import ChannelElectricalRating, ElectricalOperatingRange, ModelElectricalRatings
from powers_tool_core.core import CoreValidationError, OperationRequest, SequenceRequest, TriggerRequest
from powers_tool_core.safety import SafetyConfigError, SafetyLimits, SafetyValidationError, resolve_safety_config, validate_channel


def request_safety_limits(
    request: OperationRequest | SequenceRequest | TriggerRequest, *, channel: int | None, model: str | None
) -> SafetyLimits | None:
    if request.runtime.safety_config is None:
        return None
    try:
        return resolve_safety_config(
            request.runtime.safety_config,
            resource=None if request.runtime.resource_alias is not None else request.runtime.resource,
            resource_alias=request.runtime.resource_alias,
            model=model,
            channel=channel,
        ).limits
    except SafetyConfigError as exc:
        raise CoreValidationError(str(exc)) from exc


@dataclass(frozen=True)
class EffectiveSetpointLimits:
    model: str | None
    channel: int
    official_rating: ChannelElectricalRating | None
    safety_limits: SafetyLimits | None
    max_voltage: float | None
    max_current: float | None
    voltage_source: str | None
    current_source: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "max_voltage": self.max_voltage,
            "max_current": self.max_current,
            "voltage_source": self.voltage_source,
            "current_source": self.current_source,
        }


def effective_setpoint_limits(
    *,
    model: str | None,
    channel: int,
    electrical_ratings: ModelElectricalRatings | None,
    safety_limits: SafetyLimits | None,
    operating_range: str | None = None,
) -> EffectiveSetpointLimits:
    validate_channel(channel, safety_limits)
    rating = electrical_ratings.channel(channel) if electrical_ratings is not None else None
    rated_limits: ChannelElectricalRating | ElectricalOperatingRange | None = rating
    official_source = "official DC output rating"
    if operating_range is not None:
        ranges = rating.operating_ranges if rating is not None else ()
        rated_limits = next((item for item in ranges if item.name == operating_range), None)
        if rated_limits is None:
            raise SafetyValidationError(
                f"unknown electrical operating range {operating_range!r} for {model} channel {channel}"
            )
        official_source = f"official DC output rating ({operating_range} range)"
    max_voltage, voltage_source = _effective_max(
        rated_limits.max_voltage if rated_limits else None,
        safety_limits.max_voltage if safety_limits else None,
        official_source,
    )
    max_current, current_source = _effective_max(
        rated_limits.max_current if rated_limits else None,
        safety_limits.max_current if safety_limits else None,
        official_source,
    )
    return EffectiveSetpointLimits(
        model=model,
        channel=channel,
        official_rating=rating,
        safety_limits=safety_limits,
        max_voltage=max_voltage,
        max_current=max_current,
        voltage_source=voltage_source,
        current_source=current_source,
    )


def validate_effective_setpoint(
    *,
    model: str | None,
    channel: int,
    electrical_ratings: ModelElectricalRatings | None,
    safety_limits: SafetyLimits | None = None,
    voltage: float | None = None,
    current: float | None = None,
    operating_range: str | None = None,
) -> EffectiveSetpointLimits:
    limits = effective_setpoint_limits(
        model=model,
        channel=channel,
        electrical_ratings=electrical_ratings,
        safety_limits=safety_limits,
        operating_range=operating_range,
    )
    if voltage is not None and limits.max_voltage is not None and voltage > limits.max_voltage:
        raise SafetyValidationError(_message("voltage", voltage, limits.max_voltage, model, channel, limits.voltage_source))
    if current is not None and limits.max_current is not None and current > limits.max_current:
        raise SafetyValidationError(_message("current", current, limits.max_current, model, channel, limits.current_source))
    if (
        operating_range is None
        and voltage is not None
        and current is not None
        and limits.official_rating is not None
        and limits.official_rating.operating_ranges
        and not any(
            voltage <= operating_range.max_voltage
            and current <= operating_range.max_current
            for operating_range in limits.official_rating.operating_ranges
        )
    ):
        model_name = model or "unknown model"
        raise SafetyValidationError(
            f"requested voltage {voltage:g} V and current {current:g} A do not fit "
            f"any official electrical operating range for {model_name} channel {channel}"
        )
    return limits


def _effective_max(official: float | None, safety: float | None, official_source: str) -> tuple[float | None, str | None]:
    if official is None:
        return safety, "safety config" if safety is not None else None
    if safety is None or official <= safety:
        return official, official_source
    return safety, "safety config"


def _message(kind: str, value: float, maximum: float, model: str | None, channel: int, source: str | None) -> str:
    model_name = model or "unknown model"
    return (
        f"{kind} {value:g} exceeds effective maximum {maximum:g} "
        f"{'V' if kind == 'voltage' else 'A'} for {model_name} channel {channel}, limited by {source}"
    )
