# WebUI Localization Contract

## Purpose and Current Status

This document defines the maintained localization contract for the Powers Tool
browser WebUI. The supported locales are `en` and `zh-TW`. English is the
source and fallback locale, and localization is limited to presentation owned
by the browser WebUI.

The contract applies to catalogs, locale selection, DOM presentation, dynamic
browser-owned summaries, and state-preserving runtime switching. It does not
change Core, CLI, API, SCPI, VISA, transport, Product support, or diagnostic
behavior.

The CLI, Core, drivers, workflow file schemas, CSV, JSON, JSONL, logs, exported
artifacts, and raw diagnostics remain outside WebUI localization ownership.
Backend modules may provide presentation metadata or message sources, but Core
and backend data remain authoritative.

## Locale Resolution and User Interface

The maintained constants are:

```text
SOURCE_LOCALE = "en"
FALLBACK_LOCALE = "en"
SUPPORTED_LOCALES = ["en", "zh-TW"]
LOCALE_STORAGE_KEY = "powers-tool.webui.locale"
```

Initial locale resolution uses this precedence:

1. Use the saved locale only when the storage value is exactly `en` or
   `zh-TW`.
2. Otherwise select `zh-TW` when the browser language matches `zh-TW`, a
   `zh-TW-` prefix, `zh-Hant`, or a `zh-Hant-` prefix.
3. Use `en` for all other browser languages and saved values.

Saved-locale validation is exact and does not perform case folding, underscore
replacement, or permissive canonicalization. Browser-language matching is
case-insensitive and normalizes `_` to `-`. Other Chinese language tags do not
map to `zh-TW`.

Only the first non-empty entry of `navigator.languages` is considered (falling
back to `navigator.language` when the list is unavailable or empty). Later
entries are not consulted: a browser whose first language is French and second
is `zh-TW` therefore resolves to `en`, not `zh-TW`.

The upper-right of the main interface presents labeled Appearance and Language
controls. The Language control displays the current locale: `English` in
English and `繁體中文` in Traditional Chinese. Its accessible name describes the
destination locale. Switching takes effect immediately, updates the visible
locale name and `<html lang>`, and persists a manual selection when storage is
available. Storage read or write failures must not make the WebUI unusable.
The Appearance control displays the current System, Light, or Dark preference;
its accessible name and title describe the next preference in the cycle.

## Desktop and Help

The Electron Desktop shell presents the same localized WebUI and does not define
a separate Desktop locale system. The WebUI Help target follows the selected
locale. Help document localization comes from the maintained localized Markdown
Help sources, not from the WebUI JavaScript message catalog. Machine-facing
values and contracts remain unchanged.

## Ownership and Architecture Boundary

The browser owns presentation such as headings, labels, help text, option
display text, placeholders, titles, ARIA labels, empty states, known status and
summary text, and known browser-generated validation or error presentation.

Localization must never become an input to validation, authorization,
capability selection, identity selection, Product admission, support decisions,
or runtime behavior. It must not change:

- Real, Simulate, or Dry-run semantics or their separate identity slots;
- Expected Model, planning model, or planning profile semantics;
- fail-closed command admission, Product support, model lifecycle, or feature
  status;
- request and response schemas, command IDs, command values, Job behavior, or
  workflow document fields;
- Stop, safe-off, cleanup, local/release, Restore, SCPI, VISA, transport,
  backend, hardware-lock, evidence, or Product promotion boundaries.

`app.py`, `commands.py`, and `jobs.py` remain backend-owned. Only explicit
browser-facing presentation metadata or message sources are localized. Unknown
Core, backend, validation, VISA, SCPI, instrument, HTTP, support, admission,
and rejection details remain verbatim.

## Non-Translatable Machine Contracts

Display text may be translated, but these values must neither be translated
nor derived from translated text:

| Contract area | Protected values | Rule |
| --- | --- | --- |
| HTTP interface | Endpoints, methods, status codes | Preserve exactly; locale switching makes no request. |
| API schema | JSON keys, booleans, enum values, schema versions | Preserve exactly in payloads and logic. |
| Commands | Command IDs and command-count semantics | Translate labels and descriptions only. |
| Models and support | Model IDs, Product IDs, capability and support values | Keep authoritative raw values; never infer support from a label. |
| Planning | Planning model and profile IDs | Keep submitted and stored IDs unchanged. |
| Execution | `real`, `simulate`, `dry-run`, and runtime status values | Translate presentation only; compare canonical state. |
| Device communication | Transport/backend values, VISA resources, SCPI tokens | Preserve verbatim and never interpolate as HTML. |
| Electrical data | Channel values, units, and numeric values | Preserve values and units; translate surrounding labels only. |
| Forms and DOM | Form names/values, DOM IDs, and `data-*` values | Translate associated presentation nodes or safe attributes only. |
| Workflow documents | Paths, field names, enums, JSON structure, schema versions | Do not translate submitted, saved, previewed, or restored data. |
| Artifacts | CSV, JSON, JSONL, and machine-readable fields | Outside browser localization ownership. |
| Diagnostics | Unknown error, rejection, validation, support, HTTP, VISA, SCPI, and instrument text | Preserve original text as a visible fallback. |

