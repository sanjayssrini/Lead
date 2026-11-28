import React, { useEffect, useState } from "react";
import { Download, Plus, Save, Trash2 } from "lucide-react";
import { api } from "../api";
import type { DmTone, Product, SettingsConfig } from "../types";

interface ProductsSettingsViewProps {
  settings: SettingsConfig | null;
  onSettingsUpdated: (s: SettingsConfig) => void;
  onNotify: (msg: string) => void;
}

export const ProductsSettingsView: React.FC<ProductsSettingsViewProps> = ({
  settings,
  onSettingsUpdated,
  onNotify,
}) => {
  const [products, setProducts] = useState<Product[]>([]);
  const [form, setForm] = useState<SettingsConfig | null>(settings);
  const [keywordsText, setKeywordsText] = useState("");
  const [subredditsText, setSubredditsText] = useState("");
  const [apifyIdsText, setApifyIdsText] = useState("");

  // New product form
  const [prodName, setProdName] = useState("");
  const [prodCategory, setProdCategory] = useState("Clean Nutrition & Protein");
  const [prodPrice, setProdPrice] = useState(45);
  const [prodPitch, setProdPitch] = useState("");
  const [prodKeywords, setProdKeywords] = useState("");

  useEffect(() => {
    api.listProducts().then(setProducts);
  }, []);

  useEffect(() => {
    if (settings) {
      setForm(settings);
      setKeywordsText(settings.target_keywords.join(", "));
      setSubredditsText((settings.reddit_subreddits || []).join(", "));
      setApifyIdsText(settings.apify_dataset_ids.join(", "));
    }
  }, [settings]);

  const handleAddProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    const created = await api.createProduct({
      name: prodName,
      category: prodCategory,
      price: Number(prodPrice) || 0,
      pitch: prodPitch,
      keywords: prodKeywords
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean),
      product_url: "",
      active: true,
    });
    setProducts((prev) => [...prev, created]);
    setProdName("");
    setProdPitch("");
    setProdKeywords("");
    onNotify(`Added product "${created.name}" to Scout matcher.`);
  };

  const handleDeleteProduct = async (id: number) => {
    await api.deleteProduct(id);
    setProducts((prev) => prev.filter((p) => p.id !== id));
    onNotify("Removed product.");
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    const payload: SettingsConfig = {
      ...form,
      target_keywords: keywordsText
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean),
      reddit_subreddits: subredditsText
        .split(",")
        .map((s) => s.trim().replace(/^\/?r\//i, ""))
        .filter(Boolean),
      apify_dataset_ids: apifyIdsText
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean),
    };
    const saved = await api.saveSettings(payload);
    onSettingsUpdated(saved);
    onNotify("Settings saved to SQLite.");
  };

  const currency = settings?.currency_symbol || "₹";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="panel">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
          <div>
            <h2>Fitness Product Catalog</h2>
            <p style={{ margin: 0, fontSize: 13, color: "var(--ink-secondary)" }}>
              Scout automatically matches scraped leads against these products and drafts DMs around your exact pitches.
            </p>
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <a className="btn btn-sm" href="/api/export/csv" download>
              <Download size={13} /> Export CSV
            </a>
            <a className="btn btn-sm" href="/api/export/json" download>
              <Download size={13} /> Full JSON Backup
            </a>
          </div>
        </div>

        <div className="table-wrap" style={{ marginTop: 14 }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Product</th>
                <th>Category</th>
                <th>Price</th>
                <th>Pitch</th>
                <th>Match Keywords</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {products.map((p) => (
                <tr key={p.id}>
                  <td style={{ fontWeight: 700 }}>{p.name}</td>
                  <td>{p.category}</td>
                  <td style={{ fontFamily: "var(--font-mono)" }}>{currency}{p.price.toFixed(0)}</td>
                  <td style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>{p.pitch}</td>
                  <td style={{ fontFamily: "var(--font-mono)", fontSize: 11.5 }}>
                    {p.keywords.join(", ")}
                  </td>
                  <td>
                    <button
                      className="btn btn-sm"
                      onClick={() => handleDeleteProduct(p.id)}
                      title="Delete product"
                    >
                      <Trash2 size={13} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <form onSubmit={handleAddProduct} style={{ marginTop: 16, paddingTop: 14, borderTop: "1px solid var(--border)" }}>
          <div style={{ fontWeight: 700, fontSize: 13, marginBottom: 10 }}>Add New Fitness Product</div>
          <div className="form-grid">
            <div className="field">
              <label>Product Name</label>
              <input required value={prodName} onChange={(e) => setProdName(e.target.value)} placeholder="Collagen Hydration Mix" />
            </div>
            <div className="field">
              <label>Category</label>
              <input value={prodCategory} onChange={(e) => setProdCategory(e.target.value)} />
            </div>
            <div className="field">
              <label>Price ({currency})</label>
              <input type="number" value={prodPrice} onChange={(e) => setProdPrice(Number(e.target.value))} />
            </div>
            <div className="field">
              <label>Match Keywords (comma separated)</label>
              <input value={prodKeywords} onChange={(e) => setProdKeywords(e.target.value)} placeholder="joints, skin, hydration, recovery" />
            </div>
          </div>
          <div className="field" style={{ marginTop: 10 }}>
            <label>1-Line Honest Pitch</label>
            <input required value={prodPitch} onChange={(e) => setProdPitch(e.target.value)} placeholder="unflavored grass-fed collagen that dissolves cold with zero clump" />
          </div>
          <div style={{ marginTop: 10 }}>
            <button type="submit" className="btn btn-primary btn-sm">
              <Plus size={14} /> Add Product
            </button>
          </div>
        </form>
      </div>

      {form && (
        <form className="panel" onSubmit={handleSaveSettings}>
          <h2>Workspace, Assistant &amp; Platform API Keys</h2>
          <p style={{ margin: "0 0 14px", fontSize: 13, color: "var(--ink-secondary)" }}>
            Scout works locally out-of-the-box with zero keys. Optionally connect xAI Grok, Gemini, OpenAI, Reddit OAuth, X API v2, or Apify Datasets here.
          </p>

          <div className="form-grid">
            <div className="field">
              <label>Business / Brand Name</label>
              <input
                value={form.brand_name}
                onChange={(e) => setForm({ ...form, brand_name: e.target.value })}
              />
            </div>
            <div className="field">
              <label>Your Client's Name</label>
              <input
                value={form.client_name}
                onChange={(e) => setForm({ ...form, client_name: e.target.value })}
              />
            </div>
            <div className="field">
              <label>Target Audience / Region</label>
              <select
                value={form.target_region}
                onChange={(e) =>
                  setForm({
                    ...form,
                    target_region: e.target.value,
                    currency_symbol: e.target.value === "India" ? "₹" : "$",
                  })
                }
              >
                <option value="India">India (r/Fitness_India, X India, ₹ INR)</option>
                <option value="Global">Global ($ USD)</option>
              </select>
            </div>
            <div className="field">
              <label>Currency Symbol</label>
              <input
                value={form.currency_symbol}
                onChange={(e) => setForm({ ...form, currency_symbol: e.target.value })}
              />
            </div>
            <div className="field">
              <label>Default DM Tone</label>
              <select
                value={form.default_dm_tone}
                onChange={(e) => setForm({ ...form, default_dm_tone: e.target.value as DmTone })}
              >
                <option value="friendly">Friendly (Warm &amp; Conversational)</option>
                <option value="punchy">Punchy (Short &amp; Direct)</option>
                <option value="coach">Coach-Style (Value-First)</option>
              </select>
            </div>
            <div className="field">
              <label>Default Call Meeting Link</label>
              <input
                value={form.default_meeting_link}
                onChange={(e) => setForm({ ...form, default_meeting_link: e.target.value })}
              />
            </div>
          </div>

          <div className="field" style={{ marginTop: 12 }}>
            <label>Default Target Keywords</label>
            <input value={keywordsText} onChange={(e) => setKeywordsText(e.target.value)} />
          </div>

          <div className="form-grid" style={{ marginTop: 12 }}>
            <div className="field">
              <label>Reddit Subreddits (comma separated)</label>
              <input
                value={subredditsText}
                onChange={(e) => setSubredditsText(e.target.value)}
                placeholder="Fitness_India, indianfitness, TwoXIndia, Fitness"
              />
            </div>
            <div className="field">
              <label>Reddit Discovery Scope</label>
              <select
                value={form.reddit_search_all ? "all" : "subs"}
                onChange={(e) => setForm({ ...form, reddit_search_all: e.target.value === "all" })}
              >
                <option value="all">Custom Subreddits + Auto-Discover Across All Reddit</option>
                <option value="subs">Only Listed Subreddits</option>
              </select>
            </div>
          </div>

          <h3 style={{ marginTop: 20 }}>Smart Assistant Brain (Optional Cloud LLM Upgrade)</h3>
          <div className="form-grid">
            <div className="field">
              <label>Assistant Engine</label>
              <select
                value={form.llm_provider}
                onChange={(e) =>
                  setForm({
                    ...form,
                    llm_provider: e.target.value as SettingsConfig["llm_provider"],
                  })
                }
              >
                <option value="local">Built-in Local Scout Engine (Zero API Key)</option>
                <option value="xai">xAI Grok API (api.x.ai)</option>
                <option value="gemini">Google Gemini API</option>
                <option value="openai">OpenAI API</option>
              </select>
            </div>
            <div className="field">
              <label>LLM API Key (optional)</label>
              <input
                type="password"
                value={form.llm_api_key}
                onChange={(e) => setForm({ ...form, llm_api_key: e.target.value })}
                placeholder="xai-... / AIza... / sk-..."
              />
            </div>
            <div className="field">
              <label>Model Override (optional)</label>
              <input
                value={form.llm_model}
                onChange={(e) => setForm({ ...form, llm_model: e.target.value })}
                placeholder="grok-3-mini / gemini-2.5-flash"
              />
            </div>
          </div>

          <h3 style={{ marginTop: 20 }}>Optional Platform API Connectors</h3>
          <div className="form-grid">
            <div className="field">
              <label>Reddit Client ID</label>
              <input
                value={form.reddit_client_id}
                onChange={(e) => setForm({ ...form, reddit_client_id: e.target.value })}
              />
            </div>
            <div className="field">
              <label>Reddit Client Secret</label>
              <input
                type="password"
                value={form.reddit_client_secret}
                onChange={(e) => setForm({ ...form, reddit_client_secret: e.target.value })}
              />
            </div>
            <div className="field">
              <label>X (Twitter) Bearer Token</label>
              <input
                type="password"
                value={form.x_bearer_token}
                onChange={(e) => setForm({ ...form, x_bearer_token: e.target.value })}
              />
            </div>
            <div className="field">
              <label>Apify Token (IG / TikTok / FB)</label>
              <input
                type="password"
                value={form.apify_token}
                onChange={(e) => setForm({ ...form, apify_token: e.target.value })}
              />
            </div>
          </div>
          <div className="field" style={{ marginTop: 10 }}>
            <label>Apify Dataset IDs (comma separated)</label>
            <input value={apifyIdsText} onChange={(e) => setApifyIdsText(e.target.value)} />
          </div>

          <div style={{ marginTop: 16, display: "flex", justifyContent: "flex-end" }}>
            <button type="submit" className="btn btn-primary">
              <Save size={14} /> Save Configuration
            </button>
          </div>
        </form>
      )}
    </div>
  );
};
