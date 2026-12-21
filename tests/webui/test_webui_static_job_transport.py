"""Direct behavior checks for Job HTTP and SSE transport helpers."""

from __future__ import annotations

from _webui_shared import read_static_javascript, read_static_texts, run_frontend_javascript_assertions, run_webui_module_assertions


def test_job_transport_module_preserves_post_and_sse_binding_contract() -> None:
    _index_html, app_js, _styles_css = read_static_texts()
    job_transport_js = read_static_javascript("jobs.js")

    assert 'from "./jobs.js"' in app_js
    assert "export function renderHistory" in job_transport_js
    assert "fetch(" not in job_transport_js

    run_webui_module_assertions(
        r"""
const transport = globalThis.webuiJobTransport;
const requests = [];
const fetchJson = async (path, options) => { requests.push({ path, options }); return { job_id: "job-1" }; };
const payload = { command: "snapshot", parameters: {} };
await transport.submitJob(fetchJson, payload);
strictAssert.deepEqual(requests, [{ path: "/api/jobs", options: { method: "POST", body: JSON.stringify(payload) } }]);
const listeners = {};
const source = { addEventListener: (type, handler) => { listeners[type] = handler; }, onerror: null };
let closed = 0;
const events = [];
const opened = transport.openJobEvents({ jobId: "job 1", baseUrl: "/api/events", closeEvents: () => { closed += 1; }, onEvent: (jobId, event) => events.push({ jobId, event }), onError: (jobId) => events.push({ error: jobId }), eventSourceFactory: (url) => { strictAssert.equal(url, "/api/events?job_id=job%201"); return source; } });
strictAssert.equal(opened, source);
strictAssert.equal(closed, 1);
listeners.progress({ data: '{"type":"progress"}' });
listeners.error({}); // Native EventSource error has no JSON payload.
source.onerror();
strictAssert.deepEqual(events, [{ jobId: "job 1", event: { type: "progress" } }, { error: "job 1" }]);
strictAssert.equal("PowersToolWebUI" in globalThis, false);
""",
        ("jobs.js",),
    )


def test_backend_change_discards_late_job_effects_but_retains_history():
    run_webui_module_assertions(
        r"""
const sources = [];
globalThis.EventSource = class {
  constructor() { this.listeners = {}; sources.push(this); }
  addEventListener(name, callback) { this.listeners[name] = callback; }
};
const history = [];
const effects = [];
let resolveDetail;
const detail = new Promise((resolve) => { resolveDetail = resolve; });
const state = { backendGeneration: 0, workflowControl: { phase: "idle" }, basicJobActions: {} };
const controller = webuiJobTransport.createJobEventController({
  state,
  updateHistory: (id, status) => history.push({ id, status }),
  closeEventSource: () => effects.push("close"),
  renderJobDetail: (_id, _event, generation) => { strictAssert.equal(generation, 0); return detail; },
  jobCommand: () => "list-resources",
  populateResourceSelect: () => effects.push("scan"),
  captureResourceScanFailure: () => effects.push("scan-error"),
  updateResourceModelFromJob: () => effects.push("identity"),
  captureWorkspaceResult: () => effects.push("workspace"),
  captureLatestSnapshotDocument: () => effects.push("snapshot"),
  refreshHealth: () => effects.push("health")
});
controller.subscribeToJob("old-scan", "/api/events");
const completed = sources[0].listeners.finished({ data: JSON.stringify({ type: "finished", data: { result: { resources: ["OLD-RESOURCE"] } } }) });
const beforeSwitch = [...effects];
// Returning to the same backend must not revive callbacks from its earlier use.
state.backendGeneration += 2;
resolveDetail({ command: "list-resources", runtime: { backend: null }, status: "finished" });
await completed;
await sources[0].listeners.failed({ data: JSON.stringify({ type: "failed", data: { error: "old" } }) });
strictAssert.deepEqual(effects, beforeSwitch);
strictAssert.deepEqual(history, [{ id: "old-scan", status: "finished" }]);
""",
        ("jobs.js",),
    )

