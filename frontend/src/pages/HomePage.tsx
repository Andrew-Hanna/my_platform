import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Notice } from "./shared";
import { page } from "./styles";

type MyCourse = {
  course_id: number;
  title: string;
  progress_percent: number;
  is_complete: boolean;
};

function greetingFor(hour: number): string {
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

export default function HomePage() {
  const { user } = useAuth();
  const [courses, setCourses] = useState<MyCourse[] | null>(null);
  const [error, setError] = useState("");
  const [hour] = useState(() => new Date().getHours());

  useEffect(() => {
    apiGet<{ courses: MyCourse[] }>("/my/courses")
      .then((body) => setCourses(body.courses))
      .catch(() => setError("Could not load your courses."));
  }, []);

  const enrolled = courses?.length ?? 0;
  const completed = courses?.filter((c) => c.is_complete).length ?? 0;
  const average =
    enrolled > 0
      ? Math.round(
          courses!.reduce((sum, c) => sum + c.progress_percent, 0) / enrolled,
        )
      : 0;
  const inProgress = (courses ?? [])
    .filter((c) => !c.is_complete)
    .sort((a, b) => b.progress_percent - a.progress_percent);

  return (
    <main style={page}>
      <div className="greeting">
        <div>
          <p>{greetingFor(hour)}</p>
          <h1 style={{ margin: 0 }}>{user?.name}</h1>
        </div>
        <Link to="/courses" className="chip">
          Browse courses
        </Link>
      </div>

      {error && <Notice tone="error">{error}</Notice>}

      <div className="stat-row">
        <div className="stat-tile is-primary">
          <div className="stat-value">{average}%</div>
          <div className="stat-label">Average progress</div>
        </div>
        <div className="stat-tile">
          <div className="stat-value">{enrolled}</div>
          <div className="stat-label">Enrolled courses</div>
        </div>
        <div className="stat-tile">
          <div className="stat-value">{completed}</div>
          <div className="stat-label">Completed</div>
        </div>
      </div>

      <div className="section-head">
        <h2>Continue learning</h2>
        <Link to="/my-courses">View all</Link>
      </div>

      {courses === null && !error && <p>Loading…</p>}
      {courses?.length === 0 && (
        <p>
          You are not enrolled in any course yet.{" "}
          <Link to="/courses">Browse the catalog</Link>.
        </p>
      )}
      {inProgress.length > 0 && (
        <ul className="course-grid">
          {inProgress.map((course) => (
            <li key={course.course_id} className="course-card">
              <div className="course-thumb" aria-hidden="true">
                {course.title.charAt(0).toUpperCase()}
              </div>
              <div className="course-body">
                <h3>
                  <Link to={`/learn/${course.course_id}`}>{course.title}</Link>
                </h3>
                <div
                  className="progress"
                  role="progressbar"
                  aria-label={`${course.title} progress`}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={course.progress_percent}
                >
                  <div style={{ width: `${course.progress_percent}%` }} />
                </div>
                <p className="course-meta">
                  {course.progress_percent}% complete
                </p>
                <Link to={`/learn/${course.course_id}`} className="course-cta">
                  Continue →
                </Link>
              </div>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
