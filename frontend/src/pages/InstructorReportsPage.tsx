import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { apiGet, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { page } from "./styles";

type Summary = {
  active_enrollments: number;
  completed_enrollments: number;
  completion_rate_percent: number;
};

export default function InstructorReportsPage() {
  const { id = "" } = useParams();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiGet<Summary>(`/courses/${id}/reports/summary`)
      .then(setSummary)
      .catch((err: unknown) =>
        setError(
          err instanceof ApiError ? err.message : "Could not load the report.",
        ),
      );
  }, [id]);

  const cards: [string, string][] = summary
    ? [
        ["Active enrollments", String(summary.active_enrollments)],
        ["Completed learners", String(summary.completed_enrollments)],
        ["Completion rate", `${summary.completion_rate_percent}%`],
      ]
    : [];

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1 style={{ fontSize: 22 }}>Course report</h1>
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
              border: "1px solid #dfe2e8",
              borderRadius: 8,
              padding: 14,
            }}
          >
            <div style={{ fontSize: 26, fontWeight: 600 }}>{value}</div>
            <div style={{ color: "#5d6676" }}>{label}</div>
          </div>
        ))}
      </div>
      <p style={{ marginTop: 20 }}>
        <a href={`/api/courses/${id}/reports/progress.csv`} download>
          Download learner progress (CSV)
        </a>
      </p>
    </main>
  );
}
