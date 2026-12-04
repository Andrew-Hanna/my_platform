import { useEffect, useState } from "react";
import { apiGet, apiSend, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { button, field, page } from "./styles";

type Settings = { recording_access_days: number; invite_days: number };

export default function AdminSettingsPage() {
  const [recording, setRecording] = useState("");
  const [invite, setInvite] = useState("");
  const [message, setMessage] = useState<{
    tone: "error" | "ok";
    text: string;
  } | null>(null);

  useEffect(() => {
    apiGet<Settings>("/admin/settings")
      .then((data) => {
        setRecording(String(data.recording_access_days));
        setInvite(String(data.invite_days));
      })
      .catch((err: unknown) =>
        setMessage({
          tone: "error",
          text:
            err instanceof ApiError ? err.message : "Could not load settings.",
        }),
      );
  }, []);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setMessage(null);
    try {
      const saved = await apiSend<Settings>("PUT", "/admin/settings", {
        recording_access_days: Number(recording),
        invite_days: Number(invite),
      });
      setRecording(String(saved.recording_access_days));
      setInvite(String(saved.invite_days));
      setMessage({
        tone: "ok",
        text: "Settings saved. They apply right away.",
      });
    } catch (err: unknown) {
      setMessage({
        tone: "error",
        text:
          err instanceof ApiError ? err.message : "Could not save settings.",
      });
    }
  }

  return (
    <main style={{ ...page, maxWidth: 520 }}>
      <h1 style={{ fontSize: 22 }}>Platform settings</h1>
      {message && <Notice tone={message.tone}>{message.text}</Notice>}
      <form onSubmit={save}>
        <label>
          Recording access days
          <input
            type="number"
            value={recording}
            onChange={(event) => setRecording(event.target.value)}
            style={field}
          />
        </label>
        <label>
          Invite days
          <input
            type="number"
            value={invite}
            onChange={(event) => setInvite(event.target.value)}
            style={field}
          />
        </label>
        <button type="submit" style={button}>
          Save settings
        </button>
      </form>
    </main>
  );
}
