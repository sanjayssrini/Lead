import React, { useEffect, useRef, useState } from "react";
import { CornerDownLeft, MessageCircleHeart, X } from "lucide-react";
import { api } from "../api";
import type { AssistantAction, AssistantMessage, Customer, DmTone } from "../types";

interface AssistantPanelProps {
  selectedCustomer: Customer | null;
  defaultTone: DmTone;
  onClose: () => void;
  onExecuteAction: (action: AssistantAction) => void;
}

const QUICK_PROMPTS = [
  "Who should I message first?",
  "Make the message warmer",
  "What if they say it's too expensive?",
  "How are my sales doing?",
  "Find 10 new customers",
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
      text: "Hi! I'm your personal fitness sales assistant. Ask me who to message first, ask me to rewrite any DM, or tell me what kind of customers to go find!",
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
          actions: res.actions,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: "assistant",
          text: `Sorry, something hiccuped: ${String(err)}`,
        },
      ]);
    } finally {
      setThinking(false);
    }
  };

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside className="drawer-card assistant-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="assistant-head">
          <div>
            <div
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: 19,
                fontWeight: 600,
                display: "flex",
                alignItems: "center",
                gap: 8,
              }}
            >
              <MessageCircleHeart size={19} color="var(--accent)" />
              Your Sales Assistant
            </div>
            <div style={{ fontSize: 12.5, color: "var(--ink-muted)" }}>
              {selectedCustomer
                ? `Helping with ${selectedCustomer.display_name || selectedCustomer.username}`
                : "Here whenever you need help"}
            </div>
          </div>
          <button className="btn btn-sm" onClick={onClose} aria-label="Close assistant">
            <X size={15} />
          </button>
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
            </div>
          ))}
          {thinking && (
            <div className="chat-bubble assistant" style={{ color: "var(--ink-muted)" }}>
              Thinking...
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
            placeholder="Ask me anything..."
          />
          <button type="submit" className="btn btn-primary btn-sm" disabled={thinking}>
            <CornerDownLeft size={14} />
          </button>
        </form>
      </aside>
    </div>
  );
};
