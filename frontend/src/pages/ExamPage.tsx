import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { apiGet, apiPost, apiSend, getCsrfToken } from "../lib/api";
import { Notice } from "./shared";
import { button, page } from "./styles";

type Option = { id: number; text: string };
type Question = {
  id: number;
  text: string;
  type: "single" | "multiple" | "true_false" | "essay";
  points: number;
  position: number;
  options: Option[];
};
type Quiz = { id: number; questions: Question[] };
type ResultBody = {
  auto_score: number | null;
  manual_score: number | null;
  total_points: number | null;
  status: string;
  result: "pending" | "partial" | "passed" | "failed";
  percent: number | null;
};
type Attempt = {
  id: number;
  status: string;
  deadline: string | null;
  questions: Question[];
  result: ResultBody;
};

const TIME_UP = "Time is up";
const FILE_FAILED = "The file could not be uploaded. Please try again.";

async function detailOf(response: Response, fallback: string): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
  } catch {
    // Not JSON; use the fallback.
  }
  return fallback;
}

function formatRemaining(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

// Counts down to the server's deadline. Warns in the last minute.
function useCountdown(deadline: string | null) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!deadline) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [deadline]);
  if (!deadline) return null;
  return new Date(deadline).getTime() - now;
}

export default function ExamPage() {
  const { lessonId = "" } = useParams();
  const [quiz, setQuiz] = useState<Quiz | null | undefined>(undefined);
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [choices, setChoices] = useState<Record<number, number[]>>({});
  const [essays, setEssays] = useState<Record<number, string>>({});
  const [fileNames, setFileNames] = useState<Record<number, string>>({});
  const [result, setResult] = useState<ResultBody | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Quiz>(`/lessons/${lessonId}/quiz`)
      .then(setQuiz)
      .catch(() => setQuiz(null));
  }, [lessonId]);

  const remaining = useCountdown(attempt?.deadline ?? null);
  const finished = result !== null;

  async function start() {
    setError(null);
    try {
      const started = await apiPost<Attempt>(`/lessons/${lessonId}/attempts`);
      setAttempt(started);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Could not start the quiz.",
      );
    }
  }

  function toggle(question: Question, optionId: number) {
    setChoices((current) => {
      const picked = current[question.id] ?? [];
      if (question.type === "multiple") {
        const next = picked.includes(optionId)
          ? picked.filter((id) => id !== optionId)
          : [...picked, optionId];
        return { ...current, [question.id]: next };
      }
      return { ...current, [question.id]: [optionId] };
    });
  }

  async function saveAnswers() {
    if (!attempt) return;
    setError(null);
    const answers = attempt.questions.map((question) =>
      question.type === "essay"
        ? { question_id: question.id, text: essays[question.id] ?? "" }
        : { question_id: question.id, option_ids: choices[question.id] ?? [] },
    );
    try {
      await apiSend("PUT", `/attempts/${attempt.id}/answers`, { answers });
      setNotice("Answers saved");
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Answers could not be saved.",
      );
    }
  }

  async function uploadEssay(question: Question, file: File) {
    if (!attempt) return;
    setError(null);
    try {
      const token = await getCsrfToken();
      const body = new FormData();
      body.append("file", file);
      const response = await fetch(
        `/api/attempts/${attempt.id}/answers/${question.id}/file`,
        {
          method: "POST",
          credentials: "same-origin",
          headers: { "X-CSRF-Token": token },
          body,
        },
      );
      if (!response.ok) {
        throw new Error(await detailOf(response, FILE_FAILED));
      }
      const data = (await response.json()) as { file_name: string };
      setFileNames((current) => ({
        ...current,
        [question.id]: data.file_name,
      }));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : FILE_FAILED);
    }
  }

  async function submit() {
    if (!attempt) return;
    setError(null);
    try {
      const response = await apiPost<Attempt>(`/attempts/${attempt.id}/submit`);
      setResult(response.result);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "";
      if (message === TIME_UP) {
        setError(TIME_UP);
        const latest = await apiGet<Attempt>(`/attempts/${attempt.id}`);
        setResult(latest.result);
      } else {
        setError(message || "The quiz could not be submitted.");
      }
    }
  }

  const questions = useMemo(
    () =>
      attempt
        ? [...attempt.questions].sort((a, b) => a.position - b.position)
        : [],
    [attempt],
  );

  if (quiz === undefined) {
    return (
      <main style={page}>
        <p>Loading…</p>
      </main>
    );
  }
  if (quiz === null) {
    return (
      <main style={page}>
        <p>This quiz is not available.</p>
      </main>
    );
  }

  if (finished && result) {
    return (
      <main style={page}>
        <h1>Your result</h1>
        {error && <Notice tone="error">{error}</Notice>}
        {result.result === "passed" && (
          <>
            <p>
              <strong>Passed</strong>
            </p>
            <p>
              Score: {(result.auto_score ?? 0) + (result.manual_score ?? 0)} /{" "}
              {result.total_points}
              {result.percent !== null ? ` (${result.percent}%)` : ""}
            </p>
          </>
        )}
        {result.result === "failed" && (
          <>
            <p>
              <strong>Not passed</strong>
            </p>
            <p>
              Score: {(result.auto_score ?? 0) + (result.manual_score ?? 0)} /{" "}
              {result.total_points}
              {result.percent !== null ? ` (${result.percent}%)` : ""}
            </p>
          </>
        )}
        {(result.result === "partial" || result.result === "pending") && (
          <p>
            Your answers are in. Some answers are still waiting for your teacher
            to grade them. Your result will show here when grading is done.
          </p>
        )}
      </main>
    );
  }

  if (!attempt) {
    return (
      <main style={page}>
        <h1>Quiz</h1>
        {error && <Notice tone="error">{error}</Notice>}
        <button type="button" onClick={start} style={button}>
          Start quiz
        </button>
      </main>
    );
  }

  return (
    <main style={page}>
      <h1>Quiz</h1>
      {remaining !== null && <p>Time left: {formatRemaining(remaining)}</p>}
      {remaining !== null && remaining > 0 && remaining <= 60_000 && (
        <p role="status">1 minute left</p>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      {notice && <Notice tone="ok">{notice}</Notice>}

      <form
        onSubmit={(event) => {
          event.preventDefault();
        }}
      >
        {questions.map((question) => (
          <fieldset key={question.id} style={{ marginBottom: 16 }}>
            <legend>
              {question.text} ({question.points} pt)
            </legend>
            {question.type === "essay" ? (
              <>
                <textarea
                  aria-label={`Answer to ${question.text}`}
                  value={essays[question.id] ?? ""}
                  onChange={(e) =>
                    setEssays((current) => ({
                      ...current,
                      [question.id]: e.target.value,
                    }))
                  }
                  rows={5}
                  style={{ width: "100%" }}
                />
                <div>
                  <label>
                    Upload a file (PDF or image)
                    <input
                      type="file"
                      accept="application/pdf,image/png,image/jpeg"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) void uploadEssay(question, file);
                      }}
                    />
                  </label>
                  {fileNames[question.id] && (
                    <p>Uploaded: {fileNames[question.id]}</p>
                  )}
                </div>
              </>
            ) : (
              question.options.map((option) => {
                const picked = (choices[question.id] ?? []).includes(option.id);
                const inputType =
                  question.type === "multiple" ? "checkbox" : "radio";
                return (
                  <label key={option.id} style={{ display: "block" }}>
                    <input
                      type={inputType}
                      name={`question-${question.id}`}
                      checked={picked}
                      onChange={() => toggle(question, option.id)}
                    />{" "}
                    {option.text}
                  </label>
                );
              })
            )}
          </fieldset>
        ))}
        {!finished && (
          <>
            <button type="button" onClick={saveAnswers} style={button}>
              Save answers
            </button>
            <button
              type="button"
              onClick={submit}
              style={{ ...button, marginTop: 8 }}
            >
              Submit
            </button>
          </>
        )}
      </form>
    </main>
  );
}
