import { useEffect, useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { apiGet, apiPost, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { button, field, page } from "./styles";

type Session = {
  id: number;
  title: string;
  starts_at: string;
  join_url?: string | null;
  recording_url?: string | null;
};
type Attendee = {
  user_id: number;
  name: string;
  checked_in_at: string;
  method: string;
};

export default function InstructorSessionsPage() {
  const { id = "" } = useParams();
  const [sessions, setSessions] = useState<Session[]>([]);
  const [title, setTitle] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [joinAll, setJoinAll] = useState("");
  const [message, setMessage] = useState<{
    tone: "error" | "ok";
    text: string;
  } | null>(null);
  const [activeCode, setActiveCode] = useState<{
    sessionId: number;
    code: string;
    seconds: number;
  } | null>(null);
  const [attendance, setAttendance] = useState<Record<number, Attendee[]>>({});

  function reload() {
    apiGet<Session[]>(`/courses/${id}/sessions`)
      .then(setSessions)
      .catch(() => setSessions([]));
  }

  useEffect(reload, [id]);

  function fail(caught: unknown) {
    setMessage({
      tone: "error",
      text:
        caught instanceof ApiError ? caught.message : "Something went wrong.",
    });
  }

  async function createSession(event: FormEvent) {
    event.preventDefault();
    setMessage(null);
    try {
      await apiPost(`/courses/${id}/sessions`, {
        title,
        starts_at: new Date(start).toISOString(),
        ends_at: new Date(end).toISOString(),
      });
      setTitle("");
      reload();
    } catch (caught) {
      fail(caught);
    }
  }

  async function setJoinForAll(event: FormEvent) {
    event.preventDefault();
    setMessage(null);
    try {
      const result = await apiPost<{ updated: number }>(
        `/courses/${id}/sessions/join-link`,
        { join_url: joinAll },
      );
      setMessage({
        tone: "ok",
        text: `Join link set on ${result.updated} session(s).`,
      });
      reload();
    } catch (caught) {
      fail(caught);
    }
  }

  async function showCode(sessionId: number) {
    setMessage(null);
    try {
      const result = await apiGet<{ code: string; seconds_left: number }>(
        `/sessions/${sessionId}/checkin-code`,
      );
      setActiveCode({
        sessionId,
        code: result.code,
        seconds: result.seconds_left,
      });
    } catch (caught) {
      fail(caught);
    }
  }

  async function loadAttendance(sessionId: number) {
    try {
      const rows = await apiGet<Attendee[]>(
        `/sessions/${sessionId}/attendance`,
      );
      setAttendance({ ...attendance, [sessionId]: rows });
    } catch (caught) {
      fail(caught);
    }
  }

  return (
    <main style={{ ...page, maxWidth: 760 }}>
      <h1 style={{ fontSize: 22 }}>Live sessions</h1>
      {message && <Notice tone={message.tone}>{message.text}</Notice>}

      <form
        onSubmit={setJoinForAll}
        style={{
          border: "1px solid #e2e0d8",
          borderRadius: 12,
          padding: 12,
          marginBottom: 16,
        }}
      >
        <label htmlFor="joinall">One Zoom join link for all sessions</label>
        <input
          id="joinall"
          placeholder="https://zoom.us/j/..."
          value={joinAll}
          onChange={(e) => setJoinAll(e.target.value)}
          style={field}
        />
        <button type="submit" style={button}>
          Apply to all sessions
        </button>
      </form>

      <form
        onSubmit={createSession}
        style={{ display: "grid", gap: 6, marginBottom: 16 }}
      >
        <label htmlFor="stitle">Session title</label>
        <input
          id="stitle"
          required
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          style={field}
        />
        <label htmlFor="sstart">Starts</label>
        <input
          id="sstart"
          type="datetime-local"
          required
          value={start}
          onChange={(e) => setStart(e.target.value)}
          style={field}
        />
        <label htmlFor="send">Ends</label>
        <input
          id="send"
          type="datetime-local"
          required
          value={end}
          onChange={(e) => setEnd(e.target.value)}
          style={field}
        />
        <button type="submit" style={button}>
          Add session
        </button>
      </form>

      {sessions.map((session) => (
        <section
          key={session.id}
          style={{
            border: "1px solid #e2e0d8",
            borderRadius: 12,
            padding: 12,
            marginBottom: 12,
          }}
        >
          <strong>{session.title}</strong>
          <p style={{ margin: "4px 0", fontSize: 13, color: "#5d6676" }}>
            {new Date(session.starts_at).toLocaleString()}
          </p>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button onClick={() => showCode(session.id)}>
              Show check-in code
            </button>
            <button onClick={() => loadAttendance(session.id)}>
              Attendance
            </button>
          </div>
          {activeCode?.sessionId === session.id && (
            <p
              style={{ fontSize: 28, letterSpacing: 6, marginTop: 8 }}
              aria-label="Check-in code"
            >
              {activeCode.code}{" "}
              <span style={{ fontSize: 13, color: "#5d6676" }}>
                changes every 30 seconds
              </span>
            </p>
          )}
          {attendance[session.id] && (
            <ul>
              {attendance[session.id].length === 0 && (
                <li>No one has checked in yet.</li>
              )}
              {attendance[session.id].map((row) => (
                <li key={row.user_id}>
                  {row.name} ·{" "}
                  {new Date(row.checked_in_at).toLocaleTimeString()} ·{" "}
                  {row.method}
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </main>
  );
}
