import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet } from "../lib/api";
import { Notice } from "./shared";
import { page } from "./styles";

type Unit = { id: number; title: string; position: number };
type CatalogBooklet = {
  id: number;
  title: string;
  description: string;
  units: Unit[];
};
type GrantedBooklet = { id: number; title: string; description: string };

export default function BookletCatalogPage() {
  const [catalog, setCatalog] = useState<CatalogBooklet[] | null>(null);
  const [granted, setGranted] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<CatalogBooklet[]>("/booklets")
      .then(setCatalog)
      .catch((err: unknown) =>
        setError(
          err instanceof Error
            ? err.message
            : "Something went wrong. Please try again.",
        ),
      );
    apiGet<GrantedBooklet[]>("/me/booklets")
      .then((items) => setGranted(new Set(items.map((item) => item.id))))
      .catch(() => setGranted(new Set()));
  }, []);

  return (
    <main style={page}>
      <h1>Booklets</h1>
      {error && <Notice tone="error">{error}</Notice>}
      {!error && catalog === null && <p>Loading…</p>}
      {catalog?.map((booklet) => (
        <section key={booklet.id} style={{ marginBottom: 24 }}>
          <h2 style={{ fontSize: 20, marginBottom: 4 }}>{booklet.title}</h2>
          {booklet.description && <p>{booklet.description}</p>}
          <ol>
            {[...booklet.units]
              .sort((a, b) => a.position - b.position)
              .map((unit) => (
                <li key={unit.id}>{unit.title}</li>
              ))}
          </ol>
          {granted.has(booklet.id) ? (
            <Link to={`/booklets/${booklet.id}`}>Read</Link>
          ) : (
            <p>Ask your teacher for access</p>
          )}
        </section>
      ))}
    </main>
  );
}
