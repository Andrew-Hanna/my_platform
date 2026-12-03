// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import CoursePlayerPage from "./CoursePlayerPage";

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

// Lesson 11 is done, lesson 12 is the next one, lesson 13 is the quiz at the end.
// The mock keeps completions in state, so a completed lesson shows as completed on later reads.
function makeState() {
  return { completed: new Set<number>([11]) };
}

const lessonBodies: Record<number, Record<string, unknown>> = {
  11: {
    id: 11,
    title: "Variables",
    content_type: "text",
    body: "Names store values.",
    is_required: true,
    previous_lesson_id: null,
    next_lesson_id: 12,
  },
  12: {
    id: 12,
    title: "Loops",
    content_type: "text",
    body: "Loops repeat work.",
    is_required: true,
    previous_lesson_id: 11,
    next_lesson_id: 13,
  },
  13: {
    id: 13,
    title: "Final quiz",
    content_type: "quiz",
    body: null,
    quiz_id: 9,
    is_required: true,
    previous_lesson_id: 12,
    next_lesson_id: null,
  },
};

function playerBody(state: ReturnType<typeof makeState>) {
  const row = (id: number, title: string, content_type: string) => ({
    id,
    title,
    content_type,
    is_required: true,
    position: id - 10,
    completed: state.completed.has(id),
  });
  return {
    course: { id: 7, title: "Python Basics", slug: "python-basics" },
    progress_percent: 33,
    is_complete: false,
    next_lesson_id: state.completed.has(12) ? 13 : 12,
    sections: [
      {
        id: 1,
        title: "Week 1",
        lessons: [row(11, "Variables", "text"), row(12, "Loops", "text")],
      },
      {
        id: 2,
        title: "Week 2",
        lessons: [row(13, "Final quiz", "quiz")],
      },
    ],
  };
}

function lessonView(id: number, state: ReturnType<typeof makeState>) {
  const lesson = lessonBodies[id];
  return { ...lesson, completed: state.completed.has(id) };
}

function routes(
  state: ReturnType<typeof makeState>,
  overrides: Record<string, Handler> = {},
) {
  const views: Record<string, Handler> = {};
  for (const id of [11, 12, 13]) {
    views[`GET /api/lessons/${id}/view`] = () => json(lessonView(id, state));
    views[`POST /api/lessons/${id}/view`] = () =>
      new Response(null, { status: 204 });
  }
  return {
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/courses/7/player": () => json(playerBody(state)),
    "POST /api/lessons/12/complete": () => {
      state.completed.add(12);
      return json({
        lesson_id: 12,
        completed: true,
        progress_percent: 67,
        is_complete: false,
      });
    },
    ...views,
    ...overrides,
  };
}

let container: HTMLDivElement;
let root: Root;

async function renderAt(path: string) {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/learn/:courseId" element={<CoursePlayerPage />} />
          <Route
            path="/learn/:courseId/lessons/:lessonId"
            element={<CoursePlayerPage />}
          />
        </Routes>
      </MemoryRouter>,
    );
  });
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

// True when some element's accessible name (aria-label, title, or its own text) is exactly the given name.
function hasElementNamed(name: string): boolean {
  return Array.from(container.querySelectorAll("*")).some((el) => {
    const label =
      el.getAttribute("aria-label") ??
      el.getAttribute("title") ??
      el.textContent?.trim();
    return label === name;
  });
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

describe("CoursePlayerPage", () => {
  it("lists the sections and lesson titles in the sidebar", async () => {
    mockFetch(routes(makeState()));
    await renderAt("/learn/7/lessons/12");
    await waitFor(() => text().includes("Week 2"), "sidebar");

    expect(text()).toContain("Week 1");
    expect(text()).toContain("Week 2");
    expect(text()).toContain("Variables");
    expect(text()).toContain("Loops");
    expect(text()).toContain("Final quiz");
  });

  it("shows a Completed marker for a completed lesson", async () => {
    mockFetch(routes(makeState()));
    await renderAt("/learn/7/lessons/12");
    await waitFor(() => text().includes("Week 2"), "sidebar");

    expect(hasElementNamed("Completed")).toBe(true);
  });

  it("opens the next_lesson_id lesson when no lesson is in the URL", async () => {
    const fetchMock = mockFetch(routes(makeState()));
    await renderAt("/learn/7");
    await waitFor(() => text().includes("Loops repeat work."), "lesson 12");

    expect(callsTo(fetchMock, "GET", "/api/lessons/12/view")).not.toHaveLength(
      0,
    );
  });

  it("shows the body of a text lesson", async () => {
    mockFetch(routes(makeState()));
    await renderAt("/learn/7/lessons/12");
    await waitFor(() => text().includes("Loops repeat work."), "lesson body");

    expect(text()).toContain("Loops repeat work.");
  });

  it("Mark complete posts to /api/lessons/:id/complete with the CSRF header, then shows Completed", async () => {
    const fetchMock = mockFetch(routes(makeState()));
    await renderAt("/learn/7/lessons/12");
    await waitFor(() => buttonByText("Mark complete") !== undefined, "button");

    await act(async () => {
      buttonByText("Mark complete")?.click();
    });
    await waitFor(
      () => buttonByText("Mark complete") === undefined,
      "button gone",
    );

    const [, init] = callsTo(fetchMock, "POST", "/api/lessons/12/complete")[0];
    expect(init).toBeDefined();
    expect(header(init as RequestInit, "X-CSRF-Token")).toBe("t");
    expect(hasElementNamed("Completed")).toBe(true);
  });

  it("Previous opens the previous_lesson_id lesson", async () => {
    const fetchMock = mockFetch(routes(makeState()));
    await renderAt("/learn/7/lessons/12");
    await waitFor(() => buttonByText("Previous") !== undefined, "Previous");

    await act(async () => {
      buttonByText("Previous")?.click();
    });
    await waitFor(() => text().includes("Names store values."), "lesson 11");

    expect(callsTo(fetchMock, "GET", "/api/lessons/11/view")).not.toHaveLength(
      0,
    );
  });

  it("Next opens the next_lesson_id lesson", async () => {
    const fetchMock = mockFetch(routes(makeState()));
    await renderAt("/learn/7/lessons/12");
    await waitFor(() => buttonByText("Next") !== undefined, "Next");

    await act(async () => {
      buttonByText("Next")?.click();
    });
    await waitFor(
      () => container.querySelector('a[href="/quizzes/13"]') !== null,
      "quiz link",
    );

    expect(callsTo(fetchMock, "GET", "/api/lessons/13/view")).not.toHaveLength(
      0,
    );
  });

  it("a quiz lesson shows Take the quiz linking to /quizzes/:lessonId and no Mark complete button", async () => {
    mockFetch(routes(makeState()));
    await renderAt("/learn/7/lessons/13");
    await waitFor(() => text().includes("Final quiz"), "quiz lesson");

    const link = container.querySelector('a[href="/quizzes/13"]');
    expect(link?.textContent).toContain("Take the quiz");
    expect(buttonByText("Mark complete")).toBeUndefined();
  });

  it("shows the enroll message when the player returns 403", async () => {
    mockFetch(
      routes(makeState(), {
        "GET /api/courses/7/player": () =>
          json({ detail: "Enroll in this course to see its lessons" }, 403),
      }),
    );
    await renderAt("/learn/7");
    await waitFor(
      () => text().includes("Enroll in this course to see its lessons"),
      "403 message",
    );

    expect(text()).toContain("Enroll in this course to see its lessons");
  });
});
