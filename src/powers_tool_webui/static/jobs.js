const JOB_EVENT_TYPES = [
  "accepted", "started", "progress", "cancel_requested",
  "finished", "failed", "cancelled", "error"
];

const workflowKey = "powers-tool.workflow";

export function savedWorkflow() {
  try {
    // A new tab can inherit a copy of its opener's sessionStorage.
    if (globalThis.performance?.getEntriesByType?.("navigation")?.[0]?.type !== "reload") {
      saveWorkflow(null);
      return null;
    }
    return JSON.parse(sessionStorage.getItem(workflowKey));
  } catch {
    saveWorkflow(null);
    return null;
  }
}

export function saveWorkflow(record) {
  try {
    if (record) sessionStorage.setItem(workflowKey, JSON.stringify({ runtimeId: record.runtimeId, jobId: record.jobId }));
    else sessionStorage.removeItem(workflowKey);
  } catch { /* Storage can be disabled. The current subscription still works. */ }
}

export function submitJob(fetchJson, payload) {
  return fetchJson("/api/jobs", { method: "POST", body: JSON.stringify(payload) });
}

export function openJobEvents({ jobId, baseUrl, closeEvents, onEvent, onError, eventSourceFactory = (url) => new EventSource(url) }) {
  closeEvents();
  const events = eventSourceFactory(`${baseUrl}?job_id=${encodeURIComponent(jobId)}`);
  JOB_EVENT_TYPES.forEach((type) => {
    events.addEventListener(type, (event) => {
      if (typeof event.data === "string") return onEvent(jobId, JSON.parse(event.data));
    });
  });
  events.onerror = () => onError(jobId);
  return events;
}

