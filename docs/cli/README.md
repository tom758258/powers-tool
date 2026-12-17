# Powers Tool CLI

## Parameter Admission

The CLI sends argparse-parsed Python primitives to the shared Core command
contract. This preserves valid flag usage while keeping raw Worker/WebUI JSON
fail closed: Core rejects unknown or inapplicable fields, aliases supplied
together, explicit nulls unless documented nullable, and coercible strings or
numbers used in place of exact booleans, integers, or finite numeric fields.

Vendor-neutral CLI adapter for controlling supported DC power supplies.
Current Product-active models are the exact model scopes documented in
[Supported Models](../core/supported-models.md); unknown live hardware remains
fail closed.

The CLI ships inside the single `powers-tool` distribution while
preserving the `powers_tool_cli` import boundary. It exposes the
`powers-tool` console command and adapts operator commands to the shared
`powers_tool_core` runtime.

## Documentation Set

- [CLI User Guide](USER_GUIDE.md) - operator workflow, live resource
  selection, and safe first checks.
- [CLI README](README.md) - engineering setup, validation scripts, detailed
  command reference, automation, and maintainer boundaries.
- [Power CLI JSON / JSONL Contract](../contracts/power-cli-jsonl-contract.md)
  - command-line JSON envelope and JSONL rules.
- [Power Worker Contract](../contracts/power-worker-contract.md) - local
  worker REST, JSONL, and artifact contract.
- [Power Orchestrator Workflows](../contracts/power-orchestrator-workflows.md)
  - subprocess handoff and result polling guidance.
- [Commands Parameter Contract](../contracts/commands-parameter-contract.md)
  - stable command parameter boundaries.

### Built-in CLI Help

`powers-tool user-guide` opens the bundled CLI Help in the default browser;
`powers-tool user-guide --language zh-TW` opens the Traditional Chinese Help.
The bundled pages are generated from the maintained CLI `USER_GUIDE` Markdown
and [Supported Models](../core/supported-models.md) documentation. Generated
HTML is presentation output for the runtime bundle, not a separately maintained
documentation source.

## Purpose

This package provides the `powers-tool` console script, command argument
parsing, JSON envelope handling, SCPI logging, command adapters over
`powers_tool_core`, and the local Power Worker service used by
orchestrators/agents.

Hardware-affecting commands remain explicit and opt-in; the default package
test suite runs without hardware.

For normal operator workflows, start with the [CLI User Guide](USER_GUIDE.md).
This README keeps the detailed command reference, validation paths,
JSON/JSONL contracts, examples, and maintainer-facing CLI behavior in one
place.

## Package Contents

- `powers_tool_cli.cli`: top-level composition and entry point (`build_parser`,
  `main`), explicit wiring of command-owner handlers, and the retained
  Core-delegated handlers (`_run_core_trigger`, `_run_sequence`,
  `_run_restore_from_snapshot`).
- `powers_tool_cli.cli_runtime`: shared resource I/O, safety resolution, JSON
  file helpers, error/exit emission, and direct Core/resource adapters.
- `powers_tool_cli.cli_request`: JSON request envelopes and Core request
  construction (`OperationRequest`, `TriggerRequest`, and related helpers).
- `powers_tool_cli.cli_io`: stable JSON success/error envelope helpers and
  optional `--save-json` output.
- `powers_tool_cli.cli_rendering`: pure human-readable success-line formatters,
  including shared workflow execution notices, for Output, Trigger, plan,
  Sequence, discovery, read-only, inspection, write, workflow, and
  artifact-success summaries.
- `powers_tool_cli.lifecycle_client`: Worker lifecycle HTTP request construction,
  response validation, dry-run handling, lifecycle output, and error mapping.
- `powers_tool_cli.request_primitives`: shared argv parsing and JSON request
  envelope fields, including serial, completion-pulse, and write-verification
  request shapes.
- `powers_tool_cli.runtime_mapping`: runtime identity, execution, support-policy,
  and serial-option mapping for Core requests.
- `powers_tool_cli.worker`: Worker entry point and composition root (`run_worker`),
  with retained public compatibility re-exports; internal/private consumers use
  their owning worker_* modules directly.
- `powers_tool_cli.worker_protocol`: Worker schema version, command taxonomy,
  context/request validation, response envelopes, and parameter normalization.
- `powers_tool_cli.worker_config`: Worker configuration loading, validation,
  serial option parsing, and event-sink verification.
- `powers_tool_cli.worker_state`: thread-safe `WorkerState` tracker for job status,
  events, server references, and cleanup tracking.
- `powers_tool_cli.worker_http`: `WorkerHTTPServer`, `WorkerHTTPHandler` endpoint
  orchestration (`/status`, `/stop`, `/cancel`, `/command`), and server shutdown helper.
- `powers_tool_cli.worker_execution`: background `job_runner` loop, `_run_job_impl`,
  PyVISA/simulator connection opening, cleanup recording, telemetry logging,
  and Core execution/error mapping.
- `powers_tool_cli.worker_io`: thread-safe event emission (`emit_event`) and
  atomic JSON artifact publishing (`_write_json_artifact_atomic`).
- `powers_tool_cli.commands.discovery`: discovery and generic instrument I/O
  command handlers (`list-resources`, `verify`, `clear`, `error`, `measure`).
- `powers_tool_cli.commands.readonly`: read-only, protection, snapshot artifact,
  hardware-report, and logging command handlers.
- `powers_tool_cli.commands.inspection`: `doctor`, `capabilities`,
  `safety inspect`, and `worker` command handlers.
- `powers_tool_cli.cli_parser`: shared argparse construction helpers and
  subcommand registration used by the command-family modules.
- `powers_tool_cli.commands.manifest`: static `manifest` tool-identity and
  Worker-protocol introspection.
- `powers_tool_cli.commands.output_run`: output command execution, dry-run
  planning, and output result adapters.
- `powers_tool_cli.commands.trigger_run`: shared Trigger request/configuration
  validation and result-payload helpers. Active Trigger execution is owned by
  `powers_tool_core.trigger`.
- `powers_tool_cli.commands.sequence_run`: ramp-list workflow handler and
  shared sequence/Trigger compatibility helpers. Sequence planning and
  execution are owned by `powers_tool_core.sequence`.
- `powers_tool_cli.commands.lifecycle`: Worker lifecycle parser registration.
- `powers_tool_cli.commands.output`: output command parser registration, runner
  adapter, and JSON request-envelope mapping.
- `powers_tool_cli.commands.ramp_list`: independent Ramp List parser
  registration and request-envelope mapping.
- `powers_tool_cli.commands.sequence`: sequence command registration and CLI
  request conversion.
- `powers_tool_cli.commands.trigger`: Trigger parser registration, runner
  adapter, and Trigger JSON request-envelope mapping.

Parser construction binds explicit runner callables. Command-family modules
import shared argparse primitives directly from `powers_tool_cli.cli_parser`
and receive only their own execution callback; parsed argparse Namespaces do
not carry the top-level `powers_tool_cli.cli` module or another service-locator
object.

Command handlers, parser registration, and request mapping remain
owned by their command-family modules; `cli.py` is the composition root rather
than a re-export facade.

The CLI owns argument parsing, request mapping, human and machine rendering,
JSON/JSONL envelopes, exit-code mapping, and top-level composition. The three
retained root handlers above remain implemented by `cli.py`. Core owns
IDN/model resolution, capability metadata, exact live-support admission, driver
selection, and model-specific execution.

`validate-readonly` uses the narrow
`powers_tool_core.readonly.run_validate_readonly()` adapter boundary; it is not
added to `COMMAND_CONTRACTS` or shared command routing. A model that supports
an existing command contract is integrated in Core without a new concrete
driver branch in the CLI.

CLI-only fields such as `measurement_cli_name`, parsed `argparse.Namespace`
values, command aliases, and adapter error text remain adapter concerns rather
than Core schema.

## Requirements

