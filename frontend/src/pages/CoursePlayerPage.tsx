import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiGet, apiPost, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { button, page } from "./styles";

type PlayerLesson = {
  id: number;
  title: string;
  content_type: string;
  is_required: boolean;
  position: number;
  completed: boolean;
};
type Player = {
  course: { id: number; title: string; slug: string };
  progress_percent: number;
  is_complete: boolean;
  next_lesson_id: number | null;
  sections: { id: number; title: string; lessons: PlayerLesson[] }[];
};
type LessonView = {
  id: number;
  title: string;
  content_type: string;
  body: string | null;
  completed: boolean;
  previous_lesson_id: number | null;
  next_lesson_id: number | null;
};

export default function CoursePlayerPage() {
  const { courseId = "", lessonId } = useParams();
  const navigate = useNavigate();
  const [player, setPlayer] = useState<Player | null>(null);
  const [lesson, setLesson] = useState<LessonView | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadPlayer = useCallback(
    () =>
      apiGet<Player>(`/courses/${courseId}/player`)
        .then((data) => {
          setPlayer(data);
          return data;
        })
        .catch((err: unknown) => {
          setError(
            err instanceof ApiError
              ? err.message
              : "Could not load this course.",
          );
          return null;
        }),
    [courseId],
  );

  useEffect(() => {
    loadPlayer();
  }, [loadPlayer]);

  // Without a lesson in the URL, open the first incomplete lesson (resume).
  const currentId = lessonId
    ? Number(lessonId)
    : (player?.next_lesson_id ?? null);

  useEffect(() => {
    if (currentId === null) return;
    apiGet<LessonView>(`/lessons/${currentId}/view`)
      .then(setLesson)
      .catch((err: unknown) =>
        setError(
          err instanceof ApiError ? err.message : "Could not load this lesson.",
        ),
      );
  }, [currentId]);

  function go(id: number | null) {
    if (id !== null) navigate(`/learn/${courseId}/lessons/${id}`);
  }

  async function markComplete() {
    if (!lesson) return;
    setBusy(true);
    setError("");
    try {
      await apiPost(`/lessons/${lesson.id}/complete`);
      const [view] = await Promise.all([
        apiGet<LessonView>(`/lessons/${lesson.id}/view`),
        loadPlayer(),
      ]);
      setLesson(view);
    } catch (err: unknown) {
      setError(
        err instanceof ApiError ? err.message : "Could not save your progress.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (error && !player)
    return (
      <main style={page}>
        <Notice tone="error">{error}</Notice>
      </main>
    );
  if (!player)
    return (
      <main style={page}>
        <p>Loading…</p>
      </main>
    );

  return (
    <main
      style={{
        ...page,
        maxWidth: 960,
        display: "flex",
        gap: 24,
        flexWrap: "wrap",
      }}
    >
      <nav
        aria-label="Course lessons"
        style={{ minWidth: 220, flex: "0 0 240px" }}
      >
        <Link to="/my-courses">← My courses</Link>
        <h1 style={{ fontSize: 18 }}>{player.course.title}</h1>
        <p style={{ fontSize: 14, color: "var(--muted)" }}>
          {player.progress_percent}% complete
          {player.is_complete ? " · Course complete" : ""}
        </p>
        {player.sections.map((section) => (
          <section key={section.id} style={{ marginBottom: 12 }}>
            <h2 style={{ fontSize: 15 }}>{section.title}</h2>
            <ul style={{ listStyle: "none", padding: 0 }}>
              {section.lessons.map((item) => (
                <li key={item.id} style={{ marginBottom: 4 }}>
                  {item.completed && (
                    <span
                      aria-label="Completed"
                      style={{ color: "var(--primary)", marginRight: 6 }}
                    >
                      ✓
                    </span>
                  )}
                  <Link
                    to={`/learn/${courseId}/lessons/${item.id}`}
                    aria-current={item.id === currentId ? "page" : undefined}
                  >
                    {item.title}
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </nav>

      <section style={{ flex: 1, minWidth: 280 }}>
        {error && <Notice tone="error">{error}</Notice>}
        {lesson && (
          <>
            <h2 style={{ fontSize: 20 }}>{lesson.title}</h2>
            {lesson.content_type === "quiz" ? (
              <p>
                <Link to={`/quizzes/${lesson.id}`} style={button}>
                  Take the quiz
                </Link>
              </p>
            ) : lesson.content_type === "video_link" && lesson.body ? (
              <p>
                <a href={lesson.body} target="_blank" rel="noreferrer">
                  Open the video
                </a>
              </p>
            ) : (
              <p style={{ whiteSpace: "pre-wrap" }}>{lesson.body ?? ""}</p>
            )}
            <div
              style={{
                display: "flex",
                gap: 8,
                flexWrap: "wrap",
                marginTop: 16,
              }}
            >
              <button
                type="button"
                onClick={() => go(lesson.previous_lesson_id)}
                disabled={lesson.previous_lesson_id === null}
              >
                Previous
              </button>
              {lesson.content_type !== "quiz" && !lesson.completed && (
                <button type="button" onClick={markComplete} disabled={busy}>
                  Mark complete
                </button>
              )}
              {lesson.completed && <span>Completed</span>}
              <button
                type="button"
                onClick={() => go(lesson.next_lesson_id)}
                disabled={lesson.next_lesson_id === null}
              >
                Next
              </button>
            </div>
          </>
        )}
      </section>
    </main>
  );
}
