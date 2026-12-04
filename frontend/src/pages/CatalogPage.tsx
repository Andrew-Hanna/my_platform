import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet } from "../lib/api";
import { field, page } from "./styles";

type CatalogItem = {
  id: number;
  title: string;
  slug: string;
  short_description: string;
  instructor_name: string;
  category: string | null;
  cover_url: string | null;
  level: string | null;
};

export default function CatalogPage() {
  const [items, setItems] = useState<CatalogItem[]>([]);
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const query = q ? `?q=${encodeURIComponent(q)}` : "";
    apiGet<CatalogItem[]>(`/catalog${query}`)
      .then(setItems)
      .finally(() => setLoading(false));
  }, [q]);

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1 style={{ fontSize: 22 }}>Courses</h1>
      <input
        aria-label="Search courses"
        placeholder="Search courses"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        style={field}
      />
      {loading && <p>Loading…</p>}
      {!loading && items.length === 0 && <p>No courses found.</p>}
      <ul style={{ listStyle: "none", padding: 0, display: "grid", gap: 12 }}>
        {items.map((item) => (
          <li
            key={item.id}
            style={{
              border: "1px solid #e2e0d8",
              borderRadius: 12,
              padding: 14,
            }}
          >
            <Link to={`/courses/${item.slug}`} style={{ fontWeight: 600 }}>
              {item.title}
            </Link>
            <p style={{ margin: "4px 0", color: "#5d6676", fontSize: 14 }}>
              {item.short_description}
            </p>
            <p style={{ margin: 0, color: "#5d6676", fontSize: 13 }}>
              {item.instructor_name}
              {item.category ? ` · ${item.category}` : ""}
            </p>
          </li>
        ))}
      </ul>
    </main>
  );
}
