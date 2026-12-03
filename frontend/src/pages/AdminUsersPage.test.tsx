// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminUsersPage from "./AdminUsersPage";

type Handler = (init?: RequestInit, url?: URL) => Response;
type FetchMock = ReturnType<typeof mockFetch>;

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

// Stubs global fetch with a route table keyed by "METHOD /api/path" (the query string is ignored
// for matching, and the parsed URL is passed to the handler). Unknown routes return 404.
function mockFetch(routes: Record<string, Handler>) {
  const fetchMock = vi.fn(
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      const key = `${(init?.method ?? "GET").toUpperCase()} ${url.pathname}`;
      const handler =
        routes[key] ?? (() => json({ detail: `No route for ${key}` }, 404));
      return handler(init, url);
    },
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const users = [
  {
    id: 2,
    name: "Ada Lovelace",
    email: "ada@example.com",
    role: "student",
    status: "active",
    created_at: "2026-01-05T10:00:00Z",
  },
  {
    id: 3,
    name: "Grace Hopper",
    email: "grace@example.com",
    role: "instructor",
    status: "active",
    created_at: "2026-01-06T10:00:00Z",
  },
];

// The list answers like the server does: q matches name or email, case-insensitively.
function listResponse(url: URL) {
  const q = (url.searchParams.get("q") ?? "").toLowerCase();
  const items = users.filter(
    (user) =>
      q === "" ||
      user.name.toLowerCase().includes(q) ||
      user.email.toLowerCase().includes(q),
  );
  return json({ items, total: items.length, page: 1, page_size: 50 });
}

function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/admin/users": (_init?: RequestInit, url?: URL) =>
      listResponse(url ?? new URL("http://localhost/api/admin/users")),
    "PATCH /api/admin/users/2/role": (init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as { role: string };
      return json({ id: 2, role: body.role });
    },
    ...overrides,
  };
}

let container: HTMLDivElement;
let root: Root;

async function renderPage() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/admin/users"]}>
        <Routes>
          <Route path="/admin/users" element={<AdminUsersPage />} />
        </Routes>
      </MemoryRouter>,
    );
  });
}

// Waits (up to about 1.5 seconds) for a condition, letting pending fetches, renders and any search delay finish.
async function waitFor(check: () => boolean, label: string) {
  for (let i = 0; i < 150; i++) {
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

// The table row that shows a user's name.
function rowFor(name: string): HTMLTableRowElement {
  const row = Array.from(container.querySelectorAll("tr")).find((tr) =>
    tr.textContent?.includes(name),
  );
  if (!row) throw new Error(`No row for ${name}`);
  return row;
}

function roleSelectIn(row: HTMLElement): HTMLSelectElement {
  const select = row.querySelector("select");
  if (!select) throw new Error("No role select in row");
  return select;
}

// Sets a select's value the way a user would pick an option, so React sees the change event.
function pickOption(select: HTMLSelectElement, value: string) {
  Object.getOwnPropertyDescriptor(
    HTMLSelectElement.prototype,
    "value",
  )?.set?.call(select, value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
}

// The search box: a search input, or an input labelled or named as a search.
function searchBox(): HTMLInputElement {
  const found = Array.from(container.querySelectorAll("input")).find(
    (input) =>
      input.type === "search" ||
      /search/i.test(input.getAttribute("aria-label") ?? "") ||
      /search/i.test(input.placeholder ?? "") ||
      input.name === "q",
  );
  if (!found) throw new Error("No search box");
  return found;
}

function typeInto(input: HTMLInputElement, value: string) {
  Object.getOwnPropertyDescriptor(
    HTMLInputElement.prototype,
    "value",
  )?.set?.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}

function callsTo(fetchMock: FetchMock, method: string, pathname: string) {
  return fetchMock.mock.calls.filter(([input, init]) => {
    const url = new URL(String(input), "http://localhost");
    return (
      url.pathname === pathname &&
      (init?.method ?? "GET").toUpperCase() === method
    );
  });
}

function header(init: RequestInit, name: string): string | null {
  const headers = init.headers;
  if (headers instanceof Headers) return headers.get(name);
  return (headers as Record<string, string> | undefined)?.[name] ?? null;
}

beforeEach(() => {
  (
    globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }
  ).IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

describe("AdminUsersPage", () => {
  it("shows each user's name, email and role in a table row", async () => {
    mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Ada Lovelace"), "user rows");

    const row = rowFor("Ada Lovelace");
    expect(row.textContent).toContain("ada@example.com");
    expect(roleSelectIn(row).value).toBe("student");
    expect(rowFor("Grace Hopper").textContent).toContain("grace@example.com");
  });

  it("changing a role PATCHes /api/admin/users/:id/role with the new role", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Ada Lovelace"), "user rows");

    await act(async () => {
      pickOption(roleSelectIn(rowFor("Ada Lovelace")), "assistant");
    });
    await waitFor(
      () => callsTo(fetchMock, "PATCH", "/api/admin/users/2/role").length > 0,
      "PATCH call",
    );

    const [, init] = callsTo(fetchMock, "PATCH", "/api/admin/users/2/role")[0];
    const request = init as RequestInit;
    expect(header(request, "X-CSRF-Token")).toBe("t");
    expect(JSON.parse(String(request.body))).toEqual({ role: "assistant" });
  });

  it("shows the server message when a role change is refused with 409", async () => {
    mockFetch(
      routes({
        "PATCH /api/admin/users/2/role": () =>
          json({ detail: "You cannot change your own role" }, 409),
      }),
    );
    await renderPage();
    await waitFor(() => text().includes("Ada Lovelace"), "user rows");

    await act(async () => {
      pickOption(roleSelectIn(rowFor("Ada Lovelace")), "admin");
    });
    await waitFor(
      () => text().includes("You cannot change your own role"),
      "409 message",
    );

    expect(text()).toContain("You cannot change your own role");
  });

  it("typing in the search box asks the server for the matching users", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Ada Lovelace"), "user rows");

    await act(async () => {
      typeInto(searchBox(), "ada");
    });
    await waitFor(
      () =>
        callsTo(fetchMock, "GET", "/api/admin/users").some(
          ([input]) =>
            new URL(String(input), "http://localhost").searchParams.get("q") ===
            "ada",
        ),
      "search request with q=ada",
    );

    expect(text()).toContain("Ada Lovelace");
    expect(text()).not.toContain("Grace Hopper");
  });
});
