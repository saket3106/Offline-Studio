// The model menu above the chat.
import React, { useEffect, useRef, useState } from "react";
import { formatModelName, modelBlurb, qualityLabel } from "./uiLogic.js";
import { usePresence } from "./presence.js";
import { ArrowUpRight, Check, ChevronDown, SquarePen } from "lucide-react";
import { call, modelDisplayName, parse, useDismissiblePanel } from "./appCore.jsx";

function modelHealthSummary(modelHealth = {}) {

  if (modelHealth.modelSelectionState === "missing-model" || modelHealth.loadState === "missing-model") return { label: "Select a model", tone: "idle" };

  if (["error", "failed"].includes(modelHealth.loadState) || modelHealth.testState === "failed" || (modelHealth.lastError && !modelHealth.loaded && modelHealth.testState !== "passed")) return { label: "Needs attention", tone: "error" };

  if (["loading", "testing"].includes(modelHealth.loadState) || modelHealth.testState === "testing") return { label: "Loading model", tone: "loading" };

  if (modelHealth.loaded) return { label: "Model ready", tone: "ready" };

  if (modelHealth.runtimePresent === false) return { label: "Engine missing", tone: "error" };

  if (modelHealth.runtimePresent) return { label: "Not loaded yet", tone: "idle" };

  return { label: "Checking local model", tone: "idle" };

}

function formatBytes(bytes) {

  const value = Number(bytes);

  if (!Number.isFinite(value) || value <= 0) return "";

  return value >= 1024 ** 3 ? `${(value / 1024 ** 3).toFixed(1)} GB` : `${(value / 1024 ** 2).toFixed(0)} MB`;

}

