// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminAuditPage from "./AdminAuditPage";

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const entry = (id: number, action: string, meta: Record<string, unknown>) => ({
  id,
  actor_name: "Site Admin",
  action,
  target_type: "user",
  target_id: "4",
  meta,
  created_at: "2026-11-02T09:15:00+00:00",
});

let container: HTMLDivElement;
let root: Root;
let requested: string[];

function mockAudit(pages: Record<number, unknown>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/admin/audit-log") {
        const page = Number(url.searchParams.get("page") ?? "1");
        requested.push(url.search);
        return json(
          pages[page] ?? { items: [], total: 0, page, page_size: 50 },
        );
      }
      return json({ detail: "No route" }, 404);
    }),
  );
}

async function renderPage() {
  await act(async () => {
    root.render(
      <MemoryRouter>
        <AdminAuditPage />
      </MemoryRouter>,
    );
  });
}

async function waitFor(check: () => boolean, label: string) {
  for (let i = 0; i < 50; i++) {
    if (check()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(`Timed out waiting for ${label}`);
}

function text(): string {
  return container.textContent ?? "";
}

beforeEach(() => {
  (
    globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }
  ).IS_REACT_ACT_ENVIRONMENT = true;
  requested = [];
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

describe("AdminAuditPage", () => {
  it("lists each admin action with who did it, what changed, and when", async () => {
    mockAudit({
      1: {
        items: [
          entry(2, "user.role_changed", { from: "student", to: "instructor" }),
          entry(1, "settings.updated", {}),
        ],
        total: 2,
        page: 1,
        page_size: 50,
      },
    });
    await renderPage();
    await waitFor(() => text().includes("Role changed"), "audit rows");

    expect(text()).toContain("Site Admin");
    expect(text()).toContain("student → instructor");
    expect(text()).toContain("Settings updated");
  });

  it("shows an empty message when nothing has been logged", async () => {
    mockAudit({});
    await renderPage();
    await waitFor(() => text().includes("No admin actions"), "empty message");
  });

  it("moves between pages with Next and Previous", async () => {
    mockAudit({
      1: {
        items: [entry(3, "settings.updated", {})],
        total: 2,
        page: 1,
        page_size: 1,
      },
      2: {
        items: [
          entry(2, "user.role_changed", { from: "student", to: "admin" }),
        ],
        total: 2,
        page: 2,
        page_size: 1,
      },
    });
    await renderPage();
    await waitFor(() => text().includes("Settings updated"), "page 1");

    const next = Array.from(container.querySelectorAll("button")).find(
      (b) => b.textContent === "Next",
    );
    await act(async () => next?.click());
    await waitFor(() => text().includes("Role changed"), "page 2");

    expect(requested.some((search) => search.includes("page=2"))).toBe(true);
  });
});
