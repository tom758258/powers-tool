# Supported Models

## Product Live Support Boundary

Normal Product LIVE execution uses the exact Product matrix below. Powers Tool
identifies the connected model and requires an exact model, command,
transport, backend, and required feature match. Missing, unsupported, or
non-Product-open scopes fail closed. A Product-open system VISA scope does not
inherit to pyvisa-py, pyvisa-bt, or a custom backend. No current Product-open
exact scope uses pyvisa-bt. E3646A and PSM-2010 remain ASRL / RS-232 +
system VISA only.

## Product LIVE Exact-Scope Matrix

The current Product-open command inventories are:

| Model | Exact product connections | Product-open model-aware commands |
| --- | --- | --- |
| `keysight-e36312a` (Keysight E36312A) | USB + system VISA; TCPIP + system VISA; TCPIP + pyvisa-py (`@py`) | 30 exact commands, listed below |
| `keysight-edu36311a` (Keysight EDU36311A) | USB + system VISA; TCPIP + system VISA; TCPIP + pyvisa-py (`@py`) | 21 exact commands, listed below |
| `keysight-e3646a` (Keysight E3646A) | ASRL / RS-232 + system VISA | 17 exact commands, listed below |
| `gw-instek-psm-2010` (GW Instek PSM-2010) | ASRL / RS-232 + system VISA | 23 exact commands, listed below |

Product-open commands by model:

- **E36312A (30)** — read-only/inspection: `measure`, `output-state`,
  `read-status`, `readback`, `validate-readonly`, `capabilities`,
  `measure-all`, `log`, `doctor`; output: `set`, `output-on`, `output-off`,
  `safe-off`, `cycle-output`, `apply`, `ramp`, `smoke-output`, `ramp-list`,
  `sequence`; protection/snapshot: `protection-status`, `protection-set`,
  `clear-protection`, `snapshot`, `restore-from-snapshot`; trigger:
  `trigger-status`, `trigger-step`, `trigger-list`, `trigger-abort`,
  `trigger-fire`, `trigger-pulse`.
- **EDU36311A (21)** — read-only/inspection: `measure`, `output-state`,
  `read-status`, `readback`, `validate-readonly`, `capabilities`, `log`,
  `doctor`; output: `set`, `output-on`, `output-off`, `safe-off`,
  `cycle-output`, `apply`, `ramp`, `smoke-output`, `ramp-list`, `sequence`;
  protection: `protection-status`, `protection-set`, `clear-protection`.
- **E3646A (17)** — read-only/inspection: `measure`, `output-state`,
  `read-status`, `readback`, `capabilities`, `log`, `doctor`; output: `set`,
  `output-on`, `output-off`, `safe-off`, `cycle-output`, `apply`, `ramp`,
  `smoke-output`, `ramp-list`, `sequence`.
- **PSM-2010 (23)** — read-only/inspection: `measure`, `output-state`,
  `read-status`, `readback`, `validate-readonly`, `capabilities`, `log`,
  `doctor`; output: `set`, `output-on`, `output-off`, `safe-off`,
  `cycle-output`, `apply`, `ramp`, `smoke-output`, `ramp-list`, `sequence`;
  protection/snapshot: `protection-status`, `protection-set`,
  `clear-protection`, `snapshot`, `restore-from-snapshot`.

`doctor` and `capabilities` also run offline (for example
`capabilities --model <model-id>` or `doctor` without `--resource`). Offline
use does not open an instrument resource and is not governed by the
exact-scope matrix; unless `--simulate` is given, `doctor` still probes
whether the selected local VISA backend can enumerate resources and discards
the enumerated real resources. For that probe, its JSON diagnostics record
only the outcome (backend availability, plus any probe error), and neither
text nor JSON output presents a real-resource list. When a resource is
supplied for live use, the exact connections above apply.

`list-resources`, `verify`, `identify`, `error`, and `clear` are explicit
diagnostic exemptions. Their success proves only that diagnostic operation; it
does not open a model, feature family, transport/backend scope, or another
command.

The Product-open command rows above are exact scopes, not transport/backend
inheritance. A command or feature not listed is not opened by another model,
connection, backend, or command family.

## Feature-Aware Exact Scopes

The Product-open command rows above are not wildcards for other command
sub-features. Powers Tool checks Sequence step actions and Trigger Step/List
sources individually. Sequence `wait` and `log` remain host-only actions.
Current live trigger sources are `bus` and `immediate` (`imm` normalizes to
`immediate`); PIN/EXT inputs are rejected.

On a Product-open connection, only individually Product-open actions and sources
are available for Product use.

