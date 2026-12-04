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
      ? { bg: "#fbe9e7", fg: "#8a1c0f" }
      : { bg: "#dcefe9", fg: "#0f6b5c" };
  return (
    <p
      role={tone === "error" ? "alert" : "status"}
      style={{
        background: colors.bg,
        color: colors.fg,
        padding: "10px 12px",
        borderRadius: 8,
      }}
    >
      {children}
    </p>
  );
}
