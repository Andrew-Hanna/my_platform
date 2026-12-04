import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { page } from "./styles";

type MyCourse = {
  course_id: number;
  title: string;
  progress_percent: number;
  completed_required: number;
  total_required: number;
  is_complete: boolean;
};

export default function MyCoursesPage() {
  const [courses, setCourses] = useState<MyCourse[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiGet<{ courses: MyCourse[] }>("/my/courses")
      .then((body) => setCourses(body.courses))
      .catch((err: unknown) =>
        setError(
          err instanceof ApiError
            ? err.message
            : "Could not load your courses.",
        ),
      );
  }, []);

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1 style={{ fontSize: 22 }}>My courses</h1>
      {error && <Notice tone="error">{error}</Notice>}
      {!error && courses === null && <p>Loading…</p>}
      {courses?.length === 0 && <p>You are not enrolled in any course yet.</p>}
      <ul style={{ listStyle: "none", padding: 0 }}>
        {courses?.map((course) => (
          <li
            key={course.course_id}
            style={{
              border: "1px solid #dfe2e8",
              borderRadius: 8,
              padding: 14,
              marginBottom: 12,
            }}
          >
            <Link to={`/learn/${course.course_id}`} style={{ fontWeight: 600 }}>
              {course.title}
            </Link>
            <div
              role="progressbar"
              aria-label={`${course.title} progress`}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={course.progress_percent}
              style={{
                background: "#e6ebe9",
                borderRadius: 6,
                height: 10,
                margin: "8px 0",
              }}
            >
              <div
                style={{
                  width: `${course.progress_percent}%`,
                  background: "#0f6b5c",
                  height: "100%",
                  borderRadius: 6,
                }}
              />
            </div>
            <p style={{ margin: 0, color: "#5d6676", fontSize: 14 }}>
              {course.progress_percent}% · {course.completed_required} of{" "}
              {course.total_required} required lessons
              {course.is_complete ? " · Complete" : ""}
            </p>
          </li>
        ))}
      </ul>
    </main>
  );
}