export function ModelSelector({ modelHealth, currentChat, bridge, busy = false, onRefresh, onOpenSettings, onOpenChat }) {

  const [open, setOpen] = useState(false);
  const modelPresence = usePresence(open);

  const [availableModels, setAvailableModels] = useState([]);

  const [chatModel, setChatModel] = useState("");

  const [switching, setSwitching] = useState(false);

  const [selectionError, setSelectionError] = useState("");
  const modelChatRef = useRef(currentChat);
  modelChatRef.current = currentChat;
  const modelRefreshEpoch = useRef(0);

  const panelRef = useRef(null);

  useDismissiblePanel(open, setOpen, panelRef);

  const health = modelHealthSummary(modelHealth);

  const inMemory = modelHealth.runtimeLoaded ? formatModelName(modelHealth.runtimeModelName || "Local model").name : modelHealth.loaded ? modelDisplayName(modelHealth) : "";
  const context = Number(modelHealth.effectiveContext || modelHealth.context);
  const fetchModels = async () => {
    const epoch = ++modelRefreshEpoch.current;
    const chat = currentChat;
    const applicable = () => epoch === modelRefreshEpoch.current && chat === modelChatRef.current;

    try {

      if (bridge?.listLocalModels) {

        const raw = await call(bridge, "listLocalModels");

        const res = parse(raw, {});

        if (!res.ok) throw new Error(res.error || "Local models could not be read.");
        if (applicable() && Array.isArray(res.models)) setAvailableModels(res.models);

      }

      if (currentChat && bridge?.getChatModel) {

        const cm = await call(bridge, "getChatModel", currentChat);

        if (applicable()) setChatModel(cm || "");

      } else if (applicable()) setChatModel("");

    } catch (error) { if (applicable()) setSelectionError(error?.message || "Local models could not be read."); }

  };

  useEffect(() => {
    setChatModel(""); setSelectionError(""); fetchModels();
    return () => { modelRefreshEpoch.current++; };
  }, [bridge, currentChat]);

  const handleSelectModel = async (modelId) => {

    if (busy || switching || !currentChat || !bridge?.setChatModel) return;

    setSwitching(true);
    setSelectionError("");
    const chat = currentChat;

    try {

      const result = parse(await call(bridge, "setChatModel", chat, modelId), {});
      if (!result?.ok) throw new Error(result?.error || "Conversation model was not changed.");

      if (modelChatRef.current === chat) setChatModel(modelId);

      onRefresh?.();

    } catch (error) { if (modelChatRef.current === chat) setSelectionError(error?.message || "Conversation model was not changed."); }
    finally {

      setSwitching(false);

    }

  };

  const handleNewChatWithModel = async (modelId) => {

    if (busy || switching || !bridge?.newChatWithModel) return;

    setSwitching(true); setSelectionError("");
    try {
      const id = await call(bridge, "newChatWithModel", modelId);
      if (!id) throw new Error("The conversation could not be created. Finish the current task and retry.");
      if (onOpenChat && await onOpenChat(id) === false) throw new Error("The new conversation could not be opened. Select it from history and retry.");
      setOpen(false); onRefresh?.();
    } catch (error) { setSelectionError(error?.message || "The conversation could not be created."); }
    finally { setSwitching(false); }

  };

  // Find active display title

  const activeModel = availableModels.find(m => m.id === chatModel || m.path === chatModel);

  const modelName = m => formatModelName(m.name || m.path || "").name || m.name;
  const currentDisplay = activeModel ? modelName(activeModel) : chatModel ? formatModelName(chatModel).name : modelDisplayName(modelHealth);
  const statusLine = health.tone === "loading" ? "Getting ready…" : health.tone === "error" ? health.label : !inMemory ? "Starts with your next message" : inMemory === currentDisplay ? "Ready" : `${inMemory} is loaded now; this one starts with your next message`;
  // A quality word only where two files of the same model would otherwise look identical.
  const twins = new Set(availableModels.map(modelName).filter((name, i, all) => all.indexOf(name) !== i));
  const modelNote = m => [modelBlurb(m), twins.has(modelName(m)) && qualityLabel(m.quantizationLabel), formatBytes(m.fileBytes)].filter(Boolean).join(" · ");
  return <div className="model-selector" ref={panelRef}>

    <button type="button" className="model-chip" title={`${currentDisplay}. ${statusLine}`} aria-label={`Current model: ${currentDisplay}`} aria-haspopup="dialog" aria-expanded={open} onClick={() => { const next = !open; setOpen(next); if (next) { fetchModels(); onRefresh?.(); } }}>
      <span>{currentDisplay}</span><ChevronDown size={13} aria-hidden="true" />
    </button>

    {modelPresence.mounted && <section className={"model-popover" + (modelPresence.closing ? " is-closing" : "")} role="dialog" aria-label="Current local model" {...modelPresence.props}>

      <div className="model-menu-now">
        <strong>{currentDisplay}</strong>
        <small>{statusLine}</small>
        {context > 0 && <small>Reads back about {(Math.round(context * .75 / 500) * 500).toLocaleString()} words of a chat</small>}
      </div>
      {selectionError && <p className="settings-feedback is-error" role="alert">{selectionError}</p>}
      {availableModels.length > 0 && <div className="model-selector-list">

        <div className="model-selector-heading">{currentChat ? "Model for this chat" : "Model for the next chat"}</div>

        <button

          type="button"

          className={`model-option-btn ${!chatModel ? 'is-active' : ''}`}

          aria-pressed={!chatModel}

          onClick={() => currentChat ? handleSelectModel("") : handleNewChatWithModel("")}

          disabled={switching || busy}

        >

          <span className="model-option-text"><span className="truncate">Default model</span><small>{modelHealth.modelName ? `${modelDisplayName(modelHealth)}, as chosen in Settings` : "None chosen yet"}</small></span>

          {!chatModel && <Check size={13} />}

        </button>

        {availableModels.map(m => {

          const isSelected = chatModel === m.id || chatModel === m.path;

          const isDefault = !!modelHealth.modelName && modelName(m) === modelDisplayName(modelHealth) && (!twins.has(modelName(m)) || modelHealth.modelPath === m.path);
          return <div key={m.id} className="model-option-row">

            <button

              type="button"

              className={`model-option-btn ${isSelected ? 'is-active' : ''}`}

              aria-pressed={isSelected}

              onClick={() => currentChat ? handleSelectModel(m.path || m.id) : handleNewChatWithModel(m.path || m.id)}

              disabled={switching || busy || !m.selectable || m.fileState !== "present"}
              title={m.selectionWarning}

            >

              <span className="model-option-text"><span className="truncate">{modelName(m)}{isDefault && <span className="model-default-badge">Default</span>}</span>

              <small>{modelNote(m)}</small></span>{isSelected && <Check size={13} aria-hidden="true" />}

            </button>

            <button

              type="button"

              title="New chat with this model"
              disabled={switching || busy || !m.selectable || m.fileState !== "present"}

              aria-label={`New chat with ${modelName(m)}`} className="icon-button model-option-new"

              onClick={() => handleNewChatWithModel(m.path || m.id)}

            >

              <SquarePen size={14} aria-hidden="true" />

            </button>

          </div>;

        })}

      </div>}

      <div className="model-popover-actions">

        <button type="button" className="popover-action" onClick={() => { setOpen(false); onOpenSettings?.(); }}>Open model settings <ArrowUpRight size={14} /></button>

      </div>

    </section>}

  </div>;

}
