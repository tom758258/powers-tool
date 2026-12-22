# Powers Tool WebUI User Guide

This guide is for operators who use the built WebUI launcher or the Electron
Desktop application to inspect and control supported DC power supplies. The
framework is vendor-neutral, while current hardware support is defined by the
documented [Product scopes](../core/supported-models.md). This guide covers normal product
operation, screen workflows, and safety behavior.

## Choose Your Interface

The Windows release has three operator entry points. Browser WebUI and Desktop display the same WebUI; do not use separate clients to control the same physical supply at once.

| Program | Use |
| --- | --- |
| `powers-tool.exe` | CLI commands, scripts, and automation. |
| `powers-tool-webui-launcher.exe` | Browser WebUI on the local computer. |
| `Powers Tool.exe` | Desktop window showing the same WebUI. |

This guide covers the browser and Desktop interfaces. For command-line operation, start `powers-tool.exe` and use its bundled `user-guide` command for instructions. `powers-tool-webui-host.exe` is a private Desktop host, not another operator entry point.

## Start The WebUI

For a local shared onedir build, double-click the WebUI launcher in the bundle:

```text
dist\powers-tool\powers-tool-webui-launcher.exe
```

To confirm the launcher version from PowerShell:

```powershell
.\dist\powers-tool\powers-tool-webui-launcher.exe --version
```

