import React, { useMemo, useState } from "react";
import {
  ArrowRight,
  CalendarCheck,
  Check,
  CheckCircle2,
  MapPin,
  MessageSquareShare,
  PackagePlus,
  Play,
  Plus,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../api";
import type { Product } from "../types";

interface OnboardingWizardProps {
  userUid: string;
  userName?: string | null;
  products: Product[];
  currencySymbol: string;
  onProductsChanged: (next: Product[]) => void;
  onCompleteAndSearch: (opts: { platforms: string[]; keywords: string[] }) => void;
  onSkipToApp: () => void;
}

const QUICK_STARTERS = [
  {
    label: "Whey / Protein",
    name: "Clean Whey & Plant Protein",
    category: "Fitness & Nutrition",
    price: 1899,
    keywords: "protein powder, whey, muscle gain, gym, vegetarian protein, fitness",
    pitch: "clean daily protein blend for muscle recovery and lean strength",
  },
  {
    label: "Hair & Skin Serum",
    name: "Marine Collagen & Hair Care",
    category: "Skin & Hair Care",
    price: 1499,
    keywords: "hair fall, hairfall, hair loss, skin glow, dandruff, skincare, collagen",
    pitch: "targeted skin & hair nutrition for glow and stronger roots",
  },
  {
    label: "Weight & Meal Shake",
    name: "Daily Meal & Weight Shake",
    category: "Weight Management",
    price: 1990,
    keywords: "weight loss, fat loss, belly fat, meal replacement, pcod, pcos",
    pitch: "balanced low-calorie meal shake for sustainable fat loss",
  },
  {
    label: "Gut & Acidity Relief",
    name: "Probiotic & Aloe Gut Care",
    category: "Digestive Wellness",
    price: 1299,
    keywords: "bloating, acidity, gas, gut health, digestion, constipation",
    pitch: "gentle daily digestive support for bloating and acidity relief",
  },
  {
    label: "1-on-1 Coaching",
    name: "Personal Fitness & Diet Coaching",
    category: "Coaching & Services",
    price: 2999,
    keywords: "personal trainer, diet plan, nutritionist, workout, fat loss, pcos",
    pitch: "customized South Indian home-food meal & workout coaching",
  },
  {
    label: "Joint & Mobility",
    name: "Joint & Knee Care Formula",
    category: "Joint & Mobility",
    price: 1690,
    keywords: "joint pain, knee pain, stairs, calcium, vitamin d, parents knee",
    pitch: "daily joint comfort & bone strength support",
  },
];

const AUTO_KEYWORD_HINTS: Array<{ match: RegExp; suggestions: string[] }> = [
  { match: /hair|scalp|dandruff|serum|shampoo/i, suggestions: ["hair fall", "hairfall", "hair thinning", "dandruff", "hard water"] },
  { match: /skin|glow|collagen|acne|cream|facial/i, suggestions: ["skin glow", "dull skin", "pigmentation", "bridal", "skincare"] },
  { match: /weight|fat|slim|meal|shake|diet/i, suggestions: ["weight loss", "belly fat", "fat loss", "calorie deficit", "pcos"] },
  { match: /protein|whey|muscle|gym|creatine/i, suggestions: ["protein", "whey", "muscle gain", "gym", "post workout"] },
  { match: /gut|aloe|acid|bloat|fiber|probiotic/i, suggestions: ["bloating", "acidity", "gut health", "constipation", "digestion"] },
  { match: /coach|consult|plan|train|course/i, suggestions: ["diet plan", "personal trainer", "coaching", "workout", "nutritionist"] },
  { match: /saas|software|app|crm|tool|agency/i, suggestions: ["looking for tool", "software", "automation", "agency", "recommendations"] },
];

const TUTORIAL_PLATFORMS = [
  { id: "reddit", label: "Reddit" },
  { id: "instagram", label: "Instagram" },
  { id: "x", label: "X (Twitter)" },
  { id: "threads", label: "Threads" },
  { id: "facebook", label: "Facebook" },
  { id: "quora", label: "Quora" },
];

export const OnboardingWizard: React.FC<OnboardingWizardProps> = ({
  userUid,
  userName,
  products,
  currencySymbol,
  onProductsChanged,
  onCompleteAndSearch,
  onSkipToApp,
}) => {
  const [stage, setStage] = useState<"products" | "tutorial">(products.length >= 3 ? "tutorial" : "products");
  const [tutStep, setTutStep] = useState<0 | 1 | 2>(0);

  // Quick-add form state
  const [name, setName] = useState("");
  const [category, setCategory] = useState("Fitness & Nutrition");
  const [price, setPrice] = useState("1499");
  const [keywords, setKeywords] = useState("");
  const [pitch, setPitch] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // Interactive tutorial state
  const [selectedProductIds, setSelectedProductIds] = useState<number[]>(() =>
    products.slice(0, 3).map((p) => p.id)
  );
  const [selectedPlatforms, setSelectedPlatforms] = useState<string[]>([
    "reddit",
    "instagram",
    "x",
    "threads",
    "facebook",
    "quora",
  ]);
  const [demoWarmupCopied, setDemoWarmupCopied] = useState(false);
  const [demoDmSent, setDemoDmSent] = useState(false);
  const [demoBooked, setDemoBooked] = useState(false);

  const suggestedKeywords = useMemo(() => {
    const out = new Set<string>();
    for (const rule of AUTO_KEYWORD_HINTS) {
      if (rule.match.test(name) || rule.match.test(category)) {
        rule.suggestions.forEach((s) => out.add(s));
      }
    }
    if (out.size === 0 && name.trim().length >= 3) {
      out.add(name.trim().toLowerCase());
      out.add("looking for");
      out.add("recommendations");
    }
    return Array.from(out).slice(0, 6);
  }, [name, category]);

  const applyStarter = (tpl: (typeof QUICK_STARTERS)[number]) => {
    setName(tpl.name);
    setCategory(tpl.category);
    setPrice(String(tpl.price));
    setKeywords(tpl.keywords);
    setPitch(tpl.pitch);
    setErr(null);
  };

  const appendKeywordChip = (kw: string) => {
    const existing = keywords
      .split(",")
      .map((x) => x.trim().toLowerCase())
      .filter(Boolean);
    if (existing.includes(kw.toLowerCase())) return;
    setKeywords((prev) => (prev.trim() ? `${prev.trim()}, ${kw}` : kw));
  };

  const handleAddProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setErr("Enter a product or service name first.");
      return;
    }
    setSaving(true);
    setErr(null);
    try {
      const kwList = keywords
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean);
      const created = await api.createProduct({
        name: name.trim(),
        category: category.trim() || "General",
        price: Number(price) || 0,
        pitch: pitch.trim() || `solves customer needs around ${name.trim()}`,
        keywords: kwList.length > 0 ? kwList : [name.trim().toLowerCase()],
        product_url: "",
        active: true,
      });
      const next = [...products, created];
      onProductsChanged(next);
      setSelectedProductIds((prev) => [...prev, created.id]);
      setName("");
      setKeywords("");
      setPitch("");
    } catch (e2) {
      setErr(String(e2));
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteProduct = async (id: number) => {
    await api.deleteProduct(id);
    const next = products.filter((p) => p.id !== id);
    onProductsChanged(next);
    setSelectedProductIds((prev) => prev.filter((x) => x !== id));
  };

  const finishOnboardingAndSearch = () => {
    localStorage.setItem(`stridedesk_onboarded_${userUid}`, "1");
    localStorage.setItem("stridedesk_tutorial_v1", "1");
    const chosenProds = products.filter((p) => selectedProductIds.includes(p.id));
    const kwPool = (chosenProds.length > 0 ? chosenProds : products)
      .flatMap((p) => (p.keywords && p.keywords.length > 0 ? p.keywords : [p.name]))
      .slice(0, 10);
    onCompleteAndSearch({
      platforms: selectedPlatforms,
      keywords: kwPool,
    });
  };

  const firstProduct = products[0];
  const needed = Math.max(0, 3 - products.length);

  return (
    <div
      style={{
        minHeight: "100vh",
        background: "var(--bg-canvas)",
        padding: "24px 16px 48px",
        display: "flex",
        justifyContent: "center",
        alignItems: "flex-start",
      }}
    >
      <div
        className="panel"
        style={{
          maxWidth: 820,
          width: "100%",
          padding: "26px 24px",
          display: "flex",
          flexDirection: "column",
          gap: 18,
          boxShadow: "0 18px 50px rgba(24, 24, 27, 0.08)",
        }}
      >
        {/* Top Progress Header */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
          <div>
            <div className="brand-title" style={{ fontSize: 20 }}>
              StrideDesk <span className="brand-dot" />
            </div>
            <div style={{ fontSize: 12.5, color: "var(--ink-secondary)", marginTop: 2 }}>
              Welcome{userName ? `, ${userName.split(" ")[0]}` : ""}! Set up your workspace in 60 seconds.
            </div>
          </div>

          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <span className={`pill-btn ${stage === "products" ? "active" : ""}`} style={{ cursor: "default", fontSize: 12 }}>
              1. Add 3+ Products ({Math.min(3, products.length)}/3)
            </span>
            <span className={`pill-btn ${stage === "tutorial" ? "active" : ""}`} style={{ cursor: "default", fontSize: 12 }}>
              2. Interactive Search Tour
            </span>
          </div>
        </div>

        {stage === "products" && (
          <>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <h1 style={{ fontFamily: "var(--font-serif)", fontSize: 26, margin: 0 }}>
                What do you sell? Add at least 3 products to search
              </h1>
              <p style={{ margin: 0, fontSize: 14, color: "var(--ink-secondary)" }}>
                StrideDesk uses your products and keywords to hunt real South India buyers across Reddit, Instagram, X, Threads, Facebook &amp; Quora.
              </p>
              {/* Visual 3-slot progress bar */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8, marginTop: 6 }}>
                {[0, 1, 2].map((idx) => {
                  const filled = Boolean(products[idx]);
                  return (
                    <div
                      key={idx}
                      style={{
                        height: 8,
                        borderRadius: 999,
                        background: filled ? "var(--status-success)" : "var(--border)",
                        transition: "background 0.25s ease",
                      }}
                    />
                  );
                })}
              </div>
            </div>

            {/* 1-Tap Quick Templates */}
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-secondary)", marginBottom: 7, display: "flex", alignItems: "center", gap: 6 }}>
                <Sparkles size={13} color="var(--accent)" /> Need inspiration? Tap a starter template to pre-fill (editable):
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
                {QUICK_STARTERS.map((tpl) => (
                  <button
                    key={tpl.label}
                    type="button"
                    className={`pill-btn ${name === tpl.name ? "active" : ""}`}
                    style={{ fontSize: 12.5, padding: "5px 11px" }}
                    onClick={() => applyStarter(tpl)}
                  >
                    + {tpl.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Super-easy Add Product Form */}
            <form
              onSubmit={handleAddProduct}
              style={{
                background: "var(--bg-canvas)",
                border: "1px solid var(--border)",
                borderRadius: 14,
                padding: 16,
                display: "flex",
                flexDirection: "column",
                gap: 11,
              }}
            >
              <div style={{ display: "grid", gridTemplateColumns: "2fr 1.2fr 0.8fr", gap: 10 }}>
                <label className="field-label">
                  Product / Service Name *
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Rosemary Hair Growth Serum"
                  />
                </label>
                <label className="field-label">
                  Category
                  <input
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    placeholder="e.g. Skin & Hair Care"
                  />
                </label>
                <label className="field-label">
                  Price ({currencySymbol})
                  <input
                    type="number"
                    min="0"
                    value={price}
                    onChange={(e) => setPrice(e.target.value)}
                  />
                </label>
              </div>

              <label className="field-label">
                Buyer Search Keywords (comma-separated — what customers complain or ask about)
                <input
                  value={keywords}
                  onChange={(e) => setKeywords(e.target.value)}
                  placeholder="e.g. hair fall, dandruff, thinning hair, hard water"
                />
              </label>

              {suggestedKeywords.length > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
                  <span style={{ fontSize: 11.5, color: "var(--ink-muted)", fontWeight: 600 }}>Tap to add keyword:</span>
                  {suggestedKeywords.map((kw) => (
                    <button
                      key={kw}
                      type="button"
                      className="pill-btn"
                      style={{ fontSize: 11.5, padding: "3px 9px" }}
                      onClick={() => appendKeywordChip(kw)}
                    >
                      + {kw}
                    </button>
                  ))}
                </div>
              )}

              <label className="field-label">
                1-Line Benefit (used to tailor DMs automatically)
                <input
                  value={pitch}
                  onChange={(e) => setPitch(e.target.value)}
                  placeholder="e.g. lightweight scalp serum that reduces hard-water hair fall in 4 weeks"
                />
              </label>

              {err && <div style={{ color: "#b91c1c", fontSize: 12.5, fontWeight: 600 }}>{err}</div>}

              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  <Plus size={15} /> {saving ? "Adding..." : "Add This Product"}
                </button>
              </div>
            </form>

            {/* Added Products List */}
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ fontSize: 13, fontWeight: 700, color: "var(--ink-secondary)" }}>
                Your Search Catalog ({products.length} added{needed > 0 ? ` · ${needed} more required` : " · Ready!"})
              </div>
              {products.length === 0 ? (
                <div style={{ fontSize: 13, color: "var(--ink-muted)", padding: "10px 0" }}>
                  No products added yet — tap a template above or type your first product!
                </div>
              ) : (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(230px, 1fr))", gap: 10 }}>
                  {products.map((p) => (
                    <div
                      key={p.id}
                      style={{
                        border: "1px solid var(--border)",
                        borderRadius: 12,
                        padding: "10px 12px",
                        background: "#fff",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "flex-start",
                        gap: 8,
                      }}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 700, fontSize: 13.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {p.name}
                        </div>
                        <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                          {p.category} · {currencySymbol}{Number(p.price || 0).toFixed(0)}
                        </div>
                        <div style={{ fontSize: 11.5, color: "var(--ink-muted)", marginTop: 3 }}>
                          {(p.keywords || []).slice(0, 4).join(", ")}
                        </div>
                      </div>
                      <button
                        type="button"
                        className="btn btn-sm"
                        style={{ padding: "4px 7px" }}
                        onClick={() => handleDeleteProduct(p.id)}
                        title="Remove product"
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, paddingTop: 6, borderTop: "1px solid var(--border)" }}>
              <span style={{ fontSize: 12.5, color: needed > 0 ? "var(--ink-secondary)" : "var(--status-success)", fontWeight: 600 }}>
                {needed > 0
                  ? `Add ${needed} more product${needed === 1 ? "" : "s"} to unlock the interactive search tour`
                  : "Awesome! Your 3+ products are ready to hunt buyers."}
              </span>
              <button
                type="button"
                className="btn btn-primary btn-lg"
                disabled={needed > 0}
                onClick={() => {
                  setSelectedProductIds(products.map((p) => p.id));
                  setStage("tutorial");
                  setTutStep(0);
                }}
              >
                <PackagePlus size={16} /> Continue to Interactive Search Guide <ArrowRight size={15} />
              </button>
            </div>
          </>
        )}

        {stage === "tutorial" && (
          <>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
              <span style={{ fontSize: 12, fontWeight: 700, color: "var(--accent)", background: "var(--accent-soft)", padding: "4px 11px", borderRadius: 999 }}>
                Interactive Search Tour · Step {tutStep + 1} of 3
              </span>
              <button type="button" className="btn btn-sm" onClick={() => setStage("products")}>
                Edit My Products ({products.length})
              </button>
            </div>

            {tutStep === 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <h2 style={{ fontFamily: "var(--font-serif)", fontSize: 24, margin: 0 }}>
                  Step 1: Toggle which of your products to hunt today
                </h2>
                <p style={{ margin: 0, fontSize: 14, color: "var(--ink-secondary)" }}>
                  Tap any of the products you just added below! StrideDesk turns their keywords into smart multi-platform queries automatically.
                </p>

                <div style={{ padding: 16, borderRadius: 14, background: "var(--bg-canvas)", border: "1px solid var(--border)", display: "flex", flexDirection: "column", gap: 10 }}>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                    {products.map((p) => {
                      const active = selectedProductIds.includes(p.id);
                      return (
                        <button
                          key={p.id}
                          type="button"
                          className={`pill-btn ${active ? "active" : ""}`}
                          style={{ display: "inline-flex", alignItems: "center", gap: 5 }}
                          onClick={() =>
                            setSelectedProductIds((prev) =>
                              prev.includes(p.id)
                                ? prev.length > 1 ? prev.filter((x) => x !== p.id) : prev
                                : [...prev, p.id]
                            )
                          }
                        >
                          {active && <Check size={12} />} {p.name}
                        </button>
                      );
                    })}
                  </div>
                  <div style={{ fontSize: 12.5, color: "var(--status-success)", fontWeight: 600 }}>
                    Live Search Keywords Active:{" "}
                    {products
                      .filter((p) => selectedProductIds.includes(p.id))
                      .flatMap((p) => p.keywords || [p.name])
                      .slice(0, 7)
                      .join(" · ")}
                  </div>
                </div>

                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <button type="button" className="btn btn-primary" onClick={() => setTutStep(1)}>
                    Next: Choose Platforms &amp; South India <ArrowRight size={14} />
                  </button>
                </div>
              </div>
            )}

            {tutStep === 1 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <h2 style={{ fontFamily: "var(--font-serif)", fontSize: 24, margin: 0 }}>
                  Step 2: Pick social apps &amp; South India focus
                </h2>
                <p style={{ margin: 0, fontSize: 14, color: "var(--ink-secondary)" }}>
                  Our 3-Hop Interlinked Crawler + Multi-Engine Search hunts across Reddit, Instagram, X, Threads, Facebook &amp; Quora strictly inside Tamil Nadu, Karnataka, Kerala &amp; Andhra Pradesh.
                </p>

                <div style={{ padding: 16, borderRadius: 14, background: "var(--bg-canvas)", border: "1px solid var(--border)", display: "flex", flexDirection: "column", gap: 12 }}>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                    {TUTORIAL_PLATFORMS.map((pl) => {
                      const on = selectedPlatforms.includes(pl.id);
                      return (
                        <button
                          key={pl.id}
                          type="button"
                          className={`pill-btn ${on ? "active" : ""}`}
                          style={{ display: "inline-flex", alignItems: "center", gap: 5 }}
                          onClick={() =>
                            setSelectedPlatforms((prev) =>
                              prev.includes(pl.id)
                                ? prev.length > 1 ? prev.filter((x) => x !== pl.id) : prev
                                : [...prev, pl.id]
                            )
                          }
                        >
                          {on && <Check size={12} />} {pl.label}
                        </button>
                      );
                    })}
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5, color: "var(--ink-secondary)" }}>
                    <MapPin size={14} color="var(--accent)" />
                    Geo-Fence Locked: <strong>Tamil Nadu · Karnataka · Kerala · Andhra Pradesh</strong>
                  </div>
                </div>

                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <button type="button" className="btn btn-sm" onClick={() => setTutStep(0)}>
                    Back
                  </button>
                  <button type="button" className="btn btn-primary" onClick={() => setTutStep(2)}>
                    Next: Practice Lead Outreach <ArrowRight size={14} />
                  </button>
                </div>
              </div>
            )}

            {tutStep === 2 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <h2 style={{ fontFamily: "var(--font-serif)", fontSize: 24, margin: 0 }}>
                  Step 3: Try 1-tap outreach &amp; launch your first search!
                </h2>
                <p style={{ margin: 0, fontSize: 14, color: "var(--ink-secondary)" }}>
                  Every lead card matches your catalog, drafts a non-salesy warmup comment + tailored DM, and tracks calls &amp; sales. Try tapping the buttons on this practice lead:
                </p>

                <div style={{ padding: 16, borderRadius: 14, background: "var(--bg-canvas)", border: "1px solid var(--border)", display: "flex", flexDirection: "column", gap: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                    <strong>Ananya R. · Bengaluru (Quora / Reddit)</strong>
                    <span className="product-chip">
                      Best match: {firstProduct?.name || "Your Top Product"}
                    </span>
                  </div>
                  <div className="post-quote" style={{ background: "#fff", fontSize: 13 }}>
                    &ldquo;Indiranagar, Bengaluru — looking for genuine local recommendations for {(firstProduct?.keywords?.[0] || firstProduct?.name || "this").toLowerCase()}. Anything that actually worked?&rdquo;
                  </div>

                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                    <button
                      type="button"
                      className={`btn btn-sm ${demoWarmupCopied ? "btn-soft" : ""}`}
                      onClick={() => setDemoWarmupCopied(true)}
                    >
                      {demoWarmupCopied ? <CheckCircle2 size={14} /> : <Sparkles size={14} />}
                      {demoWarmupCopied ? "Warmup Copied!" : "1. Copy Warmup Comment"}
                    </button>

                    <button
                      type="button"
                      className={`btn btn-sm ${demoDmSent ? "btn-soft" : "btn-primary"}`}
                      onClick={() => setDemoDmSent(true)}
                    >
                      {demoDmSent ? <CheckCircle2 size={14} /> : <MessageSquareShare size={14} />}
                      {demoDmSent ? "DM Copied & Chat Opened!" : "2. Copy & Send DM"}
                    </button>

                    <button
                      type="button"
                      className={`status-pill ${demoBooked ? "active-call_scheduled" : ""}`}
                      onClick={() => setDemoBooked(true)}
                    >
                      <CalendarCheck size={14} /> {demoBooked ? "Call Booked!" : "3. Book a Call"}
                    </button>
                  </div>
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
                  <button type="button" className="btn btn-sm" onClick={() => setTutStep(1)}>
                    Back
                  </button>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <button type="button" className="btn" onClick={() => {
                      localStorage.setItem(`stridedesk_onboarded_${userUid}`, "1");
                      localStorage.setItem("stridedesk_tutorial_v1", "1");
                      onSkipToApp();
                    }}>
                      Go to Dashboard
                    </button>
                    <button type="button" className="btn btn-primary btn-lg" onClick={finishOnboardingAndSearch}>
                      <Play size={15} /> Find My First 10 Real Buyers!
                    </button>
                  </div>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};