export function createJobEventController({ state, fetchJson, closeEventSource, updateHistory, setWorkflowControl, updateJobResult, jobCommand, refreshSnapshotFormIfVisible, renderJobDetail, populateResourceSelect, captureResourceScanFailure, refreshHealth, startLivePreviewSnapshot, shouldRefreshLiveAfterCommand, captureLatestSnapshotDocument, captureWorkspaceResult, captureSimulationPanel, updateBasicActionFromJob, updateResourceModelFromJob, finishResourceLiveSupportEvaluation, jobLabel, captureRestorePlanPreview, renderForm, updateSelectedCommandState, reconcileWorkflowJob, refreshJobControls }) {
  let activeSubscription = null;
  const noHardwareJobs = new Map();
  const terminalTypes = ["finished", "failed", "cancelled"];

  function closeSubscription(subscription) {
    if (activeSubscription === subscription) closeEventSource("events");
    else subscription.source.close();
  }

  function forgetNoHardwareJob(jobId, subscription) {
    if (noHardwareJobs.get(jobId) === subscription) noHardwareJobs.delete(jobId);
    state.noHardwareJobsPending = noHardwareJobs.size;
  }

  // Snapshot and Restore Preview state must survive a user clearing Job History.
  let latestSnapshotJobId = null;
  let latestRestorePreviewJobId = null;

  function invalidateNoHardwareJobs() {
    const lostJobs = [...noHardwareJobs.keys()];
    for (const [jobId, subscription] of noHardwareJobs) {
      if (!subscription.terminal) {
        updateJobResult(jobId, "unknown", { key: "job.summary.runtime_restarted" });
      }
      subscription.terminal = true;
      closeSubscription(subscription);
      if (activeSubscription === subscription) activeSubscription = null;
    }
    noHardwareJobs.clear();
    state.noHardwareJobsPending = 0;
    latestSnapshotJobId = null;
    latestRestorePreviewJobId = null;
    return lostJobs;
  }

  function recoverNoHardwareJob(jobId, job = null) {
    const subscription = noHardwareJobs.get(jobId);
    if (!subscription) return null;
    return recoverSubscription(jobId, subscription, job);
  }

  async function recoverSubscription(jobId, subscription, recoveredJob) {
    if (subscription.terminal || (subscription.recovering && !recoveredJob)) return true;
    subscription.recovering = true;
    try {
      const job = recoveredJob || await fetchJson(`/api/jobs/${encodeURIComponent(jobId)}`);
      if (subscription.terminal || noHardwareJobs.get(jobId) !== subscription
        || subscription.generation !== state.backendGeneration) return true;
      if (terminalTypes.includes(job.status)) {
        await handleJobEvent(jobId, { type: job.status, timestamp: job.updated_at, data: {
          result: job.result, error: job.error, code: job.error_code
        } }, subscription.generation, subscription, job);
      } else if (job.status === "cancel_requested" && state.workflowControl.jobId === jobId) {
        setWorkflowControl("stopping", { jobId, command: state.workflowControl.command });
      }
      return terminalTypes.includes(job.status) || job.status === "cancel_requested";
    } finally {
      subscription.recovering = false;
    }
  }
  function subscribeToJob(jobId, baseUrl, payload = null) {
    const generation = state.backendGeneration;
    // Keep the submitted no-hardware context for terminal-event recovery.
    // Never reconstruct a Real job from browser-side metadata.
    const submitted = payload?.runtime?.simulate === true || payload?.runtime?.dry_run === true
      ? JSON.parse(JSON.stringify(payload))
      : null;
    const previous = activeSubscription;
    const subscription = { submitted, terminal: false, generation, label: jobLabel?.(jobId) };
    // A newer foreground job must not disconnect an accepted no-hardware job.
    // Real jobs retain the existing single-stream behavior.
    if (submitted) {
      noHardwareJobs.set(jobId, subscription);
      state.noHardwareJobsPending = noHardwareJobs.size;
      if (submitted.command === "snapshot") latestSnapshotJobId = jobId;
      if (subscription.label === "Restore plan preview") latestRestorePreviewJobId = jobId;
    }
    activeSubscription = subscription;
    state.events = openJobEvents({
      jobId, baseUrl, closeEvents: () => {
        if (!previous?.submitted || previous.generation !== generation) closeEventSource("events");
      },
      onEvent: (id, event) => handleJobEvent(id, event, generation, subscription),
      onError: (activeJobId) => {
        if (subscription.terminal || generation !== state.backendGeneration) return;
        if (submitted) {
          // EventSource can reconnect; a terminal GET also recovers a lost event.
          return recoverNoHardwareJob(activeJobId)?.catch(() => {});
        }
        if (activeSubscription === subscription
          && state.workflowControl.jobId === activeJobId && state.workflowControl.phase !== "idle") reconcileWorkflowJob(activeJobId);
      }
    });
    subscription.source = state.events;
  }
  async function handleJobEvent(jobId, event, generation = state.backendGeneration, subscription = null, recoveredJob = null) {
    const isCurrent = () => generation === state.backendGeneration
      && (subscription === null || activeSubscription === subscription);
    const ownsNoHardwareJob = () => Boolean(subscription?.submitted)
      && generation === state.backendGeneration && noHardwareJobs.get(jobId) === subscription;
    // Only the foreground job and still-owned simulations may update history.
    if (subscription?.terminal || (!isCurrent() && !ownsNoHardwareJob())) {
      if (subscription?.submitted && generation !== state.backendGeneration && !subscription.terminal) {
        subscription.terminal = true;
        closeSubscription(subscription);
        forgetNoHardwareJob(jobId, subscription);
      }
      return;
    }
    updateHistory(jobId, event.type);
    if (state.workflowControl.jobId === jobId) {
      if (event.type === "cancel_requested") { setWorkflowControl("stopping", { jobId, command: state.workflowControl.command }); updateJobResult(jobId, "cancel_requested", { key: "job.summary.waiting_cleanup" }); }
      else if (["started", "progress"].includes(event.type) && !["stopping", "unknown"].includes(state.workflowControl.phase)) setWorkflowControl("active", { jobId, command: state.workflowControl.command });
    }
    if (!(state.workflowControl.jobId === jobId && state.workflowControl.phase === "unknown")
      && typeof event.data?.message === "string" && ["accepted", "progress"].includes(event.type)) {
      updateJobResult(jobId, event.type, event.data.message);
    }
    if (["accepted", "started", "progress"].includes(event.type)) {
      if (ownsNoHardwareJob() && latestSnapshotJobId === jobId) refreshSnapshotFormIfVisible();
      else if (isCurrent() && jobCommand(jobId) === "snapshot") refreshSnapshotFormIfVisible(jobId);
    }
    if (!terminalTypes.includes(event.type)) return;
    if (ownsNoHardwareJob()) {
      subscription.terminal = true;
      closeSubscription(subscription);
      try {
        const job = await renderJobDetail(jobId, event, generation, subscription.submitted,
          ownsNoHardwareJob, isCurrent, recoveredJob);
        if (!ownsNoHardwareJob() || !job) return;
        if (state.workflowControl.jobId === jobId && terminalTypes.includes(job.status)) {
          if (job.status === "failed" && job.error_code === "cleanup_failed") updateJobResult(jobId, "failed", { key: "job.summary.cleanup_failed" });
          else if (job.status === "cancelled") updateJobResult(jobId, "cancelled", { key: "job.summary.cancelled" });
          setWorkflowControl("idle");
        }
        if (state.basicJobActions[jobId]) updateBasicActionFromJob(jobId, event, job);
        captureSimulationPanel?.(job, event.timestamp, isCurrent());
        if (event.type === "finished") {
          if (latestSnapshotJobId === jobId) captureLatestSnapshotDocument(job);
          captureWorkspaceResult(job, isCurrent());
          if (isCurrent()) updateResourceModelFromJob?.(job);
        }
        if (latestSnapshotJobId === jobId) refreshSnapshotFormIfVisible();
        if (latestRestorePreviewJobId === jobId) {
          captureRestorePlanPreview(job);
          if (state.selected === "restore-from-snapshot") { renderForm("restore-from-snapshot"); updateSelectedCommandState(); }
        }
      } finally {
        forgetNoHardwareJob(jobId, subscription);
        if (generation === state.backendGeneration) {
          refreshJobControls?.();
          if (isCurrent()) {
            activeSubscription = null;
            refreshHealth?.();
          }
        }
      }
      return;
    }
    if (subscription) subscription.terminal = true;
    closeEventSource("events");
    const recovered = state.workflowControl.jobId === jobId && state.workflowControl.recoveredMode;
    const job = await renderJobDetail(jobId, event, generation, subscription?.submitted, isCurrent);
    if (!isCurrent()) return;
    if (state.workflowControl.jobId === jobId && terminalTypes.includes(job?.status ?? event.type)) {
      if (job?.status === "failed" && job.error_code === "cleanup_failed") updateJobResult(jobId, "failed", { key: "job.summary.cleanup_failed" });
      else if (job?.status === "cancelled") updateJobResult(jobId, "cancelled", { key: "job.summary.cancelled" });
      setWorkflowControl("idle");
    }
    let healthState = null;
    if (event.type === "finished" && jobCommand(jobId) === "list-resources") await populateResourceSelect(event.data?.result?.resources || []);
    if (["failed", "cancelled"].includes(event.type) && jobCommand(jobId) === "list-resources") captureResourceScanFailure?.(job?.error || event.data?.error || event.data?.detail || job?.error_code || "Resource scan failed");
    else if (!recovered && shouldRefreshLiveAfterCommand(event, job)) {
      healthState = await refreshHealth();
      if (isCurrent() && shouldRefreshLiveAfterCommand(event, job)) startLivePreviewSnapshot(healthState, job.runtime.resource);
    }
    if (!isCurrent()) return;
    if (event.type === "finished" && job) { captureLatestSnapshotDocument(job); captureWorkspaceResult(job); }
    if (jobCommand(jobId) === "snapshot") refreshSnapshotFormIfVisible(jobId);
    if (state.basicJobActions[jobId]) updateBasicActionFromJob(jobId, event, job);
    captureSimulationPanel?.(job);
    if (event.type === "finished") updateResourceModelFromJob(job);
    await finishResourceLiveSupportEvaluation?.(jobId);
    if (!isCurrent()) return;
    if (jobLabel(jobId) === "Restore plan preview") { captureRestorePlanPreview(job); if (state.selected === "restore-from-snapshot") { renderForm("restore-from-snapshot"); updateSelectedCommandState(); } }
    if (!healthState) refreshHealth();
  }
  return { subscribeToJob, handleJobEvent, recoverNoHardwareJob, invalidateNoHardwareJobs };
}

