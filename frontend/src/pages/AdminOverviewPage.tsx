import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { page } from "./styles";

type Overview = {
  users: number;
  courses: number;
  published_courses: number;
  active_enrollments: number;
};

export default function AdminOverviewPage() {
  const [totals, setTotals] = useState<Overview | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiGet<Overview>("/admin/overview")
      .then(setTotals)
      .catch((err: unknown) =>
        setError(
          err instanceof ApiError ? err.message : "Could not load totals.",
        ),
      );
  }, []);

  const cards: [string, number][] = totals
    ? [
        ["Users", totals.users],
        ["Courses", totals.courses],
        ["Published courses", totals.published_courses],
        ["Active enrollments", totals.active_enrollments],
      ]
    : [];

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1>Admin overview</h1>
      {error && <Notice tone="error">{error}</Notice>}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
          gap: 12,
        }}
      >
        {cards.map(([label, value]) => (
          <div
            key={label}
            style={{
              border: "1px solid var(--border)",
              borderRadius: 8,
              padding: 14,
            }}
          >
            <div style={{ fontSize: 26, fontWeight: 600 }}>{value}</div>
            <div style={{ color: "var(--muted)" }}>{label}</div>
          </div>
        ))}
      </div>
      <p style={{ marginTop: 20 }}>
        <Link to="/admin/users">Manage users</Link> ·{" "}
        <Link to="/admin/settings">Platform settings</Link> ·{" "}
        <Link to="/admin/audit">Audit log</Link>
      </p>
    </main>
  );
}
