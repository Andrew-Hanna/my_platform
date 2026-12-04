import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { apiGet, apiPost } from "../lib/api";
import { renderPdf } from "../lib/pdfViewer";
import { Notice } from "./shared";
import { page } from "./styles";

type Unit = { id: number; title: string; position: number };
type Booklet = { id: number; title: string; units: Unit[] };
type ReadLink = { url: string; expires_in: number };

const VIEW_FAILED = "This unit could not be opened. Please try again.";

// Reads a FastAPI-style {"detail": "..."} body, falling back to a plain message.
async function detailOf(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
  } catch {
    // Not JSON; use the fallback.
  }
  return VIEW_FAILED;
}

export default function BookletReadPage() {
  const { id = "" } = useParams();
  const [booklet, setBooklet] = useState<Booklet | null | undefined>(undefined);
  const [openUnit, setOpenUnit] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const viewerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    apiGet<Booklet[]>("/booklets")
      .then((items) => {
        const found = items.find((item) => String(item.id) === id);
        setBooklet(found ?? null);
      })
      .catch(() => setBooklet(null));
  }, [id]);

  async function open(unit: Unit) {
    if (!booklet) return;
    setError(null);
    setOpenUnit(unit.id);
    try {
      const link = await apiPost<ReadLink>(
        `/booklets/${booklet.id}/units/${unit.id}/read-link`,
      );
      const response = await fetch(`/api${link.url}`, {
        credentials: "same-origin",
      });
      if (!response.ok) {
        setError(await detailOf(response));
        return;
      }
      const data = await response.arrayBuffer();
      if (viewerRef.current) {
        await renderPdf(viewerRef.current, data);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : VIEW_FAILED);
    }
  }

  if (booklet === undefined) {
    return (
      <main style={page}>
        <p>Loading…</p>
      </main>
    );
  }
  if (booklet === null) {
    return (
      <main style={page}>
        <p>This booklet is not available.</p>
      </main>
    );
  }

  return (
    <main style={page}>
      <h1>{booklet.title}</h1>
      {error && <Notice tone="error">{error}</Notice>}
      <ol>
        {[...booklet.units]
          .sort((a, b) => a.position - b.position)
          .map((unit) => (
            <li key={unit.id} style={{ marginBottom: 8 }}>
              {unit.title}{" "}
              <button type="button" onClick={() => open(unit)}>
                Open
              </button>
            </li>
          ))}
      </ol>
      <div
        ref={viewerRef}
        onContextMenu={(event) => event.preventDefault()}
        data-open-unit={openUnit ?? ""}
        style={{ userSelect: "none" }}
      />
    </main>
  );
}
