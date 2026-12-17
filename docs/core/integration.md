# Core Integration

`powers_tool_core` owns the vendor-neutral hardware-facing runtime for
supported DC power supplies. Current Product support is defined by
[Supported Models](supported-models.md). Adapter packages should build
parser-neutral request objects
and call the shared command runners instead of constructing SCPI directly.

`powers_tool_core` ships as part of the single `powers-tool`
distribution. Its installed version follows `[project].version` from the root
`pyproject.toml`, while the import boundary remains `powers_tool_core`.

The package exposes `__version__` through `powers_tool_core.__all__`.

## Boundary

Core may depend on PyVISA, simulator helpers, model drivers, safety validation,
sequence loading, and command runner modules. It must not import from
`powers_tool_cli` or `powers_tool_webui`.

One current exception to the adapter boundary below remains: the CLI entry
point `cli.py` and the shared `cli_runtime.py` module still import concrete
driver types (an E36312A/EDU36311A type tuple and `GenericScpiPowerSupply`
annotations). Other adapter modules do not import concrete driver types
(capabilities metadata is read through the Core registry, `MODEL_DRIVERS`,
where needed); converging this exception is separate work.

## Adapter Integration Boundary

Core owns adapter-neutral domain logic, command admission, model identity,
Product policy, driver and SCPI execution, and workflow runtime. The bundled
CLI (including the Worker) and WebUI are parallel adapters: they map their
transport inputs to parser-neutral Core request objects, then own their own
serialization and presentation.

Bounded telemetry follows the same boundary. Core owns the top-level `log`
contract, session/identity/support/channel validation, instrument reads,
complete-cycle cadence, and cooperative cancellation. It reports the existing
flat telemetry rows through a callback. CLI and Worker own CSV/JSONL
serialization and artifact paths; paths and append behavior never enter Core.
This top-level command is unrelated to the host-only Sequence `log` action.

For generic command routing,
`powers_tool_core.command_runner.validate_request_admission()` and
`powers_tool_core.command_runner.run_core_command()` are the adapter-facing
Core integration entry points used by those bundled adapters. Request and
runtime types (`RuntimeOptions`, `OperationRequest`) live in
`powers_tool_core.core`. Admission performs canonicalization without
hardware, VISA, or SCPI I/O and without device-state mutation. File-backed
requests may perform local filesystem I/O during one-time materialization.
`run_core_command()` admits before dispatching the request.

These statements describe the bundled-adapter integration boundary; they do not
expand package exports or make other non-underscore functions broad stable
third-party APIs. Underscore-prefixed helpers, including `_run_*_admitted`, are
Core-internal handoffs for already admitted requests and are not stable adapter
APIs.

## Support-Policy Contract

This section documents the status, reason, and feature-state values currently
implemented by Core support-policy projections and enforcement. The values
remain layer-specific; they are not a new unified state taxonomy.

### Policy modes

`RuntimeOptions.support_policy_mode` defaults to Product mode. Product mode is
the normal user-facing path and requires an exact Product-open scope for
model-aware live commands; documented diagnostic exemptions keep their limited
diagnostic boundary. Contributor Validation mode is an internal validation
role: it keeps existing Product-open scopes available and may additionally
admit either explicitly registered pending policy entries or separately
registered internal validation-candidate allowlist entries. Internal
validation-candidate entries require explicit command and exact connection
allowlists. They are not published through the current Product support
projections and do not modify Product metadata. Validation mode preserves the
same physical identity, expected-model, request, safety, confirmation, and
cleanup boundaries. Registered policy scopes remain subject to exact command,
transport, backend, and required-feature enforcement.

### Exact support key and normalization

The exact support key is:

```text
canonical detected model_id + effective command + transport + backend + required feature
```