## Catalog, Keys, Interpolation, and Fallback

Translation keys are semantic, stable, and independent of presentation wording.
Use dot-separated namespaces with lowercase `snake_case` segments. Do not use
complete English sentences, DOM IDs as the only meaning, array indexes, or
locale names in keys.

The maintained namespace families are the 27 families present in the committed
catalogs:

```text
accessibility.*
app.*
basic_controls.*
command.*
common.*
device.*
execution_mode.*
file.*
form.*
health.*
job.*
live_data.*
locale.*
ramp.*
ramp_list.*
resource.*
restore.*
result.*
sequence.*
serial.*
snapshot.*
status.*
support.*
supported_devices.*
theme.*
workflow.*
workspace.*
```

There is no `error.*` or `validation.*` family; known error and validation
presentation lives under the owning surface families above, and unknown raw
diagnostics remain verbatim.

Dynamic messages use named interpolation such as `{command}`, `{channel}`,
`{count}`, `{model}`, `{path}`, or `{status}`. Positional interpolation is not
allowed. Catalog strings and parameters are inserted as text with
`textContent`, explicit text nodes, or a fixed safe attribute; they must never
be executed or interpreted as HTML.

Lookup order is:

1. the selected locale key;
2. the English key;
3. an explicitly supplied raw fallback;
4. the semantic key as a diagnosable last resort.

The committed English and Traditional Chinese catalogs must have key parity.
An absent Traditional Chinese key falls back to English. An absent English key
is a catalog contract failure. Unknown semantic keys and unknown raw backend
details must remain diagnosable and must not be hidden or replaced by an empty
string.

## Current Traditional Chinese Terminology

The following terms are the maintained presentation choices. Canonical machine
values and technical tokens remain unchanged. The catalog is authoritative for
the current display value. Where a catalog string is exactly the term (apart
from capitalization or an interpolation placeholder), the Context column names
that key as the representative key to check the term against, and this table
must be updated when that key's value changes. Rows marked "no exact catalog
string" have no such key: the named key is only the closest current context in
which the term's translation appears inside a longer string, or, where the row
says so, the term does not currently appear as a display string at all. For
those rows the `zh-TW` column is the maintained translation to use when the
term appears, not a value read from the named key.

| English term | `zh-TW` display | Keep token | Context (representative key) |
| --- | --- | --- | --- |
| Real | 實機（Real） | Yes | Execution mode (`execution_mode.option.real`) |
| Simulate | 模擬（Simulate） | Yes | Execution mode (`execution_mode.option.simulate`) |
| Dry-run | Dry-run（規劃） | Yes | Execution mode (`execution_mode.option.dry_run`) |
| Device | 裝置 | No | Device identity and summary; no exact catalog string, closest context `device.heading` (Device / Resource) |
| Resource | 資源 | No | Workspace summary field (`workspace.field.resource`) |
| VISA Resource | VISA 資源 | Yes | Communication resource (`resource.visa_resource`) |
| Expected Model | 預期型號 | No | Real identity guard label (`device.identity.expected_model`) |
| Planning Model | 規劃型號 | No | Non-Real planning (`device.planning_model.value`) |
| Planning Profile | 規劃設定檔 | No | Dry-run planning (`device.planning_profile.value`) |
| Command | 指令 | No | Workspace summary field (`workspace.field.command`) |
| Parameter | 參數 | No | Command form; no exact catalog string, closest context `ramp.help.multi_channel` (Ramp parameters / Ramp 參數; individual labels are `form.field.*` keys) |
| Job | 作業 | No | Queued execution; no exact catalog string, closest context `job.result_heading` (Job Result) |
| Job History | 作業歷程 | No | History list under Job Result; no exact catalog string and the term does not currently appear as a display string (entries use `job.summary.*` keys) |
| Latest Successful Result | 最新成功結果 | No | Workspace latest-result heading (`workspace.latest_successful_result`) |
| Result Detail | 結果詳細資料 | No | Raw JSON detail heading (`result.detail_heading`) |
| Live Data | 即時資料 | No | Real-only monitoring (`live_data.heading`) |
| Basic command | 基本指令 | No | Direct controls heading (`basic_controls.heading`) |
| Ramp | 單段逐步輸出 | No | Workflow editor (`command.name.ramp`) |
| Ramp List | 多段逐步輸出 | No | Workflow editor (`command.name.ramp_list`) |
| Sequence | 序列 | No | Workflow editor (`command.name.sequence`) |
| Snapshot | 快照 | No | State capture (`command.category.artifact`) |
| Restore | 還原 | No | State restoration; no exact catalog string, closest context `command.name.restore_from_snapshot` (Restore snapshot) |
| Protection | 保護 | No | OVP/OCP presentation (`command.category.protection`) |
| Trigger | 觸發 | No | Trigger workflow (`command.category.trigger`) |
| Pulse | 脈衝 | No | Completion pulse; no exact catalog string, closest context `command.name.trigger_pulse` (Trigger pulse) |
| Output | 輸出 | No | Channel output (`command.category.output`) |
| Channel | 通道 | No | Channel selection and status (`form.field.channel`) |
| Pending live validation | 待實機驗證：{scope} | No | Support-validation context (`support.status.pending_live_validation`); canonical support values remain unchanged |
| Supported devices | 支援裝置 | No | Supported devices panel (`supported_devices.heading`) |

