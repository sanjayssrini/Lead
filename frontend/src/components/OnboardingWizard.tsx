import React, { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  ArrowLeft,
  ArrowRight,
  CalendarCheck,
  Check,
  CheckCircle2,
  MapPin,
  MessageSquareShare,
  PackagePlus,
  Play,
  Plus,
  Radar,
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

const BRAND_LETTERS = "StrideDesk".split("");

const FEATURE_CARDS = [
  {
    id: "radar",
    badge: "1 · Hyper-Local Radar",
    title: "Only real buyers in South India",
    desc: "Filters out global spam and brand ads—hunting fresh posts strictly across Tamil Nadu, Karnataka, Kerala & Andhra Pradesh.",
    visual: "radar",
  },
  {
    id: "apps",
    badge: "2 · 6-App Interlinked Hunter",
    title: "Searches 6 social apps at once",
    desc: "Scans Reddit, Instagram, X, Threads, Facebook & Quora—and automatically discovers interlinked local communities.",
    visual: "apps",
  },
  {
    id: "dms",
    badge: "3 · Smart Match & Warmups",
    title: "Instant local-warmth DMs",
    desc: "Matches every lead to your exact product, drafts a non-salesy warmup comment, and writes ready-to-send DMs in 4 tones.",
    visual: "dms",
  },
  {
    id: "crm",
    badge: "4 · Smart CRM & Refills",
    title: "Replaces your sticky notes & brain",
    desc: "Tracks replies, books calls straight to Google/Apple Calendar, and alerts you when Day-21 customer check-ins are due.",
    visual: "crm",
  },
] as const;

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

const FeatureVisual: React.FC<{ kind: (typeof FEATURE_CARDS)[number]["visual"] }> = ({ kind }) => {
  if (kind === "radar") {
    return (
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 12, padding: "14px 0" }}>
        <div style={{ position: "relative", width: 84, height: 84, display: "flex", alignItems: "center", justifyContent: "center" }}>
          <motion.div
            animate={{ scale: [1, 1.55], opacity: [0.65, 0] }}
            transition={{ duration: 1.8, repeat: Infinity, ease: "easeOut" }}
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: "50%",
              border: "2px solid var(--accent)",
              background: "var(--accent-soft)",
            }}
          />
          <motion.div
            animate={{ scale: [1, 1.07, 1] }}
            transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
            style={{
              width: 54,
              height: 54,
              borderRadius: "50%",
              background: "var(--accent)",
              color: "#fff",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              zIndex: 1,
              boxShadow: "0 8px 20px rgba(217, 93, 57, 0.28)",
            }}
          >
            <Radar size={26} />
          </motion.div>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 6 }}>
          {["Tamil Nadu", "Karnataka", "Kerala", "Andhra Pradesh"].map((st, idx) => (
            <motion.span
              key={st}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.15 + idx * 0.08 }}
              className="pill-btn active"
              style={{ fontSize: 11.5, padding: "4px 10px", cursor: "default" }}
            >
              <MapPin size={11} style={{ marginRight: 3, verticalAlign: "-1px" }} />
              {st}
            </motion.span>
          ))}
        </div>
      </div>
    );
  }

  if (kind === "apps") {
    return (
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 8, padding: "18px 8px" }}>
        {TUTORIAL_PLATFORMS.map((pl, idx) => (
          <motion.div
            key={pl.id}
            animate={{ y: [0, -5, 0] }}
            transition={{ duration: 1.8, delay: idx * 0.16, repeat: Infinity, ease: "easeInOut" }}
            className="pill-btn"
            style={{
              background: "#fff",
              borderColor: "var(--accent-border)",
              color: "var(--ink-primary)",
              fontWeight: 700,
              fontSize: 12.5,
              padding: "7px 13px",
              cursor: "default",
              boxShadow: "0 4px 12px rgba(24,24,27,0.06)",
            }}
          >
            {pl.label}
          </motion.div>
        ))}
      </div>
    );
  }

  if (kind === "dms") {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: "10px 6px" }}>
        <motion.div
          initial={{ opacity: 0, x: -10 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.35 }}
          style={{
            background: "#fff",
            border: "1px solid var(--border)",
            borderRadius: 12,
            padding: "9px 12px",
            fontSize: 12.5,
            color: "var(--ink-secondary)",
          }}
        >
          &ldquo;Chennai — struggling with hair fall due to hard water, any suggestions?&rdquo;
        </motion.div>
        <motion.div
          initial={{ opacity: 0, x: 10 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ delay: 0.25, duration: 0.35 }}
          style={{
            background: "var(--accent-soft)",
            border: "1px solid var(--accent-border)",
            borderRadius: 12,
            padding: "9px 12px",
            fontSize: 12.5,
            color: "var(--ink-primary)",
            fontWeight: 600,
            display: "flex",
            alignItems: "center",
            gap: 8,
          }}
        >
          <Sparkles size={15} color="var(--accent)" style={{ flexShrink: 0 }} />
          Vanakkam! Matched to your product + ready-to-send DM drafted in 1 tap.
        </motion.div>
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: "10px 6px" }}>
      {[
        { label: "Warmup & DM Sent", badge: "48h Nudge", delay: 0.1 },
        { label: "Discovery Call Booked", badge: "Calendar Synced", delay: 0.25 },
        { label: "Day-21 Refill Alert", badge: "Repeat Sale", delay: 0.4 },
      ].map((row) => (
        <motion.div
          key={row.label}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: row.delay }}
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            background: "#fff",
            border: "1px solid var(--border)",
            borderRadius: 10,
            padding: "8px 12px",
            fontSize: 12.5,
            fontWeight: 600,
          }}
        >
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <CheckCircle2 size={14} color="var(--status-success)" /> {row.label}
          </span>
          <span style={{ fontSize: 11, color: "var(--accent)", fontWeight: 700 }}>{row.badge}</span>
        </motion.div>
      ))}
    </div>
  );
};