def test_overlapping_no_hardware_jobs_settle_without_replacing_foreground():
    run_webui_module_assertions(
        r"""
const state = { backendGeneration: 0, workflowControl: { phase: "idle" },
  basicJobActions: {}, jobs: [], events: null };
const history = new Map(), actions = [], panels = [], presented = [], closed = [];
const noop = () => {};
let getJob = async () => { throw new Error("detail temporarily unavailable"); };
globalThis.EventSource = class {
  constructor() { this.listeners = {}; this.closed = false; }
  addEventListener(type, handler) { this.listeners[type] = handler; }
  close() { this.closed = true; closed.push(this); }
  emit(type, timestamp, data = {}) {
    return this.listeners[type]({ data: JSON.stringify({ type, timestamp, data }) });
  }
};
const controller = webuiJobTransport.createJobEventController({
  state, fetchJson: (url) => getJob(url),
  closeEventSource: () => { state.events?.close(); state.events = null; },
  updateHistory: (id, status) => history.set(id, status),
  setWorkflowControl: (phase) => { state.workflowControl.phase = phase; },
  updateJobResult: noop, jobCommand: (id) => state.jobs.find((job) => job.jobId === id)?.command,
  refreshSnapshotFormIfVisible: noop,
  renderJobDetail: async (id, event, _generation, submitted, owns, foreground, recovered) => {
    let job = recovered;
    if (!job) {
      try { job = await getJob(id); }
      catch { job = { job_id: id, status: event.type, runtime: submitted.runtime,
        result: event.data.result, error_code: event.data.code }; }
    }
    if (!owns()) return null;
    if (foreground()) presented.push(id);
    return job;
  },
  populateResourceSelect: noop, refreshHealth: async () => null,
  shouldRefreshLiveAfterCommand: () => false, captureLatestSnapshotDocument: noop,
  captureWorkspaceResult: noop, captureSimulationPanel: (job, timestamp) => panels.push([job.job_id, timestamp]),
  updateBasicActionFromJob: (id, event) => { actions.push([id, event.type]); delete state.basicJobActions[id]; },
  jobLabel: () => "", captureRestorePlanPreview: noop, renderForm: noop, updateSelectedCommandState: noop
});
const start = (id, command, basic = false, runtime = { simulate: true }) => {
  state.jobs.unshift({ jobId: id, command });
  if (basic) state.basicJobActions[id] = {};
  if (["ramp", "ramp-list", "sequence"].includes(command)) state.workflowControl = { phase: "active", jobId: id, command };
  controller.subscribeToJob(id, "/api/events", { command, runtime, parameters: {} });
  return state.events;
};
let first = start("ch1", "output-on", true), second = start("ch2", "output-on", true);
strictAssert.equal(first.closed, false);
await first.emit("finished", 1);
strictAssert.equal(first.closed, true);
strictAssert.equal(second.closed, false);
await second.emit("finished", 2);
strictAssert.deepEqual(actions, [["ch1", "finished"], ["ch2", "finished"]]);
strictAssert.deepEqual(presented, ["ch2"]);
strictAssert.deepEqual(state.basicJobActions, {});
await first.emit("progress", 3);
strictAssert.equal(history.get("ch1"), "finished");

let resolveDetail;
getJob = (id) => id === "old" ? new Promise((resolve) => { resolveDetail = resolve; }) : Promise.reject(new Error("offline"));
first = start("old", "set", true);
const pending = first.emit("finished", 4);
second = start("new", "set", true);
await second.emit("finished", 5);
resolveDetail({ job_id: "old", status: "finished", runtime: { simulate: true } });
await pending;
strictAssert.deepEqual(actions.slice(-2), [["new", "finished"], ["old", "finished"]]);
strictAssert.deepEqual(panels.slice(-2), [["new", 5], ["old", 4]]);
strictAssert.equal(presented.at(-1), "new");

for (const command of ["ramp", "ramp-list", "sequence"]) {
  for (const status of ["finished", "failed", "cancelled"]) {
    getJob = async () => { throw new Error("offline"); };
    first = start(command + status, command);
    second = start(command + status + "-set", "set", true);
    await first.emit(status, 6, { code: status === "failed" ? "cleanup_failed" : null });
    strictAssert.equal(state.workflowControl.phase, "idle");
    strictAssert.equal(second.closed, false);
    await second.emit("finished", 7);
  }
}
first = start("recover", "ramp");
second = start("foreground", "set", true);
getJob = async () => ({ job_id: "recover", status: "cancelled", runtime: { simulate: true }, updated_at: 8 });
await first.onerror();
strictAssert.equal(state.workflowControl.phase, "idle");
strictAssert.equal(first.closed, true);
strictAssert.equal(second.closed, false);
getJob = async () => { throw new Error("offline"); };
await second.emit("finished", 9);
strictAssert.deepEqual(state.basicJobActions, {});
strictAssert.equal(state.events, null);

// Restart invalidates both a pending stream and a terminal detail still in flight.
let resolveRestartDetail;
getJob = () => new Promise((resolve) => { resolveRestartDetail = resolve; });
first = start("restart-detail", "set", true);
const delayed = first.emit("finished", 10);
second = start("restart-stream", "ramp");
const beforeRestart = actions.length;
strictAssert.deepEqual(controller.invalidateNoHardwareJobs(), ["restart-detail", "restart-stream"]);
strictAssert.equal(first.closed, true);
strictAssert.equal(second.closed, true);
strictAssert.equal(state.noHardwareJobsPending, 0);
strictAssert.equal(state.events, null);
resolveRestartDetail({ job_id: "restart-detail", status: "finished", runtime: { simulate: true } });
await delayed;
await second.emit("finished", 11);
strictAssert.equal(actions.length, beforeRestart);
strictAssert.equal(panels.some(([id]) => id === "restart-detail" || id === "restart-stream"), false);
getJob = async () => { throw new Error("offline"); };
const fresh = start("fresh-runtime", "set", true);
await fresh.emit("finished", 12);
strictAssert.deepEqual(actions.at(-1), ["fresh-runtime", "finished"]);
strictAssert.equal(state.noHardwareJobsPending, 0);
""",
        ("jobs.js",),
    )