On the system-VISA scopes, the Product-open `sequence` actions are `apply`,
`cycle-output`, `measure`, `output-off`, `output-on`, `output-state`,
`readback`, `safe-off`, and `set` for every model above; E36312A additionally
opens the `trigger-pulse` action (10 actions in total). The other three models
do not open `trigger-pulse` as a Sequence action. On the TCPIP + pyvisa-py
scopes, `sequence` allows only `set`, `output-off`, `output-on`,
`output-state`, and `readback`; other implemented Sequence actions remain
`feature_pending`.

For E36312A `trigger-step` and `trigger-list` on system VISA (USB and TCPIP),
both `bus` and `immediate` sources are Product-open. On TCPIP + pyvisa-py,
only `bus` is Product-open and `immediate` remains `feature_pending`. Missing
support for an action or source does not make it available.

## Models Not Currently Available For Product Use

The following catalog-known model IDs are not active Product planning or live
expected-model identities: `keysight-e36313a`, `keysight-e36233a`,
`keysight-e36441a`, and `keysight-e36155a`.

`keysight-e36103b` and `keysight-e36232a` are de-scoped. They are rejected as
no-hardware planning identities, live expected-model guards, WebUI model
selections, and live model-aware operations. They must not fall back to
`generic-scpi`.

Other Keysight E36xxx / E36000-series models currently have no Product support.
`generic-scpi` remains a conservative no-hardware planning profile and is not a
physical live model.

## Connection-Scoped Product Support

Product support is scoped by model, connection, backend, command, and feature.

The current exact Product connections are E36312A USB and TCPIP (LAN),
EDU36311A USB and TCPIP (including independently accepted TCPIP + pyvisa-py for
those two models), and E3646A and PSM-2010 ASRL / RS-232. Each connection
remains limited to the commands and feature entries listed in the Product
matrix. E3646A and PSM-2010 USB and TCPIP are outside the current scope.

E36312A and EDU36311A now have independently accepted TCPIP + pyvisa-py Product
scopes, limited to the 30 and 21 exact commands shown above and
the separately validated feature values. This does not extend to USB + pyvisa-py,
pyvisa-bt, custom VISA, or any other model/backend combination.

| Model | USB | TCPIP (LAN) | ASRL / RS-232 |
| --- | --- | --- | --- |
| E36312A | Product-open exact commands, system VISA only | Product-open exact commands: system VISA (full feature set) and pyvisa-py (`@py`, feature subset above) | N/A |
| EDU36311A | Product-open exact commands, system VISA only | Product-open exact commands: system VISA (full feature set) and pyvisa-py (`@py`, feature subset above) | N/A |
| E3646A | not current scope | not current scope | Product-open exact commands, system VISA only |
| PSM-2010 | not current scope | not current scope | Product-open exact commands, system VISA only |

EDU36311A trigger/native LIST and snapshot/restore remain disabled in live,
simulate, and dry-run. E3646A protection, trigger/native LIST,
snapshot/restore, and completion-pulse remain disabled. E3646A `ramp-list` and
`sequence` remain software workflows only, not native LIST.

EDU36311A USB read-only, output/write, and protection commands are enabled for
real execution within the exact Product scopes above. EDU36311A
`protection-set` and `clear-protection` require `--confirm` for real execution
and are supported for Product use.

Trigger workflows are E36312A-only. EDU36311A trigger commands remain
disabled. E3646A, PSM-2010, and
`generic-scpi` do not expose trigger workflows in live, simulate, or dry-run
modes. PSM-2010 does not support Powers trigger workflows.

## No-Hardware Planning Identity Matrix

Dry-run and simulate do not open real VISA hardware. Dry-run plans without changing state; simulate executes supported commands against model-specific, isolated simulator state. Simulator availability does not grant or expand Product LIVE support. Model-specific
no-hardware commands require an explicit planning identity or a known
deterministic SIM resource. Fake or live-looking resource strings are
placeholders and must not imply a model.

| Planning identity | Deterministic SIM resource | No-hardware channels | Output control scope | Trigger / LIST / protection notes |
| --- | --- | --- | --- | --- |
| `keysight-e36312a` | `USB0::SIM::E36312A::INSTR` | CH1, CH2, CH3 | Per-channel output control; `all` expands to CH1-CH3 | Trigger workflows and native LIST are E36312A-only and Product-open on supported live E36312A paths. Protection read/write paths are supported. |
| `keysight-edu36311a` | `USB0::SIM::EDU36311A::INSTR` | CH1, CH2, CH3 | Per-channel output control; `all` expands to CH1-CH3 | Protection read/write paths are supported. Trigger workflows and native LIST are not exposed in dry-run, simulate, or real mode. |
| `keysight-e3646a` | `ASRL1::SIM::E3646A::INSTR` | CH1, CH2 | Global output enable/disable; channel selection is used for setpoints and readback | RS-232 / ASRL output workflows are Product-open within the exact scope. Protection writes, trigger workflows, snapshot restore, completion pulses, and native LIST are disabled. |
| `gw-instek-psm-2010` | `ASRL1::SIM::PSM2010::INSTR` | CH1 | Global output control | Product LIVE includes the exact read-only, output, protection, snapshot/restore, ramp, and software-sequence commands in the matrix. LOW and HIGH ranges remain distinct. Powers trigger workflows are not supported by the model profile. |
| `generic-scpi` planning profile | None; use explicit `--profile generic-scpi` in dry-run | CH1 | Unknown | Conservative no-hardware planning only. Trigger workflows, native LIST, and protection writes are not exposed. |

