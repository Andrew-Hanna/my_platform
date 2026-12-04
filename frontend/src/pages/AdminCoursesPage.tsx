import { useEffect, useState } from "react";
import { apiGet, apiSend, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { page } from "./styles";

type AdminCourse = {
  id: number;
  title: string;
  status: string;
  access_days: number | null;
  instructor_name: string;
};

export default function AdminCoursesPage() {
  const [courses, setCourses] = useState<AdminCourse[]>([]);
  const [days, setDays] = useState<Record<number, string>>({});
  const [message, setMessage] = useState<{
    tone: "error" | "ok";
    text: string;
  } | null>(null);

  useEffect(() => {
    apiGet<{ items: AdminCourse[] }>("/admin/courses")
      .then((data) => {
        setCourses(data.items);
        setDays(
          Object.fromEntries(
            data.items.map((course) => [
              course.id,
              course.access_days?.toString() ?? "",
            ]),
          ),
        );
      })
      .catch((err: unknown) =>
        setMessage({
          tone: "error",
          text:
            err instanceof ApiError ? err.message : "Could not load courses.",
        }),
      );
  }, []);

  async function save(course: AdminCourse) {
    setMessage(null);
    const raw = days[course.id] ?? "";
    try {
      await apiSend("PATCH", `/courses/${course.id}`, {
        access_days: raw === "" ? null : Number(raw),
      });
      setCourses((list) =>
        list.map((item) =>
          item.id === course.id
            ? { ...item, access_days: raw === "" ? null : Number(raw) }
            : item,
        ),
      );
      setMessage({
        tone: "ok",
        text: `Saved recording days for ${course.title}.`,
      });
    } catch (err: unknown) {
      setMessage({
        tone: "error",
        text: err instanceof ApiError ? err.message : "Could not save.",
      });
    }
  }

  return (
    <main style={{ ...page, maxWidth: 800 }}>
      <h1 style={{ fontSize: 22 }}>Courses and recording days</h1>
      <p style={{ color: "#5d6676", fontSize: 14 }}>
        Leave blank to use the session setting or the platform default.
      </p>
      {message && <Notice tone={message.tone}>{message.text}</Notice>}
      <ul style={{ listStyle: "none", padding: 0 }}>
        {courses.map((course) => (
          <li
            key={course.id}
            style={{
              display: "flex",
              gap: 12,
              alignItems: "center",
              borderBottom: "1px solid #dfe2e8",
              padding: "10px 0",
            }}
          >
            <span style={{ flex: 1 }}>
              {course.title}{" "}
              <span style={{ color: "#5d6676", fontSize: 13 }}>
                {course.instructor_name} · {course.status}
              </span>
            </span>
            <input
              type="number"
              aria-label={`Recording days for ${course.title}`}
              value={days[course.id] ?? ""}
              onChange={(event) =>
                setDays((map) => ({ ...map, [course.id]: event.target.value }))
              }
              style={{ width: 90, padding: 6 }}
            />
            <button type="button" onClick={() => save(course)}>
              Save
            </button>
          </li>
        ))}
      </ul>
    </main>
  );
}
