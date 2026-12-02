import React, { useState } from "react";
import { PlusCircle, X } from "lucide-react";
import { api } from "../api";

import type { Customer } from "../types";

interface QuickAddModalProps {
  onClose: () => void;
  onAdded: (message: string, inserted?: Customer[]) => Promise<void>;
}

export const QuickAddModal: React.FC<QuickAddModalProps> = ({ onClose, onAdded }) => {
  const [platform, setPlatform] = useState("instagram");
  const [username, setUsername] = useState("");
  const [postText, setPostText] = useState("");
  const [postUrl, setPostUrl] = useState("");
  const [saving, setSaving] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await api.ingestManualBatch([
        {
          platform,
          username,
          display_name: username,
          post_text: postText,
          post_url: postUrl,
        },
      ]);
      if (res.run.inserted_new > 0) {
        await onAdded(
          `Added @${username} from ${platform} and wrote a DM for you!`,
          res.inserted_customers
        );
      } else {
        await onAdded(`Already saved before—skipped duplicate for @${username}.`, []);
      }
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <div>
            <h2 style={{ fontFamily: "var(--font-serif)", margin: 0, fontSize: 20 }}>
              Add a Customer Manually
            </h2>
            <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
              Spotted someone on Instagram, Facebook, Threads, X, or Reddit? Paste them here.
            </div>
          </div>
          <button className="btn btn-sm" onClick={onClose}>
            <X size={14} />
          </button>
        </div>

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="form-grid">
            <div className="field">
              <label>Which App?</label>
              <select value={platform} onChange={(e) => setPlatform(e.target.value)}>
                <option value="instagram">Instagram</option>
                <option value="facebook">Facebook</option>
                <option value="threads">Threads</option>
                <option value="x">X (Twitter)</option>
                <option value="reddit">Reddit</option>
              </select>
            </div>
            <div className="field">
              <label>Their Username</label>
              <input
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. priya_lifts"
              />
            </div>
          </div>

          <div className="field">
            <label>What did they write or ask?</label>
            <textarea
              required
              rows={3}
              value={postText}
              onChange={(e) => setPostText(e.target.value)}
              placeholder="e.g. Looking for a clean whey protein without bloating..."
            />
          </div>

          <div className="field">
            <label>Post Link (Optional)</label>
            <input
              value={postUrl}
              onChange={(e) => setPostUrl(e.target.value)}
              placeholder="https://instagram.com/p/..."
            />
          </div>

          <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 4 }}>
            <button type="button" className="btn" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              <PlusCircle size={14} />
              {saving ? "Adding..." : "Save & Write DM"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