Live hardware uses manufacturer-plus-model IDN resolution. In live mode,
`--model` is an expected-model guard: the detected canonical identity must
match before command-specific SCPI, and mismatch fails closed. The guard never
overrides the IDN-selected driver. `generic-scpi` is a conservative
nonphysical dry-run profile and is not a live expected model.

For model-aware live execution, Powers Tool makes the final Product decision
using the detected `*IDN?` model plus the exact command, transport, and VISA
backend.
Missing and non-Product-open scopes reject in normal Product use; identity
diagnostics do not imply model or feature support.

## Output Setpoint Programming Ranges

For output workflows, `voltage` means output voltage setpoint and `current`
means output current limit/current setting. The values below are programming
range metadata from the model manuals; they are separate from the existing DC
output rating safety limits. Powers Tool does not currently enforce a hard
manual-derived decimal-place rule and does not round or truncate user
setpoints before SCPI.

| Model | Channel / output | Range | Voltage programming range | Current-limit programming range | Current MIN keyword value |
| --- | --- | --- | --- | --- | --- |
| E36312A | CH1 / P6V | fixed | 0 to 6.18 V | 0 to 5.15 A | 0.001 A |
| E36312A | CH2 / P25V | fixed | 0 to 25.75 V | 0 to 1.03 A | 0.001 A |
| E36312A | CH3 / N25V | fixed | 0 to 25.75 V | 0 to 1.03 A | 0.001 A |
| EDU36311A | CH1 / P6V | fixed | 0 to 6.18 V | 0 to 5.15 A | 0.002 A |
| EDU36311A | CH2 / P30V | fixed | 0 to 30.9 V | 0 to 1.03 A | 0.001 A |
| EDU36311A | CH3 / N30V | fixed | 0 to 30.9 V | 0 to 1.03 A | 0.001 A |
| E3646A | OUT1 / CH1 | LOW / P8V | 0 to 8.24 V | 0 to 3.09 A | N/A |
| E3646A | OUT1 / CH1 | HIGH / P20V | 0 to 20.60 V | 0 to 1.545 A | N/A |
| E3646A | OUT2 / CH2 | LOW / P8V | 0 to 8.24 V | 0 to 3.09 A | N/A |
| E3646A | OUT2 / CH2 | HIGH / P20V | 0 to 20.60 V | 0 to 1.545 A | N/A |
| PSM-2010 | OUT1 / CH1 | LOW / P8V | 0 to 8.24 V | 0 to 20.6 A | N/A |
| PSM-2010 | OUT1 / CH1 | HIGH / P20V | 0 to 20.6 V | 0 to 10.3 A | N/A |

Sources: E36300 Series Programmable DC Power Supplies Programming Guide,
manual part number E36311-90008, printed page 16; EDU36311A Programming Guide,
manual part number EDU36311-90013, printed pages 15 and 39; Agilent E364xA
Dual Output DC Power Supplies User's and Service Guide, manual part number
E3646-90001, printed pages 82, 83, 84, and 91; GW Instek PSM-Series
Programming Manual, manual part number 82SM-60030IA, printed page 28. E3646A
and PSM-2010 ranges are range-dependent and are not flattened into a single
voltage/current maximum. Powers enforces the E3646A DC output rating on each
channel: **8 V / 3 A** in LOW (P8V) and **20 V / 1.5 A** in HIGH (P20V).
These ratings come from Table 7-2 of the Agilent guide. A stricter safety
config takes precedence. Live setpoints must fit the instrument's currently
selected range. Dry-run and simulation check
compatibility with the rated ranges. At *RST, the E3646A low voltage range is
selected. The PSM-2010 manual documents an instrument-wide *RST current value of 20 A;
this does not mean 20 A is valid while HIGH range is retained. HIGH remains
limited to a 10 A rating and a 10.3 A programming maximum.

## Command Support Notes

The matrix above reflects these command-level facts:

- Unsupported model, command, and mode combinations fail intentionally. These
  feature-lock failures mean the workflow is not supported for that model,
  not that `--model` or the WebUI selector can unlock it.
