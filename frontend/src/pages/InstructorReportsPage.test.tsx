// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import InstructorReportsPage from "./InstructorReportsPage";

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

// Distinct numbers, so each one can be found next to its label.
const summary = {
  active_enrollments: 24,
  completed_enrollments: 9,
  completion_rate_percent: 37.5,
};

function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/courses/7/reports/summary": () => json(summary),
    ...overrides,
  };
}

let container: HTMLDivElement;
let root: Root;

async function renderPage() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/instructor/courses/7/reports"]}>
        <Routes>
          <Route
            path="/instructor/courses/:id/reports"
            element={<InstructorReportsPage />}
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

// True when a text element matching the label has the value in the same card (within three levels up).
function valueNextTo(label: RegExp, value: string): boolean {
  const leaves = Array.from(container.querySelectorAll("*")).filter(
    (el) => el.children.length === 0 && label.test(el.textContent ?? ""),
  );
  return leaves.some((leaf) => {
    let node: HTMLElement | null = leaf.parentElement;
    for (let level = 0; level < 3 && node; level++) {
      if (node.textContent?.includes(value)) return true;
      node = node.parentElement;
    }
    return false;
  });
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

describe("InstructorReportsPage", () => {
  it("shows active enrollments, completed learners and the completion rate", async () => {
    mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("37.5"), "summary numbers");

    expect(valueNextTo(/active/i, "24")).toBe(true);
    expect(valueNextTo(/completed/i, "9")).toBe(true);
    expect(valueNextTo(/completion rate/i, "37.5")).toBe(true);
  });

  it("links to the progress CSV download at /api/courses/:id/reports/progress.csv", async () => {
    mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("37.5"), "summary numbers");

    const link = container.querySelector(
      'a[href="/api/courses/7/reports/progress.csv"]',
    );
    expect(link).not.toBeNull();
    expect(link?.getAttribute("href")).toBe(
      "/api/courses/7/reports/progress.csv",
    );
  });

  it("sends the date range to the summary and shows one bar per day with enrollments", async () => {
    const seen: string[] = [];
    mockFetch(
      routes({
        "GET /api/courses/7/reports/summary": (_init, url) => {
          seen.push(url?.search ?? "");
          return json({
            ...summary,
            by_day: [
              { date: "2024-03-10", enrolled: 2 },
              { date: "2024-03-12", enrolled: 5 },
            ],
          });
        },
      }),
    );
    await renderPage();
    await waitFor(() => text().includes("37.5"), "summary numbers");

    setInput(dateInput("From date"), "2024-03-01");
    setInput(dateInput("To date"), "2024-03-31");
    await waitFor(
      () => seen.some((search) => search.includes("to=2024-03-31")),
      "range request",
    );

    expect(seen.some((search) => search.includes("from=2024-03-01"))).toBe(
      true,
    );
    expect(
      container.querySelector('[aria-label="Enrollments on 2024-03-12: 5"]'),
    ).not.toBeNull();
    expect(
      container.querySelector('[aria-label="Enrollments on 2024-03-10: 2"]'),
    ).not.toBeNull();
  });

  it("adds the same range to the CSV download link", async () => {
    mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("37.5"), "summary numbers");

    setInput(dateInput("From date"), "2024-03-01");
    setInput(dateInput("To date"), "2024-03-31");

    await waitFor(
      () =>
        container
          .querySelector("a[download]")
          ?.getAttribute("href")
          ?.includes("to=2024-03-31") ?? false,
      "CSV link with range",
    );
    expect(container.querySelector("a[download]")?.getAttribute("href")).toBe(
      "/api/courses/7/reports/progress.csv?from=2024-03-01&to=2024-03-31",
    );
  });

  it("shows the server message when the range is backwards", async () => {
    mockFetch(
      routes({
        "GET /api/courses/7/reports/summary": (_init, url) =>
          url?.searchParams.get("from") === "2024-04-01"
            ? json({ detail: "Start date must be on or before end date" }, 422)
            : json({ ...summary, by_day: [] }),
      }),
    );
    await renderPage();
    await waitFor(() => text().includes("37.5"), "summary numbers");

    setInput(dateInput("From date"), "2024-04-01");
    setInput(dateInput("To date"), "2024-03-01");
    await waitFor(
      () => text().includes("Start date must be on or before end date"),
      "range error",
    );
  });
});

function dateInput(label: string): HTMLInputElement {
  const found = container.querySelector(`input[aria-label="${label}"]`);
  if (!(found instanceof HTMLInputElement)) throw new Error(`No ${label}`);
  return found;
}

// Sets a controlled input's value the way a user typing would, so React sees the change.
function setInput(input: HTMLInputElement, value: string) {
  const setter = Object.getOwnPropertyDescriptor(
    HTMLInputElement.prototype,
    "value",
  )?.set;
  act(() => {
    setter?.call(input, value);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
}
