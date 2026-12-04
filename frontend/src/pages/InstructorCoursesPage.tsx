import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { apiGet, apiPost, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { button, field, page } from "./styles";

type MyCourse = { id: number; title: string; slug: string; status: string };

export default function InstructorCoursesPage() {
  const [courses, setCourses] = useState<MyCourse[]>([]);
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);

  function reload() {
    apiGet<MyCourse[]>("/courses/mine").then(setCourses);
  }

  useEffect(reload, []);

  async function onCreate(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await apiPost("/courses", { title });
      setTitle("");
      reload();
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Something went wrong. Please try again.",
      );
    }
  }

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1>My courses</h1>
      {error && <Notice tone="error">{error}</Notice>}
      <form onSubmit={onCreate}>
        <label htmlFor="title">New course title</label>
        <input
          id="title"
          required
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          style={field}
        />
        <button type="submit" style={button}>
          Create draft course
        </button>
      </form>
      <ul
        style={{
          listStyle: "none",
          padding: 0,
          marginTop: 16,
          display: "grid",
          gap: 10,
        }}
      >
        {courses.map((course) => (
          <li
            key={course.id}
            style={{
              border: "1px solid var(--border)",
              borderRadius: 12,
              padding: 12,
            }}
          >
            <Link to={`/instructor/courses/${course.id}`}>{course.title}</Link>
            <span
              style={{ marginLeft: 8, fontSize: 13, color: "var(--muted)" }}
            >
              {course.status}
            </span>
          </li>
        ))}
      </ul>
    </main>
  );
}