For the Electron Desktop application included in the formal Windows release,
see [Desktop Application](#desktop-application) below.

### Port selection and startup

| Startup option | Behavior |
| --- | --- |
| No options | Tries port `7999` on `127.0.0.1`, followed by up to 99 higher ports (normally through `8098`). |
| `--port 9000` | Uses the specified port; does not switch automatically. |
| `--port 9000 --auto-port` | Starts automatic selection at the specified port. |

Without `--auto-port`, a fixed port never switches automatically.

Each automatic candidate is tested by binding. The launcher skips ports in use or denied by Windows; it never opens an existing service. It stays hidden during automatic selection and opens the browser after the new WebUI passes `/api/health` readiness. The compact Running window then shows the actual URL, Running status, and Quit; port settings and Start are hidden.

From PowerShell:

```powershell
.\dist\powers-tool\powers-tool-webui-launcher.exe --port 9000
.\dist\powers-tool\powers-tool-webui-launcher.exe --port 9000 --auto-port
```

### Startup failures

| Situation | Result and next step |
| --- | --- |
| All automatic candidates unavailable | Opens the manual port settings window. Enter another local port and click Start. An unavailable manual candidate keeps the window open; a successful retry returns to the compact Running window. |
| Fixed port unavailable | Reports the selected port, cleans up, and exits with a nonzero status; does not open manual fallback. |
| Other bind, application startup, server exit, or readiness errors | Reports original details, cleans up, and exits without manual fallback. |

The window presentation does not change port selection, startup failure, cleanup, or exit-code behavior.

If the browser does not open automatically after the launcher reports that the
server is running, open the URL shown by the launcher. For the default port it
is:

```text
http://127.0.0.1:7999/
```

The WebUI runs on the same Windows computer that has access to the instrument.
It is a local tool, not a cloud service. Closing the browser tab does not
always stop the server; use `Quit` in the launcher when you are done.

## Built-in Help

Click `Help` in the upper-right corner to open the built-in Help in a browser
context. In the Desktop shell, Help opens externally in the system default
browser. Help is served locally by the same Powers Tool WebUI and does not
require an external documentation website. English WebUI opens English Help;
Traditional Chinese WebUI opens Traditional Chinese Help. Both use the same
local built-in Help served by Powers Tool.

## Desktop Application

### Start The Desktop Application

The formal Windows release includes the Electron Desktop application. To start
it:

1. Extract the versioned Windows release ZIP.
2. Open the extracted application directory.
3. Start `Powers Tool.exe`.

Desktop automatically starts and manages its private local WebUI Host. It waits
for the local WebUI to become ready before showing the Desktop window. You do
not need to choose a port, start the browser-oriented WebUI launcher, start the
private host, or open a browser for the main Desktop interface.

The release contains several related executables:

- `Powers Tool.exe` is the Desktop application and the normal Desktop user
  entry point.
- `powers-tool-webui-launcher.exe` starts the browser-oriented WebUI launcher.
- `powers-tool-webui-host.exe` is the private host managed by Desktop. Do not
  start it manually.

### Desktop And WebUI

Desktop displays the same Powers Tool WebUI. The normal screens, commands,
workflows, language behavior, safety rules, live-support behavior, and
instrument restrictions are the same. After Desktop starts, use the common
WebUI guidance in the rest of this guide, including [First Use](#first-use),
[Resource Scanning](#resource-scanning), [Live Data](#live-data), and
[Basic Commands](#basic-commands).

The Desktop window targets 1920x1080 when the primary display work area permits
it. If the available work area is smaller, the window is clamped to that area;
1920x1080 is not a guaranteed fixed size.

### Help, Language, And Appearance

Desktop has no separate Help, language, or appearance settings. Help follows
[Built-in Help](#built-in-help) above, except that Desktop opens it externally
in the system default browser. The `Language` and Appearance controls behave
as described in [Browser Language](#browser-language) below; the Electron
window theme follows the selected WebUI appearance preference, including the
operating system choice when `System` is selected.

### Multiple Desktop Instances

Multiple Desktop instances may be used for different physical instruments.
Different clients or instances must not operate the same physical instrument
resource concurrently. Before starting a command, confirm that the selected
resource belongs to the intended instrument and is not being used by another
client.

### Closing The Desktop Application

When you finish, close the Desktop window normally. Desktop requests a graceful
shutdown of its private WebUI Host and allows active cleanup to finish; closing
does not promise an immediate exit.

If Desktop reports `Cleanup is not complete.`, leave the application open and
review the reported detail. Retry closing the application after cleanup can
complete. Avoid repeatedly force-terminating Desktop or the private host while
instrument cleanup may still be in progress.

### Desktop Startup And Shutdown Problems

If Desktop reports that the private host cannot be started, confirm that the
release was fully extracted and that you started `Powers Tool.exe` from the
extracted application directory. Do not start the private host or the browser
launcher as a workaround.

If Desktop reports an invalid local connection, cannot load the local WebUI, or
the backend exits unexpectedly, the Desktop application could not establish or
keep its local WebUI running. Note the message, close or retry Desktop only
after any cleanup has completed, and start `Powers Tool.exe` again. If the
problem continues with a complete release directory, provide the reported
message to your support contact.

## Browser Language

The upper-right of the main interface provides two labeled controls:
Appearance and Language. The Language button displays the current locale:
`English` for English and `繁體中文` for Traditional Chinese. Its accessible
name describes the language that clicking the button will switch to.

Language switching takes effect at runtime without reloading the page. It keeps
the current page state, including:

- execution mode;
- resource and identity selection;
- command form;
- workflow editor;
- Job History and Job Result;
- Result Detail;
- Live Data display state.

The switch changes browser presentation only. It does not make an HTTP request,
create a Job, run a workflow action, or create, stop, or otherwise affect an
EventSource.

### Appearance

The Appearance control displays the current System / Light / Dark preference
and cycles to the next preference when clicked. System follows the operating
system's appearance preference. The selected preference is retained for normal
reuse of the WebUI, and the Electron Desktop window follows the same preference.
The selected theme applies to the main panels, cards, fields, and status
surfaces, not only the page background.
Dark theme keeps primary controls, status text, and unavailable or disabled
controls visually distinguishable against dark surfaces.

### Language and machine values

Machine-facing values remain unchanged and are not translated, including
command IDs, model IDs, VISA resources, API payloads and schemas, SCPI, raw
diagnostics, and original error content.

English is the source and fallback locale. The language preference is retained
in the same browser. If browser storage is unavailable, the WebUI safely falls
back without affecting normal operation.

## Screen Overview

The page is an instrument control console.

| UI area | Purpose |
| --- | --- |
| Execution mode | Page-local Real, Simulate, or Dry-run selection. The page always opens in Real mode. |
| Device options | Gear-icon panel with execution mode, VISA backend, Expected model, real-write authorization, and serial overrides. |
| Supported devices | Read-only Model / Connections list of Product-open connections for the backend being viewed. |
| VISA resource | Explicit instrument address used by Real command jobs. |
| Live resource | Resources discovered by Scan Device. |
| Scan Device | Searches for live VISA resources and fills the selector. |
| Live Data | Read-only channel cards and state indicators. |
| Basic command | Per-channel Voltage, Current, Set, and output controls. |
| Show more commands | Opens the advanced command rail and generated form. |
| Workspace (Latest Successful Result) | Latest successful result for the selected command in the current execution context, inside the advanced workspace. |
| Job Result | Recent submitted jobs and their state. |
| Result Detail | Raw JSON details for the selected job. |

Hardware-affecting jobs remain explicit and confirmed.

## First Use

Use this flow when checking a new computer, VISA runtime, connection, or power
supply setup.

1. Confirm the supply and connected DUT are safe to query.
2. Open the Powers Tool interface using either the browser WebUI launcher or
   `Powers Tool.exe`. You do not need to run both.
3. Click `Scan Device`.
4. Select the intended live resource or copy it into `VISA resource`.
5. Click Start Monitor in Live Data to confirm read-only communication and channel state.
6. Review model identity, output state, programmed setpoints, and protection
   state before running any output-affecting command.
7. Use Basic command or the advanced command rail only after the target channel
   and setpoints are known safe.

Do not guess a resource when more than one instrument may be connected.

## Resource Scanning

`Scan Device` runs the WebUI resource discovery job with live-resource filtering
enabled. It is intended to show resources that currently answer, not stale VISA
cache entries.

### Scan results

1. Scanning lists responding instruments without selecting a new target. Select the intended live resource to copy its address to VISA resource.
2. That selection runs a read-only identity job to evaluate exact Product live support.
3. Selecting another live resource runs the same evaluation again.

The evaluation does not enable output, change settings, or require real-write authorization. You may also type a known operator-provided VISA resource.

### Instrument identity and expected model

Device options includes execution mode and, in Real mode, Expected model.

| Option | Behavior |
| --- | --- |
| Auto-detect | Recommended for normal live use. The connected instrument IDN determines the actual model. |
| `Require <model>` | Frontend capability planning and expected-model guard. The connected `*IDN?` model must match before setup or write SCPI; the selection does not force that model's driver. |

The Supported devices button to the left of the gear icon opens a read-only two-column list (Model and Connections) of Product-open connections. It opens on the current Device options backend; its System VISA / PyVISA-py buttons switch only which backend you are viewing and do not change the Device options backend used for jobs. There is no vendor column and no expandable command or feature detail.

The Device / Resource summary joins the execution mode, VISA resource, detected model, expected-model guard (`Auto-detect` or `Require <model>`), and the evaluated transport/backend scope with ` / ` separators; before evaluation the last segment reports that the scope is not evaluated.

- The model dropdown uses Core Product-active metadata; see [Supported Models](../core/supported-models.md) for exact connections and backends.
- Auto-detect may use available detected live model metadata, but frontend state never overrides the Core IDN-selected driver. Unsupported direct model submissions are rejected.
- After successful read-only evaluation of a Product-open scope, the summary shows detected transport/backend without command-count statistics.
- Diagnostics may show pending commands but cannot enable them. Changing Expected model only updates planning guidance; it does not rewrite the detected model or scope. WebUI has no validation mode.

### VISA backend

Select VISA Backend in Device options.

| Backend | Behavior |
| --- | --- |
| System VISA (default) | Requires installed vendor/system VISA runtime; explicitly uses IVI. Loading fails without automatic fallback to PyVISA-py, even if `PYVISA_LIBRARY` selects another backend. |
| PyVISA-py | Included; only E36312A and EDU36311A over TCPIP + `@py` have exact Product-open scopes. USB + `@py` and unverified features remain closed. |

All Real commands, Scan Device, Identify, and Live Data use the same selection. Simulate and Dry-run do not use a real backend.

### Changing the backend

Switching is blocked while a job is unfinished. Live Data monitoring and the one-shot post-command Live Data refresh must stop and finish cleanup first; there is no separate Preview control to stop. (Preview restore plan is a different, read-only Snapshot action.)

| After switching | Items |
| --- | --- |
| Cleared | Old scan, detected identity, live samples, exact support, current Workspace results. |
| Retained | VISA resource, Expected model, serial settings, command drafts, Job History. |
| Repeated | Read-only identity evaluation. |

Real write authorization is revoked; enable it explicitly after checking the new connection.

Backend loading, Scan, or Identify success does not grant Product support. Supported devices shows Product-open Model / Connections rows for the backend being viewed rather than reusing the System VISA list, and viewing the other backend there does not switch the Device options backend. Each command and feature still requires exact support.

### Unresolved instruments and missing resources

If identity succeeds for an unknown or de-scoped instrument, the WebUI shows
that no Product-open live scope could be resolved instead of showing an
unevaluated state. Normal model-aware live commands remain disabled, and an
`Expected model` mismatch still fails the diagnostic.

If no live resource appears, check instrument power, cabling, VISA driver
visibility, and whether another program is holding the instrument.

## RS-232 / ASRL Serial Controls

For Product-open RS-232 / ASRL operation, Device options provides optional
serial overrides. Current Product LIVE ASRL scopes include E3646A and PSM-2010
with system VISA; see [Supported Models](../core/supported-models.md) for the
exact command scope.

The Device options serial controls are summarized below. Leave a field blank to keep its current VISA or Connection Expert setting; enter an override only when the instrument setup requires it.

| Setting | Behavior |
| --- | --- |
| `Baud rate`, `Data bits`, `Parity`, `Stop bits`, `Flow control` | Optional serial overrides. |
| `Read termination`, `Write termination` | Accept `CR`, `LF`, `CRLF`, and `NONE`; `NONE`, blank, or omitted does not override the termination setting. |
| `Serial remote`, `Local on close` | Affect remote/local state where supported; use only when the procedure requires that change. |

For E3646A, the documented factory example is 9600 baud, 8 data bits, none parity, 2 stop bits, and DTR/DSR handshake, but the actual front-panel settings may differ. Do not assume those values apply to PSM-2010; use the actual instrument and VISA configuration.

## Live Data

Live Data is a read-only monitor. Use Start Monitor to begin monitoring and Stop Monitor to stop it. It reads the selected resource on an
interval, updates channel cards, and shows WebUI, command, and live monitor
state.

Use Live Data before output commands to confirm:

- the expected model answered;
- measured voltage/current look plausible;
- programmed setpoints are understood;
- output state is known;
- OVP/OCP trip state is visible when supported.

### Refresh and model-specific information

Live Data may refresh once after successful real hardware commands. It remains
read-only and should be treated as the source of displayed instrument state.
For PSM-2010, the CH1 card also shows the current actual LOW/HIGH output range
as a read-only badge. It shows `--` when the range is unknown or not yet
available; other models do not show this badge.

## Basic Commands

The Basic command panel is for common per-channel setpoint and output actions.

### Setting voltage and current

Voltage and Current fields are blankable. Blank fields are omitted and left
unchanged by Core. To set both, fill both fields and click `Set` for the
channel.

### Output controls and write authorization

Output controls show the next action from fresh Live Data.

| Latest output state | Button |
| --- | --- |
| OFF or unknown | Turn on |
| ON | Turn off |

A lit control means the latest Live Data reports ON. **An unlit control is not confirmation of OFF unless Live Data is fresh.**

#### Real hardware write authorization

- In Real mode, `Enable real hardware writes for this resource` is enabled and selected by default whenever a non-blank VISA resource is present.
- Clear the checkbox in Device options to disable writes for the current resource and identity context.
- Selecting or typing another resource, changing Expected model, detecting a different model, or returning to Real mode creates a new context with writes enabled by default.
- With no resource, the checkbox is disabled and no write authorization exists.

The Device / Resource header shows `Real · Writes locked` or `Real · Writes enabled`. This is a status indicator, not a control.

### E3646A global output

E3646A does not support independent CH1 or CH2 output switching. Their output
controls show `Controlled by ALL`; use the ALL control to turn both channels on
or off together. CH1 and CH2 Voltage, Current, and Set controls remain
independent.

### Before enabling output

Before enabling output:

1. Confirm the selected channel.
2. Set a safe current limit and voltage.
3. Confirm the values through Live Data or readback.
4. Enable output only when the connected DUT can tolerate the request.

## Advanced Commands

Use Show more commands for the command rail and generated form.

| Command category | Purpose |
| --- | --- |
| Output | Setpoints and output control. |
| Output Workflows | Ramp, Ramp List, and Sequence workflows. |
| Protection | Protection settings and status. |
| Trigger | Trigger and LIST workflows. |
| Snapshot | Capture and restore state. |
| Advanced Diagnostics | Instrument identity, capabilities, and errors. |

### Output, protection, and trigger commands

The commands below are visible in the rail but are not covered by the Basic
command panel or the workflow sections. Output-affecting commands require
real-write authorization in Real mode, and exact model/connection support
still applies.

| Command | Purpose and precautions |
| --- | --- |
| Apply | Writes the Voltage and Current setpoints and enables output. Output stays ON after normal completion; turn it off explicitly when finished. |
| Safe off | Disables the selected output, or every output for `all`, then reads back each output state. Setpoints and protection settings are not changed. |
| Cycle output | Turns the selected output on, waits for Duration, then turns it off. An optional finished pulse is available on supported models. Confirm the DUT can tolerate the on-time. |
| Smoke output | Guarded output diagnostic for one channel: writes the Current limit and Voltage, enables output for Duration, measures voltage and current, then turns output off and reads back its state. It really energizes the output, so use low, safe Voltage/Current values for the connected DUT and check the form values instead of assuming the defaults are safe. |
| Set protection | Sets OVP voltage and, where supported, OCP on/off, delay, and delay trigger for the selected channel or `all`. It does not clear an existing protection latch; use Clear protection for that after the cause is understood. |
| Trigger status | Read-only query of rear pins, trigger source, and STEP/LIST state. It does not modify instrument settings. |
| Trigger pulse | Configures the selected rear pins as trigger outputs and emits a BUS trigger pulse (E36312A only). The global `*TRG` may also fire other armed BUS triggers; rear pins are not output channels. |
| Trigger fire | Sends `*TRG` to already armed BUS triggers; see the Trigger And Pulse Workflows section for Wait complete rules. |
| Trigger abort | Aborts Trigger/LIST execution for the selected channel or `all`. It does not turn outputs off. |

### Availability and required fields

The form is generated from WebUI command metadata. Required fields must be
filled before Run. Disabled commands or controls indicate unsupported model,
mode, or WebUI scope.

Disabled-command explanations are intentional feature-lock guidance, not random
UI failures. Product LIVE support is exact by detected model, command,
transport, and backend. A read-only, output, protection, or trigger feature
family does not mean every command in that family is product-open; missing and
pending scopes fail closed. E3646A product LIVE remains ASRL / RS-232 + system
VISA only, and its software `ramp-list` and step-limited `sequence` are not
native LIST.

Sequence actions and Trigger Step/List sources also have exact feature status.
A Product-open command does not automatically open a future action
or source that lacks metadata. The browser may display this additive inventory,
but Core validates the actual request and keeps missing or pending features
closed in normal Product mode.

### Understanding disabled commands

The command rail omits repeated positive live-support labels for commands that
are available. Disabled, pending, model-unsupported, unresolved, missing exact
scope, and `Connection scope not evaluated` reasons remain visible. Pending
commands remain disabled; pending means the instrument profile recognizes the
command but the exact connection/backend evidence is not Product-open. These
browser states are guidance only. Core repeats the exact policy check for every
submitted live job, including direct or stale API requests.

Offline-only utilities are not identity/status diagnostics and are not shown
as Product-open live commands.

The WebUI is product-only. It does not offer a validation override, and raw
job submissions cannot use one to turn pending evidence into normal product
support.

### Protection And Diagnostics

| Command or workflow | Purpose and precautions |
| --- | --- |
| Clear protection | Acts on OVP/OCP protection state. Use only after the cause of a trip is understood. |
| Clear Status / Errors | Clears instrument status/error state, not OVP/OCP protection latches. |
| Get capabilities | Inspect instrument capabilities. |
| Read device information | Inspect instrument identity. |
| Read errors | Read the error queue; returned entries are removed from the queue. |

Advanced Diagnostics commands are inspection/diagnostic tools, not output workflows.

#### Snapshot and Restore

Create snapshot captures instrument state. Restore snapshot can reapply saved setpoints, output state, and protection state. Preview restore plan shows the restore steps without opening VISA, locking hardware, or changing the instrument.

**Safety:** Inspect the selected snapshot and use Dry-run first when practical.

### Trigger And Pulse Workflows

Trigger and LIST controls require exact model/connection support.

| Trigger condition | Behavior |
| --- | --- |
| Immediate | Trigger Step/List starts when `INIT` is sent; Fire now is not used. |
| BUS + Wait complete | Requires Fire now in the same command. |
| LIST continues asynchronously | Requires Leave configured so active Trigger/LIST configuration is not restored during execution. |

#### Completion pulses

- Completion-pulse controls and the Sequence Trigger pulse action can temporarily change trigger/rear-pin configuration.
- Rear pulse pins are not output channels.
- Supported pulse workflows are E36312A-only.

**Safety:** On E36312A, Trigger fire sends instrument-wide `*TRG`. Global `*TRG` may also affect other armed BUS-triggered behavior. Use pulse options only when the surrounding trigger state is understood.

### Output Workflow State

#### Output enabling

| Workflow | Output-enable control |
| --- | --- |
| Ramp | Enable output |
| Ramp List | Auto-enable output for each channel |

- Selected: the workflow stages the required initial setpoint before enabling output.
- Not selected: the prior output state is preserved.

**Safety:** Normal completion leaves outputs enabled by the workflow ON. Turn them off explicitly when the test is finished.

#### Loop execution

Ramp, Ramp List, and Sequence provide an Enable loop checkbox.

| Enable loop | Loop count | Total executions |
| --- | --- | --- |
| Off | Hidden | 1 |
| On | Inline field, 2–10,000 | Specified count |

Loop count is the total number of workflow executions, not additional repeats. Ramp and Ramp List offer Loop complete in Pulse timing only while Loop is enabled.

#### Ramp channel selection

- Channel follows the selected or detected model and lists each channel, supported channel combinations, and All for multi-channel models.
- Selected channels share the same current and voltage settings and advance in lockstep. A voltage step completes only after every selected channel succeeds.
- A channel combination or All shows a full-width note below Channel and Current explaining this behavior. The note is absent for a single channel, without leaving an empty row.

#### Ramp List channels

- Each Segment has its own channel-combination selector. All is written as an explicit channel list.
- Multi-channel Segments advance in lockstep. Progress and pulses count one logical voltage step rather than one action per channel.
- Pulse trigger channels are selected internally.

**E3646A:** With Auto-enable output for each channel selected, Ramp List pre-stages the first safe setpoint for every channel used in the list before enabling global output once.

#### JSON Load/Save

Use the following controls for repeatable workflows.

| Workspace | Load | Save |
| --- | --- | --- |
| Ramp List | Load Ramp List (v2–v5) | Save Ramp List (v5) |
| Sequence | Load Sequence | Save Sequence (v2) |
| Trigger List | Load Trigger List | Save Trigger List |
| Snapshot | Load Snapshot | Save Snapshot |

Ramp List and Sequence save explicit `loop_count` values, including 1.

**Privacy:** Keep saved files free of private lab resource strings unless intentionally local-only.

## Job Results

Submitted commands appear in `Job Result`. Select a job to inspect its state
and raw JSON in `Result Detail`.

Typical raw job states include `accepted`, `started`, `progress`, `finished`,
`failed`, `cancel_requested`, and `cancelled`. A failed job should include a message in the
result payload.

### Execution modes

Use Device options to select Simulate or Dry-run for no-hardware work.

| Mode | Planning selection |
| --- | --- |
| Simulate | Physical planning model only |
| Dry-run | Physical planning model or planning profile |

Both modes disable VISA resource, scanning, serial controls, and Live Data. Neither opens or locks real hardware.

Simulate executes supported commands and retains each model's simulated settings and output state across jobs in the same WebUI runtime. Basic controls show simulated readback after a supported job completes. Dry-run only plans commands and leaves that state unchanged. Restarting the WebUI backend resets the simulator. Simulated measurements use a simplified deterministic load, not a physical instrument.

### Safety and result validation

- For live raw API jobs, the optional `runtime.expected_model_id` guard is checked after manufacturer-plus-model IDN resolution. A mismatch fails before setup or write SCPI.
- The browser learns live model support from scan/job IDN metadata. Fake resource strings do not imply a model.
- Browser disabled or hidden state is not the safety boundary: the WebUI backend and Core reject direct `/api/jobs` submissions for unsupported models, commands, or modes.

### JSON files and results

Use the workspace Load/Save controls for repeatable workflows. JSON values must have the required types; for example, the string `"false"` is not a boolean. A snapshot must have the supported document version, identity, and complete channel records before it can be restored. Review the job error message if a file or request is rejected.

## Stop And Cancel

After a refresh in the same tab, you can track or stop the original Real or Simulate Ramp, Ramp List, or Sequence if session storage is available and the server has not restarted. The page defaults to Real without restoring write authorization, resubmitting the job, or starting monitoring.

Use Stop for Ramp, Ramp List, or Sequence. When Stopping... is displayed, allow cleanup to finish.

If a job has not started, cancel can finish quickly. If a real hardware job is
already executing, cancellation is cooperative: the WebUI requests cancellation
and waits for Core cleanup to finish.

**Safety:** Do not close the browser or kill the process to interrupt normal cleanup unless
there is an external safety reason. Cleanup and release/local behavior belong
to Core and may take time.

`Quit` requests cancellation of active WebUI work, including Live Data, and
waits for normal cleanup before stopping the local server. If shutdown cannot
finish before its timeout, the launcher stays open and reports `Shutdown
incomplete` so you can resolve the problem and try again.

## Common Problems

### The page does not load

Confirm the server is still running and open:

```text
http://127.0.0.1:7999/
```

Check the URL shown by the launcher because automatic startup may have selected
a port other than `7999`.

### The launcher says the port is already in use

The launcher never opens the service that already owns a candidate port.
Default automatic startup skips address-in-use candidates and candidates Windows
refuses to bind. A fixed `--port` that cannot be bound exits without choosing
another port. If the manual fallback window is open, choose another port or stop
the service that owns the selected port, then click `Start` again.

If the launcher reports that access to bind the port was denied, Windows is
refusing that specific port, which happens for ports inside a reserved or
excluded local TCP port range. Choose a different port, or have an administrator
release the port range.

### Scan Device finds nothing

Check that:

- the instrument is powered on;
- USB, LAN, or applicable ASRL/RS-232 is connected;
- the VISA driver can see the instrument;
- no other program is holding the resource;
- the correct backend is available on this PC.

You can still type a known VISA resource manually.

### Run is blocked

Read the visible validation message and Result Detail. Common causes are a
missing resource, missing required command field, unsupported model or exact connection scope,
unsafe setpoint, or missing write authorization/required confirmation for real
output-affecting commands.
Selecting an expected model does not unlock disabled commands; it only plans
no-hardware requests or guards a live command against the connected `*IDN?`
model.

### Output buttons do not look current

Start or refresh Live Data. The WebUI avoids displaying stale output state as
fresh truth.

### A command appears busy

Real hardware commands are serialized by the WebUI hardware lock. Wait for the
current command and cleanup to finish, or cancel only when that is the intended
operator action.

### Live Data reports stale or error state

Check the resource, connection, and whether another command owns hardware I/O.
Live Data does not override real command execution.

## Operator Safety Notes

- Use read-only Live Data before output-affecting commands.
- Keep first live checks low voltage/current and explicit channel.
- Confirm current limit before enabling output.
- Treat `channel all` as a deliberate multi-channel action.
- Do not clear protection until the cause of the trip is understood.
- Treat trigger and LIST workflows as advanced operations.
- Stop or turn output off before disconnecting the DUT when practical.

## More Product Documentation

- [Supported Models](../core/supported-models.md): the current Product support
  matrix and model-specific limits.
