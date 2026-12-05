import React, { useEffect, useState } from "react";
import { Plus, Save, Sparkles, X } from "lucide-react";
import { api } from "../api";
import type { Product } from "../types";

interface QuickProductModalProps {
  editingProduct?: Product | null;
  currencySymbol: string;
  onClose: () => void;
  onSaved: (product: Product, isEdit: boolean) => void;
}

const STARTER_TEMPLATES = [
  {
    label: "Meal & Nutrition Shake",
    name: "Daily Meal & Nutrition Shake",
    category: "Weight Management & Meals",
    price: 1990,
    keywords: "meal replacement, weight loss, belly fat, pcod, postpartum, inch loss",
    pitch: "balanced meal-replacement shake with protein, fiber, and essential vitamins for healthy weight management",
  },
  {
    label: "Energy & Focus Mix",
    name: "Green Tea & Botanical Energy Mix",
    category: "Energy & Tea/Coffee Swap",
    price: 790,
    keywords: "energy drink, tired, fatigue, quit chai, quit coffee, 3pm crash, metabolism",
    pitch: "low-calorie green tea antioxidant lift that replaces sugary milk tea/coffee without jitters",
  },
  {
    label: "Protein Blend",
    name: "Clean Soy & Whey Protein Blend",
    category: "Protein & Toning",
    price: 1495,
    keywords: "protein powder, whey, vegetarian protein, cravings, toning, muscle",
    pitch: "clean protein boost that controls evening hunger cravings and supports toning",
  },
  {
    label: "Gut & Aloe Support",
    name: "Soothing Aloe & Gut Support",
    category: "Digestive Wellness",
    price: 1650,
    keywords: "aloe, acidity, bloating, gas, indigestion, gut health, heartburn",
    pitch: "soothes stomach acidity, reduces post-meal bloating, and supports gentle daily hydration",
  },
  {
    label: "Skin & Hair Collagen",
    name: "Marine Collagen Skin & Hair Booster",
    category: "Skin, Hair & Bridal Glow",
    price: 2990,
    keywords: "skin booster, collagen, skin glow, dull skin, bridal, wedding glow, hair fall",
    pitch: "hydrolyzed marine collagen peptides + vitamins for glowing skin and hair strength",
  },
  {
    label: "Joint Care",
    name: "Glucosamine Joint & Mobility Care",
    category: "Joint & Mobility Care",
    price: 1790,
    keywords: "joint pain, knee pain, stairs, parents knee, arthritis, mobility, glucosamine",
    pitch: "glucosamine + herbal formula supporting comfortable knees and everyday mobility",
  },
  {
    label: "Sports Hydration",
    name: "Electrolyte & Sports Hydration Mix",
    category: "Sports & Summer Hydration",
    price: 1350,
    keywords: "hydrate, electrolytes, running, marathon, cramps, dehydration",
    pitch: "electrolyte sports hydration tailored for South Indian summer workouts & runners",
  },
];

export const QuickProductModal: React.FC<QuickProductModalProps> = ({
  editingProduct,
  currencySymbol,
  onClose,
  onSaved,
}) => {
  const [name, setName] = useState(editingProduct?.name || "");
  const [category, setCategory] = useState(editingProduct?.category || "Weight Management & Meals");
  const [price, setPrice] = useState(editingProduct?.price ?? 2179);
  const [keywords, setKeywords] = useState(editingProduct?.keywords?.join(", ") || "");
  const [pitch, setPitch] = useState(editingProduct?.pitch || "");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (editingProduct) {
      setName(editingProduct.name);
      setCategory(editingProduct.category);
      setPrice(editingProduct.price);
      setKeywords(editingProduct.keywords.join(", "));
      setPitch(editingProduct.pitch);
    }
  }, [editingProduct]);

  const [activeTemplate, setActiveTemplate] = useState<string | null>(null);

  const applyTemplate = (tpl: (typeof STARTER_TEMPLATES)[number]) => {
    if (activeTemplate === tpl.label) {
      setActiveTemplate(null);
      setName("");
      setCategory("Weight Management & Meals");
      setPrice(0);
      setKeywords("");
      setPitch("");
      return;
    }
    setActiveTemplate(tpl.label);
    setName(tpl.name);
    setCategory(tpl.category);
    setPrice(tpl.price);
    setKeywords(tpl.keywords);
    setPitch(tpl.pitch);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSaving(true);
    try {
      const payload = {
        name: name.trim(),
        category: category.trim() || "Wellness",
        price: Number(price) || 0,
        pitch: pitch.trim(),
        keywords: keywords
          .split(",")
          .map((k) => k.trim())
          .filter(Boolean),
        product_url: editingProduct?.product_url || "",
        active: editingProduct ? editingProduct.active : true,
      };
      const saved = editingProduct
        ? await api.updateProduct(editingProduct.id, payload)
        : await api.createProduct(payload);
      onSaved(saved, Boolean(editingProduct));
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" style={{ maxWidth: 560 }} onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <div>
            <h2 style={{ fontFamily: "var(--font-serif)", margin: 0, fontSize: 21 }}>
              {editingProduct ? "Edit Product" : "Add Product Quickly"}
            </h2>
            <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
              Tap a 1-click starter template below or type your own custom product.
            </div>
          </div>
          <button type="button" className="btn btn-sm" onClick={onClose}>
            <X size={14} />
          </button>
        </div>

        {!editingProduct && (
          <div style={{ marginBottom: 12 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-secondary)", marginBottom: 6, display: "flex", alignItems: "center", gap: 5 }}>
              <Sparkles size={13} color="var(--accent)" /> 1-Tap Quick Templates:
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
              {STARTER_TEMPLATES.map((t) => (
                <button
                  key={t.label}
                  type="button"
                  className={`pill-btn ${name === t.name ? "active" : ""}`}
                  style={{ fontSize: 12, padding: "4px 10px" }}
                  onClick={() => applyTemplate(t)}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 11 }}>
          <div className="form-grid">
            <div className="field">
              <label>Product Name</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Daily Meal & Nutrition Shake"
              />
            </div>
            <div className="field">
              <label>Price ({currencySymbol})</label>
              <input
                type="number"
                min={0}
                value={price}
                onChange={(e) => setPrice(Number(e.target.value))}
              />
            </div>
          </div>

          <div className="form-grid">
            <div className="field">
              <label>Category</label>
              <input
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="e.g. Weight Management & Meals"
              />
            </div>
            <div className="field">
              <label>Keywords customers type (comma-separated)</label>
              <input
                value={keywords}
                onChange={(e) => setKeywords(e.target.value)}
                placeholder="bloating, acidity, aloe, digestion"
              />
            </div>
          </div>

          <div className="field">
            <label>1-Sentence Benefit Pitch</label>
            <textarea
              required
              rows={2}
              value={pitch}
              onChange={(e) => setPitch(e.target.value)}
              placeholder="Explain cleanly why customers love this product..."
            />
          </div>

          <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 4 }}>
            <button type="button" className="btn" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {editingProduct ? <Save size={14} /> : <Plus size={14} />}
              {saving ? "Saving..." : editingProduct ? "Save Product" : "Add to My Catalog"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
