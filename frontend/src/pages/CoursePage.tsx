import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiGet, apiPost, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { button, page } from "./styles";

type Lesson = {
  id: number;
  title: string;
  content_type: string;
  is_required: boolean;
};
type Section = { id: number; title: string; lessons: Lesson[] };
type CourseDetail = {
  id: number;
  title: string;
  description: string;
  short_description: string;
  instructor_name: string | null;
  level: string | null;
  sections: Section[];
};
type LiveSession = {
  id: number;
  title: string;
  starts_at: string;
  has_access: boolean;
};

export default function CoursePage() {
  const { slug = "" } = useParams();
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [sessions, setSessions] = useState<LiveSession[]>([]);
  const [missing, setMissing] = useState(false);
  const [enrollError, setEnrollError] = useState("");
  const [enrolling, setEnrolling] = useState(false);
  const navigate = useNavigate();

  async function enroll() {
    if (!course) return;
    setEnrollError("");
    setEnrolling(true);
    try {
      await apiPost(`/courses/${course.id}/enroll`);
      navigate(`/learn/${course.id}`);
    } catch (err: unknown) {
      setEnrollError(
        err instanceof ApiError ? err.message : "Could not enroll. Try again.",
      );
    } finally {
      setEnrolling(false);
    }
  }

  useEffect(() => {
    apiGet<CourseDetail>(`/catalog/${slug}`)
      .then(setCourse)
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 404) setMissing(true);
      });
  }, [slug]);

  useEffect(() => {
    if (!course) return;
    apiGet<LiveSession[]>(`/courses/${course.id}/sessions`)
      .then(setSessions)
      .catch(() => setSessions([]));
  }, [course]);

  if (missing)
    return (
      <main style={page}>
        <p>This course could not be found.</p>
      </main>
    );
  if (!course)
    return (
      <main style={page}>
        <p>Loading…</p>
      </main>
    );

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1 style={{ fontSize: 22 }}>{course.title}</h1>
      <p style={{ color: "#5d6676" }}>
        {course.instructor_name}
        {course.level ? ` · ${course.level}` : ""}
      </p>
      <p>{course.description || course.short_description}</p>
      {enrollError && <Notice tone="error">{enrollError}</Notice>}
      <p>
        <button
          type="button"
          style={button}
          onClick={enroll}
          disabled={enrolling}
        >
          Enroll
        </button>
      </p>
      {sessions.length > 0 && (
        <>
          <h2 style={{ fontSize: 18 }}>Live sessions</h2>
          <ul>
            {sessions.map((item) => (
              <li key={item.id}>
                {item.has_access ? (
                  <Link to={`/sessions/${item.id}`}>{item.title}</Link>
                ) : (
                  item.title
                )}{" "}
                <span style={{ color: "#5d6676", fontSize: 13 }}>
                  {new Date(item.starts_at).toLocaleString()}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      <h2 style={{ fontSize: 18 }}>Course outline</h2>
      {course.sections.map((section) => (
        <section key={section.id} style={{ marginBottom: 14 }}>
          <h3 style={{ fontSize: 16, marginBottom: 6 }}>{section.title}</h3>
          <ul>
            {section.lessons.map((lesson) => (
              <li key={lesson.id}>{lesson.title}</li>
            ))}
          </ul>
        </section>
      ))}
    </main>
  );
}
