import type { ReactNode } from "react";

export function Notice({
  tone,
  children,
}: {
  tone: "error" | "ok";
  children: ReactNode;
}) {
  const colors =
    tone === "error"
      ? { bg: "var(--error-bg)", fg: "var(--error-text)" }
      : { bg: "var(--success-bg)", fg: "var(--success-text)" };
  return (
    <p
      role={tone === "error" ? "alert" : "status"}
      style={{
        background: colors.bg,
        color: colors.fg,
        padding: "10px 14px",
        borderRadius: 8,
        border: "1px solid transparent",
      }}
    >
      {children}
    </p>
  );
}
