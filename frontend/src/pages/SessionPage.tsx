import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { apiGet, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { page } from "./styles";

type Session = {
  id: number;
  title: string;
  starts_at: string;
  ends_at: string;
  has_access: boolean;
  notes?: string;
};

// Opens the Zoom link in a new tab. The link is fetched from the server only when the button is pressed.
async function openLink(path: string, setMessage: (text: string) => void) {
  try {
    const { url } = await apiGet<{ url: string }>(path);
    window.open(url, "_blank", "noopener");
  } catch (caught) {
    setMessage(
      caught instanceof ApiError
        ? caught.message
        : "Something went wrong. Please try again.",
    );
  }
}

export default function SessionPage() {
  const { id = "" } = useParams();
  const [session, setSession] = useState<Session | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [checkedIn, setCheckedIn] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Session>(`/sessions/${id}`)
      .then(setSession)
      .catch((caught: unknown) =>
        setMessage(
          caught instanceof ApiError ? caught.message : "Something went wrong.",
        ),
      );
  }, [id]);

  async function checkIn() {
    setCheckedIn(null);
    try {
      const { apiPost } = await import("../lib/api");
      const result = await apiPost<{ checked_in: boolean; detail?: string }>(
        `/sessions/${id}/checkin`,
        { code },
      );
      setCheckedIn(
        result.checked_in
          ? "You are checked in."
          : (result.detail ?? "Already checked in"),
      );
    } catch (caught) {
      setMessage(
        caught instanceof ApiError ? caught.message : "Something went wrong.",
      );
    }
  }

  if (!session)
    return (
      <main style={page}>
        {message ? <Notice tone="error">{message}</Notice> : <p>Loading…</p>}
      </main>
    );

  return (
    <main style={{ ...page, maxWidth: 720 }}>
      <h1>{session.title}</h1>
      <p style={{ color: "var(--muted)" }}>
        {new Date(session.starts_at).toLocaleString()}
      </p>
      {message && <Notice tone="error">{message}</Notice>}
      {!session.has_access && (
        <Notice tone="error">You do not have access to this session.</Notice>
      )}
      {session.has_access && (
        <>
          <div style={{ display: "grid", gap: 8, margin: "12px 0" }}>
            <button
              onClick={() => openLink(`/sessions/${id}/join`, setMessage)}
              style={primary}
            >
              Join Zoom
            </button>
            <button
              onClick={() => openLink(`/sessions/${id}/recording`, setMessage)}
              style={secondary}
            >
              Watch recording
            </button>
          </div>
          <h2 style={{ fontSize: 18 }}>Check in</h2>
          <p style={{ fontSize: 14, color: "var(--muted)" }}>
            Enter the code shown on screen by your teacher.
          </p>
          <input
            aria-label="Check-in code"
            inputMode="numeric"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            style={input}
          />
          <button onClick={checkIn} style={primary}>
            Check in
          </button>
          {checkedIn && <Notice tone="ok">{checkedIn}</Notice>}
          {session.notes && (
            <>
              <h2 style={{ fontSize: 18, marginTop: 20 }}>Notes</h2>
              <p style={{ whiteSpace: "pre-wrap" }}>{session.notes}</p>
            </>
          )}
        </>
      )}
    </main>
  );
}

const primary = {
  padding: "12px 14px",
  fontSize: 16,
  borderRadius: 8,
  border: "none",
  background: "var(--primary)",
  color: "var(--on-primary)",
} as const;
const secondary = {
  padding: "12px 14px",
  fontSize: 16,
  borderRadius: 8,
  border: "1px solid var(--primary)",
  background: "var(--on-primary)",
  color: "var(--primary)",
} as const;
const input = {
  padding: "10px 12px",
  fontSize: 20,
  letterSpacing: 4,
  borderRadius: 8,
  border: "1px solid var(--border-strong)",
  width: 180,
  marginRight: 8,
} as const;