Core resolves the canonical physical `model_id` from reported manufacturer and
model before applying the expected-model guard. Transport and backend are
normalized independently; current machine values include `usb`, `tcpip`,
`asrl`, `gpib`, `system_visa`, `pyvisa_py`, `pyvisa_bt`, and `custom_visa`.
Backend selectors normalize as follows: unset or blank to `system_visa`, `@py`
to `pyvisa_py`, `@bt` to `pyvisa_bt`, and any other selector to `custom_visa`.
Backend identity does not itself grant Product support. No current Product-open
exact scope uses `pyvisa_bt`, so model-aware Product execution with `@bt` fails
closed.

### Status and feature-state values

The currently implemented values have these existing field-level meanings:

| Value | Meaning |
| --- | --- |
| `profile_validated` | Command/profile classification. Does not by itself authorize an exact live transport/backend scope. |
| `not_supported_by_model` | Command or feature the current model/profile does not support; rejected in both policy modes. |
| `live_validated_full_suite` | Exact Product-open scope; allowed in both Product and Validation mode. |
| `transport_pending` | Explicitly registered exact parent scope that is not Product-open; eligible only for Validation mode. |
| `feature_pending` | Explicitly registered exact feature entry that is not Product-open; eligible only for Validation mode. |

Missing or unknown command, scope, or feature metadata is not pending. The
runtime gate fails closed for missing metadata, including missing exact feature
metadata; it does not infer support from a profile, a catalog identity, another
transport, another backend, or a sibling feature.

### Feature-aware scopes

Feature-aware commands use exact normalized `sequence_action` and
`trigger_source` entries. A validated transport/backend parent may contain
both validated and pending feature entries: Product mode opens only the
validated features, while Validation mode may use an explicitly registered
pending feature. A `transport_pending` parent may contain only pending or
explicitly unsupported feature entries; it must not contain a Product-validated
feature.

### Metadata projections and enforcement

`powers_tool_core.support_policy.live_support_policy_metadata()` and
`powers_tool_core.support_policy.exact_live_support_metadata()` are safe
schema-v2 display projections. They expose the current Product-facing
classification, including fields such as `validation_status`, `product_open`,
`pending`, `disabled_reason`, and `support_reason` where applicable.
For a model-aware exact scope, a non-Product-open result is reported as
`product_open=false`; a Product-open exact result is reported as
`product_open=true`.

Policy-exempt diagnostics (`list-resources`, `verify`, `identify`, `error`, and
`clear`) do not require an exact model feature scope and do not open another
scope; offline-only commands are not live authorization. `doctor` and
`capabilities` also run offline (for example `capabilities --model <model-id>`
or `doctor` without `--resource`); offline use does not open an instrument
resource and is not governed by exact scope. Unless `--simulate` is given,
`doctor` still probes whether the selected local VISA backend can enumerate
resources and discards the enumerated real resources; for that probe, its
JSON diagnostics record only the outcome (backend availability, plus any
probe error), and neither text nor JSON output presents a real-resource list.
Live use with a resource is subject to the exact connections in
[Supported Models](supported-models.md). These projections do
not replace the enforcing runtime gate:
`powers_tool_core.support_policy.ensure_live_scope_supported()` and
the live-support enforcement path apply the exact policy before
command-specific SCPI I/O.

### Validation candidates

Validation mode does not modify Product support metadata. Passing a validation
run does not automatically promote a Product scope. The
`powers_tool_core.support_policy.internal_validation_candidate_inventory()`
contract returns only explicitly
registered pending validation candidates and does not derive candidates from
catalog recognition, missing metadata, or Product support. It is an exact
allowlist for internal validation admission; its current contents and count
are not documented here. Contributor execution, artifacts, review, and
promotion workflow remain in [Contributing](../CONTRIBUTING.md).

The current public Product support matrix is documented in
[Supported Models](supported-models.md). Core support-policy metadata and the
enforcing runtime gate remain authoritative for actual admission decisions.

Core documentation is package-local:

- [README.md](README.md) and [README.zh-TW.md](README.zh-TW.md)
- [supported-models.md](supported-models.md) and
  [supported-models.zh-TW.md](supported-models.zh-TW.md)
- [integration.md](integration.md) (this guide)

The cross-adapter JSONL and worker contracts remain under `../contracts/`.