export const OnboardingWizard: React.FC<OnboardingWizardProps> = ({
  userUid,
  userName,
  products,
  currencySymbol,
  onProductsChanged,
  onCompleteAndSearch,
  onSkipToApp,
}) => {
  const [stage, setStage] = useState<"intro" | "features" | "products" | "tutorial">(
    products.length >= 3 ? "tutorial" : "intro"
  );
  const [featureIdx, setFeatureIdx] = useState(0);
  const [tutStep, setTutStep] = useState<0 | 1 | 2>(0);

  // Quick-add form state
  const [activeTemplate, setActiveTemplate] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("General");
  const [price, setPrice] = useState("");
  const [keywords, setKeywords] = useState("");
  const [pitch, setPitch] = useState("");
  const [showMoreFields, setShowMoreFields] = useState(false);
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

  // Auto-dock "StrideDesk" + tagline from center to top after letter-by-letter reveal
  useEffect(() => {
    if (stage !== "intro") return;
    const t = setTimeout(() => setStage("features"), 2100);
    return () => clearTimeout(t);
  }, [stage]);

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
    return Array.from(out).slice(0, 5);
  }, [name, category]);

  const handleToggleStarter = (tpl: (typeof QUICK_STARTERS)[number]) => {
    setErr(null);
    if (activeTemplate === tpl.label) {
      // Deselect template cleanly
      setActiveTemplate(null);
      setName("");
      setCategory("General");
      setPrice("");
      setKeywords("");
      setPitch("");
      return;
    }
    setActiveTemplate(tpl.label);
    setName(tpl.name);
    setCategory(tpl.category);
    setPrice(String(tpl.price));
    setKeywords(tpl.keywords);
    setPitch(tpl.pitch);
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
      setActiveTemplate(null);
      setName("");
      setCategory("General");
      setPrice("");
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
  const currentCard = FEATURE_CARDS[featureIdx];

  return (
    <div className="onboard-page">
      {/* Phase 1: Centered Letter-by-Letter Intro */}
      {stage === "intro" && (
        <motion.div
          onClick={() => setStage("features")}
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            textAlign: "center",
            padding: "40px 20px",
            cursor: "pointer",
            maxWidth: 520,
          }}
        >
          <motion.div
            layoutId="brand-hero"
            style={{
              display: "inline-flex",
              alignItems: "baseline",
              gap: 1,
              fontFamily: "var(--font-serif)",
              fontSize: "clamp(34px, 8vw, 52px)",
              fontWeight: 700,
              letterSpacing: "-0.03em",
              color: "var(--ink-primary)",
            }}
          >
            {BRAND_LETTERS.map((ch, idx) => (
              <motion.span
                key={idx}
                initial={{ opacity: 0, y: 18, filter: "blur(4px)" }}
                animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                transition={{ delay: idx * 0.06, duration: 0.32, ease: "easeOut" }}
                style={{ display: "inline-block" }}
              >
                {ch}
              </motion.span>
            ))}
            <motion.span
              className="brand-dot"
              initial={{ scale: 0 }}
              animate={{ scale: 1 }}
              transition={{ delay: 0.65, type: "spring", stiffness: 360, damping: 16 }}
              style={{ marginLeft: 5, width: 11, height: 11 }}
            />
          </motion.div>

          <motion.p
            layoutId="brand-tagline"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.78, duration: 0.45 }}
            style={{
              margin: "12px 0 0",
              fontSize: "clamp(14px, 3.6vw, 17px)",
              color: "var(--ink-secondary)",
              lineHeight: 1.5,
            }}
          >
            Your intelligent South India buyer finder &amp; smart CRM.
          </motion.p>
        </motion.div>
      )}

      {/* Phase 2: Brand Docked to Top + 4 Animated Feature Cards */}
      {stage === "features" && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="onboard-card"
          style={{ maxWidth: 560 }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 10 }}>
            <div>
              <motion.div
                layoutId="brand-hero"
                transition={{ type: "spring", stiffness: 220, damping: 26 }}
                className="brand-title"
                style={{ fontSize: 24 }}
              >
                StrideDesk <span className="brand-dot" />
              </motion.div>
              <motion.p
                layoutId="brand-tagline"
                transition={{ type: "spring", stiffness: 220, damping: 26 }}
                style={{ margin: "3px 0 0", fontSize: 13, color: "var(--ink-secondary)" }}
              >
                Your intelligent South India buyer finder &amp; smart CRM.
              </motion.p>
            </div>
            <button
              type="button"
              className="btn btn-sm"
              style={{ fontSize: 11.5 }}
              onClick={() => setStage("products")}
            >
              Skip
            </button>
          </div>

          <AnimatePresence mode="wait">
            <motion.div
              key={currentCard.id}
              initial={{ opacity: 0, x: 24 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -24 }}
              transition={{ duration: 0.28, ease: "easeOut" }}
              style={{
                background: "var(--bg-canvas)",
                border: "1px solid var(--border)",
                borderRadius: 16,
                padding: "18px 16px",
                display: "flex",
                flexDirection: "column",
                gap: 10,
              }}
            >
              <span
                style={{
                  alignSelf: "flex-start",
                  fontSize: 11.5,
                  fontWeight: 700,
                  color: "var(--accent)",
                  background: "var(--accent-soft)",
                  padding: "4px 10px",
                  borderRadius: 999,
                }}
              >
                {currentCard.badge}
              </span>

              <FeatureVisual kind={currentCard.visual} />

              <h2 style={{ fontFamily: "var(--font-serif)", fontSize: 22, margin: "4px 0 0" }}>
                {currentCard.title}
              </h2>
              <p style={{ margin: 0, fontSize: 13.5, color: "var(--ink-secondary)", lineHeight: 1.55 }}>
                {currentCard.desc}
              </p>
            </motion.div>
          </AnimatePresence>

          {/* Dots + Next / Get Started */}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
              {FEATURE_CARDS.map((fc, idx) => (
                <button
                  key={fc.id}
                  type="button"
                  aria-label={`Slide ${idx + 1}`}
                  onClick={() => setFeatureIdx(idx)}
                  style={{
                    width: idx === featureIdx ? 22 : 8,
                    height: 8,
                    borderRadius: 999,
                    border: "none",
                    padding: 0,
                    cursor: "pointer",
                    background: idx === featureIdx ? "var(--accent)" : "var(--border-strong)",
                    transition: "all 0.25s ease",
                  }}
                />
              ))}
            </div>

            <div style={{ display: "flex", gap: 8 }}>
              {featureIdx > 0 && (
                <button type="button" className="btn btn-sm" onClick={() => setFeatureIdx((i) => i - 1)}>
                  <ArrowLeft size={14} /> Back
                </button>
              )}
              {featureIdx < FEATURE_CARDS.length - 1 ? (
                <button type="button" className="btn btn-primary" onClick={() => setFeatureIdx((i) => i + 1)}>
                  Next <ArrowRight size={14} />
                </button>
              ) : (
                <motion.button
                  whileTap={{ scale: 0.97 }}
                  type="button"
                  className="btn btn-primary"
                  onClick={() => setStage("products")}
                >
                  Get Started <ArrowRight size={15} />
                </motion.button>
              )}
            </div>
          </div>
        </motion.div>
      )}

      {/* Phase 3: Simpler Mobile-First "Add 3 Products" */}
      {stage === "products" && (
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
          className="onboard-card"
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
            <div>
              <div className="brand-title" style={{ fontSize: 20 }}>
                StrideDesk <span className="brand-dot" />
              </div>
              <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
                Welcome{userName ? `, ${userName.split(" ")[0]}` : ""}! Step 1 of 2
              </div>
            </div>
            <span className="pill-btn active" style={{ cursor: "default", fontSize: 12 }}>
              {Math.min(3, products.length)} / 3 Products Added
            </span>
          </div>

          <div>
            <h1 style={{ fontFamily: "var(--font-serif)", fontSize: "clamp(21px, 5vw, 26px)", margin: "0 0 4px" }}>
              Add 3 products you want to sell
            </h1>
            <p style={{ margin: 0, fontSize: 13.5, color: "var(--ink-secondary)" }}>
              Type your own product or tap a template below (tap again to deselect).
            </p>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8, marginTop: 10 }}>
              {[0, 1, 2].map((idx) => (
                <motion.div
                  key={idx}
                  animate={{ backgroundColor: products[idx] ? "#1b7f4b" : "#e4e4e7" }}
                  style={{ height: 7, borderRadius: 999 }}
                />
              ))}
            </div>
          </div>

          {/* Toggleable 1-Tap Templates */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
            {QUICK_STARTERS.map((tpl) => {
              const selected = activeTemplate === tpl.label;
              return (
                <button
                  key={tpl.label}
                  type="button"
                  className={`pill-btn ${selected ? "active" : ""}`}
                  style={{ fontSize: 12.5, padding: "5px 11px", display: "inline-flex", alignItems: "center", gap: 5 }}
                  onClick={() => handleToggleStarter(tpl)}
                >
                  {selected ? <Check size={12} /> : <Plus size={12} />}
                  {tpl.label}
                </button>
              );
            })}
          </div>

          {/* Clean Full-Width Form using .field CSS */}
          <form onSubmit={handleAddProduct} className="onboard-form-box">
            <div className="onboard-row-2">
              <div className="field">
                <label>Product or Service Name *</label>
                <input
                  required
                  value={name}
                  onChange={(e) => {
                    setName(e.target.value);
                    if (activeTemplate) setActiveTemplate(null);
                  }}
                  placeholder="e.g. Rosemary Hair Growth Serum"
                />
              </div>
              <div className="field">
                <label>Price ({currencySymbol})</label>
                <input
                  type="number"
                  min="0"
                  value={price}
                  onChange={(e) => setPrice(e.target.value)}
                  placeholder="1499"
                />
              </div>
            </div>

            <div className="field">
              <label>What customers ask about (search keywords)</label>
              <input
                value={keywords}
                onChange={(e) => setKeywords(e.target.value)}
                placeholder="e.g. hair fall, dandruff, hard water, thinning"
              />
            </div>

            {suggestedKeywords.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
                <span style={{ fontSize: 11.5, color: "var(--ink-muted)", fontWeight: 600 }}>Quick add:</span>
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

            <div>
              <button
                type="button"
                onClick={() => setShowMoreFields((v) => !v)}
                style={{
                  border: "none",
                  background: "transparent",
                  color: "var(--ink-secondary)",
                  fontSize: 12,
                  fontWeight: 600,
                  cursor: "pointer",
                  padding: 0,
                  textDecoration: "underline",
                }}
              >
                {showMoreFields ? "Hide optional details" : "+ Add category & 1-line benefit (optional)"}
              </button>
            </div>

            {showMoreFields && (
              <div className="onboard-row-even">
                <div className="field">
                  <label>Category</label>
                  <input
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    placeholder="e.g. Skin & Hair Care"
                  />
                </div>
                <div className="field">
                  <label>1-Line Benefit (for DMs)</label>
                  <input
                    value={pitch}
                    onChange={(e) => setPitch(e.target.value)}
                    placeholder="e.g. reduces hair fall in 4 weeks"
                  />
                </div>
              </div>
            )}

            {err && <div style={{ color: "#b91c1c", fontSize: 12.5, fontWeight: 600 }}>{err}</div>}

            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <motion.button whileTap={{ scale: 0.97 }} type="submit" className="btn btn-primary" disabled={saving}>
                <Plus size={15} /> {saving ? "Adding..." : "Add Product"}
              </motion.button>
            </div>
          </form>

          {/* Added Catalog */}
          <div className="onboard-catalog-grid">
            <AnimatePresence>
              {products.map((p) => (
                <motion.div
                  key={p.id}
                  initial={{ opacity: 0, scale: 0.94 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.9 }}
                  style={{
                    border: "1px solid var(--border)",
                    borderRadius: 12,
                    padding: "10px 12px",
                    background: "#fff",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 8,
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 700, fontSize: 13.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {p.name}
                    </div>
                    <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                      {currencySymbol}{Number(p.price || 0).toFixed(0)} · {(p.keywords || []).slice(0, 2).join(", ")}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-sm"
                    style={{ padding: "5px 8px", flexShrink: 0 }}
                    onClick={() => handleDeleteProduct(p.id)}
                    title="Remove product"
                  >
                    <Trash2 size={13} />
                  </button>
                </motion.div>
              ))}
            </AnimatePresence>
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, paddingTop: 8, borderTop: "1px solid var(--border)" }}>
            <span style={{ fontSize: 12.5, color: needed > 0 ? "var(--ink-secondary)" : "var(--status-success)", fontWeight: 600 }}>
              {needed > 0
                ? `Add ${needed} more product${needed === 1 ? "" : "s"} to unlock the interactive search guide`
                : "All set! Ready for the quick search walkthrough."}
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
              <PackagePlus size={16} /> Next: Search Guide <ArrowRight size={15} />
            </button>
          </div>
        </motion.div>
      )}

      {/* Phase 4: Interactive Search Tour */}
      {stage === "tutorial" && (
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          className="onboard-card"
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
            <span style={{ fontSize: 12, fontWeight: 700, color: "var(--accent)", background: "var(--accent-soft)", padding: "4px 11px", borderRadius: 999 }}>
              Interactive Search Tour · Step {tutStep + 1} of 3
            </span>
            <button type="button" className="btn btn-sm" onClick={() => setStage("products")}>
              Edit Products ({products.length})
            </button>
          </div>

          <AnimatePresence mode="wait">
            {tutStep === 0 && (
              <motion.div
                key="tut-0"
                initial={{ opacity: 0, x: 18 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -18 }}
                style={{ display: "flex", flexDirection: "column", gap: 14 }}
              >
                <h2 style={{ fontFamily: "var(--font-serif)", fontSize: 22, margin: 0 }}>
                  1. Pick which of your products to hunt today
                </h2>
                <p style={{ margin: 0, fontSize: 13.5, color: "var(--ink-secondary)" }}>
                  Tap products below to toggle them—StrideDesk turns their keywords into live South India search queries.
                </p>

                <div className="onboard-form-box">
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
                    Active Search Keywords:{" "}
                    {products
                      .filter((p) => selectedProductIds.includes(p.id))
                      .flatMap((p) => p.keywords || [p.name])
                      .slice(0, 7)
                      .join(" · ")}
                  </div>
                </div>

                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <button type="button" className="btn btn-primary" onClick={() => setTutStep(1)}>
                    Next: Choose Apps <ArrowRight size={14} />
                  </button>
                </div>
              </motion.div>
            )}

            {tutStep === 1 && (
              <motion.div
                key="tut-1"
                initial={{ opacity: 0, x: 18 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -18 }}
                style={{ display: "flex", flexDirection: "column", gap: 14 }}
              >
                <h2 style={{ fontFamily: "var(--font-serif)", fontSize: 22, margin: 0 }}>
                  2. Choose apps &amp; South India focus
                </h2>
                <p style={{ margin: 0, fontSize: 13.5, color: "var(--ink-secondary)" }}>
                  Toggle which platforms to scan. All results stay locked to Tamil Nadu, Karnataka, Kerala &amp; Andhra Pradesh.
                </p>

                <div className="onboard-form-box">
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
                    Next: Try 1-Tap Outreach <ArrowRight size={14} />
                  </button>
                </div>
              </motion.div>
            )}

            {tutStep === 2 && (
              <motion.div
                key="tut-2"
                initial={{ opacity: 0, x: 18 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -18 }}
                style={{ display: "flex", flexDirection: "column", gap: 14 }}
              >
                <h2 style={{ fontFamily: "var(--font-serif)", fontSize: 22, margin: 0 }}>
                  3. Practice reaching out &amp; start hunting!
                </h2>
                <p style={{ margin: 0, fontSize: 13.5, color: "var(--ink-secondary)" }}>
                  Try tapping the buttons on this sample lead matched to your catalog, then launch your first real search.
                </p>

                <div className="onboard-form-box">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                    <strong>Ananya R. · Bengaluru (Quora / Reddit)</strong>
                    <span className="product-chip">Best match: {firstProduct?.name || "Your Top Product"}</span>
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
                      {demoWarmupCopied ? "Warmup Copied!" : "1. Copy Warmup"}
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
                      <CalendarCheck size={14} /> {demoBooked ? "Call Booked!" : "3. Book Call"}
                    </button>
                  </div>
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
                  <button type="button" className="btn btn-sm" onClick={() => setTutStep(1)}>
                    Back
                  </button>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => {
                        localStorage.setItem(`stridedesk_onboarded_${userUid}`, "1");
                        localStorage.setItem("stridedesk_tutorial_v1", "1");
                        onSkipToApp();
                      }}
                    >
                      Go to Dashboard
                    </button>
                    <motion.button
                      whileTap={{ scale: 0.97 }}
                      type="button"
                      className="btn btn-primary btn-lg"
                      onClick={finishOnboardingAndSearch}
                    >
                      <Play size={15} /> Find My First 10 Real Buyers!
                    </motion.button>
                  </div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </motion.div>
      )}
    </div>
  );
};
