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
    <main style={page}>
      <h1>My courses</h1>
      {error && <Notice tone="error">{error}</Notice>}
      {!error && courses === null && <p>Loading…</p>}
      {courses?.length === 0 && <p>You are not enrolled in any course yet.</p>}
      <ul className="course-grid">
        {courses?.map((course) => (
          <li key={course.course_id} className="course-card">
            <div className="course-thumb" aria-hidden="true">
              {course.title.charAt(0).toUpperCase()}
            </div>
            <div className="course-body">
              <h3>
                <Link to={`/learn/${course.course_id}`}>{course.title}</Link>
              </h3>
              <div
                className={`progress${course.is_complete ? " is-complete" : ""}`}
                role="progressbar"
                aria-label={`${course.title} progress`}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={course.progress_percent}
              >
                <div style={{ width: `${course.progress_percent}%` }} />
              </div>
              <p className="course-meta">
                {course.progress_percent}% · {course.completed_required} of{" "}
                {course.total_required} required lessons
                {course.is_complete ? " · Complete" : ""}
              </p>
              <Link to={`/learn/${course.course_id}`} className="course-cta">
                {course.is_complete ? "Review course →" : "Continue →"}
              </Link>
            </div>
          </li>
        ))}
      </ul>
    </main>
  );
}
