import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet } from "../lib/api";
import { page } from "./styles";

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

const ALL = "All";

export default function CatalogPage() {
  const [items, setItems] = useState<CatalogItem[]>([]);
  const [q, setQ] = useState("");
  const [category, setCategory] = useState(ALL);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const query = q ? `?q=${encodeURIComponent(q)}` : "";
    apiGet<CatalogItem[]>(`/catalog${query}`)
      .then(setItems)
      .finally(() => setLoading(false));
  }, [q]);

  const categories = useMemo(() => {
    const names = new Set<string>();
    items.forEach((item) => item.category && names.add(item.category));
    return [ALL, ...Array.from(names).sort()];
  }, [items]);

  const visible =
    category === ALL ? items : items.filter((i) => i.category === category);

  return (
    <main style={page}>
      <h1>Courses</h1>
      <label className="search-pill">
        <span aria-hidden="true">🔍</span>
        <input
          aria-label="Search courses"
          placeholder="Search courses"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      </label>

      {categories.length > 1 && (
        <div
          className="chip-row"
          role="group"
          aria-label="Filter by category"
          style={{ margin: "16px 0 24px" }}
        >
          {categories.map((name) => (
            <button
              key={name}
              type="button"
              className="chip"
              aria-pressed={category === name}
              onClick={() => setCategory(name)}
            >
              {name}
            </button>
          ))}
        </div>
      )}

      {loading && <p>Loading…</p>}
      {!loading && visible.length === 0 && <p>No courses found.</p>}
      <ul className="course-grid">
        {visible.map((item) => (
          <li key={item.id} className="course-card">
            <div className="course-thumb" aria-hidden="true">
              {item.cover_url ? (
                <img src={item.cover_url} alt="" />
              ) : (
                item.title.charAt(0).toUpperCase()
              )}
            </div>
            <div className="course-body">
              {item.category && (
                <span className="course-meta">{item.category}</span>
              )}
              <h3>
                <Link to={`/courses/${item.slug}`}>{item.title}</Link>
              </h3>
              <p className="course-meta">{item.short_description}</p>
              <p className="course-meta" style={{ marginTop: "auto" }}>
                {item.instructor_name}
                {item.level ? ` · ${item.level}` : ""}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </main>
  );
}
