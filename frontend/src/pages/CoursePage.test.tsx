// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../lib/auth";
import CoursePage from "./CoursePage";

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

const catalogCourse = {
  id: 7,
  title: "Intro to Python",
  description: "Learn the basics of Python.",
  short_description: "Python basics.",
  instructor_name: "Ada Lovelace",
  level: "beginner",
  sections: [
    {
      id: 1,
      title: "Week 1",
      lessons: [
        { id: 11, title: "Variables", content_type: "text", is_required: true },
      ],
    },
  ],
};

// The signed-in user is a student, so the Enroll button is the learner's one.
function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/auth/me": () =>
      json({ id: 3, name: "Sam", email: "sam@example.com", role: "student" }),
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/catalog/intro-to-python": () => json(catalogCourse),
    "GET /api/courses/7/sessions": () => json([]),
    "POST /api/courses/7/enroll": () =>
      json({ course_id: 7, status: "active" }, 201),
    ...overrides,
  };
}

let container: HTMLDivElement;
let root: Root;

async function settle() {
  await act(async () => {
    for (let i = 0; i < 5; i++) {
      await new Promise((resolve) => setTimeout(resolve, 0));
    }
  });
}

async function renderPage() {
  await act(async () => {
    root.render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/courses/intro-to-python"]}>
          <Routes>
            <Route path="/courses/:slug" element={<CoursePage />} />
            <Route path="/learn/:courseId" element={<p>Player page</p>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    );
  });
  await settle();
}

// Waits (up to about 0.5 seconds) for a condition, letting pending fetches and renders finish.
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

function buttonByText(label: string): HTMLButtonElement | undefined {
  return Array.from(container.querySelectorAll("button")).find(
    (button) => button.textContent?.trim() === label,
  );
}

function callFor(
  fetchMock: FetchMock,
  method: string,
  pathname: string,
): RequestInit {
  const call = fetchMock.mock.calls.find(([input, init]) => {
    const url = new URL(String(input), "http://localhost");
    return (
      url.pathname === pathname &&
      (init?.method ?? "GET").toUpperCase() === method
    );
  });
  if (!call) throw new Error(`No ${method} ${pathname} call`);
  return (call[1] ?? {}) as RequestInit;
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

describe("CoursePage enrolling", () => {
  it("Enroll posts to /api/courses/:id/enroll and then opens /learn/:id", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();
    await waitFor(() => buttonByText("Enroll") !== undefined, "Enroll button");

    await act(async () => {
      buttonByText("Enroll")?.click();
    });
    await waitFor(() => text().includes("Player page"), "player page");

    const init = callFor(fetchMock, "POST", "/api/courses/7/enroll");
    expect(header(init, "X-CSRF-Token")).toBe("t");
    expect(text()).toContain("Player page");
  });

  it("shows Already enrolled when the server answers 409", async () => {
    mockFetch(
      routes({
        "POST /api/courses/7/enroll": () =>
          json({ detail: "Already enrolled" }, 409),
      }),
    );
    await renderPage();
    await waitFor(() => buttonByText("Enroll") !== undefined, "Enroll button");

    await act(async () => {
      buttonByText("Enroll")?.click();
    });
    await waitFor(() => text().includes("Already enrolled"), "409 message");

    expect(text()).toContain("Already enrolled");
  });

  it("shows Only learners can enroll when the server answers 403", async () => {
    mockFetch(
      routes({
        "POST /api/courses/7/enroll": () =>
          json({ detail: "Only learners can enroll" }, 403),
      }),
    );
    await renderPage();
    await waitFor(() => buttonByText("Enroll") !== undefined, "Enroll button");

    await act(async () => {
      buttonByText("Enroll")?.click();
    });
    await waitFor(
      () => text().includes("Only learners can enroll"),
      "403 message",
    );

    expect(text()).toContain("Only learners can enroll");
  });
});
