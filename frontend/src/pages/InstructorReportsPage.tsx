import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { apiGet, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { field, page } from "./styles";

type Summary = {
  active_enrollments: number;
  completed_enrollments: number;
  completion_rate_percent: number;
  by_day: { date: string; enrolled: number }[];
};

// "?from=...&to=..." for the dates that are set, or "" when neither is.
function rangeQuery(from: string, to: string): string {
  const query = new URLSearchParams();
  if (from) query.set("from", from);
  if (to) query.set("to", to);
  const text = query.toString();
  return text ? `?${text}` : "";
}

export default function InstructorReportsPage() {
  const { id = "" } = useParams();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState("");

  const suffix = rangeQuery(from, to);

  useEffect(() => {
    apiGet<Summary>(`/courses/${id}/reports/summary${rangeQuery(from, to)}`)
      .then((data) => {
        setSummary(data);
        setError("");
      })
      .catch((err: unknown) =>
        setError(
          err instanceof ApiError ? err.message : "Could not load the report.",
        ),
      );
  }, [id, from, to]);

  const cards: [string, string][] = summary
    ? [
        ["Active enrollments", String(summary.active_enrollments)],
        ["Completed learners", String(summary.completed_enrollments)],
        ["Completion rate", `${summary.completion_rate_percent}%`],
      ]
    : [];

  const days = summary?.by_day ?? [];
  const peak = Math.max(1, ...days.map((d) => d.enrolled));

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1>Course report</h1>
      <div
        style={{ display: "flex", gap: 12, flexWrap: "wrap", marginBottom: 16 }}
      >
        <label style={{ display: "grid", gap: 4 }}>
          From
          <input
            type="date"
            aria-label="From date"
            value={from}
            onChange={(e) => setFrom(e.target.value)}
            style={field}
          />
        </label>
        <label style={{ display: "grid", gap: 4 }}>
          To
          <input
            type="date"
            aria-label="To date"
            value={to}
            onChange={(e) => setTo(e.target.value)}
            style={field}
          />
        </label>
      </div>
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

      <h2 style={{ fontSize: 18, marginTop: 24 }}>Enrollments per day</h2>
      {days.length === 0 ? (
        <p style={{ color: "var(--muted)" }}>No enrollments in this range.</p>
      ) : (
        <div
          style={{
            display: "flex",
            alignItems: "flex-end",
            gap: 6,
            height: 160,
            overflowX: "auto",
            paddingBottom: 4,
          }}
        >
          {days.map((day) => (
            <div
              key={day.date}
              style={{ display: "grid", justifyItems: "center", minWidth: 36 }}
            >
              <span style={{ fontSize: 12 }}>{day.enrolled}</span>
              <div
                role="img"
                aria-label={`Enrollments on ${day.date}: ${day.enrolled}`}
                style={{
                  width: 24,
                  height: `${Math.round((day.enrolled / peak) * 110)}px`,
                  background: "var(--accent, #4f46e5)",
                  borderRadius: 4,
                }}
              />
              <span style={{ fontSize: 11, color: "var(--muted)" }}>
                {day.date.slice(5)}
              </span>
            </div>
          ))}
        </div>
      )}

      <p style={{ marginTop: 20 }}>
        <a href={`/api/courses/${id}/reports/progress.csv${suffix}`} download>
          Download learner progress (CSV)
        </a>
      </p>
    </main>
  );
}
