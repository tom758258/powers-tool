# Powers Tool CLI User Guide

This guide is for operators who receive the built CLI executable or an
already-installed `powers-tool` command to control supported DC power
supplies. The framework is vendor-neutral, while the currently supported
hardware is the exact Product scope in [Supported Models](../core/supported-models.md).
It focuses on normal product operation, important limits, and safe behavior.
Model support authority is [Supported Models](../core/supported-models.md);
this guide covers the common workflow and the model differences an operator
needs, without reproducing the full support matrix. For command-specific
options and usage, run `powers-tool <command> --help`.

## Choose Your Interface

The Windows release has three operator entry points. Choose the interface for your workflow; do not use separate clients to control the same physical supply at once.

| Program | Use |
| --- | --- |
| `powers-tool.exe` | CLI commands, scripts, and automation. |
| `powers-tool-webui-launcher.exe` | Browser WebUI on the local computer. |
| `Powers Tool.exe` | Desktop window showing the same WebUI. |

This guide covers the CLI. For graphical operation, open the browser or Desktop WebUI and use its bundled Help. `powers-tool-webui-host.exe` is an internal Desktop helper, not an additional operator entry point.

## Start The CLI

Open PowerShell in the folder that contains the CLI executable and check it:

```powershell
.\powers-tool.exe --version
```

For a formal Windows release, extract the versioned Desktop ZIP and use the CLI
executable from its application root:

```text
powers-tool-<version>-windows-x64.zip
\powers-tool-<version>\powers-tool.exe
```

Use that extracted path in the commands below.

For an already-installed command, replace `.\powers-tool.exe` with
`powers-tool`:

```powershell
powers-tool --version
```

### VISA backend

- Normal Product use leaves `--backend` unset and explicitly uses System VISA
  through IVI (`@ivi`). A missing IVI runtime fails without fallback,
  regardless of `PYVISA_LIBRARY`.
- Use `--backend @py` to explicitly select the included PyVISA-py backend.
  Loading it does not itself grant Product support.
- Only E36312A and EDU36311A over TCPIP + PyVISA-py (`@py`) have Product-open
  scopes, and only for individually accepted sub-features: `sequence` allows
  only the `set`, `output-off`, `output-on`, `output-state`, and `readback`
  instrument actions there (the host-only `wait` and `log` actions are not
  subject to that feature gate), and E36312A `trigger-step`/`trigger-list`
  allow the BUS
  source while `immediate` remains closed on that backend.
- USB + `@py` remains closed. Specifying another backend does not unlock
  Product support; unsupported model, command, transport, backend, or feature
  combinations still fail closed.

For command-specific options, run `powers-tool <command> --help`.

## Built-in Help

The CLI includes the complete bundled operator Help. For an installed command:

```powershell
powers-tool user-guide
powers-tool user-guide --language zh-TW
```

For the built Windows executable, use:

```powershell
.\powers-tool.exe user-guide
.\powers-tool.exe user-guide --language zh-TW
```

These commands open the bundled CLI User Guide in the default browser. The Help
is local/offline content bundled with the installed or released product, so it
matches that product version. For one command's arguments and options, use
`powers-tool <command> --help` instead.

## Choose A First Check

Without a connected supply, start with the simulator diagnostic. It does not open VISA or enable real instrument output:

```powershell
.\powers-tool.exe doctor --simulate --json
```

