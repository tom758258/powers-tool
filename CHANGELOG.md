# Changelog

## 4.0.0

### Breaking Changes

- Upgrades the Powers Worker from Common Worker Protocol v2 to v3-only.
  Worker HTTP requests/responses and runtime JSONL use schema 3; v2 clients
  must migrate. Manifest, ordinary CLI, and request/result artifact schemas
  remain 2. The Manifest declares execution/context binding, async command
  kinds, and independently versioned async-job and cancellation features.
- Standardizes HTTP acceptance/rejection, Common Errors, lifecycle status,
  and stop acknowledgements. All job outcomes now emit `job_finished` with
  terminal state, result, error, and a matching fixed-timestamp `last_job`.
  Job completion is distinct from Worker shutdown; shutdown confirmation
  requires summary, EOF, and actual exit. Stop acceptance closes admission
  to new commands; startup/runtime failures retain exit codes 2/3.
- Clients must send schema 3 and per-command `context`, correlate `run_id`
  and `worker_job_id`, and use the new envelopes and terminal rules. See the
  [Worker v2 migration guide](docs/cli/README.md#upgrading-from-worker-v2)
  ([Traditional Chinese](docs/cli/README.zh-TW.md#從-worker-v2-升級)). Other Tools and the
  Orchestrator require their own migration; this release does not establish it.

### Added

- Includes PyVISA-py with explicit `--backend @py` and WebUI backend selection,
  plus TCPIP discovery dependencies. E36312A and EDU36311A support independently
  validated TCPIP + PyVISA-py Product scopes. USB + PyVISA-py and other
  model/backend combinations remain closed; Sequence actions and E36312A
  Trigger sources remain individually scoped. See [Supported Models](docs/core/supported-models.md).
- Adds manual Windows build downloads and a `release-acceptance` mode that
  runs the complete clean-HEAD release gate. Only this mode, from `main` and
  with explicit opt-in, can create a Draft Release using verified report data,
  original artifacts, checksums, and this changelog's version notes.
- Executes supported SIM control and workflow commands against isolated,
  stateful simulator instances; retains state across Worker and WebUI jobs,
  preserves Dry-run planning and exact LIVE admission, and derives simulated
  readback from output state and setpoints.

### Changed

- System VISA explicitly selects IVI (`@ivi`) without fallback to PyVISA-py.
  Optional USB/serial backend libraries remain separately installed.
- Removes the optional repository orchestration Skill and its wrapper examples;
  use the documented Worker API and maintained simulator smoke example.
- Validation scripts retain minimal artifacts by default, with detailed
  diagnostics available through `-DebugArtifacts`. CI separates focused
  Windows validation and packaging smoke from formal release acceptance.
- Converts the Windows build and acceptance PowerShell entry points to thin
  wrappers over shared Python release tooling (`release_tool.py`,
  `release_builders.py`, and `release_artifacts.py`). Formal acceptance runs
  the complete no-hardware suite once, hands off the same run's original
  artifacts, and re-verifies them at each stage; Draft creation remains
  limited to `main` with explicit opt-in.
- Disables the WebUI's default FastAPI documentation routes (`/docs`,
  `/redoc`, and `/openapi.json`); they are not part of the supported API.
- Updates Desktop application icons (PNG and ICO) for improved transparency
  and visual clarity.

### Fixed

- Rejects new Worker commands after Stop acceptance, including the admission
  race while cleanup is pending; preserves startup failure exit meanings.
- Prevents dry-run diagnostics and WebUI capability inspection from opening
  VISA, and fixes races during backend changes and TCPIP discovery setup.
- Handles access-denied ports when the WebUI launcher selects an automatic port.
- Corrects validation snapshot/comparison evidence and artifact cleanup guards.
- Enforces the E3646A electrical ratings during setpoint validation, and
  fixes a CLI `set` simulation failure when only a single setpoint is given.
- Updates the Desktop Electron runtime from 43.3.0 to 43.9.0 for bug fixes.

## 3.1.2

- Fixes the browser and Electron Desktop window title to use the canonical
  `Powers Tool` product name instead of `Powers Tool WebUI`.
- Adds model-aware Protection feature metadata to `capabilities`, so external
  orchestrators can determine OVP, OCP, OCP delay, and delay trigger support.

## 3.1.1

- Expands English and Traditional Chinese CLI and WebUI operator guidance for
  RS-232 / ASRL setup, advanced safety-critical workflows, trigger and pulse
  behavior, and output workflow state.
- Clarifies the canonical documentation and bundled Help generation and
  synchronization workflow, with the tracked runtime Help regenerated from the
  maintained User Guides.

## 3.1.0

- Adds the `powers-tool manifest --json` machine introspection command for
  discovering tool identity, version, and Worker protocol compatibility
  without opening VISA resources or starting a Worker.
- Adds an opt-in in-memory Worker mode for orchestrators that want command
  results and telemetry through JSONL and Worker status without creating
  filesystem artifacts, while preserving the existing file-backed mode as
  the default.
- Improves the WebUI appearance and language controls with clearly labeled
  Appearance and Language settings. The language control now displays the
  current locale, and the dark theme has been refined for clearer visual
  hierarchy and control states.
- Adds a shared Powers application icon to the user-facing Windows Desktop,
  CLI, and WebUI Launcher, including the Launcher window and taskbar.
- Adds local, version-matched built-in Help for the CLI, browser WebUI, and
  Electron Desktop, with English and Traditional Chinese operator content.
- Adds offline model capability inspection through `powers-tool capabilities
  --model ...`, allowing Product-active model metadata, command support,
  electrical ratings, and hardware-validation status to be queried without
  opening VISA resources.  

## 3.0.0

- Adds Product LIVE support for the GW Instek PSM-2010 over ASRL / RS-232 +
  system VISA, with 23 model-aware commands covering read-only, output,
  protection, snapshot/restore, ramp, and software-sequence workflows.
- Adds range-aware electrical rating validation for instruments with multiple
  operating ranges, requiring combined voltage/current setpoints to fit an
  official range.
- Adds bounded Power Worker telemetry logging with job-local CSV/JSONL
  artifacts and cooperative cancellation.
- Expands Keysight E3646A ASRL + system VISA Product LIVE support with the
  telemetry `log` command.
- Adds the Electron Desktop shell with System, Light, and Dark themes.
- Adds the shared Windows onedir bundle and unified versioned Windows ZIP
  packaging flow.
- Adds multi-channel Ramp support and Ramp List v5 per-Segment channel
  selections while preserving legacy Ramp List compatibility.

## 2.0.0

- Updates the Common Worker, CLI JSON/JSONL, and orchestrator
  contracts to schema version 2 only for the shared `POST /command` mode/model
  context. Common fields are `mode`, live-only `expected_model_id`, and physical
  `planning_model_id`; project-specific contracts may define an additional
  planning identity without changing Common field meanings.
- Moves Powers Worker execution mode and model identity from command arguments
  to top-level `context`. Powers retains the dry-run-only, project-specific
  `planning_profile_id: "generic-scpi"`; queue, status, stop, cancellation,
  cleanup, artifacts, Product support, and hardware-evidence behavior remain
  unchanged.
- Renames the product from Keysight Powers to Powers Tool and the distribution
  from `keysight-powers` to `powers-tool`.
- Renames the Python packages to `powers_tool_core`, `powers_tool_cli`, and
  `powers_tool_webui`, and renames the CLI/WebUI entry points to `powers-tool`,
  `powers-tool-webui`, and `powers-tool-webui-launcher`.
- Removes old command, import-package, field, environment-variable, and schema
  compatibility aliases.
- Introduces vendor-qualified physical `model_id` values and requires reported
  manufacturer plus model to jointly resolve live identity. An expected model
  is a safety guard and never overrides the IDN-selected driver.
- Replaces the physical-model-like `GENERIC` identity with the no-hardware-only
  `generic-scpi` planning profile.
- Splits the ambiguous model-profile contract into `planning_model_id`,
  `expected_model_id`, and `planning_profile_id`.
- Moves affected public schemas to version 2 and changes the Ramp List
  discriminator to `powers-tool-ramp-list`.
- Migrates support policy to canonical `model_id` while preserving the exact
  Product-open and pending command, transport, backend, and feature boundaries.
- Preserves the documented Keysight hardware support boundaries during the
  identity migration. Product support remains limited to exact model, command,
  transport, backend, and required-feature scopes.
- Keeps Product release artifacts limited to the single `powers-tool`
  distribution and excludes repository validation scripts, private fixtures,
  candidate evidence, and internal-only tests.

## 1.0.0

- First stable release of `keysight-powers` for Keysight DC power supply
  workflows.
- Provides the shared Core runtime, `keysight-power` CLI, local WebUI server,
  and Windows WebUI launcher in one installable distribution.
- Supports USB and LAN VISA communication, simulator and dry-run workflows,
  JSON/JSONL automation output, ramp, sequence, trigger, snapshot, restore,
  and protection operations.
- Keeps real hardware output opt-in; default tests and simulator flows do not
  enable instrument output.