def test_workflow_storage_keeps_only_identifiers_and_tolerates_disabled_storage():
    run_webui_module_assertions(
        r"""
const { savedWorkflow, saveWorkflow } = globalThis.webuiJobTransport;
let value = null;
globalThis.sessionStorage = {
  getItem: () => value,
  setItem: (_, data) => { value = data; },
  removeItem: () => { value = null; }
};
let navigation = "reload";
globalThis.performance = { getEntriesByType: () => [{ type: navigation }] };
const ids = { runtimeId: "runtime", jobId: "job" };
saveWorkflow({ ...ids, runtime: { confirm: true, resource: "fake" }, parameters: { voltage: 1 } });
strictAssert.deepEqual(JSON.parse(value), ids);
strictAssert.deepEqual(savedWorkflow(), ids);
navigation = "navigate";
strictAssert.equal(savedWorkflow(), null);
navigation = "reload";
strictAssert.equal(savedWorkflow(), null);
strictAssert.equal(value, null);
Object.defineProperty(globalThis, "sessionStorage", { get() { throw Error("disabled"); } });
saveWorkflow(ids);
strictAssert.equal(savedWorkflow(), null);
""",
        ("jobs.js",),
    )


def test_workflow_recovery_keeps_identifiers_on_temporary_failure_only():
    run_frontend_javascript_assertions(
        r"""
const check = require("node:assert/strict");
const ids = { runtimeId: "server", jobId: "mine" };
state.runtimeId = ids.runtimeId;
let stored = JSON.stringify(ids);
globalThis.sessionStorage = { removeItem() { stored = null; } };
const deadline = AbortSignal.timeout(10000);
setTimeout = callback => callback();
refreshHealth = async signal => { check.equal(signal, deadline); };
renderCommands = updateWorkflowRunButton = addHistory = updateJobResult = () => {};
let status = 503;
let requests = [];
globalThis.fetch = async (url, options) => {
  requests.push([url, options.method || "GET", options.signal]);
  return { ok: false, status, json: async () => ({ detail: "unavailable" }) };
};
(async () => {
  await restoreWorkflow(ids, deadline);
  check.equal(state.workflowControl.phase, "unknown");
  check.equal(stored, JSON.stringify(ids));
  check.ok(requests.length > 1 && requests.length <= 3);
  for (const request of requests) check.deepEqual(request, ["/api/jobs/mine", "GET", deadline]);
  status = 404;
  requests = [];
  await restoreWorkflow(ids, deadline);
  check.equal(stored, null);
  check.equal(requests.length, 1);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    )


def test_rejected_cancel_uses_current_job_status_without_resubmission():
    run_frontend_javascript_assertions(
        r"""
const check = require("node:assert/strict");
state.runtimeId = "same";
refreshHealth = async () => ({ serverReady: true });
renderCommands = updateWorkflowRunButton = updateJobResult = () => {};
(async () => {
  for (const [status, phase] of [["started", "active"], ["progress", "active"],
                                 ["cancel_requested", "stopping"], [null, "unknown"]]) {
    state.workflowControl = { jobId: "mine", command: "sequence", phase: "active" };
    const requests = [];
    webuiApi.fetchJson = async (url, options) => {
      requests.push(url);
      if (options.method === "POST" || !status) throw Error("unavailable");
      return { job_id: "mine", command: "sequence", status };
    };
    await stopActiveWorkflow();
    check.deepEqual(requests, ["/api/jobs/mine/cancel", "/api/jobs/mine"]);
    check.equal(state.workflowControl.phase, phase);
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    )
