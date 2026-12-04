import { useEffect, useState, type FormEvent } from "react";
import { apiGet, apiPost, getCsrfToken } from "../lib/api";
import { Notice } from "./shared";
import { button, field, page } from "./styles";

type BookletSummary = { id: number; title: string; status: string };
type Unit = { id: number; title: string; position: number; has_file: boolean };
type BookletDetail = BookletSummary & {
  description: string;
  units: Unit[];
};

const UPLOAD_FAILED = "The file could not be uploaded. Please try again.";

// Reads a FastAPI-style {"detail": "..."} body, falling back to a plain message.
async function detailOf(response: Response, fallback: string): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
  } catch {
    // Not JSON; use the fallback.
  }
  return fallback;
}

function statusLabel(status: string): string {
  return status === "published" ? "Published" : "Draft";
}

const row = { display: "flex", gap: 8, alignItems: "center" } as const;

export default function InstructorBookletsPage() {
  const [mine, setMine] = useState<BookletSummary[]>([]);
  const [selected, setSelected] = useState<BookletDetail | null>(null);
  const [newTitle, setNewTitle] = useState("");
  const [newDescription, setNewDescription] = useState("");
  const [unitTitle, setUnitTitle] = useState("");
  const [unitPosition, setUnitPosition] = useState("");
  const [studentId, setStudentId] = useState("");
  const [assistantId, setAssistantId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    apiGet<BookletSummary[]>("/booklets/mine")
      .then(setMine)
      .catch(() => setError("Your booklets could not be loaded."));
  }, []);

  async function reloadSelected(id: number) {
    const detail = await apiGet<BookletDetail>(`/booklets/${id}`);
    setSelected(detail);
    setMine((items) =>
      items.map((item) =>
        item.id === id ? { ...item, status: detail.status } : item,
      ),
    );
  }

  async function run(action: () => Promise<void>, success?: string) {
    setError(null);
    setNotice(null);
    try {
      await action();
      if (success) setNotice(success);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    }
  }

  async function createBooklet(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      const created = await apiPost<BookletDetail>("/booklets", {
        title: newTitle,
        description: newDescription,
      });
      setMine((items) => [...items, created]);
      setNewTitle("");
      setNewDescription("");
      setSelected(created);
    }, "Booklet created");
  }

  async function chooseBooklet(id: number) {
    await run(() => reloadSelected(id));
  }

  async function uploadFile(unit: Unit, file: File) {
    if (!selected) return;
    const bookletId = selected.id;
    await run(async () => {
      const token = await getCsrfToken();
      const body = new FormData();
      body.append("file", file);
      const response = await fetch(
        `/api/booklets/${bookletId}/units/${unit.id}/file`,
        {
          method: "POST",
          credentials: "same-origin",
          headers: { "X-CSRF-Token": token },
          body,
        },
      );
      if (!response.ok) {
        throw new Error(await detailOf(response, UPLOAD_FAILED));
      }
      await reloadSelected(bookletId);
    }, "File uploaded");
  }

  async function addUnit(event: FormEvent) {
    event.preventDefault();
    if (!selected) return;
    const bookletId = selected.id;
    await run(async () => {
      await apiPost(`/booklets/${bookletId}/units`, {
        title: unitTitle,
        position: Number(unitPosition),
      });
      setUnitTitle("");
      setUnitPosition("");
      await reloadSelected(bookletId);
    }, "Unit added");
  }

  async function publish() {
    if (!selected) return;
    const bookletId = selected.id;
    await run(async () => {
      await apiPost(`/booklets/${bookletId}/publish`);
      await reloadSelected(bookletId);
    }, "Booklet published");
  }

  async function grantAccess(event: FormEvent) {
    event.preventDefault();
    if (!selected) return;
    const bookletId = selected.id;
    await run(async () => {
      await apiPost(`/booklets/${bookletId}/access`, {
        user_id: Number(studentId),
        reason: "manual",
      });
      setStudentId("");
    }, "Access granted");
  }

  async function addAssistant(event: FormEvent) {
    event.preventDefault();
    if (!selected) return;
    const bookletId = selected.id;
    await run(async () => {
      await apiPost(`/booklets/${bookletId}/staff`, {
        user_id: Number(assistantId),
      });
      setAssistantId("");
    }, "Assistant added");
  }

  const units = selected
    ? [...selected.units].sort((a, b) => a.position - b.position)
    : [];

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1>Booklets</h1>
      {error && <Notice tone="error">{error}</Notice>}
      {notice && <Notice tone="ok">{notice}</Notice>}

      <section>
        <h2>Your booklets</h2>
        <ul style={{ listStyle: "none", padding: 0 }}>
          {mine.map((item) => (
            <li key={item.id} style={{ marginBottom: 6 }}>
              <button
                type="button"
                onClick={() => chooseBooklet(item.id)}
                style={{ ...button, width: "auto", display: "inline-block" }}
              >
                <span>{item.title}</span>{" "}
                <span>{statusLabel(item.status)}</span>
              </button>
            </li>
          ))}
        </ul>

        <form onSubmit={createBooklet}>
          <h3>New booklet</h3>
          <label style={{ display: "block" }}>
            Title
            <input
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              style={field}
            />
          </label>
          <label style={{ display: "block" }}>
            Description
            <textarea
              value={newDescription}
              onChange={(e) => setNewDescription(e.target.value)}
              style={field}
            />
          </label>
          <button type="submit" style={button}>
            Create booklet
          </button>
        </form>
      </section>

      {selected && (
        <section style={{ marginTop: 32 }}>
          <h2>
            {selected.title} <small>({statusLabel(selected.status)})</small>
          </h2>

          <ol>
            {units.map((unit) => (
              <li key={unit.id} style={{ marginBottom: 12 }}>
                <div>
                  {unit.position}. {unit.title}
                  {unit.has_file ? " (PDF uploaded)" : ""}
                </div>
                <input
                  type="file"
                  accept="application/pdf"
                  aria-label={`PDF for ${unit.title}`}
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) void uploadFile(unit, file);
                  }}
                />
              </li>
            ))}
          </ol>

          <form onSubmit={addUnit} style={{ marginBottom: 20 }}>
            <h3>Add a unit</h3>
            <div style={row}>
              <label style={{ flex: 1 }}>
                Unit title
                <input
                  value={unitTitle}
                  onChange={(e) => setUnitTitle(e.target.value)}
                  style={field}
                />
              </label>
              <label style={{ width: 100 }}>
                Position
                <input
                  type="number"
                  min={1}
                  value={unitPosition}
                  onChange={(e) => setUnitPosition(e.target.value)}
                  style={field}
                />
              </label>
            </div>
            <button type="submit" style={button}>
              Add unit
            </button>
          </form>

          <button type="button" onClick={publish} style={button}>
            Publish
          </button>

          <form onSubmit={grantAccess} style={{ marginTop: 24 }}>
            <h3>Give a student access</h3>
            <label style={{ display: "block" }}>
              Student ID
              <input
                type="number"
                value={studentId}
                onChange={(e) => setStudentId(e.target.value)}
                style={field}
              />
            </label>
            <button type="submit" style={button}>
              Grant access
            </button>
          </form>

          <form onSubmit={addAssistant} style={{ marginTop: 24 }}>
            <h3>Add an assistant</h3>
            <label style={{ display: "block" }}>
              Assistant ID
              <input
                type="number"
                value={assistantId}
                onChange={(e) => setAssistantId(e.target.value)}
                style={field}
              />
            </label>
            <button type="submit" style={button}>
              Add assistant
            </button>
          </form>
        </section>
      )}
    </main>
  );
}
