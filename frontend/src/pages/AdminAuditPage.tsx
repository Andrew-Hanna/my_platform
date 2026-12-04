import { useEffect, useState } from "react";
import { apiGet, ApiError } from "../lib/api";
import { Notice } from "./shared";
import { button, page } from "./styles";

type AuditItem = {
  id: number;
  actor_name: string;
  action: string;
  target_type: string;
  target_id: string;
  meta: Record<string, unknown>;
  created_at: string;
};

type AuditPage = {
  items: AuditItem[];
  total: number;
  page: number;
  page_size: number;
};

const LABELS: Record<string, string> = {
  "user.role_changed": "Role changed",
  "settings.updated": "Settings updated",
};

// A short description of what changed, read from the logged values.
function describe(item: AuditItem): string {
  if (item.action === "user.role_changed") {
    return `${String(item.meta.from)} → ${String(item.meta.to)}`;
  }
  if (item.action === "settings.updated") {
    return Object.entries(item.meta)
      .map(([key, value]) => `${key.replace(/_/g, " ")}: ${String(value)}`)
      .join(", ");
  }
  return "";
}

export default function AdminAuditPage() {
  const [data, setData] = useState<AuditPage | null>(null);
  const [current, setCurrent] = useState(1);
  const [error, setError] = useState("");

  useEffect(() => {
    apiGet<AuditPage>(`/admin/audit-log?page=${current}&page_size=50`)
      .then((page) => {
        setData(page);
        setError("");
      })
      .catch((err: unknown) =>
        setError(
          err instanceof ApiError ? err.message : "Could not load the log.",
        ),
      );
  }, [current]);

  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <main style={{ ...page, maxWidth: 900 }}>
      <h1>Audit log</h1>
      <p style={{ color: "var(--muted)" }}>
        Admin changes to roles and platform settings, newest first.
      </p>
      {error && <Notice tone="error">{error}</Notice>}
      {data && data.items.length === 0 && (
        <p>No admin actions have been logged yet.</p>
      )}
      {data && data.items.length > 0 && (
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ textAlign: "left" }}>
                <th>When</th>
                <th>Who</th>
                <th>Action</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((item) => (
                <tr
                  key={item.id}
                  style={{ borderTop: "1px solid var(--border)" }}
                >
                  <td>{new Date(item.created_at).toLocaleString()}</td>
                  <td>{item.actor_name}</td>
                  <td>{LABELS[item.action] ?? item.action}</td>
                  <td>{describe(item)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && pages > 1 && (
        <nav
          style={{
            display: "flex",
            gap: 8,
            alignItems: "center",
            marginTop: 12,
          }}
        >
          <button
            style={button}
            disabled={current <= 1}
            onClick={() => setCurrent((c) => c - 1)}
          >
            Previous
          </button>
          <span>
            Page {current} of {pages}
          </span>
          <button
            style={button}
            disabled={current >= pages}
            onClick={() => setCurrent((c) => c + 1)}
          >
            Next
          </button>
        </nav>
      )}
    </main>
  );
}
