import React, { useState } from "react";
import { Edit3, Play, Plus, Sparkles, Trash2 } from "lucide-react";
import { api } from "../api";
import type { Product } from "../types";

interface ProductsViewProps {
  products: Product[];
  currencySymbol: string;
  onQuickAdd: () => void;
  onEditProduct: (p: Product) => void;
  onSearchForProduct: (p: Product) => void;
  onProductsChanged: (next: Product[]) => void;
  onNotify: (msg: string) => void;
}

export const ProductsView: React.FC<ProductsViewProps> = ({
  products,
  currencySymbol,
  onQuickAdd,
  onEditProduct,
  onSearchForProduct,
  onProductsChanged,
  onNotify,
}) => {
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [busyHerbalife, setBusyHerbalife] = useState(false);
  const [catFilter, setCatFilter] = useState<string>("All");

  const categories = ["All", ...Array.from(new Set(products.map((p) => p.category || "Wellness")))];
  const visible = catFilter === "All" ? products : products.filter((p) => (p.category || "Wellness") === catFilter);

  const handleDelete = async (p: Product) => {
    await api.deleteProduct(p.id);
    onProductsChanged(products.filter((x) => x.id !== p.id));
    setConfirmDeleteId(null);
    onNotify(`Deleted "${p.name}".`);
  };

  const handleToggleActive = async (p: Product) => {
    const updated = await api.updateProduct(p.id, {
      name: p.name,
      category: p.category,
      price: p.price,
      pitch: p.pitch,
      keywords: p.keywords,
      product_url: p.product_url,
      active: !p.active,
    });
    onProductsChanged(products.map((x) => (x.id === p.id ? updated : x)));
    onNotify(updated.active ? `"${p.name}" turned ON for lead matching.` : `"${p.name}" paused.`);
  };

  const handleLoadAllHerbalife = async () => {
    setBusyHerbalife(true);
    try {
      const res = await api.loadHerbalifeCatalog();
      onProductsChanged(res.products);
      onNotify(
        res.added_count > 0
          ? `Added ${res.added_count} Herbalife India products to your catalog!`
          : "All 15 Herbalife India products are already loaded!"
      );
    } finally {
      setBusyHerbalife(false);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="desk-header">
        <div>
          <h1>Herbalife &amp; Custom Products ({products.length})</h1>
          <p>Add, edit, or remove products in 1 tap—or click <strong>Find Buyers</strong> on any item to search South India specifically for it!</p>
        </div>
        <div className="desk-actions">
          <button type="button" className="btn btn-primary" onClick={onQuickAdd}>
            <Plus size={15} /> + Add Product
          </button>
          <button
            type="button"
            className="btn"
            onClick={handleLoadAllHerbalife}
            disabled={busyHerbalife}
          >
            <Sparkles size={14} /> {busyHerbalife ? "Loading..." : "Load All Herbalife India"}
          </button>
        </div>
      </div>

      <div className="filter-pills">
        {categories.map((cat) => (
          <button
            key={cat}
            type="button"
            className={`pill-btn ${catFilter === cat ? "active" : ""}`}
            onClick={() => setCatFilter(cat)}
          >
            {cat}
          </button>
        ))}
      </div>

      <div className="cards-grid">
        {visible.map((p) => (
          <article key={p.id} className="lead-card" style={{ opacity: p.active ? 1 : 0.68 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 10 }}>
              <div>
                <span className="product-chip" style={{ fontSize: 11 }}>{p.category}</span>
                <h3 style={{ fontFamily: "var(--font-serif)", fontSize: 17, margin: "6px 0 2px" }}>{p.name}</h3>
                <div style={{ fontWeight: 700, color: "var(--accent)", fontSize: 15 }}>
                  {currencySymbol}{Number(p.price || 0).toFixed(0)} MRP
                </div>
              </div>
              <button
                type="button"
                className={`pill-btn ${p.active ? "active" : ""}`}
                style={{ fontSize: 11.5, padding: "4px 10px" }}
                onClick={() => handleToggleActive(p)}
              >
                {p.active ? "Active" : "Paused"}
              </button>
            </div>

            <p style={{ margin: 0, fontSize: 13, color: "var(--ink-secondary)" }}>{p.pitch}</p>

            {p.keywords.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
                {p.keywords.slice(0, 6).map((kw) => (
                  <span
                    key={kw}
                    style={{
                      fontSize: 11,
                      padding: "2px 8px",
                      borderRadius: 999,
                      background: "var(--bg-soft)",
                      color: "var(--ink-secondary)",
                    }}
                  >
                    #{kw}
                  </span>
                ))}
              </div>
            )}

            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: "auto", paddingTop: 6 }}>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => onSearchForProduct(p)}
              >
                <Play size={12} /> Find Buyers
              </button>
              <button type="button" className="btn btn-sm" onClick={() => onEditProduct(p)}>
                <Edit3 size={12} /> Edit
              </button>
              {confirmDeleteId === p.id ? (
                <>
                  <button
                    type="button"
                    className="btn btn-sm"
                    style={{ background: "#fdecec", borderColor: "#f3bcbc", color: "#9b2c2c", fontWeight: 700 }}
                    onClick={() => handleDelete(p)}
                  >
                    Confirm Delete
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => setConfirmDeleteId(null)}>
                    Cancel
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ color: "#9b2c2c", marginLeft: "auto" }}
                  onClick={() => setConfirmDeleteId(p.id)}
                  title="Delete product"
                >
                  <Trash2 size={13} /> Delete
                </button>
              )}
            </div>
          </article>
        ))}
      </div>
    </div>
  );
};
