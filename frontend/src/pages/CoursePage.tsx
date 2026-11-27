import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { apiGet, ApiError } from "../lib/api";
import { page } from "./shared";

type Lesson = {
  id: number;
  title: string;
  content_type: string;
  is_required: boolean;
};
type Section = { id: number; title: string; lessons: Lesson[] };
type CoursePage = {
  title: string;
  description: string;
  short_description: string;
  instructor_name: string | null;
  level: string | null;
  sections: Section[];
};

export default function CoursePage() {
  const { slug = "" } = useParams();
  const [course, setCourse] = useState<CoursePage | null>(null);
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    apiGet<CoursePage>(`/catalog/${slug}`)
      .then(setCourse)
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 404) setMissing(true);
      });
  }, [slug]);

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