The root [README Install guide](../../README.md#install) is the canonical setup
reference. See [Supported Models](../core/supported-models.md) for the exact
Product support matrix; this section does not add support for another model,
transport, or backend.

| Requirement | No-hardware | Live operation |
| --- | --- | --- |
| Python | Use the minimum version declared by `pyproject.toml`: `>=3.10`. | The same Python requirement applies. |
| Core/CLI runtime | Install the current `powers-tool` distribution. | Install the current `powers-tool` distribution. |
| No-hardware | Simulator, dry-run, CLI help, and ordinary tests do not require a physical instrument or vendor VISA runtime. | Not applicable. |
| Live hardware | Not applicable. | Supported instrument, loadable external VISA runtime, and an accepted connection/backend scope. |
| Product support | No-hardware availability does not imply live support. | Exact scope in [Supported Models](../core/supported-models.md). |
| Safety | Preview and simulator paths do not enable real output. | Output-affecting commands remain subject to the existing confirmation gates and safety limits. |

Live-operation notes:

- Resource-specific live commands require an explicit operator-selected VISA
  resource; discovery commands can enumerate resources without one.
- Model-aware live commands follow the exact `model + command + transport +
  backend + required feature` scope. Diagnostic exemptions remain limited to
  their documented diagnostic purpose.

Omitting `--backend` explicitly selects System VISA through
`pyvisa.ResourceManager("@ivi")`. IVI must load successfully; there is no fallback
to PyVISA-py, even with `PYVISA_LIBRARY=@py`. Python installations and Windows
bundles include PyVISA-py, selected explicitly with `--backend "@py"`. Other
explicit selectors and custom VISA libraries remain available; their backend
packages must be installed and loadable by PyVISA.

`@bt` maps to the distinct `pyvisa_bt` support-policy identity. Backend package
installation and PyVISA loadability do not themselves grant Product support;
model-aware live execution still requires an exact Product-open `model +
command + transport + backend + required feature` scope. No current
Product-open exact scope uses `pyvisa_bt`, so model-aware Product live execution
with `--backend "@bt"` fails closed.

The packaged `powers-tool.exe` includes
PyVISA-py without optional USB or serial dependencies. It does not bundle
`pyvisa_bt` or a BT runtime or service.

## Install

The root [README Install guide](../../README.md#install) is the canonical
setup reference. From the repository root, synchronize the locked development
and test environment before running the commands in this document:

```powershell
uv sync --all-extras --locked --link-mode=copy
```

Alternatively, for a basic Core/CLI runtime-only environment, use:

```powershell
uv sync --locked --link-mode=copy
```

The primary installed console entry point is `powers-tool`.

The fallback module entry point is:

```powershell
uv run python -m powers_tool_cli.cli doctor --simulate --json
```

The global `powers-tool --version` option prints `powers-tool <package-version>`
and exits without requiring a subcommand or opening VISA.

## Quick Start

Use these commands from the project root to confirm the installed console entry
point, basic CLI/Core loading, and the deterministic simulator no-hardware path:

```powershell
uv run powers-tool --version
uv run powers-tool doctor --simulate --json
```

This Quick Start does not perform live or system-VISA resource discovery, open a
VISA resource, send SCPI, modify physical instrument state, or enable output. It
does not require a physical instrument or vendor VISA runtime.

For normal operator workflows, continue with the [CLI User Guide](USER_GUIDE.md).
To use the local browser interface, see the
[WebUI User Guide](../webui/USER_GUIDE.md). Exact live model and connection
coverage is documented in [Supported Models](../core/supported-models.md).

`uv run powers-tool manifest --json` provides static tool introspection so an
orchestrator can confirm the tool itself without touching an instrument:

```powershell
uv run powers-tool manifest --json
```

On success it prints a single JSON object reporting `tool_id`, the package
version (`tool_version`), and Common Worker Protocol schema compatibility. It
does not enumerate or open a VISA resource, query `*IDN?`, start a Worker or
HTTP server, or create files or directories. See the
[Power CLI JSON / JSONL Contract](../contracts/power-cli-jsonl-contract.md) for
field semantics.

## Command Family Index

This is a quick orientation index listing representative commands only; it is
not the complete command set and not a replacement for the detailed examples
below. The complete option set, defaults, and required arguments for each
command are authoritative in `powers-tool <command> --help`; machine-readable
field semantics are in the linked contracts.

| Family | Purpose | Representative commands | Details |
| --- | --- | --- | --- |
| Setup and diagnostics | Installation, discovery, identity, error, and safety checks. | `powers-tool --version`, `doctor`, `manifest`, `list-resources`, `verify`, `identify`, `error`, `clear`, `safety inspect`, `user-guide` | [Resource Discovery And Live Resource Setup](#resource-discovery-and-live-resource-setup); [Power CLI JSON / JSONL Contract](../contracts/power-cli-jsonl-contract.md); `powers-tool --help` |
| Read-only and state | Measurements, readback, output state, capabilities, instrument status, and bounded telemetry. | `measure`, `measure-all`, `read-status`, `readback`, `output-state`, `capabilities`, `validate-readonly`, `log` | [Read-Only Command Examples](#read-only-command-examples); `read-status` is the instrument command. |
| Setpoint and output control | Setpoints, output transitions, safe-off, and guarded output actions. | `set`, `apply`, `output-on`, `output-off`, `safe-off`, `cycle-output`, `smoke-output` | [Output-Affecting Examples](#output-affecting-examples); [Safety Defaults](#safety-defaults) |
| Output workflows | Ramps, ramp lists, and software sequences. | `ramp`, `ramp-list`, `sequence` | [Ramp And Sequence Examples](#ramp-and-sequence-examples); [Safety Defaults](#safety-defaults) |
| Protection | Protection status, configuration, and clearing. | `protection-status`, `protection-set`, `clear-protection` | [Protection And Trigger Examples](#protection-and-trigger-examples); `powers-tool --help` |
| Trigger | Trigger status, setup, firing, abort, pulse, and LIST workflows. | `trigger-status`, `trigger-step`, `trigger-list`, `trigger-fire`, `trigger-abort`, `trigger-pulse` | [Protection And Trigger Examples](#protection-and-trigger-examples); exact feature scope still applies. |
| Snapshot and restore | Capture, compare, report, and restore saved instrument state. | `snapshot`, `snapshot-diff`, `hardware-report`, `restore-from-snapshot` | [Snapshot And Restore Examples](#snapshot-and-restore-examples); [Power CLI JSON / JSONL Contract](../contracts/power-cli-jsonl-contract.md) |
| Worker and automation | Local Worker lifecycle and command submission. | `worker`, `send-command`, `status`, `stop`, `wait-ready` | [Power Worker Daemon](#power-worker-daemon); [Power Worker Contract](../contracts/power-worker-contract.md). `status` is Worker lifecycle status; instrument status is `read-status`. |

Actual live availability remains determined by the exact Product scope for the
model, command, transport, backend, and required feature.

## Test

The default CLI tests are no-hardware tests:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\cli -q -p no:cacheprovider
```

Focused suites:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\cli\test_cli_output_commands.py -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest tests\cli\test_cli_trigger.py -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest tests\cli\test_worker.py -q -p no:cacheprovider
```

The former monolithic `test_cli.py` is split by command family under
`tests/cli/` (for example `test_cli_discovery.py`, `test_cli_generic_io.py`,
`test_cli_output_commands.py`). CLI parser regression tests (`tests/cli/test_cli_parser.py`)
include a Core-to-CLI command completeness drift guard ensuring all formal
Core commands in `COMMAND_CONTRACTS` are present in CLI's `COMMAND_NAMES` inventory.
Shared CLI test helpers live in `tests/cli/cli_test_helpers.py`.

Pytest uses the ignored repository-local `.tmp_pytest` directory by default,
so tests do not depend on access to the Windows system temporary directory.
Run pytest from the repository root. For an intentional per-run override, use
`--basetemp .tmp_tests/<purpose>`. Do not use `Local/` for pytest temporary
data or generated test artifacts.

### Scripted Validation

The following table lists the supported standalone validation entry points.
Run these scripts from the repository root in PowerShell.
Each validation result is limited to the models, connections, suites, and
checks actually exercised; it does not validate the entire model or broaden
Product support. See
[Contributing](../CONTRIBUTING.md) for contributor workflow details.

| Script | Hardware use | Purpose |
| --- | --- | --- |
| `scripts\preflight-cli.ps1` | No hardware | Runs model-aware CLI smoke and deep checks for supported planning and simulator paths. |
| `scripts\live-cli-check.ps1` | Plan-only or explicit live hardware | Runs a selected model-aware CLI validation suite. |
| `scripts\release-acceptance.ps1` | No hardware plus build checks | Runs the release validation workflow. |
| `scripts\batch-validation.ps1` | Selected by switches | Runs the selected E36312A output-smoke and/or EDU36311A read-only tasks; the integration-pytest task is recorded as skipped, not run. |

Parameter summary for the two scripts without a dedicated section below:

- `scripts\batch-validation.ps1`: `-E36312AUsbResource` and
  `-EDU36311AUsbResource` supply the explicit resources, and `-Backend` selects
  an optional PyVISA backend appended to the CLI commands that run.
  `-RunE36312AOutput` runs the E36312A `smoke-output` task (with `--simulate`
  and the E36312A planning model only for the exact deterministic SIM resource,
  otherwise with `--confirm`), and `-RunEDUReadOnly` runs the EDU36311A
  `validate-readonly` task (with `--simulate` only for the exact deterministic
  SIM resource). A task whose switch or resource is missing is recorded as
  skipped. `-RunIntegrationPytest` never runs pytest: with the switch, the
  `integration-pytest` task is recorded as skipped with a note to run it
  manually with the desired marker and hardware flags; without the switch, it
  is recorded as skipped for the missing switch.
- `scripts\release-acceptance.ps1`: `-OutputRoot` sets the acceptance output
  directory (default `.tmp_tests\release_acceptance`).

Real-instrument validation with `scripts\live-cli-check.ps1` assumes single-client
access to the target physical instrument. Before live execution, confirm that no
other Powers WebUI, CLI, logger, test process, or external VISA application is
using the same physical instrument resource. Independent clients on the same
instrument may interfere with SCPI request/response ordering and may change
instrument state underneath each other. Powers Tool does not enforce
single-client ownership; this is an operator prerequisite for live validation.

#### CLI preflight (`scripts\preflight-cli.ps1`)

`scripts\preflight-cli.ps1` is the no-hardware CLI validation path. It requires
the repository `.venv` CLI (`.\.venv\Scripts\powers-tool.exe`) and never opens
VISA or touches hardware. It exercises supported dry-run and simulator CLI
cases for the selected validation targets.

Run the default preflight from the repository root:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\preflight-cli.ps1
```

The default `-Target` is `all`, so every registered validation target is
checked. To validate one model only:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\preflight-cli.ps1 `
  -Target keysight-e36312a
```

Accepted `-Target` values are:

```text
keysight-e36312a
keysight-edu36311a
keysight-e3646a
gw-instek-psm-2010
```

Use `-Target all` explicitly to rerun all four targets. An unsupported target
name fails with the same supported-target list.

Select the preflight depth with `-Suite`:

- `smoke` runs a fast subset of identity, metadata, and readonly checks.
- `deep` runs the deeper dry-run and simulator cases. With `-Target all`, only
  the deep representatives `keysight-e36312a` and `keysight-e3646a` run.
- `full` (default) runs the complete no-hardware case set for each selected
  target.

Example:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\preflight-cli.ps1 `
  -Target keysight-e3646a `
  -Suite deep
```

Preflight artifacts default to `.tmp_tests\cli_preflight`. A custom `-OutputRoot`
must remain beneath `.tmp_tests`. By default each executed target retains only
`shareable/report.json` and `shareable/summary.md` under its own run/target
directory, with all case assertions embedded in the JSON report. `-Target all`
does not add an aggregate report; `-Suite deep` retains reports only for its
representative targets.

Optional `-DebugArtifacts` retains private raw
JSON/stdout/stderr and redacted per-command shareable evidence. CLI command
outputs are normally captured in memory; sequence/snapshot files are temporary.

#### Live CLI validation (`scripts\live-cli-check.ps1`)

`scripts\live-cli-check.ps1` is the maintained real-instrument validation
wrapper. It requires an explicit `-Target`, `-Connection`, and `-Resource`, and
never scans for or guesses a live resource. Running the script produces
validation evidence only; it does not by itself promote pending support or
change the [Product LIVE exact-scope matrix](../core/supported-models.md#product-live-exact-scope-matrix).

Live and PlanOnly validation also default to memory-first minimal artifacts:
only the redacted `shareable/report.json` and `shareable/summary.md`
remain under the live run directory. Necessary CSV/JSONL, snapshot, trigger,
and other temporary files are checked before removal. External CLI preflight
results are included in the live report rather than preserved as a second
minimal report tree.

Pass `-DebugArtifacts` to keep original `private/`
and detailed redacted `shareable/` diagnostics. Ordinary PASS/FAIL always
retains reviewable reports; failure to generate a valid shareable pair fails
closed with only `private/error-summary.md` inside that run. Neither
artifact mode changes live safety rules or grants Product-open support.

Before using the live wrapper, copy the exact operator-selected VISA resource
into a PowerShell session variable. Use a model- and transport-specific name so
examples stay unambiguous:

```powershell
$env:E36312A_USB_RESOURCE = "USB0::...::INSTR"
```

The environment variable is a documentation convenience only. The wrapper does
not discover or read it automatically; pass its value explicitly with
`-Resource "$env:E36312A_USB_RESOURCE"`.

Start with a plan-only run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-e36312a `
  -Connection usb `
  -Resource "$env:E36312A_USB_RESOURCE" `
  -Suite readonly `
  -PlanOnly
```

`-PlanOnly` generates and validates the suite's CLI dry-run and simulator plans
without opening the VISA resource. An explicit `-Resource` is still required so
the planned commands and artifacts represent the intended connection. External
no-hardware preflight (`preflight-cli.ps1` for the same target) still runs by
default in plan-only mode.

To generate only the live plans when preflight has already been run separately,
`-SkipExternalPreflight` may be used with `-PlanOnly`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-e36312a `
  -Connection usb `
  -Resource "$env:E36312A_USB_RESOURCE" `
  -Suite readonly `
  -PlanOnly `
  -SkipExternalPreflight
```

`-SkipExternalPreflight` is rejected for a real live run.

After reviewing the plan, run the minimal live readonly suite by removing
`-PlanOnly`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-e36312a `
  -Connection usb `
  -Resource "$env:E36312A_USB_RESOURCE" `
  -Suite readonly
```

A live run first performs external preflight and generates the suite's
no-hardware plans. It then prints possible instrument state changes and
requires an interactive Enter confirmation before any live SCPI is executed.
Redirected stdin cannot approve a live run. State-changing suites use bounded
low-power cases (typically 1 V / 0.05 A) and attempt safe-off cleanup when
`-Restore` is left at its default `$true`.

Supported parameters:

- `-Target`: canonical model ID. Current values are `keysight-e36312a`,
  `keysight-edu36311a`, `keysight-e3646a`, and `gw-instek-psm-2010`.
- `-Connection` (alias `-Transport`): `usb` or `local` for USB; `lan` or
  `network` for LAN/TCPIP; `asrl`, `rs-232`, or `serial` for ASRL/RS-232.
- `-Resource`: the exact operator-selected VISA resource. Mandatory even in
  plan-only mode.
- `-Backend`: optional PyVISA backend selector such as `@py` or `@bt`. Omit it
  to use System VISA. Backend installation and loadability do not grant Product
  support; model-aware live execution still requires an exact Product-open
  `model + command + transport + backend + required feature` scope. `@bt` is
  recognized as the `pyvisa_bt` backend identity, but no current Product-open
  or registered validation-candidate scope uses it.
- `-Suite`: `readonly` (default), `safe-state`, `output`, `protection`,
  `snapshot`, `trigger-list`, `software-sequence`, or `full`.
- `-PlanOnly`: validate and write no-hardware plans without opening VISA.
- `-SkipExternalPreflight`: skip the separate preflight only with `-PlanOnly`.
- `-Restore`: default `$true`. When `$false`, live runs may complete without
  cleanup verification; `-Restore:$false` is not allowed with `snapshot` or
  `trigger-list` live suites.
- `-DebugArtifacts`: retain the private raw artifacts and detailed redacted
  shareable diagnostics instead of only the minimal shareable report pair.

Per-target suite availability follows the current validation metadata:

- `keysight-e36312a`: `readonly`, `output`, `protection`, `snapshot`,
  `trigger-list`, `software-sequence`, `full`.
- `keysight-edu36311a`: `readonly`, `output`, `protection`, `software-sequence`,
  `full`.
- `keysight-e3646a`: `readonly`, `output`, `software-sequence`, `full`. Live
  validation currently requires `-Connection asrl`.
- `gw-instek-psm-2010`: `readonly`, `safe-state`, `output`, `protection`,
  `snapshot`, `software-sequence`, `full`. Live validation currently requires
  `-Connection asrl`.

For E3646A or PSM-2010 RS-232 validation, set an ASRL resource variable and pass
it explicitly:

```powershell
$env:E3646A_ASRL_RESOURCE = "<operator-selected-ASRL-resource>"

powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-e3646a `
  -Connection asrl `
  -Resource "$env:E3646A_ASRL_RESOURCE" `
  -Suite readonly `
  -PlanOnly
```

For LAN validation on Product-open USB/LAN scopes such as E36312A, set the LAN
resource once per session:

```powershell
$env:E36312A_LAN_RESOURCE = "TCPIP0::...::INSTR"

powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-e36312a `
  -Connection lan `
  -Resource "$env:E36312A_LAN_RESOURCE" `
  -Suite readonly `
  -PlanOnly
```

For a TCPIP/LAN connection to E36312A or EDU36311A, PyVISA-py (`@py`) is
Product-open for the commands and feature values independently accepted for the exact scope.
Select the backend explicitly. USB + `@py` remains closed:

```powershell
$env:E36312A_LAN_RESOURCE = "TCPIP0::...::INSTR"

powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-e36312a `
  -Connection lan `
  -Resource "$env:E36312A_LAN_RESOURCE" `
  -Backend "@py" `
  -Suite readonly `
  -PlanOnly
```

Live-validation output is written below `.tmp_tests\live_cli_check`:

```text
.tmp_tests\live_cli_check\<timestamp>_<target>_<connection>_<suite>\
```

By default, each run keeps only the shareable `report.json` and `summary.md`
pair under `shareable\`; private raw validation material under `private\` and
the detailed redacted shareable diagnostics are retained only with
`-DebugArtifacts` (apart from the artifact-generation failure case above,
which leaves only `private\error-summary.md`). It prints the shareable
`report.json` and `summary.md` paths when it finishes. The validation report
records the target, connection, backend scope, suite, package version, Git
HEAD, no-hardware plans, executed cases, cleanup evidence, and result status.

#### Maintainer hardware report (`hardware-report`)

`hardware-report` is a maintainer offline validation tool, not an operator
workflow: it summarizes previously saved command JSON artifacts into a report
JSON and a Markdown summary without opening VISA. All six options
`--input-dir`, `--target`, `--connection`, `--resource`, `--report-json`, and
`--summary-md` are required; `--before-json` and `--after-json` optionally add
a snapshot comparison, and `--json` prints the usual schema-2 envelope.

```powershell
uv run powers-tool hardware-report --input-dir logs\validation --target keysight-e36312a --connection usb --resource "$env:POWERS_TOOL_RESOURCE" --report-json logs\hardware-report.json --summary-md logs\hardware-report.md
```

The report records `kind: "hardware_report"`, `result` (`passed` or
`failed`), `artifact_count`, `failure_count`, the per-artifact entries and
failures, and `snapshot_diff` (null unless both snapshot options are given).
A completed report exits `0` even when `result` is `failed`, so automation
must check the `result` field rather than the exit code alone.

#### Build entry points

These are public build entry points; detailed usage is maintained in the root
[README](../../README.md):

- `scripts\build_desktop.ps1`
- `scripts\build_windows_bundle.ps1`
- `scripts\build_release.ps1`

Formal Windows releases use the unified Desktop ZIP produced by
`scripts\build_release.ps1`.

#### CI quality utilities

These scripts support CI quality checks and are not standalone validation
entries:

- `scripts/check_text_hygiene.py` checks tracked public text for UTF-8,
  BOM, replacement-character, and mojibake hygiene issues.
- `scripts/check_changed_whitespace.py` checks the GitHub Actions event range
  for whitespace errors. It depends on CI event SHA environment variables and
  is not a general local standalone command.

The complete Product-open command inventory remains the
[Product LIVE exact-scope matrix](../core/supported-models.md#product-live-exact-scope-matrix).
Only exact commands in that matrix are opened for normal LIVE use on those
connections. E3646A and PSM-2010 live use remains restricted to ASRL /
RS-232 + system VISA; their USB and LAN paths remain outside the current scope.

PSM-2010 is Product-open for the exact 23 model-aware commands listed in the
Core Product matrix.
Sequence actions and Trigger Step/List sources are also exact feature-policy
requirements. Missing or pending feature entries remain closed in normal CLI
Product mode; a Product-open command does not imply that an unregistered action
or source is open. The CLI model list remains limited to Product-active models.

### Optional Hardware Pytest

The live smoke script is the normal hardware OK gate for operator acceptance.
Run hardware pytest only when you need deeper repeatable hardware regression,
when a changed feature has matching hardware tests, or when validating SCPI,
trigger, protection-setting, or intentional protection-trip behavior beyond
the smoke script.

Hardware integration tests are excluded from normal use unless an explicit
resource is passed. If deeper hardware pytest is needed, run the read-only
hardware suite first:

```powershell
uv run python -m pytest tests\integration -q -m hardware --resource "$env:E36312A_USB_RESOURCE" --expected-model E36312A
```

Output-affecting hardware pytest additionally requires `--run-output`:

```powershell
uv run python -m pytest tests\integration -q -m hardware_output --resource "$env:E36312A_USB_RESOURCE" --expected-model E36312A --run-output
```

Add `--backend "@ivi"` when needed. Before any output-affecting run, confirm
the expected instrument, disconnect unknown DUTs, and verify the requested
voltage/current are safe.

## Planning Identities And Live Expected-Model Guards

Output-family commands, `ramp-list`, `sequence`, `protection-set`,
`clear-protection`, and trigger workflows use strict model resolution in
`--dry-run` and `--simulate` mode. In these no-hardware planning paths,
`--model` supplies a canonical physical planning ID such as
`keysight-e36312a`. Supported dry-run commands also expose
`--profile generic-scpi` for separate nonphysical planning.

The fields are
mutually exclusive. Simulator mode accepts only a physical planning model or
a known deterministic simulator resource such as
`USB0::SIM::E36312A::INSTR`.
Trigger no-hardware paths are E36312A-only and require `--model keysight-e36312a` or a
known deterministic E36312A SIM resource. The CLI does not infer a model from
arbitrary fake, live-looking, or alias-only resource strings.

Examples:

```powershell
uv run powers-tool set --dry-run --model keysight-e3646a --channel 1 --voltage 1 --current 0.05
uv run powers-tool readback --simulate --resource USB0::SIM::E36312A::INSTR --channel all
uv run powers-tool trigger-step --dry-run --model keysight-e36312a --channel 1 --source bus --fire
```

This is rejected because a fake resource is only a placeholder and must not
imply a model:

```powershell
uv run powers-tool trigger-step --dry-run --resource USB0::FAKE::E36312A::INSTR --channel 1 --source bus --fire
```

Deterministic SIM resources are accepted because they map to known simulator
IDN/model data.

In live mode, `--model` is an expected-model guard. The CLI opens the explicit
resource, queries `*IDN?`, resolves manufacturer plus model, and requires the
canonical detected `model_id` to match before command-specific SCPI. The
selected model never overrides the IDN-detected driver.

Unsupported model, command, and mode failures are intentional feature-lock
behavior. `--model` is not a feature unlock: in dry-run/simulate mode it only
selects a physical planning identity, and in live mode it only checks that the
connected canonical identity is expected. `generic-scpi` is available only
through dry-run `--profile` where the existing support matrix permits it.

Live guard example:

```powershell
uv run powers-tool set --model keysight-e36312a --resource "$env:POWER_USB_RESOURCE" --channel 1 --voltage 1 --current 0.05
```

This requires the connected `*IDN?` model to be `E36312A`.

### Planning models and profiles

Accepted physical planning IDs are defined by Core Product-active metadata and
documented in [Supported Models](../core/supported-models.md). In `--simulate`
mode, `--model` can derive the matching deterministic simulator resource. The
separate `generic-scpi` profile is dry-run-only and is not a live expected model.

If both `--model` and a SIM resource are provided, their models must match.
Unsupported models, including EDU36311A, do not expose trigger
dry-run or simulator behavior.

No-hardware plans distinguish `planning_model_id` from
`planning_profile_id`. Channel validation and `--channel all` expansion use
the resolved planning identity: E3646A expands `all` to CH1 and CH2 and
rejects CH3; PSM-2010 uses CH1; E36312A and EDU36311A expand to CH1, CH2, and CH3;
`generic-scpi` conservatively allows CH1 only.

### Model-specific workflows

Trigger/native LIST workflows and `measure-all` are E36312A-only. EDU36311A
supports read-only, output, and protection workflows, but trigger/native LIST,
`snapshot`, and `restore-from-snapshot` are disabled in live, simulate, and
dry-run, and `measure-all` is disabled in live and simulate. E3646A supports RS-232 read-only/output workflows plus
software `ramp-list` and step-limited software `sequence`; those workflows are
not native LIST support and reject unsupported protection, trigger, snapshot,
restore, native LIST, and completion-pulse sequence steps, and `measure-all`
and `validate-readonly` are likewise unavailable for E3646A.

PSM-2010 supports ASRL / RS-232 read-only, output, protection,
snapshot/restore, ramp, and software-sequence workflows on CH1 with global
output control; Powers Trigger commands, OCP-delay configuration, and
`measure-all` are not supported. See [PSM-2010 RS-232 / ASRL Scope](#psm-2010-rs-232--asrl-scope).

E36103B and E36232A are not active
supported models and are rejected as planning models and live expected-model
guards. If live `*IDN?` reports either model, model-aware commands reject the
instrument instead of falling back to `GenericScpiPowerSupply`; `verify` and
`list-resources --live-only` may still report the raw IDN as diagnostics.

Real CLI measurement keeps generic instruments on channel 1. E36312A and
EDU36311A channels 2 and 3 use IDN-selected channel-list measurement queries.
Real CLI `set` is supported for E36312A and EDU36311A channels 1, 2, and 3,
for E3646A RS-232 / ASRL channels 1 and 2, and for PSM-2010 RS-232 / ASRL
channel 1. It accepts
`--voltage`, `--current`, or both.

Omitted setpoints are left unchanged; when
both are supplied, it writes the current limit before voltage. It does not
enable output.

For all active models, `--voltage` is the output voltage setpoint and
`--current` is the output current limit/current setting. Core publishes
official programming-range metadata from the model manuals: E36312A and
EDU36311A use fixed channel ranges, while E3646A and PSM-2010 each have
distinct LOW/P8V and HIGH/P20V range-dependent voltage/current-limit ranges.

This metadata does not add a new
CLI range selector, does not silently round or truncate setpoints, and does
not implement hard decimal-place rejection.

### Exact live support

Product LIVE support is command-exact, not feature-family-wide. See the
[Product LIVE exact-scope matrix](../core/supported-models.md#product-live-exact-scope-matrix).
The `output-on`, `measure-all`, `trigger-pulse`, `trigger-fire`, `log`,
resource-backed `doctor`, and `restore-from-snapshot` scopes are Product-open
only for the exact model/transport/backend combinations in that matrix.

A Product-open command does not open every sub-feature: on the E36312A and
EDU36311A TCPIP + PyVISA-py (`@py`) scopes, `sequence` allows only the `set`,
`output-off`, `output-on`, `output-state`, and `readback` instrument actions
(other implemented instrument actions remain `feature_pending`); the host-only
`wait` and `log` actions are not subject to that feature gate. For E36312A
`trigger-step`/`trigger-list` the BUS source is Product-open while the
`immediate` source remains `feature_pending` on that backend. See
[Feature-Aware Exact Scopes](../core/supported-models.md#feature-aware-exact-scopes).

Other combinations remain fail-closed. Accepted commands
such as `set`, `output-off`, `safe-off`, `apply`, `ramp`, and model-appropriate
read/protection/trigger commands still require an exact accepted
model/transport/backend scope.

Normal CLI operation always uses the product live-support policy. Pending
transport/backend or feature scopes are not normal product support, and no
public force option is available. Unsupported model, command, connection,
backend, or feature combinations fail closed. The CLI does not bypass IDN
selection, expected-model checks, request validation, safety limits,
confirmations, or model feature locks.

`list-resources`, `verify`, `clear`, `error`, `measure`, `identify`,
`protection-status`, `protection-set`, `clear-protection`, and `snapshot` now
execute through shared core runners. The CLI still owns argparse handling,
human text output, JSON success/error envelopes, `--save-json`, and exit-code
mapping.

### Snapshot and Restore

`snapshot` produces a schema-2 `powers-tool-snapshot` document with raw
manufacturer/model/serial/firmware under `reported_identity` and canonical
`vendor_id`/`model_id` under `resolved_identity`. `restore-from-snapshot`
accepts only that versioned document; legacy, unversioned, and arbitrary
CLI-envelope documents are rejected.

`snapshot --snapshot-json PATH` writes
the raw persisted snapshot, while `--json --save-json PATH` writes the full
CLI schema-2 envelope. The paths must differ when both options are used. No
model identity is recovered from a bare reported model string.

Restore validates all restore-relevant persisted fields without coercion.
Channels are positive integers, output and OCP states are JSON booleans, and
setpoints are finite numbers. A value such as `"false"` is rejected rather
than treated as enabled or disabled. `outputs`, `readback`, and
`protection_settings` must be non-empty and contain exactly the same channels;
a protection record remains required when all of its optional protection
values are null.

Incomplete documents are rejected rather than partially
restored. CLI `--channel 1` is parsed to an integer before Core validation,
while raw Core/JSON numeric strings are rejected; exact `--channel all`
remains available only for commands that support all-channel selection.

PSM-2010 snapshots additionally carry an `output_ranges` record for CH1
(`LOW` or `HIGH`); that field is accepted only for PSM-2010 snapshots.

`snapshot --compare PATH` compares the current snapshot of a supported model
(E36312A or PSM-2010) with a
schema-2 snapshot document (directly or as saved CLI envelope data). It ignores `resource` and
`read_count`, uses default tolerances of 0.001 V/A for programmed setpoints,
0.05 V measured voltage, and 0.01 A measured current, and exits `3` when
differences are found.

### Ramp channel selection

`ramp` accepts exactly one of `--channel N` or `--channels N,N`. All selected
channels share the same current and voltage parameters and advance in
canonical channel order as one lockstep logical voltage step. The legacy
single-channel form remains unchanged. Ramp sets current limit first, then
steps voltage from `--start-voltage` to the exact `--stop-voltage`; it does not
turn output on or off unless `--enable-output` is supplied and always uses
software setpoint steps.

E3646A and EDU36311A real `ramp` do not support
completion-pulse options. `set`, `apply`, `output-on`, `output-off`, and
`ramp` accept `--settle-ms` and `--verify-after-write`; verification failures
return JSON error code `verification_failed` and exit `3`.

### Ramp List file format

`ramp-list` runs 1 to 10 ordered software-setpoint ramp segments through one
VISA session. It validates the complete versioned JSON document and all
generated setpoints before the first hardware write. By default it does not
enable or disable output; explicit `enable_output: true` enables each workflow
channel once.

It does not use native LIST or perform automatic safe-off on
ordinary execution failure.
Ramp List v5 lets each Segment select one or more channels. Those channels share
the Segment current and voltage path and advance in canonical lockstep order.

Ramp `--completion-pulse-timing segment` emits once after each complete Ramp
iteration. `--completion-pulse-timing step` emits once after every logical
voltage step,
and `--completion-pulse-timing loop` emits once after all successful
iterations. Every-step timing accepts `--delay-ms 0`.
Rear pulse pins are not output channels. Pulse workflows are E36312A-only, and
`*TRG` may affect other already armed BUS-triggered behavior.

Ramp and inline Ramp List accept `--enable-output`. Ramp writes current and
the first voltage before enabling and verifying output. Ramp List enables each
channel only on its first segment. Normal completion leaves those outputs ON;
omitting the option preserves the prior output state.

`ramp`, `ramp-list`, and `sequence` accept `--loop-count N`, where N is the
total execution count and a strict integer from 1 through 10,000. An explicit
CLI value overrides a document or implied value; otherwise the document value
is used, then 1. Ramp List v2/v3 and Sequence v1 imply 1 when no CLI value is
given.

Every Ramp List version requires the top-level fields
`kind: "powers-tool-ramp-list"`, `version`, and `segments` (1 to 10 segment
objects), and accepts an optional top-level `completion_pulse` (subject to the
completion-pulse model limits). Unknown top-level or segment fields are
rejected. Each segment requires exactly the channel selector shown below plus
`current`, `start_voltage`, `stop_voltage`, `step_voltage`, `delay_ms`, and
`hold_ms`.

| Version | Other top-level fields | Segment channel selector | Iterations |
| --- | --- | --- | --- |
| 2 | `enable_output` and `loop_count` must be absent (output is not enabled) | one `channel` | 1, unless `--loop-count` overrides it |
| 3 | `enable_output` (boolean) required; `loop_count` must be absent | one `channel` | 1, unless `--loop-count` overrides it |
| 4 | `enable_output` (boolean) and `loop_count` required | one `channel` | document `loop_count`, unless `--loop-count` overrides it |
| 5 (latest) | `enable_output` (boolean) and `loop_count` required | `channels`, a non-empty list of unique positive integers | document `loop_count`, unless `--loop-count` overrides it |

A minimal v2 document (note that v2 does not write `enable_output` at all):

```json
{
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
      "hold_ms": 0
    }
  ]
}
```

Version 1, malformed values, unknown fields, and future
versions are rejected without fallback. Inline `--segment CHANNEL ...` syntax
is unchanged, but it builds v5 with `channels: [CHANNEL]` and explicitly stores
`loop_count`, including 1.

Core limits Ramp, Ramp List, and Sequence to 1,000,000 logical execution
units. The CLI prints an execution summary before text-mode execution and
warns above 100,000 units; JSON results use the existing warnings field.
Long runs may retain only the first 100 and last 100 result details while
preserving full aggregate counters and truncation metadata.

`--file` takes `enable_output` only from the document and cannot be combined
with the CLI flag. Inline usage accepts
`--completion-pulse-timing`, `--completion-pulse-pins`, and
`--completion-pulse-polarity`; with `--file`, the document is authoritative
and CLI pulse overrides are rejected.

```powershell
$env:POWERS_TOOL_RESOURCE = "USB0::...::INSTR"
uv run powers-tool ramp-list --lint --json --file examples\ramp-list.json
uv run powers-tool ramp-list --dry-run --json --model keysight-e36312a --file examples\ramp-list.json
uv run powers-tool ramp-list --json --resource "$env:POWERS_TOOL_RESOURCE" --segment 1 0.1 0 1 0.1 100 0 --segment 2 0.05 0 2 0.2 50 500
```

## Power Worker Daemon

### Upgrading from Worker v2

Powers Tool 4.0.0 requires Worker protocol 3 (`v3-only`); v2-only clients must
upgrade before connecting. Check `manifest --json` for schema-2 Manifest fields
`worker_protocol.schema_versions: [3]`, `execution`, `features`, and command
kinds. This does not establish v3 migration of other Tools or the Orchestrator.

- Send integer-token `schema_version: 3` in Worker command/cancel requests.
  Put mode and planning/expected identity in top-level `context`, never in
  `arguments`; dry-run uses `context.mode: "dry_run"`.
- Validate schema-3 HTTP envelopes and Common Errors. Raw acceptance uses
  `status: "accepted"`, `kind: "async_job"`, and `worker_job_id`; only the CLI
  client adds diagnostic `ok`. Client `job_id` is correlation, not a path or
  retry key. Locate files through `artifact_path` or `worker_job_id`.
- Consume `job_finished` for every terminal outcome and inspect its `state`,
  `ok`, `result`, and `error`, or the matching complete `last_job` snapshot.
  Correlate `run_id` and `worker_job_id`; retain the fixed terminal timestamp.
- Read readiness from Common `worker_state: "running"`, null `fatal_error`,
  and valid runtime features/URLs. Stop accepts a Common `200`/`202`
  acknowledgement; confirm shutdown separately with summary, EOF, and exit.
  After Stop is accepted, new commands are rejected as `run_not_ready`.
- Keep ordinary CLI, Manifest, request/result artifacts, and embedded memory
  result envelopes at schema 2. Worker runtime `sample` events use schema 3.
  Cancellation supports Ramp, Ramp List, Sequence, and bounded `log`; it does
  not add Common streaming or change existing hardware safety rules.

The Powers Tool Worker is a local background service that listens on
localhost and accepts HTTP commands to control supported DC power supplies
asynchronously.

For full details on the REST API, JSONL lifecycle events, and job result
surfaces, see the [Power Worker Contract](../contracts/power-worker-contract.md).
For the orchestrator/agent handoff flow, including ready-event discovery and
artifact-mode-aware terminal result observation, see the
[Power Worker Orchestrator Guide](../contracts/power-orchestrator-workflows.md).

Start the worker in simulation mode on a dynamic port:

```powershell
uv run powers-tool worker --id power_1 --mode simulate --control-port 0
```

### Worker lifecycle client commands

The `ready` event reports the dynamically assigned control port; pass it to
the lifecycle client commands with `--port` (or a full `--url`). Each accepts
`--host` (default `127.0.0.1`), `--timeout-ms` (default 3000), and
`--format text|json` / `--json`:

```powershell
uv run powers-tool wait-ready --port $WorkerPort --wait-timeout-ms 30000 --poll-ms 200
uv run powers-tool status --port $WorkerPort --json
uv run powers-tool send-command --port $WorkerPort --command measure --arguments-json '{"resource":"USB0::SIM::E36312A::INSTR","channel":1}' --context-json '{"mode":"simulate","planning_model_id":"keysight-e36312a"}' --json
uv run powers-tool stop --port $WorkerPort --reason "manual stop" --json
```

`send-command` requires `--command` and `--context-json`; `--arguments-json`
defaults to `{}` and `--job-id` is an optional correlation ID. `status` and
`send-command` also accept `--dry-run` to validate and print the request
without HTTP. A `202` acceptance only means the job was accepted;
observe the terminal result as described in the Worker contract. `stop`
requests cooperative shutdown; confirm completion from the Worker's summary,
EOF, and exit rather than from the stop acknowledgement alone.

### Worker request context

Worker requests require top-level `context`. Mode and identity use
`context.mode`, `context.planning_model_id`, `context.expected_model_id`, and
`context.planning_profile_id`; these fields are rejected in `arguments`.
Their valid combinations follow the resolved Worker mode, and identity fields
are rejected in settings.

A deterministic SIM resource must match the explicit
physical planning model; Worker provides no identity default. The
`send-command` client requires `--context-json` with the same context object.

`POST /stop` is cooperative: the handler only sets stop state and wakes the
runner. The Worker emits structured `power_cleanup` JSONL events and does not
emit its final `summary` or stop the HTTP server until runner cleanup finishes.

### Job cancellation

`POST /cancel` is the fixed job-specific cancellation endpoint. It requires
schema 3 and the exact active `worker_job_id`; missing, stale, or mismatched
identity fails closed. It safely cancels Ramp, Ramp List, Sequence, or bounded
Worker `log` without shutting down the Worker. Workflow cancellation performs
safe-off; `log` instead finishes its active sample cycle, preserves telemetry,
and closes normally without issuing output OFF.

`/stop` keeps its existing whole-Worker shutdown
meaning. Direct CLI Ctrl+C for those three workflows requests the same
cooperative cleanup; it cannot force-interrupt blocking VISA I/O.

### Logging jobs

CLI `powers-tool log` writes caller-selected CSV/JSONL paths. Worker `log` is a
bounded, read-only asynchronous job. In `files` mode it writes fixed
`telemetry.csv` and `telemetry.jsonl` files in its own job directory and retains
completed telemetry evidence after cancellation or failure. In `memory` mode it
creates no telemetry files; each telemetry row is emitted as a schema-3 `sample`
stdout JSONL event, and the terminal result retains only a bounded summary.

It
is not background telemetry and cannot run beside another active Worker job.
The Sequence action named `log` remains a host-side message, and `--log-scpi`
remains SCPI traffic tracing rather than telemetry.

### Artifact ownership

The Worker is file-backed by default (`--artifact-mode files`): startup creates
the artifact directory and `events.jsonl`, and each accepted job writes
`request.json` and `result.json` under `jobs/<worker_job_id>`. Orchestrators can
opt into `--artifact-mode memory`, which creates no artifact directory, event
file, request/result artifacts, or telemetry files.

In memory mode the accepted
response omits `artifact_path`, terminal
`job_finished` events for all terminal states and `GET /status` `last_job`
carry the full result envelope, and `log` streams each telemetry row as a
schema-3 `sample` stdout JSONL event. Memory mode rejects an explicit
`--events-jsonl` path because stdout is the only event stream.

When started, it outputs a `ready` event on stdout containing the dynamically
assigned control endpoints.

Run the simulator-only orchestrator smoke example:

```powershell
.\examples\worker_orchestrator_smoke.ps1
```

## Examples

### Resource Discovery And Live Resource Setup

List only VISA resources that can be opened and queried with `*IDN?`:

```powershell
uv run powers-tool list-resources --live-only
```

Use this for normal live operation. Text output includes each resource's raw
IDN response so the instrument model is visible. Add `--log-scpi` to show the
verification query and response for each live check.

List VISA resource strings reported by the selected backend without opening
them:

```powershell
uv run powers-tool list-resources
```

This is passive discovery only: a resource string can appear here even when the
instrument is not currently reachable.

For live USB examples below, set the VISA resource once per PowerShell session:

```powershell
$env:POWERS_TOOL_RESOURCE = "USB0::...::INSTR"
```

### Generic USB Live Examples

Verify that one resource can be opened and queried with `*IDN?`:

```powershell
uv run powers-tool verify --resource "$env:POWERS_TOOL_RESOURCE"
uv run powers-tool verify --resource "$env:POWERS_TOOL_RESOURCE" --log-scpi
```

Clear instrument status and the error queue with `*CLS`:

```powershell
uv run powers-tool clear --resource "$env:POWERS_TOOL_RESOURCE" --log-scpi
```

Read the instrument error queue without changing output state:

```powershell
uv run powers-tool error --resource "$env:POWERS_TOOL_RESOURCE" --max-reads 20 --log-scpi
```

### E3646A RS-232 / ASRL Examples

E3646A product LIVE support is ASRL/RS-232 + system VISA only. Its exact
product-open model-aware commands are `measure`, `readback`, `read-status`,
`output-state`, `capabilities`, `log`, `set`, `apply`, `output-off`,
`safe-off`, `cycle-output`, `smoke-output`, `ramp`, `ramp-list`, and
`sequence`, `output-on`, and resource-backed `doctor`.

`identify` and `verify`
are diagnostics only. Protection, trigger, snapshot/restore, completion pulses,
native LIST, `measure-all`, and `validate-readonly` are not product-open.
`ramp-list` is software setpoint stepping, and `sequence` is a step-limited
software workflow for supported output/read-only instrument steps plus the
host-only `wait`/`log` steps; neither is native LIST.

E3646A uses `INST:NSEL` channel preselection for setpoint writes and readbacks.
`OUTP ON/OFF` is a global output enable/disable on this model, so accepted
commands such as `output-off`, `safe-off`, `cycle-output`, and
`smoke-output` can affect the instrument output state globally even when a
command accepts a channel.

E3646A `sequence` accepts only supported read-only/output instrument steps
plus the host-only `wait`/`log` steps; protection, trigger, snapshot, restore,
native LIST, and completion-pulse step types are rejected by the current
feature-lock policy.

Set the ASRL resource once per PowerShell session:

```powershell
$env:POWERS_TOOL_ASRL_RESOURCE = "ASRL1::INSTR"
```

For repeated examples, keep common ASRL settings in variables:

```powershell
$Base = @("--resource", "$env:POWERS_TOOL_ASRL_RESOURCE", "--serial-read-termination", "CRLF", "--serial-write-termination", "LF")
$Remote = @("--serial-remote", "--serial-local-on-close")
```

Plain resource discovery does not need serial options:

```powershell
uv run powers-tool list-resources
```

If Connection Expert already has the ASRL resource configured and verified,
you can let VISA use those settings:

```powershell
uv run powers-tool verify --resource "$env:POWERS_TOOL_ASRL_RESOURCE"
```

Serial settings are explicit only. If omitted, the CLI does not overwrite
VISA backend, Keysight IO Libraries Suite, or Connection Expert serial
settings. If supplied, only those supplied fields are applied to ASRL
resources. The E3646A factory example is 9600 baud, 8 data bits, none parity,
2 stop bits, and DTR/DSR handshake, but the actual instrument front-panel
settings may differ:

```powershell
uv run powers-tool verify --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --serial-baud-rate 9600 --serial-data-bits 8 --serial-parity none --serial-stop-bits 2 --serial-flow-control dtr_dsr --serial-remote --serial-local-on-close
```

`--serial-remote` sends `SYST:REM` after opening the ASRL resource.
`--serial-local-on-close` best-effort sends `SYST:LOC` during cleanup. These
commands affect the instrument remote/local state and are never sent unless
explicitly requested.

Read/status examples:

```powershell
uv run powers-tool identify --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --serial-remote --serial-local-on-close
uv run powers-tool readback --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --serial-remote --serial-local-on-close
uv run powers-tool measure --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 2 --serial-remote --serial-local-on-close
uv run powers-tool output-state --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --serial-remote --serial-local-on-close
```

Supported output examples:

```powershell
uv run powers-tool set @Base @Remote --channel 1 --voltage 1 --current 0.05 --json --log-scpi
uv run powers-tool apply @Base @Remote --channel 1 --voltage 1 --current 0.05 --no-output --json --log-scpi
uv run powers-tool output-on @Base @Remote --channel 1 --confirm --json --log-scpi
uv run powers-tool output-off @Base @Remote --channel 1 --json --log-scpi
uv run powers-tool safe-off @Base @Remote --channel 1 --json --log-scpi
uv run powers-tool ramp @Base @Remote --channel 1 --start-voltage 0 --stop-voltage 1 --step-voltage 0.25 --current 0.05 --delay-ms 100 --json --log-scpi
uv run powers-tool ramp @Base @Remote --channels 1,2 --start-voltage 0 --stop-voltage 1 --step-voltage 0.25 --current 0.05 --delay-ms 100 --json --log-scpi
```

For live execution (not `--simulate` or `--dry-run`), `apply` without
`--no-output`, `output-on`, `cycle-output`, and `smoke-output`, and
`ramp`/`ramp-list` when output enabling is selected (`--enable-output` /
`enable_output: true`), require `--confirm` only when a checked setpoint has
both voltage > 0 and current > 0 and either value exceeds its configured
safety-config threshold (`confirm_above_voltage` / `confirm_above_current`).
For `output-on`/`cycle-output` the checked setpoints are the programmed
readback values; `ramp`/`ramp-list` check each voltage in the path against
the ramp/segment current. Simulate and dry-run runs do not trigger this
confirmation, a value equal to its threshold does not exceed it, and when no
threshold is configured it is not triggered. `set`, `output-off`, and
`safe-off` do not require `--confirm`. Separately, live `protection-set`,
`clear-protection`, and `restore-from-snapshot` always require `--confirm`,
regardless of thresholds.

For serial terminations, prefer aliases in PowerShell:

```powershell
uv run powers-tool verify --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --serial-read-termination CRLF --serial-write-termination LF
```

Supported aliases are `CR`, `LF`, `CRLF`, and `NONE`/`none`. `NONE` means do
not set that termination option. Omitted or empty termination fields also mean
do not override the VISA setting. Custom raw strings are still accepted, but
PowerShell may pass values such as `\r` as a literal backslash plus `r`; use
the aliases when you need actual control characters.

### PSM-2010 RS-232 / ASRL Scope

PSM-2010 Product LIVE support is ASRL/RS-232 + system VISA only. Its exact
model-aware scope includes the 23 commands in the Core Product matrix,
including setpoint/output, protection, snapshot/restore, ramp, and software
sequence workflows. Powers Trigger commands, OCP delay
configuration/readback/trigger, and `measure-all` remain unsupported. USB, TCPIP, GPIB,
pyvisa-py, pyvisa-bt, and custom VISA scopes remain closed. Output control is
global for CH1, and the LOW/HIGH operating range is part of the snapshot
state. Do not apply the E3646A factory serial example to PSM-2010; use the
actual instrument and VISA configuration and pass serial overrides only when
the setup requires them:

```powershell
uv run powers-tool verify --resource "$env:POWERS_TOOL_ASRL_RESOURCE"
uv run powers-tool readback --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --json --log-scpi
uv run powers-tool validate-readonly --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --json --log-scpi
uv run powers-tool set --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --voltage 1 --current 0.05 --json --log-scpi
uv run powers-tool output-off --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --json --log-scpi
```

### Read-Only Command Examples

Measure voltage and current:

```powershell
uv run powers-tool measure --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --log-scpi
uv run powers-tool measure --resource "$env:POWERS_TOOL_RESOURCE" --channel 2 --log-scpi
```

Preview all-channel measurement without hardware, and read product-open live
status:

```powershell
uv run powers-tool measure-all --simulate --json --resource USB0::SIM::E36312A::INSTR
uv run powers-tool read-status --json --resource "$env:POWERS_TOOL_RESOURCE" --log-scpi
```

Run a full read-only validation pass on E36312A, EDU36311A, or PSM-2010
(not E3646A):

```powershell
uv run powers-tool validate-readonly --json --resource "$env:POWERS_TOOL_RESOURCE" --log-scpi --save-json logs\validate-readonly.json
```

Read programmed setpoints and protection state (E36312A, EDU36311A, and
PSM-2010; protection state is not Product-open for E3646A):

```powershell
uv run powers-tool readback --json --resource "$env:POWERS_TOOL_RESOURCE" --log-scpi
uv run powers-tool protection-status --json --resource "$env:POWERS_TOOL_RESOURCE" --log-scpi
```

For E36312A and EDU36311A, `protection-status` reads OVP/OCP trip flags per
channel. The existing aggregate flags remain available and are calculated as
the OR of the selected channel results.

### Telemetry Log Examples

CLI `log` collects bounded read-only telemetry. Exactly one of `--channel` /
`--channels`, plus `--interval-sec` and `--csv`, are required, and exactly one
of `--samples` / `--duration-sec` must be given; `--jsonl` and `--append` are
optional:

```powershell
uv run powers-tool log --simulate --model keysight-e36312a --channel all --interval-sec 1 --samples 5 --csv logs\telemetry.csv --jsonl logs\telemetry.jsonl
```

Each CSV row carries the columns `timestamp`, `resource`, `resource_alias`,
`model`, `serial`, `channel`, `programmed_voltage`, `programmed_current`,
`measured_voltage`, `measured_current`, `output_enabled`, and `errors`. Each
JSONL sample line is an object with `event: "sample"` and those same fields
nested inside its `sample` object (not at the top level); the JSONL file ends
with a top-level `event: "summary"` object carrying `samples_written`,
`channels`, `stopped`, and `stop_reason`. `--append` appends to existing files
instead of replacing them.

### Snapshot And Restore Examples

Capture a raw snapshot (E36312A or PSM-2010) that restore can consume,
then compare it:

```powershell
uv run powers-tool identify --json --resource "$env:POWERS_TOOL_RESOURCE" --log-scpi
uv run powers-tool snapshot --resource "$env:POWERS_TOOL_RESOURCE" --snapshot-json logs\before.json --log-scpi
uv run powers-tool snapshot --json --resource "$env:POWERS_TOOL_RESOURCE" --compare logs\e36312a-baseline.json
uv run powers-tool snapshot-diff --summary --json --before logs\before.json --after logs\after.json
```

Preview a restore plan and save the plan data without opening VISA:

```powershell
uv run powers-tool restore-from-snapshot --dry-run --json --snapshot logs\before.json --resource USB0::SIM::E36312A::INSTR --channel all --plan-json logs\restore-plan.json
```

### Protection And Trigger Examples

Preview or confirm E36312A protection actions:

```powershell
uv run powers-tool clear-protection --dry-run --json --model keysight-e36312a --all
uv run powers-tool clear-protection --json --resource "$env:POWERS_TOOL_RESOURCE" --all --confirm --log-scpi
uv run powers-tool protection-set --dry-run --json --model keysight-e36312a --channel all --ovp-voltage 5 --ocp on
uv run powers-tool protection-set --dry-run --json --model keysight-e36312a --channel 1 --ocp-delay 0.5 --ocp-delay-trigger setting-change
uv run powers-tool protection-set --json --resource "$env:POWERS_TOOL_RESOURCE" --channel all --ovp-voltage 5 --ocp on --confirm --log-scpi
```

Configure an E36312A rear digital pin as trigger output, arm one output channel
with a no-change STEP trigger sequence, and emit `*TRG`:

```powershell
uv run powers-tool trigger-pulse --dry-run --json --model keysight-e36312a --pin 1 --channel 1 --polarity positive
```

Use `--dry-run --model keysight-e36312a` or a deterministic E36312A SIM resource to
preview trigger SCPI without opening VISA. Trigger dry-run and simulator
behavior is E36312A-only; unsupported models do not expose trigger
no-hardware behavior. The final `*TRG` may also trigger any already armed
BUS-triggered instrument behavior.

`trigger-pulse` is Product-open for E36312A USB/TCPIP + system VISA and
E36312A TCPIP + pyvisa-py (`@py`) in the documented exact scopes. Live trigger behavior
for accepted commands remains IDN-driven; a live `--model` only requires the
connected IDN model to match and never overrides connected hardware.

Native E36312A trigger/LIST commands:

```powershell
uv run powers-tool trigger-status --json --resource "$env:POWERS_TOOL_RESOURCE" --channel all
uv run powers-tool trigger-step --json --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --source bus --fire --wait-complete
uv run powers-tool trigger-list --json --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --voltage-list 0,1 --current-list 0.05 --dwell-list 0.01 --completion-pulse-pins 1 --fire --wait-complete
uv run powers-tool trigger-list --json --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --voltage-list 0,1 --current-list 0.05 --dwell-list 0.01 --bost-list on,off --eost-list off,on --trigger-output-pins 1 --source immediate --wait-complete
uv run powers-tool trigger-fire --dry-run --json --model keysight-e36312a --channel 1 --wait-complete
uv run powers-tool trigger-abort --json --resource "$env:POWERS_TOOL_RESOURCE" --channel all
```

Native trigger rules:

- BUS `trigger-step` and `trigger-list` only arm by default; add `--fire` to
  send `*TRG` in the same command.
- BUS `--wait-complete` requires `--fire`.
- Immediate source starts when `INIT` is sent and rejects `--fire`. On
  TCPIP + PyVISA-py (`@py`) the `immediate` source remains `feature_pending`
  (only BUS is Product-open there), so the immediate example above requires
  a system-VISA scope.
- Arm-only LIST requires `--leave-trigger-configured`; a LIST that starts
  without `--wait-complete` also requires it, otherwise restore would abort
  it.

Trigger Step keeps its existing non-wait behavior. For
`trigger-fire`, `--channel N` is required only with `--wait-complete`; it
selects the output channel to abort if the instrument-wide completion wait
times out or is interrupted. It does not limit the scope of `*TRG` or the
completion wait. Both `trigger-fire` and `trigger-pulse` remain closed for any
other model, transport, or backend.

Canonical Trigger LIST files and flags accept per-step `bost_list` and
`eost_list` plus `trigger_output_pins` and `trigger_output_polarity`. Enabled
pulses require explicit output pins. Legacy `--completion-pulse-pins` remains
a final-step EOST pulse and cannot be mixed with canonical fields. A completed
wait restores the pre-run Trigger settings and LIST table unless
`--leave-trigger-configured` is selected.

### Output-Affecting Examples

Set low E36312A, EDU36311A, E3646A, or PSM-2010 (CH1) setpoints without
enabling output:

```powershell
uv run powers-tool set --model keysight-e36312a --resource "$env:POWER_USB_RESOURCE" --channel 1 --voltage 1 --current 0.05
uv run powers-tool set --json --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --voltage 1 --current 0.05 --log-scpi
uv run powers-tool set --json --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --voltage 1 --log-scpi
```

The first example uses `--model keysight-e36312a` as a live expected-model guard: it
requires the connected `*IDN?` model to be E36312A before any setup/write SCPI.

Real `set` first confirms the selected resource is an E36312A, EDU36311A,
E3646A, or PSM-2010 with `*IDN?`, then writes only the requested setpoint
fields. E3646A uses channels 1 and 2 with `INST:NSEL` preselection; E36312A
and EDU36311A use channels 1, 2, and 3; PSM-2010 uses channel 1.

Preview `output-on` without real hardware:

```powershell
uv run powers-tool output-on --dry-run --json --model keysight-e36312a --channel 1
uv run powers-tool output-on --simulate --json --resource USB0::SIM::E36312A::INSTR --channel all
```

`output-on` is Product-open for E36312A and EDU36311A USB/TCPIP + system
VISA, those two models over TCPIP + pyvisa-py (`@py`), and E3646A and
PSM-2010 ASRL + system VISA. Other scopes fail closed. E3646A uses one
global output switch after programming both channels, and PSM-2010 output
control is likewise global for CH1; neither is an independent per-channel
output relay.

Read back and cycle output state:

```powershell
uv run powers-tool output-state --json --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --log-scpi
uv run powers-tool cycle-output --json --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --duration-ms 500 --confirm --log-scpi
uv run powers-tool cycle-output --json --resource "$env:POWERS_TOOL_RESOURCE" --channel all --duration-ms 500 --confirm --log-scpi
```

For `cycle-output --channel all`, the CLI enables channels 1, 2, and 3 in
order, waits once for `--duration-ms`, then disables channels 1, 2, and 3 in
order.

Run a guarded single-channel smoke check (setpoints are applied, output is
enabled for `--duration-ms`, then disabled again). Preview it first; a live
run requires `--confirm` only when voltage and current are both > 0 and either
exceeds its configured confirmation threshold (simulate/dry-run do not
trigger it):

```powershell
uv run powers-tool smoke-output --dry-run --json --model keysight-e36312a --channel 1 --voltage 1 --current 0.05 --duration-ms 500
uv run powers-tool smoke-output --simulate --json --resource USB0::SIM::E36312A::INSTR --channel 1 --voltage 1 --current 0.05 --duration-ms 500
```

Apply low setpoints and enable output:

```powershell
uv run powers-tool apply --json --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --voltage 1 --current 0.05 --confirm --log-scpi
uv run powers-tool apply --json --resource "$env:POWERS_TOOL_RESOURCE" --channel all --voltage 1 --current 0.05 --confirm --log-scpi
uv run powers-tool apply --json --resource "$env:POWERS_TOOL_RESOURCE" --channel all --voltage 1 --current 0.05 --no-output --log-scpi
```

The first two examples leave the output enabled. When you are done, turn it
off explicitly with `output-off` (or `safe-off` for all channels); do not
assume the output turns off when the command exits.

Add an explicit safety config to apply local global limits to output plans:

```toml
[safety]
max_voltage = 5.0
max_current = 0.5
confirm_above_voltage = 3.3
confirm_above_current = 0.25
allowed_channels = [1, 2, 3]

[[resources]]
alias = "sim-e36312a"
resource = "USB0::SIM::E36312A::INSTR"
max_voltage = 3.3
max_current = 0.1
allowed_channels = [1]
```

The `confirm_above_*` fields set the `--confirm` thresholds described under
[E3646A RS-232 / ASRL Examples](#e3646a-rs-232--asrl-examples); omit them and
threshold confirmation is not triggered, and even with them it triggers only
for live execution with voltage and current both > 0 and either value above
its threshold. Resource-specific fields override
global `[safety]` fields one by one. A raw
`--resource` that matches a `[[resources]].resource` entry also receives that
entry's resource-specific limits; otherwise the global `[safety]` limits apply.

### Ramp And Sequence Examples

Ramp voltage setpoints without changing output state:

```powershell
uv run powers-tool ramp --json --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --start-voltage 0 --stop-voltage 1 --step-voltage 0.25 --current 0.05 --delay-ms 100 --verify-after-write --settle-ms 200 --log-scpi
uv run powers-tool ramp --json --resource "$env:POWERS_TOOL_RESOURCE" --channels 1,2 --start-voltage 0 --stop-voltage 1 --step-voltage 0.25 --current 0.05 --delay-ms 100 --verify-after-write --log-scpi
uv run powers-tool ramp --json --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --start-voltage 0 --stop-voltage 1 --step-voltage 0.5 --current 0.05 --loop-count 2 --completion-pulse-timing loop --completion-pulse-pins 1 --log-scpi
```

Validate a sequence file or preview deterministic write SCPI without opening
VISA:

```powershell
uv run powers-tool sequence --lint --json --resource "USB0::SIM::E36312A::INSTR" --file examples\sequence-readonly.yaml
uv run powers-tool sequence --dry-run --json --resource "USB0::SIM::E36312A::INSTR" --file examples\sequence-readonly.yaml
uv run powers-tool sequence --dry-run --json --model keysight-e3646a --file examples\sequence-readonly.yaml
uv run powers-tool sequence --dry-run --json --model keysight-e36312a --file examples\sequence-readonly.yaml --loop-count 2
```

Sequence YAML files are formally supported through the core package's PyYAML
runtime dependency. A small built-in parser remains as a fallback for minimal
environments.

Sequence documents also accept `{"action":"trigger-pulse","channel":1,
"pins":[1],"polarity":"positive","leave_trigger_configured":false}`. The
default restores trigger and rear-pin configuration after the pulse.
`leave_trigger_configured` controls only that restore; it does not keep the
pulse trigger armed, and enabling it may affect later steps or other BUS triggers.

Ramp List examples:

```powershell
uv run powers-tool ramp-list --lint --json --file examples\ramp-list.json
uv run powers-tool ramp-list --dry-run --json --model keysight-e36312a --file examples\ramp-list.json
uv run powers-tool ramp-list --dry-run --json --model keysight-e3646a --file examples\ramp-list.json --loop-count 2
uv run powers-tool ramp-list --json --resource "$env:POWERS_TOOL_RESOURCE" --segment 1 0.1 0 1 0.1 100 0 --segment 2 0.05 0 2 0.2 50 500
```

### Simulator Examples

Clear instrument status and the error queue on a simulated resource:

```powershell
uv run powers-tool clear --dry-run --json --resource "USB0::SIM::E36312A::INSTR"
```

Measure voltage and current on a simulated resource:

```powershell
uv run powers-tool measure --simulate --json --resource "USB0::SIM::E36312A::INSTR" --channel 2
```

Capture a snapshot on a simulated resource with redacted resource details.
A redacted snapshot is for sharing/inspection only and is intentionally not
restorable: `restore-from-snapshot`, `snapshot-diff`, and
`snapshot --compare` reject it, so keep it under a different filename and use
an unredacted raw snapshot for restore/compare:

```powershell
uv run powers-tool snapshot --simulate --redact-resource --resource "USB0::SIM::E36312A::INSTR" --snapshot-json logs\before-redacted.json
```

Preview output-affecting commands with no hardware writes:

```powershell
uv run powers-tool set --dry-run --json --resource "USB0::SIM::E36312A::INSTR" --channel 1 --voltage 1 --current 0.05
uv run powers-tool output-on --dry-run --json --model keysight-e3646a --channel all
```

Run offline diagnostics, capabilities, and safety inspect checks. `doctor`
without `--simulate` reports environment/backend diagnostics, and with
`--resource` (optionally `--model` as an expected-model guard) also identifies
that resource; `safety inspect` requires `--safety-config`, accepts at most
one of `--resource` / `--resource-alias` (both may be omitted, in which case
the global safety limits apply), plus optional `--channel`, `--model`, and
`--explain`:

```powershell
uv run powers-tool doctor --simulate --json
uv run powers-tool doctor --json --resource "$env:POWERS_TOOL_RESOURCE" --log-scpi
uv run powers-tool capabilities --simulate --json --resource "USB0::SIM::EDU36311A::INSTR" --command protection-set
uv run powers-tool safety inspect --json --explain --safety-config examples\safety-config.toml --resource-alias sim-e36312a --channel 1
```

`capabilities --model <canonical-model-id> --json` inspects Product model
metadata without opening VISA. Its top-level `data.protection_features` has
`ovp_voltage`, `ocp`, `ocp_delay`, and `ocp_delay_triggers` fields. The resource
path reports the same model-aware feature semantics after identity resolution.

The early standalone examples provide the same passive discovery and identity
query behavior:

```powershell
.\.venv\Scripts\python.exe examples\01_list_resources.py
.\.venv\Scripts\python.exe examples\02_identify.py --resource "$env:POWERS_TOOL_RESOURCE"
```

Add `--json` to supported CLI commands for the stable machine-readable
schema-2 envelope. Diagnostic logs such as `--log-scpi` remain on stderr so
JSON stdout stays parseable. General command envelopes include
`metadata.duration_ms`; `manifest --json` and the Worker lifecycle client
commands use their own formats. The lifecycle client reports `elapsed_ms`
only when an HTTP request was actually sent and its outcome is reported with
diagnostics (`send-command`, `status`, and `stop`, and `wait-ready` only when
it returns immediately on an `invalid_response`); dry-run and argument-error
outputs, a successful `wait-ready`, and a `wait-ready` timeout carry no
`elapsed_ms`. See the
[Power CLI JSON / JSONL Contract](../contracts/power-cli-jsonl-contract.md).

## Exit Codes

| Code | Meaning | Typical cases |
| --- | --- | --- |
| 0 | Completed / reported in the result data | Completed command. Some results are reported in the data instead of the exit code: `snapshot-diff` exits 0 when differences are found (check `changed`), a completed `hardware-report` exits 0 even when its `result` is `failed`, `doctor` without `--resource` exits 0 even when the backend is unavailable (check `data.real_resource_manager.available`), a `sequence` whose step failed returns a success envelope with `data.status: "failed"` and a nested `step_failed`, and a cooperatively interrupted `log` completes with `stopped: true`. |
| 1 | Instrument-command connection, backend, or execution failure | Instrument/general command failures such as `measurement_failed`, instrument-command `connection_failed` (the resource could not be opened), `json_save_failed` (`--save-json` save failure), `log_failed` (including `log` CSV/JSONL output write failure), `doctor_resource_failed` (a `--resource` check failed), `user-guide` browser-open failure, and trigger wait timeout (`wait_timeout`). Not every `*_failed` code exits 1; see the note below. |
| 2 | Argument, validation, confirmation, unsupported-combination, or input/output file read/write validation error | Unknown option, missing required option, `confirmation_required`, unsupported model/command/scope, `snapshot_compare_failed` and `snapshot_write_failed`, Worker configuration validation failure, lifecycle HTTP 400 responses (a valid error envelope or an `invalid_response` at HTTP 400), and other input/output file read/write validation errors (for example restore plan write, `hardware-report` input/output files, `ramp-list`/`sequence`/`safety-config` file reads). `--save-json` save and `log` output write failures exit 1 instead. |
| 3 | Cancellation/cleanup, comparison/verification, invalid result/response, or Worker lifecycle/runtime failure | `snapshot --compare` differences, `verification_failed`, ramp/sequence/ramp-list cancellation (`cancelled`/`stopped`) or cleanup failure (`cleanup_failed`), a failed ramp-list segment result (`ramp_list_failed`, no `data`) or stopped segment result (`stopped`), invalid Core result, Worker artifact/bind/runtime failure or non-ok summary, Worker lifecycle `connection_failed`, lifecycle `invalid_response` at a non-400 HTTP status (for example HTTP 200 with invalid content), other non-400 lifecycle HTTP errors (for example 409/429/500), and `wait-ready` timeout. |
| 130 | Interrupted | A trigger wait was interrupted, or Ctrl+C (`KeyboardInterrupt`) reached a command without cooperative interrupt handling and terminated the process. |

The `*_failed` suffix alone does not determine the exit code, and the same code
name can appear with different exits: `ramp_list_failed` exits 1 for a
connection/execution failure but 3 for a failed segment result;
instrument-command `connection_failed` exits 1 but Worker lifecycle
`connection_failed` exits 3; instrument `status_failed` (`read-status`) exits
1 but a Worker HTTP 500 `status_failed` reported by the lifecycle `status`
client exits 3; and `snapshot_compare_failed`/`snapshot_write_failed` exit 2
while `verification_failed`/`cleanup_failed` exit 3. Worker job error codes
(for example `execution_failed`, `io_failed`) are reported in the job
result/status and do not by themselves set a lifecycle client exit code.
Cooperative Ctrl+C handling also differs by command: `ramp`, `ramp-list`, and
`sequence` cancellation exits 3, `log` completes with exit 0 and
`stopped: true`, and the Worker exits 0 or 3 according to its summary.

In particular, `stop` (like `status` and `send-command`) against a port where
no Worker is listening exits `3` with `connection_failed`; it does not report
an already-stopped Worker as success. Judge whether a Worker has stopped from
`status` becoming unreachable together with its summary/EOF, not from a
`stop` exit code alone.

## Safety Defaults

- Output-affecting behavior must be explicit.
- Real product execution is limited to the exact commands and connections in
  the [Product LIVE exact-scope matrix](../core/supported-models.md#product-live-exact-scope-matrix).
  Feature-family, dry-run, simulator, or parser support does not widen it.
- Commands such as `output-on`, `measure-all`, `trigger-pulse`,
  `trigger-fire`, `log`, resource-backed `doctor`, and
  `restore-from-snapshot` are Product-open only in their documented exact
  scopes (see [Exact live support](#exact-live-support)).
- Real `clear`, `error`, and `measure` are safe I/O commands: `clear` sends
  `*CLS` and clears status/error state, while `error` and `measure` only query.
- `--safety-config` is explicit only and applies local plan validation limits;
  it does not enable real hardware output.
- E36312A and EDU36311A setpoints are also bounded by verified official
  independent-channel DC output ratings. Safety config may only lower them.
- Real VISA resources must not be hard-coded in committed files.
- Hardware tests must require a user-provided resource.
- Examples that enable output must set current limit before voltage and turn
  output off in cleanup.
