import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { apiGet, apiPost } from "../lib/api";
import { Notice } from "./shared";
import { button, field, page } from "./styles";

type EssayItem = {
  id: number;
  attempt_id: number;
  student_name: string;
  question_text: string;
  max_points: number;
  text: string | null;
  file_name: string | null;
  points: number | null;
  feedback: string;
  graded: boolean;
  graded_by: number | null;
};

type Draft = { points: string; feedback: string };

export default function QuizGradingPage() {
  const { lessonId = "" } = useParams();
  const [items, setItems] = useState<EssayItem[] | null>(null);
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<Record<number, boolean>>({});

  function load() {
    return apiGet<EssayItem[]>(`/lessons/${lessonId}/quiz/grading`).then(
      (rows) => {
        setItems(rows);
        setDrafts(
          Object.fromEntries(
            rows.map((row) => [
              row.id,
              {
                points: row.points === null ? "" : String(row.points),
                feedback: row.feedback,
              },
            ]),
          ),
        );
      },
    );
  }

  useEffect(() => {
    load().catch(() => setError("The essays could not be loaded."));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lessonId]);

  function setDraft(id: number, changes: Partial<Draft>) {
    setDrafts((current) => ({
      ...current,
      [id]: { ...(current[id] ?? { points: "", feedback: "" }), ...changes },
    }));
  }

  async function save(item: EssayItem) {
    const draft = drafts[item.id] ?? { points: "", feedback: "" };
    setError(null);
    try {
      await apiPost(`/attempts/${item.attempt_id}/answers/${item.id}/grade`, {
        points: Number(draft.points),
        feedback: draft.feedback,
      });
      setSaved((current) => ({ ...current, [item.id]: true }));
      await load();
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "The grade could not be saved.",
      );
    }
  }

  if (items === null) {
    return (
      <main style={page}>
        <p>{error ?? "Loading…"}</p>
      </main>
    );
  }

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1>Grade essays</h1>
      {error && <Notice tone="error">{error}</Notice>}
      {items.length === 0 && <p>No essays to grade yet.</p>}
      {items.map((item) => {
        const draft = drafts[item.id] ?? { points: "", feedback: "" };
        return (
          <section
            key={item.id}
            style={{
              borderTop: "1px solid var(--border)",
              paddingTop: 16,
              marginTop: 16,
            }}
          >
            <h2 style={{ fontSize: 18 }}>{item.student_name}</h2>
            <p>
              <strong>{item.question_text}</strong> (max {item.max_points})
            </p>
            {item.text ? (
              <blockquote>{item.text}</blockquote>
            ) : item.file_name ? (
              <p>File: {item.file_name}</p>
            ) : (
              <p>No answer given.</p>
            )}
            <label style={{ display: "block" }}>
              Points for {item.student_name}
              <input
                type="number"
                min={0}
                max={item.max_points}
                value={draft.points}
                onChange={(e) => setDraft(item.id, { points: e.target.value })}
                style={field}
              />
            </label>
            <label style={{ display: "block" }}>
              Feedback for {item.student_name}
              <textarea
                value={draft.feedback}
                onChange={(e) =>
                  setDraft(item.id, { feedback: e.target.value })
                }
                rows={3}
                style={field}
              />
            </label>
            <button type="button" onClick={() => save(item)} style={button}>
              Save grade
            </button>
            {(item.graded || saved[item.id]) && <p>Graded</p>}
          </section>
        );
      })}
    </main>
  );
}
