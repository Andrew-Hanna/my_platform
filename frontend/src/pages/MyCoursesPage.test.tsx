// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MyCoursesPage from "./MyCoursesPage";

type Handler = (init?: RequestInit, url?: URL) => Response;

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
    course_id: 5,
    title: "Intro to Python",
    slug: "intro-to-python",
    status: "active",
    progress_percent: 40,
    completed_required: 2,
    total_required: 5,
    is_complete: false,
    next_lesson_id: 12,
  },
  {
    course_id: 8,
    title: "Data Basics",
    slug: "data-basics",
    status: "active",
    progress_percent: 100,
    completed_required: 3,
    total_required: 3,
    is_complete: true,
    next_lesson_id: null,
  },
];

function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/my/courses": () => json({ courses }),
    ...overrides,
  };
}

let container: HTMLDivElement;
let root: Root;

async function renderPage() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<MyCoursesPage />} />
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

// The progressbar inside the card whose text contains the course title.
function progressBarFor(title: string): HTMLElement {
  for (const bar of Array.from(
    container.querySelectorAll<HTMLElement>('[role="progressbar"]'),
  )) {
    // Stop at the card: the nearest ancestor that holds the title and only this one progress bar.
    let el: HTMLElement | null = bar.parentElement;
    while (el && el !== container) {
      if (el.textContent?.includes(title)) {
        if (el.querySelectorAll('[role="progressbar"]').length === 1)
          return bar;
        break;
      }
      el = el.parentElement;
    }
  }
  throw new Error(`No progressbar for ${title}`);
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

describe("MyCoursesPage", () => {
  it("renders each course title", async () => {
    mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Intro to Python"), "course list");

    expect(text()).toContain("Intro to Python");
    expect(text()).toContain("Data Basics");
  });

  it("gives each course a progressbar whose aria-valuenow equals its progress_percent", async () => {
    mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Intro to Python"), "course list");

    expect(
      progressBarFor("Intro to Python").getAttribute("aria-valuenow"),
    ).toBe("40");
    expect(progressBarFor("Data Basics").getAttribute("aria-valuenow")).toBe(
      "100",
    );
  });

  it("links each course to /learn/:courseId", async () => {
    mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Intro to Python"), "course list");

    const link = container.querySelector('a[href="/learn/5"]');
    expect(link).not.toBeNull();
    expect(link?.textContent).toContain("Intro to Python");
    expect(container.querySelector('a[href="/learn/8"]')).not.toBeNull();
  });

  it("shows the empty state when the learner has no courses", async () => {
    mockFetch(routes({ "GET /api/my/courses": () => json({ courses: [] }) }));
    await renderPage();
    await waitFor(
      () => text().includes("You are not enrolled in any course yet."),
      "empty state",
    );

    expect(text()).toContain("You are not enrolled in any course yet.");
  });
});
