import React, { useEffect, useRef, useState } from "react";
import { CornerDownLeft, PanelRightClose, Terminal } from "lucide-react";
import { api } from "../api";
import type { AssistantAction, AssistantMessage, Customer, DmTone } from "../types";

interface AssistantPanelProps {
  selectedCustomer: Customer | null;
  defaultTone: DmTone;
  onClose: () => void;
  onExecuteAction: (action: AssistantAction) => void;
}

const QUICK_PROMPTS = [
  "Daily briefing",
  "Who should I DM first?",
  "Why did they score this?",
  "Rewrite DM punchy",
  "Handle price objection",
  "Find 10 leads",
];

export const AssistantPanel: React.FC<AssistantPanelProps> = ({
  selectedCustomer,
  defaultTone,
  onClose,
  onExecuteAction,
}) => {
  const [messages, setMessages] = useState<AssistantMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      engine: "local-scout",
      text: "Hey—I'm Scout. Think of me as your no-nonsense growth desk partner. Pick any lead card to brainstorm a custom DM, ask who's hottest in your inbox, or tell me to run a fresh social sweep.",
    },
  ]);
  const [input, setInput] = useState("");
  const [thinking, setThinking] = useState(false);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendQuery = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || thinking) return;

    const userMsg: AssistantMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      text: trimmed,
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setThinking(true);

    try {
      const history = messages
        .filter((m) => m.id !== "welcome")
        .slice(-6)
        .map((m) => ({ role: m.role, text: m.text }));
      const res = await api.queryAssistant({
        message: trimmed,
        customer_id: selectedCustomer?.id ?? null,
        tone: selectedCustomer?.dm_tone || defaultTone,
        history,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          text: res.reply,
          engine: res.engine,
          actions: res.actions,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: "assistant",
          text: `Ran into a snag talking to the backend: ${String(err)}`,
        },
      ]);
    } finally {
      setThinking(false);
    }
  };

  return (
    <aside className="assistant-panel">
      <div className="assistant-head">
        <div className="assistant-title-wrap">
          <div className="assistant-title">
            <Terminal size={17} color="var(--accent)" />
            Scout Copilot
          </div>
          <div className="assistant-sub">Sharp, blunt fitness outreach partner</div>
        </div>
        <button className="btn btn-sm" onClick={onClose} title="Collapse assistant">
          <PanelRightClose size={14} />
        </button>
      </div>

      <div className="assistant-context-bar">
        {selectedCustomer ? (
          <span>
            Focused on <strong>@{selectedCustomer.username}</strong> ({selectedCustomer.platform} · {selectedCustomer.intent_score}/100)
          </span>
        ) : (
          <span>Watching entire CRM database</span>
        )}
      </div>

      <div className="assistant-messages">
        {messages.map((m) => (
          <div key={m.id} className={`chat-bubble ${m.role}`}>
            <div>{m.text}</div>
            {m.actions && m.actions.length > 0 && (
              <div className="chat-actions">
                {m.actions.map((act, idx) => (
                  <button
                    key={idx}
                    type="button"
                    className="btn btn-soft btn-sm"
                    onClick={() => onExecuteAction(act)}
                  >
                    {act.label}
                  </button>
                ))}
              </div>
            )}
            {m.engine && m.role === "assistant" && (
              <div
                style={{
                  marginTop: 6,
                  fontFamily: "var(--font-mono)",
                  fontSize: 10.5,
                  color: "var(--ink-muted)",
                }}
              >
                via {m.engine}
              </div>
            )}
          </div>
        ))}
        {thinking && (
          <div className="chat-bubble assistant" style={{ color: "var(--ink-muted)" }}>
            Checking your leads...
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="assistant-prompts">
        {QUICK_PROMPTS.map((q) => (
          <button key={q} type="button" className="prompt-chip" onClick={() => sendQuery(q)}>
            {q}
          </button>
        ))}
      </div>

      <form
        className="assistant-input-bar"
        onSubmit={(e) => {
          e.preventDefault();
          sendQuery(input);
        }}
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask Scout anything about leads, DMs, calls..."
        />
        <button type="submit" className="btn btn-primary btn-sm" disabled={thinking}>
          <CornerDownLeft size={14} />
        </button>
      </form>
    </aside>
  );
};
