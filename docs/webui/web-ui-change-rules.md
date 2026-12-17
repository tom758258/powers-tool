# WebUI Change Rules

This document is the maintainer and agent-facing working contract for WebUI
polish and reorganization work. It is not an operator guide. It exists to let
UI work move quickly without damaging power-supply, SCPI, VISA, job, live-data,
or cleanup behavior underneath.

Read this file before changing WebUI code. Also read `AGENTS.md`, the WebUI
README, and the current task context.

## Goal

Improve the browser UI only:

- Make the existing WebUI clearer, denser, more polished, or easier to use.
- Preserve the current Core runtime behavior and browser API contracts.
- Leave SCPI, VISA, output, trigger, protection, sequence, snapshot, live-data,
  cancellation, and cleanup behavior untouched unless the user explicitly asks
  for a backend change and confirms the risk.

Assume connected supported power supplies are real hardware. A UI mistake can
set the wrong voltage/current, enable the wrong output, clear the wrong
protection state, or launch a risky workflow, so treat non-visual changes as
high risk.

## Files You May Change For UI Polish

Normal WebUI frontend work is contained under
`src/powers_tool_webui/static/`. This includes the maintained static HTML, CSS,
and browser JavaScript presentation modules, including modules such as
`command-params.js`, `dom_i18n.js`, and `theme_ui.js` when their presentation
responsibilities are in scope. File location does not make a behavioral change
presentation-only. Changes within this directory must still preserve the API,
execution, instrument-safety, job, Live Data, and cleanup boundaries below.

Generated Help files under `src/powers_tool_webui/static/help/` are runtime
outputs. Maintain canonical Markdown at its owning locations under
`docs/webui/` and `docs/core/`, and maintain shared Help presentation sources
under `docs/help/`. Follow [`docs/help/README.md`](../help/README.md) for
generation and synchronization; do not edit generated HTML by hand.

Optional, only when a stable UI contract changes or a new public behavior needs
coverage:

- `tests/webui/test_webui_*.py`
- `tests/webui/_webui_*.py`
- `tests/webui/conftest.py`

Optional documentation updates, when a stable UI contract or operator-visible
behavior changes:

- `docs/webui/README.md` and `docs/webui/README.zh-TW.md` (keep the English and
  Traditional Chinese versions semantically aligned and update both together)
- `docs/webui/USER_GUIDE.md` and `docs/webui/USER_GUIDE.zh-TW.md` (same
  bilingual rule)
- `docs/webui/localization-contract.md` when labels, catalog namespaces,
  terminology, or presentation surfaces change
- `docs/webui/web-ui-change-rules.md`

When a `USER_GUIDE` source changes, regenerate the bundled offline Help with
the existing generator and synchronize the generated assets, following
[`docs/help/README.md`](../help/README.md). Do not edit generated Help HTML by
hand.

Keep edits surgical. Do not touch unrelated files.

## Files And Behavior You Must Not Change

Do not change Core, CLI, package metadata, or WebUI backend behavior for a
visual UI task:

- `src/powers_tool_core/**`
- `src/powers_tool_cli/**`
- `pyproject.toml`
- Backend behavior in `src/powers_tool_webui/app.py`,
  `commands.py`, `jobs.py`, or `server.py`

Do not change any SCPI, VISA, output, trigger, protection, timeout, live-data,
or cleanup behavior. Specifically do not change:

- SCPI commands or command ordering.
- VISA backend, resource selection, or timeout behavior.
- Output-on, output-off, safe-off, apply, set, ramp, ramp-list, trigger, LIST,
  protection, clear, restore, snapshot, or sequence semantics.
- Safety-config interpretation or official rating limits.
- Hardware-lock behavior and real-job serialization.
- Live Data polling interval, hardware read path, stale/error semantics, or
  post-command refresh behavior.
- Cancellation, stop, release/local, close, and cleanup order.
- JSON success/error envelopes, job status values, or event stream semantics.

If a UI idea seems to require any of the above, stop and write the requested
backend/API change as a proposal instead of implementing it.

## Current WebUI Shape

