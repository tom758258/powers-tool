# Testing Guidelines

Tests in this repository should protect public contracts, safety boundaries,
instrument behavior, and durable documentation structure. They should not make
normal copy, layout, or implementation cleanup unnecessarily hard.

## What To Test

Keep strict tests around behavior that contributors and automation depend on:

- CLI flags, console entry points, exit behavior, and JSON or JSONL schema
  fields.
- HTTP endpoint paths, request payload names, response field names, and stable
  DOM IDs or form `name` attributes used by automation.
- SCPI command order, dry-run plans, confirm gates, restore order, and output
  cleanup.
- Safety validation, hardware lock behavior, simulator versus real-instrument
  boundaries, and package ownership boundaries.
- Checks that private lab resources, real VISA identifiers, credentials, and
  unreleased internal details are not committed.

## What Not To Freeze

Avoid tests that freeze details that can change without breaking the product:

- README prose, tutorial wording, visible UI copy, panel order, button text, and
  local variable names.
- CSS color, grid, spacing, font size, and visual layout details.
- JavaScript helper function names and local implementation structure.
- HTML markup ordering, unless the order is itself an automation, safety,
  accessibility, legal, or privacy contract.

## Documentation Tests

Documentation tests should verify ownership and durable structure. Prefer
checking that canonical files exist, root docs link to them, and stable headings
or tokens such as `SCPI`, `safety`, and `JSON` are present.

Do not assert full paragraphs or exact natural-language sentences unless the
text is a safety warning, legal/privacy statement, public protocol definition,
or package ownership rule.

Do not require localized docs, translated docs, or HTML docs to remain
prose-synchronized with English Markdown by default. Do not assert exact
translated wording unless it is safety, legal/privacy, public protocol, or
package ownership contract text.

## Frontend Static Tests

Frontend static tests should protect integration contracts:

- Stable DOM IDs, form field names, select option values, and payload field
  names.
- API endpoint paths such as job submission, live data, event streams, and stop
  requests.
- Safety boundaries, including no advanced JSON injection path in command forms
  and no imports between the CLI and WebUI peer adapters.
- Response fields shown in job detail or live data panels when other tooling may
  depend on them.

Do not assert exact visible copy, CSS colors, grid layout, helper function
names, local parser names, or implementation ordering unless those details are
documented contracts.

## Instrument Safety Tests

Instrument-facing tests must remain conservative. Keep strict coverage for SCPI
write order, dry-run behavior, confirm requirements, output enable/disable
cleanup, safety limits, restore order, model capability gates, and simulator
versus real-hardware selection.

Default tests must not require hardware. Any test that can affect a real output
must be explicit, opt-in, and require a caller-provided resource.

## Review Standard

When reviewing tests, ask whether a failing assertion indicates a broken public
contract, safety boundary, instrument behavior, or documentation ownership rule.
If the failure only reflects wording, styling, helper names, or local layout,
prefer loosening the test instead of forcing the implementation back to an old
shape.

## Test Output Locations

Run pytest from the repository root. The default pytest basetemp is the ignored
repository-local `.tmp_pytest` directory. When a separate per-run location is
needed, use `.tmp_tests/<purpose>`.

Do not use `Local/` for pytest basetemp directories or generated test artifacts.
`Local/` is reserved for private notes and local reference material.

## CI Responsibilities

### `quality-webui`

Owns Ruff, tracked text hygiene, reliable changed-range whitespace checks,
JavaScript syntax, each individually marked `frontend_node` test, and the
change-detection contract tests (`tests/tooling/test_ci_workflow_contracts.py`)
that guard the path-filter split below. Missing Node is a failure, not a skip.

### Python matrices

Each Linux and Windows matrix version first builds the distributions and runs
import and installed entry-point smoke checks. Linux Python 3.13 then owns the
primary no-hardware Python suite; 3.10–3.12 run defined API, safety,
CLI/Worker and packaging compatibility contracts. Windows 3.10/3.12/3.13 runs
platform and safety contracts rather than every Linux test.

### Windows PowerShell contracts

Split into three independent `windows-latest` jobs: `windows-validation` owns
Wrapper/Preflight (`tests/cli/test_cli_wrappers.py`),
`windows-live-validation` owns Live Validation script simulation/PlanOnly
(`tests/cli/test_live_cli_check_script.py`), and
`windows-release-acceptance` owns release-acceptance script contracts
(`tests/packaging/test_release_acceptance.py`). All three use the same
`validation` filter and run **no live hardware**. Mixed test files retain
their cross-platform static cases in the Linux suite.

### Change detection

`detect-validation-changes` uses `dorny/paths-filter@v4` for PR/push
`validation`, `packaging` and `release_layout` inputs. Core/CLI Python and
validation-script changes select Windows PowerShell contracts; WebUI/Desktop
changes alone do not. The shared Python release tooling selects the jobs that
test it: acceptance orchestration and builders select `validation`
(PowerShell entry boundaries), `packaging`, and `release_layout`; the
acceptance-only packaged smoke selects `validation`; artifact layout checks
select `packaging` and `release_layout`, with their unit tests in the
unconditional Linux suite. Change-detection errors must fail CI, not silently
skip Windows jobs. `Tests` runs on pull requests and pushes to `main` only; manual `Build Windows` remains separate.

### Packaging smoke and formal acceptance

`windows-packaging-smoke` performs a single actual Windows Desktop build or
(for release-layout changes) a single `build_release.ps1` including Desktop;
the release-layout branch extracts that run's ZIP once and applies the same
inspectors and safe headless CLI smoke to the extracted directory. It is not
a formal release gate.

`scripts/release-acceptance.ps1` remains the separate complete, clean-HEAD,
no-hardware release candidate gate, sharing the Python Release Builder with
ordinary builds. `build-windows.yml` offers manual builds and a
`release-acceptance` mode; only verified full acceptance can feed its opt-in
Draft Release path, and neither CI smoke nor simulation promotes live
hardware support.

For maintenance, keep every non-hardware test covered by at least one relevant CI job; review `pytest --collect-only`, skip reasons, and selected markers when moving a test between owners. Re-running tests in several matrices must have a specific compatibility or platform purpose.