## Current Presentation Surfaces

The current browser presentation boundary includes:

| Surface | Localized content | Invariant |
| --- | --- | --- |
| Static HTML | Headings, help, buttons, placeholders, titles, and ARIA text | Update presentation without replacing interactive containers or dispatching events. |
| Execution mode | Labels, badges, help, identity labels, and mode summaries | Preserve canonical mode and all identity slots. |
| Device and Resource | Scan state, resource display, identity, health, and support summaries | Use cached raw state; do not scan, fetch health, or change selection. |
| Command catalog and form | Categories, labels, descriptions, options, help, and validation presentation | Preserve raw command IDs, parameter names, option values, and drafts. |
| Workflow editors | Workflow controls, field labels, guidance, validation text, and cached summaries | Preserve invalid drafts, focus, selection, documents, Loop, and completion-pulse state. |
| Basic controls | Labels, action status, and known browser-owned messages | Redraw from cached panel and action state only; never read from or write to the device. |
| Job History | Known labels, summaries, status, and controls | Redraw from cached raw Job state and semantic descriptors; perform no Job API action. |
| Workspace Result | Known summaries, status, actions, and Result Detail heading | Preserve raw result data and serialized JSON exactly. |
| Live Data | Controls, status text, titles, and cached channel cards (there is no trend canvas or chart surface) | Redraw channel cards from the cached Live Data panel only; do not acquire, append, or alter connection state. |
| Errors and support | Known semantic wrappers and raw fallback detail | Preserve unknown diagnostics and authoritative support metadata. |
| Supported devices panel | Heading, Model/Connections columns, backend view buttons, empty state | Viewing another backend changes only the panel view; it must not change the Device options backend, job payloads, or support decisions. Model names and connection tokens stay canonical. |
| Appearance and Language controls | Current preference labels, accessible names, and titles | The controls describe the current preference and the destination/next preference; switching must not create requests or Jobs. |
| Help link | Link label and locale-specific target (`/help/` or `/help/webui.zh-TW.html`) | The target follows the selected locale; Help content itself comes from the maintained Markdown sources, not the JavaScript catalog. |
| Serial fields | Baud/data-bits/parity/stop-bits/flow-control and termination labels, placeholders, and help | Blank means no override; submitted serial values and termination tokens (`CR`, `LF`, `CRLF`, `NONE`) remain machine values. |
| Simulation panel | Simulated resource/IDN, channel output state, setpoints, measurements, and protection presentation | Presentation of simulator state only; it must not be presented as confirmed physical instrument state or as a Real Live Data stream. |

## State-Preserving Locale Switching

Locale switching may regenerate browser presentation only. It must not reload,
call an API, create or modify a Job, start or stop a workflow, rebuild an
EventSource, start or stop Live Data, change execution mode, selected command,
resource, Expected Model, planning model/profile, write authorization, form
values, workflow documents, or runtime options.

It must not clear command input, editors, Snapshot/Restore state, Job History,
Workspace Result, Result Detail, or the cached Live Data panel and samples. It
must not rescan resources, request capability/support metadata, dispatch
existing event handlers, or cause VISA, SCPI, transport, or hardware behavior.

Refresh paths must use cached raw state and semantic descriptors. In particular,
presentation refresh must not call a state-changing execution-mode update,
resource scan, health refresh, command selection handler, Job action, preview,
monitor operation, or EventSource lifecycle operation.

## Maintained Verification Requirements

Localization changes must continue to verify:

- English and `zh-TW` catalog key parity and English completeness;
- English fallback with a synthetic incomplete translation catalog;
- named interpolation, text-only insertion, and missing/unknown key behavior;
- exact saved-locale validation, browser-language mapping, and storage failure
  fallback;
- initial and runtime `<html lang>` updates;
- static and dynamic presentation in both locales;
- unchanged machine values, form values, canonical IDs, units, DOM/data
  contracts, API endpoints, and API payloads;
- preservation of unknown raw diagnostics and support/rejection reasons;
- zero API requests and zero Job creation, update, or cancellation during a
  locale switch;
- no EventSource lifecycle change, Live Data acquisition, or sample append;
- unchanged execution, identity, selected command/resource, planning state, and
  write authorization;
- preservation of forms, workflow editors, Snapshot/Restore, Job History,
  Workspace Result, Result Detail, the cached Live Data panel and samples, and
  monitor/preview state;
- locale modules in the native module graph, static asset contracts, package
  contents, and standalone build inputs.

Tests should assert semantic keys, raw values, structure, and side-effect
boundaries. Exact English source-locale literals are appropriate only when the
language itself is the subject of the test.