export function addHistory(state, jobId, command, status, label, helpers) {
  state.jobs.unshift({
    jobId,
    command,
    label,
    status,
    summary: null
  });
  state.jobs = state.jobs.filter((job, index) => index < 20
    || ["accepted", "started", "progress", "running", "cancel_requested"].includes(job.status));
  renderHistory(state, helpers);
  helpers.updateExecutionModeUi();
}

export function updateHistory(state, jobId, status, helpers) {
  const job = state.jobs.find((item) => item.jobId === jobId);
  if (job) {
    job.status = status;
    job.summary = null;
  }
  renderHistory(state, helpers);
  helpers.updateExecutionModeUi();
}

export function updateJobResult(state, jobId, status, summary, helpers, presentationJob = null) {
  const job = state.jobs.find((item) => item.jobId === jobId);
  if (!job) return;
  job.status = status;
  job.summary = summary || null;
  if (presentationJob) job.presentationJob = presentationJob;
  renderHistory(state, helpers);
  helpers.updateExecutionModeUi();
}

export function renderHistory(state, helpers) {
  const history = document.getElementById("job-history");
  history.innerHTML = "";
  state.jobs.forEach((job) => {
    const item = document.createElement("div");
    item.className = "history-item";
    const label = document.createElement("strong");
    label.textContent = /^[a-z][a-z0-9-]*$/.test(job.command || "")
      ? helpers.commandDisplayName(job.command) : String(job.label || job.command || "");
    const badge = document.createElement("span");
    badge.className = `result-status ${helpers.statusClass(job.status)}`;
    badge.textContent = helpers.statusLabel(job.status);
    const summary = document.createElement("span");
    summary.className = "result-summary";
    summary.textContent = job.presentationJob && helpers.jobSummary
      ? helpers.jobSummary(job.presentationJob)
      : semanticSummaryText(job.summary, helpers) || helpers.statusSummary(job.status);
    item.append(label, " - ", badge, " - ", summary);
    history.appendChild(item);
  });
}

function semanticSummaryText(summary, helpers) {
  if (!summary || typeof summary === "string") return summary || "";
  if (typeof summary.key === "string" && helpers.translate) {
    return helpers.translate(summary.key, summary.params || {}, summary.rawFallback);
  }
  return summary.rawFallback || "";
}
