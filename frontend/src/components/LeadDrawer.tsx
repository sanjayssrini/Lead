import React, { useEffect, useState } from "react";
import {
  CalendarPlus,
  ExternalLink,
  MessageSquareShare,
  Save,
  Trash2,
  X,
} from "lucide-react";
import type { Customer, CustomerStatus } from "../types";
import { PlatformBadge } from "./PlatformBadge";

interface LeadDrawerProps {
  customer: Customer | null;
  onClose: () => void;
  onSave: (
    customer: Customer,
    patch: Partial<{
      status: CustomerStatus;
      display_name: string;
      email: string;
      phone: string;
      deal_value: number;
      recommended_product: string;
      tags: string[];
      notes: string;
      drafted_dm: string;
    }>
  ) => Promise<void>;
  onOpenDm: (c: Customer, draft: string) => void;
  onOpenSchedule: (c: Customer) => void;
  onDelete: (c: Customer) => Promise<void>;
}

export const LeadDrawer: React.FC<LeadDrawerProps> = ({
  customer,
  onClose,
  onSave,
  onOpenDm,
  onOpenSchedule,
  onDelete,
}) => {
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [dealValue, setDealValue] = useState(0);
  const [recommendedProduct, setRecommendedProduct] = useState("");
  const [status, setStatus] = useState<CustomerStatus>("new");
  const [tagsText, setTagsText] = useState("");
  const [notes, setNotes] = useState("");
  const [draftedDm, setDraftedDm] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!customer) return;
    setDisplayName(customer.display_name);
    setEmail(customer.email);
    setPhone(customer.phone);
    setDealValue(customer.deal_value);
    setRecommendedProduct(customer.recommended_product);
    setStatus(customer.status);
    setTagsText(customer.tags.join(", "));
    setNotes(customer.notes);
    setDraftedDm(customer.drafted_dm);
  }, [customer]);

  if (!customer) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const tags = tagsText
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      await onSave(customer, {
        status,
        display_name: displayName,
        email,
        phone,
        deal_value: Number(dealValue) || 0,
        recommended_product: recommendedProduct,
        tags,
        notes,
        drafted_dm: draftedDm,
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <div className="drawer-card" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <PlatformBadge platform={customer.platform} />
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--ink-muted)" }}>
                @{customer.username}
              </span>
            </div>
            <h2 style={{ fontFamily: "var(--font-serif)", margin: 0, fontSize: 22 }}>
              {customer.display_name || customer.username}
            </h2>
          </div>
          <button className="btn btn-sm" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="post-quote">{customer.post_text}</div>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11.5, color: "var(--ink-muted)" }}>
          {customer.post_created_at
            ? `Posted at: ${new Date(customer.post_created_at).toLocaleString()}`
            : `Captured at: ${new Date(customer.created_at).toLocaleString()}`}
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            className="btn btn-primary btn-sm"
            onClick={() => onOpenDm(customer, draftedDm)}
          >
            <MessageSquareShare size={14} />
            Copy DM &amp; Open {customer.platform}
          </button>
          <button
            className="btn btn-sm"
            onClick={() => onOpenSchedule(customer)}
          >
            <CalendarPlus size={14} />
            Schedule Call
          </button>
          {customer.profile_url && (
            <a
              className="btn btn-sm"
              href={customer.profile_url}
              target="_blank"
              rel="noreferrer"
            >
              <ExternalLink size={14} />
              Profile
            </a>
          )}
        </div>

        <form onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="form-grid">
            <div className="field">
              <label>CRM Status</label>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as CustomerStatus)}
              >
                <option value="new">Fresh Lead (Inbox)</option>
                <option value="pending">DM Sent (Waiting Reply)</option>
                <option value="call_scheduled">Call Booked</option>
                <option value="success">Customer Won</option>
                <option value="rejected">Not a Fit / Passed</option>
              </select>
            </div>

            <div className="field">
              <label>Estimated Deal Value (₹ / $)</label>
              <input
                type="number"
                step="0.01"
                value={dealValue}
                onChange={(e) => setDealValue(Number(e.target.value))}
              />
            </div>

            <div className="field">
              <label>Customer Name</label>
              <input value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
            </div>

            <div className="field">
              <label>Product Match</label>
              <input
                value={recommendedProduct}
                onChange={(e) => setRecommendedProduct(e.target.value)}
              />
            </div>

            <div className="field">
              <label>Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="customer@example.com"
              />
            </div>

            <div className="field">
              <label>Phone / WhatsApp</label>
              <input
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+1 ..."
              />
            </div>
          </div>

          <div className="field">
            <label>Tags (comma separated)</label>
            <input
              value={tagsText}
              onChange={(e) => setTagsText(e.target.value)}
              placeholder="vip, whey-buyer, warm-reply"
            />
          </div>

          <div className="field">
            <label>Drafted DM Message</label>
            <textarea
              rows={3}
              value={draftedDm}
              onChange={(e) => setDraftedDm(e.target.value)}
            />
          </div>

          <div className="field">
            <label>Client CRM Notes</label>
            <textarea
              rows={4}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Track objections, sample flavor sent, follow-up date..."
            />
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 4 }}>
            <button
              type="button"
              className="btn btn-sm"
              style={{ color: "#9B2C2C", borderColor: "#E4B4B4" }}
              onClick={() => onDelete(customer)}
              title="Deletes card while keeping user & post blocked in dedupe ledger"
            >
              <Trash2 size={13} />
              Remove Card (Keep Dedupe Lock)
            </button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              <Save size={14} />
              {saving ? "Saving..." : "Save Record"}
            </button>
          </div>
        </form>

        <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14 }}>
          <div style={{ fontSize: 12, fontWeight: 700, textTransform: "uppercase", color: "var(--ink-muted)", marginBottom: 8 }}>
            Activity History ({customer.activities.length})
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {customer.activities.map((act) => (
              <div
                key={act.id}
                style={{
                  fontSize: 12.5,
                  padding: "7px 10px",
                  borderRadius: 8,
                  background: "var(--bg-canvas)",
                  border: "1px solid var(--border)",
                }}
              >
                <div style={{ fontWeight: 600 }}>{act.summary}</div>
                <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--ink-muted)" }}>
                  {new Date(act.created_at).toLocaleString()}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