Before running the developer commands below, use the root
[README Install guide](../../README.md#install) to prepare the locked
development environment from the repository root:

```powershell
uv sync --all-extras --locked --link-mode=copy
```

Developer runtime entry point:

```powershell
uv run python -m powers_tool_webui.server --host 127.0.0.1 --port 7999
```

Local URL:

```text
http://127.0.0.1:7999/
```

The WebUI is an instrument control dashboard:

- Backend: FastAPI/Uvicorn in `src/powers_tool_webui/app.py`.
- Browser frontend: static HTML/CSS/JavaScript in
  `src/powers_tool_webui/static/`.
- The browser WebUI itself has no Node build step or frontend package manager.
- The separate Electron Desktop shell is under `desktop/` and uses npm for
  source-mode development and Windows packaging.
- No external CDN dependency.
- No framework migration unless explicitly approved by the user.

### Module ownership boundaries

The per-module responsibility table is maintained in the
[WebUI README](README.md#frontend-module-ownership); do not duplicate it here.
The boundaries that table does not express, and that UI work must preserve:

- Pure modules must not access the DOM, fetch, EventSource, or mutable
  application state: `execution-context.js` (execution/workspace context and
  workspace-result entry/lookup), `electrical.js` (electrical input-constraint
  calculation), `ramp-list.js`, `trigger-list.js`, and `snapshot-restore.js`
  (document materialization/validation), and `sequence.js` (document
  normalization/serialization through explicit action-schema dependencies).
- `command-catalog.js` owns command categories, category labels, and
  catalog-key assembly for command names/descriptions; `command-params.js`
  owns parameter descriptor definitions. Neither defines backend command
  admission or Product policy.
- `command-form.js` owns fixed Output and Trigger parameter descriptors,
  shared command-form DOM primitives, guidance, accessibility help, parameter
  notes, and payload assembly (`runtimePayload`); it receives command metadata
  and guard functions explicitly from `app.js`.
- `api.js` is the shared JSON HTTP boundary; `state.js` holds only initial
  page-local state; `device-resource.js` owns Device/Resource and
  execution-mode controls, including the Supported devices panel.
- `dom_i18n.js` applies catalog translations to static DOM bindings; locale
  selection and catalog lookup stay in `locale_ui.js` / `i18n.js` and the
  `locale_en.js` / `locale_zh_tw.js` catalogs. `theme_ui.js` owns theme
  preference validation/persistence and presentation, not locale selection.
- `results.js`, `jobs.js`, `live-data.js`, `json-files.js`,
  `basic-controls.js`, `command-support.js`, and `workflows.js` keep their
  README-table responsibilities and receive state/callbacks explicitly;
  Basic Job submission remains in `app.js`, and `workflows.js` must not create
  Core requests or change workflow admission, safety, or cleanup semantics.
- `app.js` owns the DOM/state adapters, workspace cache mutation, rendering,
  and job lifecycle. `index.html` loads it as the sole native module bootstrap;
  it imports helper modules through explicit relative module dependencies.

## API Contract To Preserve

Do not rename, remove, or repurpose these endpoints:

- `GET /`
- `GET /help/` and `GET /help/*` (bundled Help pages and assets)
- `GET /static/*` (bundled static assets)
- `GET /api/health`
- `GET /api/commands`
- `POST /api/jobs`
- `GET /api/jobs/{job_id}`
- `POST /api/jobs/{job_id}/cancel`
- `GET /api/events?job_id=...`
- `POST /api/live`
- `POST /api/live/{job_id}/stop`
- `GET /api/live/{job_id}/events`

The FastAPI interactive documentation routes are intentionally not provided:
`/docs`, `/redoc`, and `/openapi.json` return HTTP 404. Do not re-enable them
as part of UI work.

Do not change request payload names unless the backend, tests, and docs are
intentionally changed together by a separate approved backend task. The
browser assembles job/live payloads in `runtimePayload` in
`command-form.js`, not in `app.js`.

Important payload fields currently sent by the UI, by layer:

- Top level (`POST /api/jobs`): `command`, `runtime`, `parameters`, and
  optional `artifacts` (empty object or `null`).
- `runtime`: `resource`, `resource_alias`, `safety_config`, `simulate`,
  `dry_run`, `backend`, `timeout_ms` (default `5000`; the browser Real payload
  sends `5000` and `safety_config: null` explicitly), `log_scpi`, `confirm`
  (the page-local real-write authorization state), `serial_options`,
  `serial_remote`, `serial_local_on_close`, `planning_model_id`,
  `expected_model_id`, and `planning_profile_id`.
- `runtime.serial_options`: `baud_rate`, `data_bits`, `parity`, `stop_bits`,
  `flow_control`, `read_termination`, and `write_termination`; blank browser
  fields are omitted, and `serial_remote` / `serial_local_on_close` are sent
  only when checked.
- `parameters`: command-specific fields generated from `/api/commands`
  metadata and the parameter descriptors, such as `channel`, `voltage`,
  `current`, and workflow documents. There is no top-level `channel`,
  `voltage`, or `current` field.
- `POST /api/live`: `{ "runtime": { ... }, "parameters": { "interval_ms": ...
  } }`. The backend default interval is `1000` ms; the browser sends `5000`
  for Start Monitor polling and `1000` for the one-shot post-command refresh.

Simulate and Dry-run runtime payloads contain only the mode flags,
`confirm: false`, and the planning identity; they omit resource, backend,
timeout, serial settings, and the expected-model guard.

The UI must continue to use `/api/commands` as the source of truth for command
metadata, confirmation requirements, supported models, disabled commands,
parameter names, and generated forms. Do not invent command or parameter
options in the frontend.

## DOM And Form Contract To Preserve

You may reorganize layout and visual grouping, but preserve functional IDs,
`name` attributes, and `data-*` attributes unless the stable UI contract
changes. Only update static tests for stable contracts; do not lock CSS colors,
layout measurements, helper function names, local JavaScript variable names, or
panel copy as a substitute for behavioral coverage. See the root
[Testing Guidelines](../testing-guidelines.md).

Important IDs include, grouped by area. This is the current `index.html` ID
set; renaming or removing any of them is a stable-contract change. There is no
`confirm` control: real-write authorization is the `real-write-enabled`
checkbox in Device options.

- Header: `theme-toggle`, `theme-toggle-label`, `locale-toggle`,
  `locale-toggle-label`, `help-link`
- Device / Resource: `device-resource-title`, `execution-mode-badge`,
  `device-resource-summary`, `supported-devices-toggle`,
  `supported-devices-panel`, `supported-devices-title`,
  `supported-devices-body`, `device-options-toggle`, `device-options-panel`,
  `execution-mode-control`, `execution-mode-help`, `visa-backend`,
  `identity-model-label`, `expected-model-id`, `identity-model-help`,
  `real-write-authorization`, `real-write-enabled`, `serial-baud-rate`,
  `serial-data-bits`, `serial-parity`, `serial-stop-bits`,
  `serial-flow-control`, `serial-read-termination`, `serial-write-termination`,
  `serial-remote`, `serial-local-on-close`, `toggle-device-resource`,
  `device-resource-body`, `resource`, `resource-select`, `scan`
- Live Data: `live-start`, `server-state`, `device-state`, `live-state`,
  `live-cards`
- Basic command: `basic-command`, `basic-output-all-header-slot`,
  `basic-output-all`, `advanced-command-toggle`, `basic-command-status`,
  `basic-output-capability-status`, `e3646a-global-output-description`,
  `basic-voltage-1`, `basic-current-1`, `basic-voltage-2`, `basic-current-2`,
  `basic-voltage-3`, `basic-current-3`
- Advanced commands and workspace: `advanced-commands`, `command-filter`,
  `command-categories`, `command-list`, `selected-command`,
  `command-description`, `run`, `command-guidance`, `command-form`,
  `workspace-summary-content`
- Job Result and Result Detail: `job-result-panel`, `job-result-clear`,
  `job-result-toggle`, `job-history`, `result-panel`, `result-toggle`, `result`

Important `data-*` attributes include `data-basic-channel`, `data-basic-output`,
`data-basic-all-output`, `data-basic-set`, `data-basic-voltage`,
`data-basic-current`, `data-basic-output-status`, `data-basic-output-info`,
`data-channel-card`, `data-support-backend`, and
`data-clear-protection-channel`. The localization binding attributes
`data-i18n`, `data-i18n-aria-label`, `data-i18n-placeholder`, and
`data-i18n-title` (plus the dynamic `data-i18n-param`, `data-i18n-option`,
`data-i18n-loop`, and `data-workflow-i18n` bindings generated by the form and
workflow editors) are part of the localization contract and must not be
renamed without updating the catalog binding code and tests together.

Hidden controls must not submit stale values. Disabled and unavailable states
must stay visible enough for operators to understand why an action is blocked.

## Behavior That Must Stay True

The UI may look different, but these behaviors must remain true:

- Health loads from `GET /api/health` and reports hardware-lock state.
- Command metadata loads from `GET /api/commands`.
- Scan Device submits the `list-resources` command through `POST /api/jobs`
  with `live_only: true`.
- Selecting a live resource copies it into the VISA resource input.
- The command rail hides CLI-only, debug, live-data internal, and unsupported
  commands while preserving direct backend rejection for invalid submissions.
- The Basic command panel omits blank Voltage/Current values instead of
  sending them as setpoints.
- Basic output buttons represent fresh Live Data output state; unknown/off is
  not displayed as confirmed ON.
- Output-affecting commands require page-local real-write authorization for
  the current Real resource. The browser uses command `requires_confirm`
  metadata and does not maintain an independent mutating-command list.
- Simulate and Dry-run are no-hardware modes: their runtime payloads never
  include a VISA resource, serial settings, expected identity, or confirmation.
- Live Data is Real-mode only; `/api/live` rejects simulate and dry-run.
- Real hardware jobs are serialized by the WebUI hardware lock.
- Simulate, dry-run, offline metadata commands, and live-data jobs do not
  occupy the real hardware command lock.
- Cancelling an executing job uses the job cancellation path and does not
  directly close VISA resources from the browser.
- Job updates are streamed through `GET /api/events?job_id=...` and shown in
  Job Result / Result Detail.
- Live Data starts through `POST /api/live` and streams through
  `GET /api/live/{job_id}/events`.
- Live Data can be stopped through `POST /api/live/{job_id}/stop`.
- Live Data reads are read-only and must not overlap real hardware command I/O.
- Fresh Live Data can repair model support cache for the selected resource;
  unknown/stale data must not invent support.
- Fresh channel trip state adds a soft guard for direct output commands on that
  channel; safe/off and recovery commands remain available.
- Advanced command forms keep generated controls, JSON Load/Save workspaces,
  Sequence limits, Ramp List limits, Trigger List channel workspaces, and pulse
  option rules aligned with Core command metadata.
- Rear digital pulse controls remain separate from output channels and
  E36312A-only where applicable.
- Execution mode is page-local, always reloads in Real, and is locked while a
  job or real submission is unfinished; mode, identity, and write
  authorization are never persisted in browser storage.
- Write authorization is page-local and context-scoped: a non-blank Real
  resource enables it by default for that resource/expected-model/detected
  context, unchecking disables it for that unchanged context, a new context
  re-enables it by default, and a backend switch revokes it until the operator
  enables it again. There is no per-command confirmation dialog; the browser
  sends the authorization state as `runtime.confirm`.
- Backend switching is blocked until active jobs, Live Data monitoring, and
  the one-shot post-command refresh finish; a successful switch clears
  detected identity, exact support, scans, live samples, and Workspace
  results, preserves resource/expected model/serial settings/drafts/Job
  History, and starts a read-only identity evaluation. Earlier backend
  generation callbacks must not update the current connection.
- The Supported devices panel is a read-only Model / Connections list that
  opens on the Device options backend; switching its System VISA / PyVISA-py
  view must not change the Device options backend or any job payload.
- Language switching is presentation-only and state-preserving (no reload, no
  HTTP request, no Job, no EventSource change); the Help link target follows
  the selected locale, and the Appearance control cycles System / Light /
  Dark with the stored preference shared with the Desktop shell.
- Simulate results may carry `result.simulation_panel`, presented as simulator
  state for the current backend `runtime_id` only; it must not be shown as
  confirmed physical state, and simulator readback from an earlier runtime
  must not be reused.
- Ramp, Ramp List, and Sequence Run is a state machine (`Run`, `Starting...`,
  red `Stop`, `Stopping...`, then `Run` only after the terminal SSE event);
  Stop means stop the workflow and safely turn all outputs off, and command
  switching and Live Data hardware access stay blocked during cleanup.

## Visual Design Boundaries

Allowed:

- Improve layout, grouping, spacing, colors, typography, responsive behavior,
  focus states, disabled states, and status readability.
- Reword visible labels when the meaning stays identical.
- Add static helper text only when it reduces operational ambiguity.
- Add purely client-side affordances such as tabs, collapsible panels, badges,
  warnings, summaries, or filters.
- Add small CSS-only motion if it does not distract from instrument safety.

Avoid:

- Marketing-style landing pages. The first screen should remain the usable
  control console.
- Decorative changes that make controls harder to scan.
- Hidden controls that still submit stale values.
- Extra network dependencies.
- A frontend build chain.
- Broad rewrites of `app.js` or its small helper modules when a small change is enough.

For this project, clarity beats spectacle. The UI should feel like a power
supply control console: readable, calm, direct, and hard to misuse.

## When To Ask Before Continuing

Ask the user before implementing if the request requires:

- New backend endpoints.
- New payload fields.
- New commands or command groups.
- New model support or capability rules.
- Any change to SCPI, VISA, output state, trigger timing, LIST behavior,
  timeout, cleanup, stop, release/local, protection, or safety behavior.
- A new dependency, frontend framework, build tool, icon package, charting
  library, or CDN.
- Removing an existing control.
- Changing what Run, Scan Device, Live Data, Cancel, or Basic output controls
  do.

If unsure whether a change is visual or behavioral, treat it as behavioral and
ask.

## Required Checks Before Completion

Run the narrowest relevant checks first:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\webui -q -p no:cacheprovider
```

If WebUI JavaScript changed, also run:

```powershell
git ls-files 'src/powers_tool_webui/static/*.js' |
    ForEach-Object {
        node --check $_
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
    }
```

Module ownership boundaries are stated under
[Current WebUI Shape](#current-webui-shape) above and in the WebUI README
module table; they are reference material, not a check step.

When practical, run broader no-hardware checks:

```powershell
uv run python -m pytest tests -q -p no:cacheprovider
```

If the local environment lacks dependencies, say exactly what could not run and
why. Do not claim validation that did not happen.

## Manual UI Smoke Checklist

If you can run the app locally, verify:

- The page loads at `http://127.0.0.1:7999/`.
- No browser console errors appear on first load.
- Scan Device updates the live resource selector or reports no live resources
  cleanly.
- Selecting a live resource fills the VISA resource input.
- Basic Voltage/Current blank fields are omitted from setpoint payloads.
- Basic output buttons show the next action (`Turn on` / `Turn off`, ALL:
  `Turn all on` / `Turn all off`); an unknown channel state still shows
  `Turn on`, with the unknown state stated in the button's `aria-label` (and
  `title`, unless an unsupported, locked, or action status replaces it), no
  `UNKNOWN` badge, and is not presented as confirmed OFF. The ALL control
  shows `Turn all on` unless every supported output is known ON.
- Real-write authorization: with a non-blank resource it is enabled by
  default, unchecking it in Device options blocks output-affecting real
  commands for that context, and there is no per-command confirmation dialog.
- Execution mode reloads in Real; Simulate and Dry-run disable resource,
  scan, serial, and Live Data controls.
- Backend switching is blocked while work is unfinished; after a switch,
  write authorization is locked until re-enabled, and the Supported devices
  panel view switch does not change the Device options backend.
- Supported devices shows only Model / Connections rows for the viewed
  backend, with no vendor column or expandable details.
- Language switching updates labels and the Help target without reloading or
  losing form/workflow state; Appearance cycles System / Light / Dark.
- Help opens the current locale (`/help/` or `/help/webui.zh-TW.html`).
- Command categories and filtering still expose supported WebUI commands.
- Generated forms show required, optional, and disabled fields clearly.
- Sequence, Ramp List, and Trigger List editors preserve Load/Save behavior.
- Live Data Start/Stop changes state without overlapping command execution.
- Job Result and Result Detail update after a simulated command.
- Mobile width around 390 px does not overlap text or controls.
- Desktop width around 1280 px remains dense but scannable.

Do not perform real-instrument output or trigger experiments unless the user
explicitly asks. If an instrument is connected and the user requests a smoke
test, start with read-only checks, then low voltage/current, explicit channel,
and output-off cleanup.

## Completion Summary

When finished, provide this short summary:

- Files changed.
- What visual/user workflow problem was addressed.
- Any behavior intentionally preserved.
- Tests and checks run, with pass/fail results.
- Manual UI checks run, with viewport notes if relevant.
- Any skipped validation and why.
- Any risk or follow-up that requires backend approval.
