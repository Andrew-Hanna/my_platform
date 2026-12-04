import { useEffect, useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { apiGet, apiPost, apiSend } from "../lib/api";
import { Notice } from "./shared";
import { button, field, page } from "./styles";

type Option = { id: number; text: string; is_correct?: boolean };
type Question = {
  id: number;
  text: string;
  type: string;
  points: number;
  position: number;
  options: Option[];
};
type Quiz = {
  id: number;
  pass_percent: number;
  max_attempts: number | null;
  show_answers: boolean;
  time_limit_minutes: number | null;
  questions: Question[];
};

const OPTION_ROWS = 4;
const TYPE_LABELS: Record<string, string> = {
  single: "Single choice",
  multiple: "Multiple choice",
  true_false: "True or false",
  essay: "Essay",
};

function optionalNumber(value: string): number | null {
  return value.trim() === "" ? null : Number(value);
}

export default function QuizBuilderPage() {
  const { lessonId = "" } = useParams();
  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [passPercent, setPassPercent] = useState("60");
  const [maxAttempts, setMaxAttempts] = useState("");
  const [timeLimit, setTimeLimit] = useState("");
  const [showAnswers, setShowAnswers] = useState(false);
  const [text, setText] = useState("");
  const [type, setType] = useState("single");
  const [points, setPoints] = useState("1");
  const [optionTexts, setOptionTexts] = useState<string[]>(
    Array.from({ length: OPTION_ROWS }, () => ""),
  );
  const [correct, setCorrect] = useState<boolean[]>(
    Array.from({ length: OPTION_ROWS }, () => false),
  );
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  function load() {
    return apiGet<Quiz>(`/lessons/${lessonId}/quiz`).then((data) => {
      setQuiz(data);
      setPassPercent(String(data.pass_percent));
      setMaxAttempts(
        data.max_attempts === null ? "" : String(data.max_attempts),
      );
      setTimeLimit(
        data.time_limit_minutes === null ? "" : String(data.time_limit_minutes),
      );
      setShowAnswers(data.show_answers);
    });
  }

  useEffect(() => {
    load().catch(() => setError("The quiz could not be loaded."));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lessonId]);

  async function saveSettings(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiSend("PUT", `/lessons/${lessonId}/quiz`, {
        pass_percent: Number(passPercent),
        max_attempts: optionalNumber(maxAttempts),
        show_answers: showAnswers,
        time_limit_minutes: optionalNumber(timeLimit),
      });
      setNotice("Settings saved");
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Settings could not be saved.",
      );
    }
  }

  async function addQuestion(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    const options =
      type === "essay"
        ? []
        : optionTexts
            .map((optionText, index) => ({
              text: optionText.trim(),
              is_correct: correct[index],
            }))
            .filter((option) => option.text !== "");
    try {
      await apiPost(`/lessons/${lessonId}/quiz/questions`, {
        text,
        type,
        points: Number(points),
        options,
      });
      setText("");
      setOptionTexts(Array.from({ length: OPTION_ROWS }, () => ""));
      setCorrect(Array.from({ length: OPTION_ROWS }, () => false));
      await load();
      setNotice("Question added");
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "The question could not be added.",
      );
    }
  }

  async function deleteQuestion(questionId: number) {
    setError(null);
    try {
      await apiSend(
        "DELETE",
        `/lessons/${lessonId}/quiz/questions/${questionId}`,
      );
      await load();
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "The question could not be deleted.",
      );
    }
  }

  const questions = quiz
    ? [...quiz.questions].sort((a, b) => a.position - b.position)
    : [];

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1>Quiz builder</h1>
      {error && <Notice tone="error">{error}</Notice>}
      {notice && <Notice tone="ok">{notice}</Notice>}

      <form onSubmit={saveSettings}>
        <h2>Settings</h2>
        <label style={{ display: "block" }}>
          Pass mark (%)
          <input
            type="number"
            min={0}
            max={100}
            value={passPercent}
            onChange={(e) => setPassPercent(e.target.value)}
            style={field}
          />
        </label>
        <label style={{ display: "block" }}>
          Max attempts (leave empty for unlimited)
          <input
            type="number"
            min={1}
            value={maxAttempts}
            onChange={(e) => setMaxAttempts(e.target.value)}
            style={field}
          />
        </label>
        <label style={{ display: "block" }}>
          Time limit in minutes (leave empty for no limit)
          <input
            type="number"
            min={1}
            value={timeLimit}
            onChange={(e) => setTimeLimit(e.target.value)}
            style={field}
          />
        </label>
        <label style={{ display: "block", marginBottom: 12 }}>
          <input
            type="checkbox"
            checked={showAnswers}
            onChange={(e) => setShowAnswers(e.target.checked)}
          />{" "}
          Show correct answers after submit
        </label>
        <button type="submit" style={button}>
          Save settings
        </button>
      </form>

      <section style={{ marginTop: 28 }}>
        <h2>Questions</h2>
        <ol>
          {questions.map((question) => (
            <li key={question.id} style={{ marginBottom: 12 }}>
              <div>
                {question.text}{" "}
                <small>
                  ({TYPE_LABELS[question.type] ?? question.type},{" "}
                  {question.points} pt)
                </small>
              </div>
              {question.options.length > 0 && (
                <ul>
                  {question.options.map((option) => (
                    <li key={option.id}>
                      {option.text}
                      {option.is_correct ? " (correct)" : ""}
                    </li>
                  ))}
                </ul>
              )}
              <button type="button" onClick={() => deleteQuestion(question.id)}>
                Delete
              </button>
            </li>
          ))}
        </ol>

        <form onSubmit={addQuestion} style={{ marginTop: 20 }}>
          <h3>Add a question</h3>
          <label style={{ display: "block" }}>
            Question text
            <input
              value={text}
              onChange={(e) => setText(e.target.value)}
              style={field}
              required
            />
          </label>
          <label style={{ display: "block" }}>
            Question type
            <select
              value={type}
              onChange={(e) => setType(e.target.value)}
              style={field}
            >
              {Object.entries(TYPE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label style={{ display: "block" }}>
            Points
            <input
              type="number"
              min={1}
              value={points}
              onChange={(e) => setPoints(e.target.value)}
              style={field}
            />
          </label>
          {type !== "essay" &&
            optionTexts.map((optionText, index) => (
              <div
                key={index}
                style={{ display: "flex", gap: 8, alignItems: "center" }}
              >
                <label style={{ flex: 1 }}>
                  Option {index + 1} text
                  <input
                    value={optionText}
                    onChange={(e) =>
                      setOptionTexts((current) =>
                        current.map((item, i) =>
                          i === index ? e.target.value : item,
                        ),
                      )
                    }
                    style={field}
                  />
                </label>
                <label>
                  <input
                    type="checkbox"
                    checked={correct[index]}
                    onChange={(e) =>
                      setCorrect((current) =>
                        current.map((item, i) =>
                          i === index ? e.target.checked : item,
                        ),
                      )
                    }
                  />{" "}
                  Correct {index + 1}
                </label>
              </div>
            ))}
          <button type="submit" style={{ ...button, marginTop: 12 }}>
            Add question
          </button>
        </form>
      </section>
    </main>
  );
}
