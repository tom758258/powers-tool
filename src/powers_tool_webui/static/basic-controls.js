import { t } from "./i18n.js";

export function createBasicControls({
  state,
  defaultChannels,
  valueOrNull,
  basicOutputPresentation,
  supportedChannelsForCurrentModel,
  channelUnsupportedReason,
  commandMeta,
  outputControlTitle,
  outputAllControlTitle,
  basicSetpointValues,
  refreshBasicInputConstraints,
  validateBasicInput,
  eventSummary
}) {
function basicActionKey(action, channel) {
  return `${action}:${channel}`;
}

function basicActionDisplayName(actionKey) {
  const [kind, target] = actionKey.split(":");
  const action = t(kind === "set" ? "basic_controls.action.set" : "basic_controls.action.output");
  return target === "all"
    ? t("basic_controls.action_name.all", { action })
    : t("basic_controls.action_name.channel", { channel: target, action });
}

function currentBasicPanel(panel = state.livePanel) {
  if (state.executionMode === "simulate") return state.simulationPanels?.[valueOrNull("expected-model-id")] || null;
  if (state.executionMode === "dry-run") return null;
  const resource = valueOrNull("resource");
  return resource && panel?.resource === resource ? panel : null;
}

function basicLiveChannel(channel) {
  const panel = currentBasicPanel();
  if (!panel || panel.stale) return null;
  return (panel.channels || []).find((item) => Number(item.channel) === Number(channel)) || null;
}

function basicChannelOutputState(channel) {
  const liveChannel = basicLiveChannel(channel);
  if (!liveChannel || liveChannel.stale || liveChannel.error || typeof liveChannel.output_enabled !== "boolean") {
    return "unknown";
  }
  return liveChannel.output_enabled ? "on" : "off";
}

function e3646aGlobalOutputState(presentation = basicOutputPresentation()) {
  if (presentation.mode !== "e3646a-global") return "unknown";
  const states = presentation.capability.channels.map((channel) => basicChannelOutputState(channel));
  if (states.every((value) => value === "on")) return "on";
  if (states.every((value) => value === "off")) return "off";
  return "unknown";
}

function basicAllOutputsOn() {
  const presentation = basicOutputPresentation();
  if (presentation.mode === "e3646a-global") {
    return e3646aGlobalOutputState(presentation) === "on";
  }
  const channels = supportedChannelsForCurrentModel();
  return channels.length > 0 && channels.every((channel) => basicLiveChannel(channel)?.output_enabled === true);
}

function setBasicActionState(actionKey, status, presentation = null, context = {}) {
  state.basicActionStates[actionKey] = {
    ...context,
    status,
    presentation: presentation && typeof presentation === "object" ? presentation : null,
    rawMessage: typeof presentation === "string" ? presentation : ""
  };
  state.basicStatusActionKey = actionKey;
  renderBasicActionState(actionKey);
  setBasicStatus(basicActionMessage(state.basicActionStates[actionKey]) || basicStatusText(status));
}

function basicActionMessage(action) {
  if (!action) return "";
  if (action.presentation?.key) {
    return t(action.presentation.key, action.presentation.params || {}, action.presentation.rawFallback);
  }
  return action.rawMessage || "";
}

function clearBasicActionState(actionKey) {
  delete state.basicActionStates[actionKey];
  if (state.basicStatusActionKey === actionKey) state.basicStatusActionKey = null;
  renderBasicActionState(actionKey);
  if (!state.basicStatusActionKey) setBasicStatus("");
}

function renderBasicActionState(actionKey) {
  const action = state.basicActionStates[actionKey];
  const [kind, target] = actionKey.split(":");
  if (kind === "output") {
    renderBasicOutputActionStates();
    if (target === "all") {
      defaultChannels.forEach((channel) => renderBasicChannelActionState(channel));
    } else {
      renderBasicChannelActionState(Number(target));
    }
    return;
  }
  const selector = `[data-basic-set="${target}"]`;
  const button = document.querySelector(selector);
  if (button) {
    button.classList.toggle("basic-action-pending", action?.status === "pending");
    button.classList.toggle("basic-action-success", action?.status === "success");
    button.classList.toggle("basic-action-error", action?.status === "error");
    button.title = basicActionMessage(action);
  }
  if (target !== "all") renderBasicChannelActionState(Number(target));
}

function renderBasicChannelActionState(channel) {
  const card = document.querySelector(`[data-basic-channel="${channel}"]`);
  if (!card) return;
  const unsupported = channelUnsupportedReason(channel);
  const setState = state.basicActionStates[basicActionKey("set", channel)]?.status;
  const outputState = state.basicActionStates[basicActionKey("output", channel)]?.status;
  const allOutputState = state.basicActionStates[basicActionKey("output", "all")]?.status;
  card.classList.toggle("unsupported", Boolean(unsupported));
  card.setAttribute("aria-disabled", String(Boolean(unsupported)));
  card.title = unsupported || "";
  const setButton = card.querySelector("[data-basic-set]");
  if (setButton) {
    const setMeta = commandMeta("set");
    const setAction = state.basicActionStates[basicActionKey("set", channel)];
    setButton.disabled = Boolean(unsupported || setMeta.disabled);
    setButton.title = basicActionMessage(setAction)
      || unsupported
      || setMeta.disabled_reason
      || setMeta.live_support_status
      || "";
  }
  card.classList.toggle("basic-action-error", setState === "error" || outputState === "error" || allOutputState === "error");
  card.classList.toggle("basic-action-pending", setState === "pending" || outputState === "pending" || allOutputState === "pending");
}

function updateBasicActionFromJob(jobId, event, job) {
  const action = state.basicJobActions[jobId];
  if (!action) return;
  if (action.submission && state.basicActionStates[action.actionKey]?.submission !== action.submission) {
    delete state.basicJobActions[jobId];
    return;
  }
  if (event.type === "finished" && job?.status === "finished") {
    if (action.command === "set") {
      if (!action.planningModelId || action.planningModelId === valueOrNull("expected-model-id")) clearBasicInputDirty(action.parameters.channel);
      setBasicActionState(action.actionKey, "success", { key: "basic_controls.status.completed" }, action);
    } else if (typeof action.desiredOutput === "boolean" && state.executionMode === "real") {
      setBasicActionState(action.actionKey, "pending", { key: "basic_controls.status.waiting_readback" }, { ...action, awaitingReadback: true });
    } else {
      setBasicActionState(action.actionKey, "success", { key: state.executionMode === "simulate"
        ? "basic_controls.status.simulation_completed"
        : state.executionMode === "dry-run"
          ? "result.summary.plan_generated"
          : "basic_controls.status.completed" }, action);
    }
  } else {
    const detail = job?.error || event.data?.error;
    setBasicActionState(action.actionKey, "error", detail || { key: "basic_controls.status.failed" }, action);
  }
  delete state.basicJobActions[jobId];
}

function syncBasicFromLivePanel(panel) {
  refreshBasicInputConstraints();
  panel = currentBasicPanel(panel);
  const fresh = Boolean(panel && !panel.stale);
  defaultChannels.forEach((channel) => {
    const liveChannel = fresh ? (panel.channels || []).find((item) => Number(item.channel) === channel) : null;
    syncBasicSetpointInput(channel, "voltage", liveChannel?.set_voltage, fresh);
    syncBasicSetpointInput(channel, "current", liveChannel?.set_current, fresh);
    renderBasicOutputButton(channel, liveChannel, fresh);
    clearResolvedBasicErrors(channel, liveChannel, fresh);
    renderBasicChannelActionState(channel);
  });
  renderBasicAllOutputButton(fresh ? panel.channels || [] : []);
  renderBasicOutputActionStates();
  applyBasicOutputPresentation();
}

function syncBasicSetpointInput(channel, kind, value, fresh) {
  const input = document.querySelector(`[data-basic-${kind}="${channel}"]`);
  if (!input) return;
  if (input.dataset.basicDirty === "true") return;
  if (!fresh || typeof value !== "number" || !Number.isFinite(value)) {
    if (!fresh && state.executionMode === "simulate" && state.simulationReadbackInvalidated && input.value !== "") {
      input.value = "";
      validateBasicInput(input);
    }
    return;
  }
  input.value = String(value);
  validateBasicInput(input);
}

function clearBasicInputDirty(channel) {
  document.querySelectorAll(`[data-basic-voltage="${channel}"], [data-basic-current="${channel}"]`).forEach((input) => {
    delete input.dataset.basicDirty;
  });
}

function renderBasicOutputButton(channel, liveChannel, fresh) {
  const button = document.querySelector(`[data-basic-output="${channel}"]`);
  if (!button) return;
  const unsupported = channelUnsupportedReason(channel);
  const known = fresh && typeof liveChannel?.output_enabled === "boolean";
  const enabled = known && liveChannel.output_enabled === true;
  button.textContent = t(enabled ? "basic_controls.output.off_control" : "basic_controls.output.on_control");
  button.classList.toggle("on", enabled);
  button.classList.toggle("off", !enabled);
  button.setAttribute("aria-pressed", String(enabled));
  button.setAttribute("aria-label", t(enabled
    ? "basic_controls.aria.channel_output_on_action"
    : known
      ? "basic_controls.aria.channel_output_off_action"
      : "basic_controls.aria.channel_output_unknown_action", { channel }));
  button.disabled = Boolean(unsupported);
  button.title = unsupported || outputControlTitle(channel, enabled, known);
  applyBasicPerChannelOutputPresentation(channel, button);
}

function renderBasicAllOutputButton(channels) {
  const button = document.querySelector("[data-basic-all-output]");
  if (!button) return;
  const presentation = basicOutputPresentation();
  if (presentation.mode === "e3646a-global") {
    const globalState = e3646aGlobalOutputState(presentation);
    button.textContent = t(globalState === "on" ? "basic_controls.output.all_off_control" : "basic_controls.output.all_on_control");
    button.classList.toggle("on", globalState === "on");
    button.classList.toggle("off", globalState === "off");
    button.classList.toggle("unknown", globalState === "unknown");
    button.setAttribute("aria-pressed", globalState === "on" ? "true" : globalState === "off" ? "false" : "mixed");
    button.setAttribute("aria-label", t(globalState === "on"
      ? "basic_controls.aria.all_outputs_on"
      : globalState === "off"
        ? "basic_controls.aria.not_all_outputs_on"
        : "basic_controls.aria.output_unknown_turn_all_on"));
    button.title = outputAllControlTitle(globalState === "on");
    applyBasicOutputPresentation();
    return;
  }
  const supported = supportedChannelsForCurrentModel();
  const allOn = supported.length > 0 && supported.every((channel) => channels.find((item) => Number(item.channel) === channel)?.output_enabled === true);
  button.textContent = t(allOn ? "basic_controls.output.all_off_control" : "basic_controls.output.all_on_control");
  button.classList.toggle("on", allOn);
  button.classList.toggle("off", !allOn);
  button.classList.remove("unknown");
  button.setAttribute("aria-pressed", String(allOn));
  button.setAttribute("aria-label", t(allOn ? "basic_controls.aria.all_outputs_on" : "basic_controls.aria.not_all_outputs_on"));
  button.title = outputAllControlTitle(allOn);
  applyBasicOutputPresentation();
}

function applyBasicPerChannelOutputPresentation(channel, button, presentation = basicOutputPresentation()) {
  const status = document.querySelector(`[data-basic-output-status="${channel}"]`);
  const info = document.querySelector(`[data-basic-output-info="${channel}"]`);
  const readOnly = presentation.mode === "e3646a-global"
    && presentation.capability.channels.includes(channel);

  button.hidden = false;
  if (readOnly) {
    button.disabled = true;
    button.textContent = t("basic_controls.output.controlled_by_all");
    button.classList.remove("on", "off");
    button.setAttribute("aria-pressed", "false");
    button.setAttribute("aria-label", t("basic_controls.aria.channel_output_control", {
      channel,
      state: button.textContent
    }));
    button.title = t("basic_controls.help.e3646a_global_output");
  }
  if (presentation.mode === "e3646a-disabled") {
    button.disabled = true;
    button.title = t("basic_controls.error.e3646a_capability");
  }

  if (status) {
    status.hidden = true;
  }
  if (info) {
    info.hidden = !readOnly;
    info.title = t("basic_controls.help.e3646a_global_output");
    info.setAttribute("aria-label", t("basic_controls.aria.e3646a_global_output_information"));
  }
}

function applyBasicAllOutputPresentation(button, presentation = basicOutputPresentation()) {
  if (presentation.mode === "e3646a-disabled") {
    button.disabled = true;
    button.title = t("basic_controls.error.e3646a_capability");
  }
}

function applyBasicOutputPresentation() {
  const presentation = basicOutputPresentation();
  const allButton = document.querySelector("[data-basic-all-output]");
  const capabilityStatus = document.getElementById("basic-output-capability-status");

  if (allButton) {
    applyBasicAllOutputPresentation(allButton, presentation);
  }
  if (capabilityStatus) {
    const disabled = presentation.mode === "e3646a-disabled";
    capabilityStatus.hidden = !disabled;
    capabilityStatus.textContent = disabled ? t("basic_controls.error.e3646a_capability") : "";
  }
  defaultChannels.forEach((channel) => {
    const button = document.querySelector(`[data-basic-output="${channel}"]`);
    if (button) applyBasicPerChannelOutputPresentation(channel, button, presentation);
  });
}

function renderBasicOutputActionStates() {
  defaultChannels.forEach((channel) => renderBasicOutputControlState(channel));
  renderBasicOutputControlState("all");
  applyBasicOutputPresentation();
}

function renderBasicOutputControlState(target) {
  const button = target === "all"
    ? document.querySelector("[data-basic-all-output]")
    : document.querySelector(`[data-basic-output="${target}"]`);
  if (!button) return;
  const unsupported = target === "all" ? "" : channelUnsupportedReason(target);
  const actionKey = basicActionKey("output", target);
  const ownAction = state.basicActionStates[actionKey];
  const lockAction = basicOutputLockAction(target);
  const enabled = target === "all"
    ? basicAllOutputsOn()
    : basicLiveChannel(Number(target))?.output_enabled === true;
  const commandMetaForState = commandMeta(enabled ? "output-off" : "output-on");
  button.disabled = Boolean(unsupported || lockAction || commandMetaForState.disabled);
  button.classList.toggle("basic-action-pending", Boolean(lockAction));
  button.classList.remove("basic-action-success");
  button.classList.toggle("basic-action-error", !lockAction && ownAction?.status === "error");
  if (unsupported) {
    button.title = unsupported;
  } else if (lockAction) {
    button.title = basicActionMessage(lockAction) || t("basic_controls.status.waiting_readback");
  } else if (commandMetaForState.disabled) {
    button.title = commandMetaForState.disabled_reason || t("basic_controls.error.output_unavailable");
  } else if (basicActionMessage(ownAction)) {
    button.title = basicActionMessage(ownAction);
  } else {
    button.title = commandMetaForState.live_support_status || button.title;
  }
  if (target === "all") applyBasicAllOutputPresentation(button);
  else applyBasicPerChannelOutputPresentation(Number(target), button);
}

function basicOutputLockAction(target) {
  const allAction = state.basicActionStates[basicActionKey("output", "all")];
  if (allAction?.status === "pending") return allAction;
  if (target === "all") {
    const presentation = basicOutputPresentation();
    const channels = presentation.mode === "e3646a-global"
      ? presentation.capability.channels
      : supportedChannelsForCurrentModel();
    return channels
      .map((channel) => state.basicActionStates[basicActionKey("output", channel)])
      .find((action) => action?.status === "pending") || null;
  }
  const channelAction = state.basicActionStates[basicActionKey("output", target)];
  return channelAction?.status === "pending" ? channelAction : null;
}

function clearResolvedBasicErrors(channel, liveChannel, fresh) {
  if (!fresh || !liveChannel) return;
  const setKey = basicActionKey("set", channel);
  const outputKey = basicActionKey("output", channel);
  if (state.basicActionStates[setKey]?.status === "error" && liveSetpointsMatchBasicInputs(channel, liveChannel)) {
    clearBasicActionState(setKey);
  }
  const outputAction = state.basicActionStates[outputKey];
  if (outputAction?.status === "pending" && outputAction.awaitingReadback === true && typeof outputAction.desiredOutput === "boolean" && liveChannel.output_enabled === outputAction.desiredOutput) {
    setBasicActionState(outputKey, "success", { key: "basic_controls.status.completed" }, outputAction);
  } else if (outputAction?.status === "error" && typeof outputAction.desiredOutput === "boolean" && liveChannel.output_enabled === outputAction.desiredOutput) {
    clearBasicActionState(outputKey);
  }
  const allAction = state.basicActionStates[basicActionKey("output", "all")];
  if (typeof allAction?.desiredOutput === "boolean") {
    const presentation = basicOutputPresentation();
    const globalState = presentation.mode === "e3646a-global" ? e3646aGlobalOutputState(presentation) : null;
    const channels = currentBasicPanel()?.channels || [];
    const allMatched = presentation.mode === "e3646a-global"
      ? globalState === (allAction.desiredOutput ? "on" : "off")
      : presentation.mode === "e3646a-disabled"
        ? false
        : supportedChannelsForCurrentModel().every((item) => channels.find((entry) => Number(entry.channel) === item)?.output_enabled === allAction.desiredOutput);
    if (allMatched && allAction.status === "pending" && allAction.awaitingReadback === true) {
      setBasicActionState(basicActionKey("output", "all"), "success", { key: "basic_controls.status.completed" }, allAction);
    } else if (allMatched && allAction.status === "error") {
      clearBasicActionState(basicActionKey("output", "all"));
    }
  }
}

function liveSetpointsMatchBasicInputs(channel, liveChannel) {
  const values = basicSetpointValues(channel);
  if (!values.ok) return false;
  const expected = values.parameters;
  if (expected.voltage !== undefined && !nearlyEqual(expected.voltage, liveChannel.set_voltage)) return false;
  if (expected.current !== undefined && !nearlyEqual(expected.current, liveChannel.set_current)) return false;
  return true;
}

function nearlyEqual(left, right) {
  return typeof right === "number" && Number.isFinite(right) && Math.abs(Number(left) - right) <= 1e-9;
}

function basicStatusText(status) {
  if (status === "success") return t("basic_controls.status.completed");
  if (status === "error") return t("basic_controls.status.failed");
  return t("basic_controls.status.live_source");
}

function setBasicStatus(text) {
  const status = document.getElementById("basic-command-status");
  if (status) status.textContent = text || t("basic_controls.status.live_source");
}

function refreshBasicControlsPresentation() {
  const panel = currentBasicPanel();
  const fresh = Boolean(panel && !panel.stale);
  defaultChannels.forEach((channel) => {
    const liveChannel = fresh ? (panel.channels || []).find((item) => Number(item.channel) === channel) : null;
    renderBasicOutputButton(channel, liveChannel, fresh);
  });
  renderBasicAllOutputButton(fresh ? panel.channels || [] : []);
  renderBasicOutputActionStates();
  defaultChannels.forEach((channel) => renderBasicChannelActionState(channel));
  applyBasicOutputPresentation();
  const active = state.basicActionStates[state.basicStatusActionKey];
  setBasicStatus(basicActionMessage(active) || basicStatusText(active?.status));
}


  return {
    basicActionKey,
    basicActionDisplayName,
    basicActionMessage,
    basicLiveChannel,
    basicChannelOutputState,
    e3646aGlobalOutputState,
    basicAllOutputsOn,
    setBasicActionState,
    clearBasicActionState,
    renderBasicActionState,
    renderBasicChannelActionState,
    updateBasicActionFromJob,
    syncBasicFromLivePanel,
    syncBasicSetpointInput,
    clearBasicInputDirty,
    renderBasicOutputButton,
    renderBasicAllOutputButton,
    applyBasicPerChannelOutputPresentation,
    applyBasicAllOutputPresentation,
    applyBasicOutputPresentation,
    renderBasicOutputActionStates,
    renderBasicOutputControlState,
    basicOutputLockAction,
    clearResolvedBasicErrors,
    liveSetpointsMatchBasicInputs,
    nearlyEqual,
    basicStatusText,
    setBasicStatus,
    refreshBasicControlsPresentation
  };
}
