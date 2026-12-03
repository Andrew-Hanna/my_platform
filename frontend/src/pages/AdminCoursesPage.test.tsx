// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminCoursesPage from "./AdminCoursesPage";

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

const courses = [
  {
    id: 5,
    title: "Intro to Python",
    slug: "intro-to-python",
    status: "published",
    category_id: null,
    access_days: 14,
    instructor_name: "Ada Lovelace",
  },
  {
    id: 6,
    title: "Advanced Go",
    slug: "advanced-go",
    status: "draft",
    category_id: null,
    access_days: null,
    instructor_name: "Grace Hopper",
  },
];

function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/admin/courses": () => json({ items: courses }),
    "PATCH /api/courses/5": (init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as {
        access_days: number | null;
      };
      return json({ ...courses[0], access_days: body.access_days });
    },
    "PATCH /api/courses/6": (init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as {
        access_days: number | null;
      };
      return json({ ...courses[1], access_days: body.access_days });
    },
    ...overrides,
  };
}

let container: HTMLDivElement;
let root: Root;

async function renderPage() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/admin/courses"]}>
        <Routes>
          <Route path="/admin/courses" element={<AdminCoursesPage />} />
        </Routes>
      </MemoryRouter>,
    );
  });
}

// Waits (up to about 1.5 seconds) for a condition, letting pending fetches and renders finish.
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

// The smallest element that shows a course title and has a button (its row).
function rowFor(title: string): HTMLElement {
  const rows = Array.from(container.querySelectorAll("li, tr, div")).filter(
    (el) => el.textContent?.includes(title) && el.querySelector("button"),
  );
  const row = rows[rows.length - 1];
  if (!row) throw new Error(`No row for ${title}`);
  return row as HTMLElement;
}

// The recording days input for one course, found by its accessible name.
function recordingInput(title: string): HTMLInputElement {
  const label = `Recording days for ${title}`;
  const found = Array.from(container.querySelectorAll("input")).find(
    (input) =>
      input.getAttribute("aria-label") === label ||
      Array.from(input.labels ?? []).some(
        (element) => element.textContent?.trim() === label,
      ),
  );
  if (!found) throw new Error(`No recording days input for ${title}`);
  return found;
}

function buttonIn(
  scope: ParentNode,
  label: RegExp,
): HTMLButtonElement | undefined {
  return Array.from(scope.querySelectorAll("button")).find((button) =>
    label.test(button.textContent ?? ""),
  );
}

function clickSaveFor(title: string) {
  const button = buttonIn(rowFor(title), /^save$/i);
  if (!button) throw new Error(`No Save button in the row for ${title}`);
  button.click();
}

// Sets an input's value the way a user would type, so React sees the change event.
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

describe("AdminCoursesPage", () => {
  it("shows each course with its recording days in a labelled input", async () => {
    mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Intro to Python"), "course rows");

    expect(text()).toContain("Advanced Go");
    expect(recordingInput("Intro to Python").value).toBe("14");
    expect(recordingInput("Advanced Go").value).toBe("");
  });

  it("changing the recording days and clicking Save PATCHes /api/courses/:id with the number", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Intro to Python"), "course rows");

    await act(async () => {
      typeInto(recordingInput("Intro to Python"), "21");
    });
    await act(async () => {
      clickSaveFor("Intro to Python");
    });
    await waitFor(
      () => callsTo(fetchMock, "PATCH", "/api/courses/5").length > 0,
      "PATCH call",
    );

    const [, init] = callsTo(fetchMock, "PATCH", "/api/courses/5")[0];
    const request = init as RequestInit;
    expect(header(request, "X-CSRF-Token")).toBe("t");
    expect(JSON.parse(String(request.body))).toEqual({ access_days: 21 });
  });

  it("an empty recording days input saves as null", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Intro to Python"), "course rows");

    await act(async () => {
      typeInto(recordingInput("Intro to Python"), "");
    });
    await act(async () => {
      clickSaveFor("Intro to Python");
    });
    await waitFor(
      () => callsTo(fetchMock, "PATCH", "/api/courses/5").length > 0,
      "PATCH call",
    );

    const [, init] = callsTo(fetchMock, "PATCH", "/api/courses/5")[0];
    expect(JSON.parse(String((init as RequestInit).body))).toEqual({
      access_days: null,
    });
  });

  it("shows the server message when a save is refused with 403", async () => {
    mockFetch(
      routes({
        "PATCH /api/courses/5": () =>
          json({ detail: "Only admins can change recording days" }, 403),
      }),
    );
    await renderPage();
    await waitFor(() => text().includes("Intro to Python"), "course rows");

    await act(async () => {
      typeInto(recordingInput("Intro to Python"), "21");
    });
    await act(async () => {
      clickSaveFor("Intro to Python");
    });
    await waitFor(
      () => text().includes("Only admins can change recording days"),
      "403 message",
    );

    expect(text()).toContain("Only admins can change recording days");
  });
});
