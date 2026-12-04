import type { CSSProperties } from "react";

// Shared page container. Pages that need a narrower column override maxWidth.
export const page: CSSProperties = {
  maxWidth: 960,
  margin: "0 auto",
  padding: "32px 24px",
  width: "100%",
  boxSizing: "border-box",
};

export const field: CSSProperties = {
  display: "block",
  width: "100%",
  padding: "10px 12px",
  marginTop: 4,
  marginBottom: 12,
  fontSize: 16,
  borderRadius: 8,
  border: "1px solid var(--border-strong)",
  background: "var(--surface)",
  color: "var(--ink)",
  boxSizing: "border-box",
};

export const button: CSSProperties = {
  width: "100%",
  padding: "11px 14px",
  fontSize: 16,
  fontWeight: 500,
  borderRadius: 8,
  border: "none",
  background: "var(--primary)",
  color: "var(--on-primary)",
  cursor: "pointer",
};

// A white surface panel with a soft border: use for lists, forms and cards.
export const card: CSSProperties = {
  background: "var(--surface)",
  border: "1px solid var(--border)",
  borderRadius: 12,
  padding: 20,
  boxShadow: "var(--shadow)",
};