- CLI `--model` and WebUI model selection choose canonical physical planning
  models in dry-run/simulate mode. Live requests use IDN-driven detection;
  driver selection always follows the connected instrument identity.
  `generic-scpi` remains a conservative no-hardware planning profile and is
  never a live expected model.
- E36312A native trigger/LIST support is exposed through `trigger-status`,
  `trigger-step`, `trigger-list`, `trigger-abort`, `trigger-fire`, and
  `trigger-pulse`. The
  trigger dry-run and simulator paths are also E36312A-only. Native LIST
  execution is limited to 100 steps, dwell values from 0.01 to 3600 seconds,
  and count values from 1 to 256. Real native trigger sources are currently
  limited to BUS and immediate; rear pin and external input sources are not
  Product-open.
- Ramp always uses software setpoint steps. Native LIST execution is confined
  to `trigger-list`.
- EDU36311A USB and TCPIP product execution is limited to the exact commands in
  the matrix above. Feature-family and sequence-step support do not widen that
  command inventory.
- E36312A and EDU36311A OVP/OCP trip status is queried per channel. Aggregate
  `protection-status` flags are the OR of the selected channel results.
- EDU36311A `sequence` must not bypass disabled trigger/native LIST,
  snapshot, or restore workflows; unsupported sequence step types stay
  rejected in live, simulate, and dry-run paths.
- **E3646A live output safety:** before any accepted live E3646A output
  command, confirm the physical setup has been checked and the requested
  voltage/current limits are safe for the connected load. E3646A product
  execution is limited to ASRL / RS-232 + system VISA and the exact commands
  in the matrix above. `output-on` is Product-open only in that
  ASRL + system-VISA scope.
  `verify` is a model-independent connection diagnostic that opens the
  selected resource and queries `*IDN?`; it is not part of the model
  capability matrix. E3646A uses `INST:NSEL` channel preselection for channels
  1 and 2 and does not use channel-list SCPI for output writes. E3646A
  `OUTP ON/OFF` is a global output enable/disable; channel selection is still
  used for setpoint writes and readbacks. Before enabling output, Powers checks
  the programmed voltage and current of both channels. When `set` changes one
  value, Powers reads the other value for validation and writes only the value
  requested. Protection changes, trigger workflows,
  snapshot, restore, completion pulses, and native LIST remain disabled.
  E3646A `ramp-list` is software setpoint stepping, and E3646A `sequence` is a
  software workflow limited to supported output/read-only steps. Neither is
  native instrument LIST support. E3646A sequence rejects unsupported step
  types such as protection, trigger, snapshot, restore, native LIST, and
  completion-pulse steps.
- E3646A serial settings are explicit only. If no serial options are provided,
  the program does not overwrite VISA backend, Keysight IO Libraries Suite, or
  Connection Expert serial settings. The factory example is 9600 baud, 8 data
  bits, none parity, 2 stop bits, and DTR/DSR handshake, but the actual
  front-panel settings may differ and are not auto-applied.
- E3646A `SYST:REM` and `SYST:LOC` are state-changing remote/local commands.
  They are sent only when `--serial-remote` or `--serial-local-on-close` is
  explicitly requested for an ASRL resource.
- PSM-2010 Product execution is limited to ASRL / RS-232 + system VISA and the
  exact commands in the matrix above. It uses CH1, global output control, and
  distinct LOW/HIGH operating ranges. Its Product-open `sequence` actions are
  `apply`, `cycle-output`, `measure`, `output-off`, `output-on`,
  `output-state`, `readback`, `safe-off`, and `set`; `wait` and `log`
  remain host-only. The protection command family supports OVP configuration,
  OCP enable/status/trip behavior, and protection clear. OCP delay
  configuration, readback, and trigger remain unsupported. Powers trigger
  commands, all other transports, and all other VISA backends remain closed.
- No-hardware output-family, Ramp List, Sequence, `protection-set`,
  `clear-protection`, and trigger plans use strict planning identity.
  `--dry-run` and `--simulate` require either an explicit physical `--model`
  or a known
  deterministic SIM resource. Trigger no-hardware plans accept only
  `--model keysight-e36312a` or a known deterministic E36312A SIM resource such as
  `USB0::SIM::E36312A::INSTR`; an EDU36311A SIM resource is resolved and then
  rejected for trigger workflows. E3646A no-hardware `--channel all` plans
  expand to CH1 and CH2; CH3 is rejected.
- Live trigger behavior remains IDN-driven. `--model` is a live
  expected-model guard and does not override connected hardware.
- `snapshot-diff`, `snapshot-diff --summary`, and `hardware-report` are
  offline/no-hardware tools and never open VISA. `sequence --lint` also
  validates without opening VISA and remains syntax/document validation unless
  combined with `--dry-run` or `--simulate`.
