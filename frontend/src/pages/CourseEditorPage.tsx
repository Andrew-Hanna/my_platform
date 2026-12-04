import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { apiGet, apiPost, apiSend, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { button, field, page } from "./styles";

type Lesson = {
  id: number;
  title: string;
  content_type: string;
  body: string | null;
  is_required: boolean;
};
type Section = { id: number; title: string; lessons: Lesson[] };
type Course = {
  id: number;
  title: string;
  status: string;
  cover_url: string | null;
  sections: Section[];
};

function errorText(caught: unknown): string {
  return caught instanceof ApiError
    ? caught.message
    : "Something went wrong. Please try again.";
}

// Move an item up or down by swapping it with its neighbour; the whole new order is then saved.
function swapped<T>(items: T[], index: number, direction: -1 | 1): T[] {
  const target = index + direction;
  if (target < 0 || target >= items.length) return items;
  const copy = [...items];
  [copy[index], copy[target]] = [copy[target], copy[index]];
  return copy;
}

export default function CourseEditorPage() {
  const { id = "" } = useParams();
  const [course, setCourse] = useState<Course | null>(null);
  const [message, setMessage] = useState<{
    tone: "error" | "ok";
    text: string;
  } | null>(null);
  const [newSection, setNewSection] = useState("");
  const [newLesson, setNewLesson] = useState<
    Record<number, { title: string; type: string; body: string }>
  >({});

  function reload() {
    apiGet<Course>(`/courses/${id}`)
      .then(setCourse)
      .catch((caught: unknown) =>
        setMessage({ tone: "error", text: errorText(caught) }),
      );
  }

  useEffect(reload, [id]);

  async function run(action: () => Promise<unknown>, okText?: string) {
    setMessage(null);
    try {
      await action();
      if (okText) setMessage({ tone: "ok", text: okText });
      reload();
    } catch (caught) {
      setMessage({ tone: "error", text: errorText(caught) });
    }
  }

  async function addSection(event: FormEvent) {
    event.preventDefault();
    await run(() => apiPost(`/courses/${id}/sections`, { title: newSection }));
    setNewSection("");
  }

  async function moveSection(
    sections: Section[],
    index: number,
    direction: -1 | 1,
  ) {
    const ids = swapped(sections, index, direction).map((s) => s.id);
    await run(() =>
      apiPost(`/courses/${id}/sections/order`, { section_ids: ids }),
    );
  }

  async function moveLesson(
    section: Section,
    index: number,
    direction: -1 | 1,
  ) {
    const ids = swapped(section.lessons, index, direction).map((l) => l.id);
    await run(() =>
      apiPost(`/sections/${section.id}/lessons/order`, { lesson_ids: ids }),
    );
  }

  async function addLesson(section: Section, event: FormEvent) {
    event.preventDefault();
    const draft = newLesson[section.id] ?? {
      title: "",
      type: "text",
      body: "",
    };
    await run(() =>
      apiPost(`/sections/${section.id}/lessons`, {
        title: draft.title,
        content_type: draft.type,
        body: draft.body || null,
        is_required: true,
      }),
    );
    setNewLesson({
      ...newLesson,
      [section.id]: { title: "", type: "text", body: "" },
    });
  }

  async function uploadCover(file: File) {
    setMessage(null);
    const form = new FormData();
    form.append("file", file);
    try {
      const token = await fetch("/api/auth/csrf", {
        credentials: "same-origin",
      }).then((r) => r.json());
      const response = await fetch(`/api/courses/${id}/cover`, {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRF-Token": token.csrf_token },
        body: form,
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new ApiError(response.status, body.detail ?? "Upload failed");
      }
      setMessage({ tone: "ok", text: "Cover saved." });
      reload();
    } catch (caught) {
      setMessage({ tone: "error", text: errorText(caught) });
    }
  }

  if (!course)
    return (
      <main style={page}>
        <p>Loading…</p>
      </main>
    );

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1 style={{ fontSize: 22 }}>{course.title}</h1>
      <p>
        <Link to={`/instructor/courses/${course.id}/reports`}>
          View learner reports
        </Link>
      </p>
      <p style={{ color: "#5d6676" }}>Status: {course.status}</p>
      {message && <Notice tone={message.tone}>{message.text}</Notice>}

      <section>
        <h2 style={{ fontSize: 18 }}>Cover image</h2>
        <input
          type="file"
          accept="image/png,image/jpeg"
          aria-label="Cover image"
          onChange={(e) =>
            e.target.files?.[0] && uploadCover(e.target.files[0])
          }
        />
        {course.cover_url && (
          <p style={{ fontSize: 13 }}>Current cover: {course.cover_url}</p>
        )}
      </section>

      <section style={{ marginTop: 20 }}>
        <h2 style={{ fontSize: 18 }}>Sections and lessons</h2>
        {course.sections.map((section, sIndex) => (
          <div
            key={section.id}
            style={{
              border: "1px solid #e2e0d8",
              borderRadius: 12,
              padding: 12,
              marginBottom: 12,
            }}
          >
            <div
              style={{
                display: "flex",
                gap: 6,
                alignItems: "center",
                flexWrap: "wrap",
              }}
            >
              <strong style={{ flex: 1 }}>{section.title}</strong>
              <button
                aria-label={`Move section ${section.title} up`}
                onClick={() => moveSection(course.sections, sIndex, -1)}
              >
                Up
              </button>
              <button
                aria-label={`Move section ${section.title} down`}
                onClick={() => moveSection(course.sections, sIndex, 1)}
              >
                Down
              </button>
              <button
                onClick={() =>
                  run(
                    () => apiSend("DELETE", `/sections/${section.id}`),
                    "Section deleted.",
                  )
                }
              >
                Delete
              </button>
            </div>
            <ul style={{ paddingLeft: 18 }}>
              {section.lessons.map((lesson, lIndex) => (
                <li key={lesson.id} style={{ marginTop: 6 }}>
                  {lesson.title}{" "}
                  <span style={{ color: "#5d6676", fontSize: 13 }}>
                    ({lesson.content_type})
                  </span>{" "}
                  <button
                    aria-label={`Move lesson ${lesson.title} up`}
                    onClick={() => moveLesson(section, lIndex, -1)}
                  >
                    Up
                  </button>{" "}
                  <button
                    aria-label={`Move lesson ${lesson.title} down`}
                    onClick={() => moveLesson(section, lIndex, 1)}
                  >
                    Down
                  </button>{" "}
                  <button
                    onClick={() =>
                      run(
                        () => apiSend("DELETE", `/lessons/${lesson.id}`),
                        "Lesson deleted.",
                      )
                    }
                  >
                    Delete
                  </button>
                </li>
              ))}
            </ul>
            <form
              onSubmit={(e) => addLesson(section, e)}
              style={{ display: "grid", gap: 6, marginTop: 8 }}
            >
              <input
                aria-label={`New lesson title for ${section.title}`}
                placeholder="Lesson title"
                required
                value={newLesson[section.id]?.title ?? ""}
                onChange={(e) =>
                  setNewLesson({
                    ...newLesson,
                    [section.id]: {
                      title: e.target.value,
                      type: newLesson[section.id]?.type ?? "text",
                      body: newLesson[section.id]?.body ?? "",
                    },
                  })
                }
                style={field}
              />
              <select
                aria-label={`Lesson type for ${section.title}`}
                value={newLesson[section.id]?.type ?? "text"}
                onChange={(e) =>
                  setNewLesson({
                    ...newLesson,
                    [section.id]: {
                      title: newLesson[section.id]?.title ?? "",
                      type: e.target.value,
                      body: newLesson[section.id]?.body ?? "",
                    },
                  })
                }
                style={field}
              >
                <option value="text">Text</option>
                <option value="video_link">
                  Video link (YouTube, Vimeo, Zoom)
                </option>
                <option value="file">File reference</option>
              </select>
              <textarea
                aria-label={`Lesson content for ${section.title}`}
                placeholder="Lesson text, video link, or file reference"
                value={newLesson[section.id]?.body ?? ""}
                onChange={(e) =>
                  setNewLesson({
                    ...newLesson,
                    [section.id]: {
                      title: newLesson[section.id]?.title ?? "",
                      type: newLesson[section.id]?.type ?? "text",
                      body: e.target.value,
                    },
                  })
                }
                style={field}
              />
              <button type="submit" style={button}>
                Add lesson
              </button>
            </form>
          </div>
        ))}
        <form onSubmit={addSection} style={{ display: "grid", gap: 6 }}>
          <label htmlFor="section">New section title</label>
          <input
            id="section"
            required
            value={newSection}
            onChange={(e) => setNewSection(e.target.value)}
            style={field}
          />
          <button type="submit" style={button}>
            Add section
          </button>
        </form>
      </section>

      <section style={{ marginTop: 20 }}>
        <button
          style={button}
          onClick={() =>
            run(() => apiPost(`/courses/${id}/publish`), "Course published.")
          }
        >
          Publish course
        </button>{" "}
        <button
          onClick={() =>
            run(
              () => apiPost(`/courses/${id}/unpublish`),
              "Course moved to draft.",
            )
          }
        >
          Unpublish
        </button>
      </section>
    </main>
  );
}