For a connected supply, follow [First Live Check](#first-live-check) and start with read-only commands. See [No-Hardware Checks](#no-hardware-checks) for more simulation and dry-run examples.

## First Live Check

Use this flow when checking a new computer, VISA runtime, connection, or power
supply setup.

1. Confirm the instrument is safe to query and any connected DUT can tolerate
   the existing output state.
2. List only VISA resources that currently answer `*IDN?`:

```powershell
.\powers-tool.exe list-resources --live-only
```

3. Copy the exact resource string and set a session variable:

```powershell
$env:POWERS_TOOL_RESOURCE = "USB0::...::INSTR"
```

4. Run a read-only identity check:

```powershell
.\powers-tool.exe verify --resource "$env:POWERS_TOOL_RESOURCE" --log-scpi
```

5. Run a read-only measurement or status check before any output action:

```powershell
.\powers-tool.exe measure --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --log-scpi
.\powers-tool.exe read-status --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
```

Use an explicit resource string for resource-specific live commands. Do not rely
on a script or unattended workflow to guess which instrument should be used.
`list-resources` and `list-resources --live-only` are discovery commands and
can enumerate backend-discovered resources without a pre-supplied resource.

## Resource Listing

For normal live use, prefer:

```powershell
.\powers-tool.exe list-resources --live-only
```

Plain `list-resources` is passive VISA discovery. It can show stale cached
resources after a device is disconnected or unavailable. `--live-only` opens
each discovered resource, queries `*IDN?`, and prints only resources that
answered.

To diagnose stale entries, compare the plain list with `--live-only`:
resources in the plain list but missing from `--live-only` did not answer.
Add `--log-scpi` to see the verification query for each live check:

```powershell
.\powers-tool.exe list-resources --live-only --log-scpi
```

Add `--json` when copying results into automation:

```powershell
.\powers-tool.exe list-resources --live-only --json
```

## Resource Variables

Use environment variables to simplify copying and running multiple commands in a session:

```powershell
$env:POWERS_TOOL_RESOURCE = "USB0::...::INSTR"
$env:POWERS_TOOL_ASRL_RESOURCE = "ASRL1::INSTR"
```

Please note:
* `$env:POWERS_TOOL_RESOURCE` is for generic live USB/LAN examples.
* `$env:POWERS_TOOL_ASRL_RESOURCE` is for RS-232 / ASRL examples. The
  model-specific notes below distinguish E3646A from PSM-2010.
* These are documentation convenience variables, not hidden CLI defaults.
* Live commands still require an explicit `--resource` argument.

## E3646A RS-232 / ASRL

E3646A Product LIVE support is limited to ASRL / RS-232 with a system VISA
backend. Serial overrides are optional: when a setting is omitted, Powers Tool
leaves the corresponding VISA setting unchanged. Consult the [Product LIVE exact-scope matrix](../core/supported-models.md#product-live-exact-scope-matrix)
for the current command inventory.

`identify` and `verify` are diagnostics only
and do not open another command. Protection, trigger, snapshot/restore,
completion pulses, and native LIST are not Product-open for E3646A; see the
matrix above for the full command inventory, including other unavailable
commands.

### Output and workflow limits

E3646A uses `INST:NSEL` channel preselection for setpoint writes and readbacks.
`OUTP ON/OFF` is a global output enable/disable on this model, so output
enable/disable actions can affect the instrument output state globally.
E3646A `ramp-list` and `sequence` are software workflows, not native LIST.
Sequence accepts only supported read-only/output instrument steps plus the
host-only `wait`/`log` steps; protection, trigger, snapshot, restore, native
LIST, and completion-pulse steps are rejected.

### Resource and serial configuration

Set the ASRL resource once per PowerShell session:

```powershell
$env:POWERS_TOOL_ASRL_RESOURCE = "ASRL1::INSTR"
```

Plain `list-resources` normally does not need serial settings:

```powershell
.\powers-tool.exe list-resources
```

If Keysight IO Libraries Suite / Connection Expert already has the ASRL
resource configured, try a read-only check without overriding those settings:

```powershell
.\powers-tool.exe verify --resource "$env:POWERS_TOOL_ASRL_RESOURCE"
```

To explicitly apply serial settings for one command, pass only the fields you
want to override. The E3646A factory example is 9600 baud, 8 data bits, none
parity, 2 stop bits, and DTR/DSR handshake, but the instrument front-panel
settings may have been changed:

```powershell
.\powers-tool.exe verify --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --serial-baud-rate 9600 --serial-data-bits 8 --serial-parity none --serial-stop-bits 2 --serial-flow-control dtr_dsr --serial-remote --serial-local-on-close
```

`--serial-remote` sends `SYST:REM`. `--serial-local-on-close` best-effort
sends `SYST:LOC` during cleanup. These affect remote/local state and are sent
only when explicitly requested.

### Read-only examples

Useful read/status examples:

```powershell
.\powers-tool.exe identify --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --serial-remote --serial-local-on-close
.\powers-tool.exe readback --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --serial-remote --serial-local-on-close
.\powers-tool.exe measure --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 2 --serial-remote --serial-local-on-close
.\powers-tool.exe output-state --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --serial-remote --serial-local-on-close
```

For serial read/write termination in PowerShell, use aliases when possible:
`CR`, `LF`, `CRLF`, or `NONE`. `NONE`, omitted, or blank termination means do
not override the VISA setting.

## PSM-2010 RS-232 / ASRL

PSM-2010 Product LIVE operation is also limited to its documented ASRL / RS-232
+ system VISA scope. It uses CH1 and global output control, and Live Data can
report its current LOW/HIGH operating range. Unlike E3646A, its accepted
commands include protection status/configuration, snapshot/restore, and
`validate-readonly`, in addition to read-only, setpoint/output, ramp, and
software-sequence workflows; Powers Trigger commands, OCP-delay
configuration, and `measure-all` are not supported. Its snapshot records the LOW/HIGH range.

Do not assume the E3646A factory serial example applies to PSM-2010. This guide
does not define a PSM-2010 factory serial profile; use the actual instrument and
VISA configuration, and apply explicit serial overrides only when the setup
requires them:

```powershell
.\powers-tool.exe verify --resource "$env:POWERS_TOOL_ASRL_RESOURCE"
.\powers-tool.exe readback --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --json --log-scpi
.\powers-tool.exe validate-readonly --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --json --log-scpi
.\powers-tool.exe output-off --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --json --log-scpi
```

See [Supported Models](../core/supported-models.md) for the current PSM-2010
command scope.

## EDU36311A Notes

EDU36311A follows the E36312A USB/TCPIP workflow above with three channels,
including read-only, output, and protection commands. The differences an
operator needs are: native Trigger/LIST, `measure-all`, `snapshot`, and
`restore-from-snapshot` are not available for EDU36311A, and its
`protection_features` values are the same as E36312A. See
[Supported Models](../core/supported-models.md) for the exact scope.

## Read-Only Workflow

Use read-only commands first when validating an instrument:

```powershell
.\powers-tool.exe identify --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
.\powers-tool.exe readback --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
.\powers-tool.exe protection-status --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
.\powers-tool.exe validate-readonly --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
```

These commands query identity, programmed setpoints (`readback`; use
`measure` for measured values), status, or protection state. They do not
intentionally enable outputs. `validate-readonly` is available for E36312A,
EDU36311A, and PSM-2010, not E3646A.

## Telemetry Logging

Use a different CSV path for each concurrent process or job. When multiple writers share one file, data integrity is not guaranteed.

CLI `log` performs bounded read-only telemetry and writes paths selected by the
caller:

```powershell
.\powers-tool.exe log --simulate --model keysight-e36312a --channel all --interval-sec 1 --samples 5 --csv telemetry.csv --jsonl telemetry.jsonl
```

The following CSV illustrates the first simulator telemetry row (serial and
programmed values match the simulator defaults; the timestamp will differ),
not a real measurement or the complete output of the `--channel all` example:

```csv
timestamp,resource,resource_alias,model,serial,channel,programmed_voltage,programmed_current,measured_voltage,measured_current,output_enabled,errors
2026-01-01T00:00:00+00:00,USB0::SIM::E36312A::INSTR,,E36312A,SIM000003,1,1.0,0.05,0.0,0.0,False,
```

Check the timestamp, channel, programmed values, measured values, output state, and errors. A successful `--channel all` run can write multiple channel rows per sample cycle.

Sequence `log` is only a message/note action; `--log-scpi` traces SCPI traffic
and is not telemetry.

## Output-Affecting Workflow

Output-affecting commands are explicit. Before using them, confirm the
instrument model, channel, DUT wiring, voltage, current limit, and protection
settings.

Set low setpoints without enabling output:

```powershell
.\powers-tool.exe set --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --voltage 1 --current 0.05 --json --log-scpi
```

Read back the programmed state:

```powershell
.\powers-tool.exe readback --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
```

Preview the implemented output-enable plan without opening real hardware:

```powershell
.\powers-tool.exe output-on --dry-run --model keysight-e36312a --channel 1 --json
```

Turn output off when the check is complete:

```powershell
.\powers-tool.exe output-off --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --json --log-scpi
```

For a short smoke check, keep voltage and current limits low, set the setpoints
first, confirm them by readback, and only enable output after confirming that
the DUT can tolerate it. Turn output off when finished. Do not run output
workflows unattended against an unknown resource.

## Advanced And Safety-Critical Workflows

Use the advanced command families only after the instrument identity, channel,
current limit, output state, and DUT conditions are understood.

`protection-set` changes protection configuration. `clear-protection` clears
protection state and should be used only after the cause of the trip is
understood. Preview supported protection changes with dry-run when practical.
Live `protection-set`, `clear-protection`, and `restore-from-snapshot` always
require `--confirm`. For live execution (not simulate or dry-run),
output-enabling commands (`apply` without `--no-output`, `output-on`,
`cycle-output`, `smoke-output`, and output-enabling ramp/ramp-list) require
`--confirm` only when a checked setpoint has both voltage > 0 and current > 0
and either value exceeds its configured safety threshold. For automation, exit
code 0 means the command completed,
but some results are reported in the data instead (for example
`snapshot-diff` differences, a `hardware-report` with `result: "failed"`,
`doctor` backend unavailability without `--resource`, and a `sequence` with
`data.status: "failed"`); 1 means an instrument-command connection, backend,
or execution failure (including `--save-json` save and `log` output write
failures); 2 means the command or arguments were rejected, including most
input/output file read/write errors, `snapshot_compare_failed` /
`snapshot_write_failed`, Worker configuration validation, and lifecycle
HTTP 400 responses; 3 means a cancellation/cleanup,
comparison/verification, invalid result/response, or Worker
lifecycle/runtime failure (including lifecycle `connection_failed` and
non-400 `invalid_response`); and 130 means a trigger wait was interrupted or
Ctrl+C terminated a command without cooperative interrupt handling. The
`*_failed` suffix alone does not determine the exit code.

`snapshot` captures instrument state without intentionally enabling output.
`snapshot-diff` compares saved state. `restore-from-snapshot` can reapply
persisted setpoints, output state, and protection state, so inspect the snapshot
and preview the restore plan before using it on live hardware.

Native Trigger STEP/LIST and rear-panel pulse workflows are advanced operations
with exact model/connection scope. On E36312A, a BUS `*TRG` is instrument-wide
and may also affect other behavior that is already armed for BUS trigger.
`Wait complete` and `Leave configured` change whether the command waits for
completion and whether trigger/LIST configuration is restored; use them only
when the intended trigger lifecycle is understood.

### Output enabling

Ramp and Ramp List do not enable output unless their explicit output-enable
option is selected. When output enabling is selected, the workflow stages the
required setpoint before enabling output. **Safety:** Normal completion leaves outputs that
the workflow enabled ON; turn them off explicitly when the test is finished.
Omitting output enabling preserves the prior output state.

## Finite Workflow Loops

### Channel selection

Ramp accepts either `--channel N` or `--channels N,N`, but not both. Multi-channel Ramp applies the same current and voltage path to every selected channel in model channel order.

Progress and completion pulses count logical voltage steps, after all selected channels finish; the existing single-channel command remains compatible.

### Loop count

For a real `sequence` that enables output with positive voltage and current, check all affected channels and add `--confirm` if either value exceeds its configured confirmation threshold. This flag cannot override ratings or hard safety limits.

Ramp, Ramp List, and Sequence accept `--loop-count N`, the total number of complete executions.

| Value | Behavior |
| --- | --- |
| 1 | Normal single run |
| 2 | Restarts once |
| 10,000 | Maximum total executions |

Values outside the strict integer range 1 through 10,000 are rejected. For Ramp List and Sequence files, the precedence is:

1. Explicit CLI value.
2. File value.
3. 1 for older supported file versions.

### Ramp List document format

Ramp List v5 is the current file format. Each Segment uses `channels` and may select a different channel combination. Selected channels share that Segment's current and voltage path and advance in lockstep.

v2/v3/v4 files with one `channel` per Segment remain supported.

### Completion pulses

| Workflow | Timing |
| --- | --- |
| Ramp | Every logical step, each complete Ramp iteration, or once after all loops |
| Ramp List | Every logical step, each Segment, or once after all loops |
| Sequence | Existing per-Step `trigger-pulse` action; no top-level completion pulse |

Loop-complete pulse timing requires at least two total executions.

## Common Commands

This table lists common commands only; it is not the complete command set.
The full set and each command's options are in
`powers-tool <command> --help`.

| Command | Typical use |
| --- | --- |
| `list-resources --live-only` | Find resources that currently answer `*IDN?`. |
| `verify` | Confirm one explicit resource opens and responds. |
| `identify` | Read the model identity. |
| `measure` | Read voltage/current for one channel. |
| `read-status` | Read output status. |
| `readback` | Read programmed setpoints (use `measure` for measured values). |
| `protection-status` | Read protection state. |
| `validate-readonly` | Run a read-only diagnostic pass. |
| `log` | Collect bounded read-only telemetry into CLI-owned CSV/JSONL files. |
| `set` | Set voltage/current without enabling output. |
| `output-on` / `output-off` | Enable or disable output on an accepted exact LIVE scope; dry-run previews and simulator execution remain available. |
| `safe-off` | Turn output off using the supported safety path. |
| `capabilities` | Inspect model capabilities offline with `--model`, or inspect a selected resource. |

For command-specific options and usage, run
`powers-tool <command> --help`.

## No-Hardware Checks

Dry-run and simulator commands do not open real VISA hardware. Dry-run only plans a command; `--simulate` executes supported commands against an isolated simulator. Each standalone CLI invocation starts with default simulated state. To retain state across commands, use a simulate Worker or WebUI runtime. Simulated output and measurements are not physical measurements or LIVE validation. When a command
needs model-specific planning, pass a canonical simulation/dry-run model ID with
`--model`, or use a deterministic SIM resource such as
`USB0::SIM::E36312A::INSTR`.

```powershell
.\powers-tool.exe capabilities --model keysight-e36312a --json
.\powers-tool.exe set --dry-run --model keysight-e3646a --channel 1 --voltage 1 --current 0.05
.\powers-tool.exe readback --simulate --resource USB0::SIM::E36312A::INSTR --channel all
.\powers-tool.exe trigger-step --dry-run --model keysight-e36312a --channel 1 --source bus --fire
.\powers-tool.exe set --dry-run --profile generic-scpi --channel 1 --voltage 1 --current 0.05
```

`capabilities --model <canonical-model-id>` is an offline inspection path. It
reports the registered model capabilities without opening VISA, which makes it
useful before choosing a live workflow.

The JSON `data.protection_features` object reports model-aware Protection
configuration support with the same fields for every model:

```json
"protection_features": {
  "ovp_voltage": true,
  "ocp": true,
  "ocp_delay": true,
  "ocp_delay_triggers": ["setting-change", "cc-transition"]
}
```

The values above are for E36312A; EDU36311A reports the same values.
PSM-2010 reports `ovp_voltage` and `ocp` as
`true`, but `ocp_delay` as `false` and `ocp_delay_triggers` as `[]`.
E3646A reports all three flags as `false` and an empty trigger list.

`--profile generic-scpi` is dry-run-only and is exposed only on commands whose
existing support matrix permits Generic planning. It cannot be combined with
`--model` and is invalid in simulator or live execution.

Do not use fake or live-looking resource strings to imply a model in
no-hardware mode. For example, `USB0::FAKE::E36312A::INSTR` is a placeholder,
not a model identity.

For live commands, `--model` accepts a canonical ID such as
`keysight-e36312a` and is an expected-model guard. The CLI still queries
`*IDN?` and uses the detected model for driver selection. If the selected model
does not match the connected IDN model, the command fails before setup or write
SCPI:

```powershell
.\powers-tool.exe set --model keysight-e36312a --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --voltage 1 --current 0.05
```

This requires the connected model to be E36312A and does not force the E36312A
driver.

`--model` is not a feature unlock. Unsupported model, command, mode, connection,
backend, or feature combinations fail closed. Product LIVE support is exact by
detected model, command, transport, backend, and required feature; missing or
pending scopes fail closed. A feature family or no-hardware plan does not imply
that every command in that family is product-open. See the
[exact matrix](../core/supported-models.md#product-live-exact-scope-matrix).

## Common Problems

If `powers-tool.exe` is missing, confirm you are in the folder that contains
the CLI executable and use the actual filename from that folder.

If no live resources are found, check instrument power, USB/LAN cabling, VISA
driver visibility, and whether another program is holding the instrument.

If a numeric or query response unexpectedly contains identity-like data,
responses appear shifted or mismatched between commands, or instrument state
changes unexpectedly, first check whether another independent client is
communicating with the same physical instrument. Independent clients on the
same instrument may interfere with SCPI request/response ordering; independent
writers may also change instrument state underneath each other. Stop the other
client or choose an exclusive validation window before retrying.

If plain `list-resources` shows old entries, rerun with `--live-only` for the
normal operator path; entries present in the plain list but absent from
`--live-only` are the stale or unresponsive ones.

If a command refuses to run, read the validation message before retrying. The
CLI intentionally rejects unsupported models, channels, unsafe setpoints, and
missing confirmations before performing risky actions.
If the message says a workflow is disabled for a model, choose a supported
command for that model or use hardware that supports that workflow. Retrying
with `--model` does not enable unsupported features.

If JSON output is needed for logs or automation, add `--json`. Diagnostic SCPI
logs from `--log-scpi` are written separately so JSON stdout remains parseable.

## More Product Documentation

- [Supported Models](../core/supported-models.md): the current Product support
  matrix and model-specific limits.
