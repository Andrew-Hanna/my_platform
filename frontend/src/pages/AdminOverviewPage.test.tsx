// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminOverviewPage from "./AdminOverviewPage";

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

// Four distinct numbers, so each one can be found in the page text.
const totals = {
  users: 42,
  courses: 7,
  published_courses: 5,
  active_enrollments: 130,
};

let container: HTMLDivElement;
let root: Root;

async function renderPage() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/admin"]}>
        <Routes>
          <Route path="/admin" element={<AdminOverviewPage />} />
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

// True when a text element with this label has the value in the same card (within three levels up).
function valueNextTo(label: string, value: number): boolean {
  const leaves = Array.from(container.querySelectorAll("*")).filter(
    (el) => el.children.length === 0 && el.textContent?.includes(label),
  );
  return leaves.some((leaf) => {
    let node: HTMLElement | null = leaf.parentElement;
    for (let level = 0; level < 3 && node; level++) {
      if (node.textContent?.includes(String(value))) return true;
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

describe("AdminOverviewPage", () => {
  it("shows the four totals with their labels", async () => {
    mockFetch({
      "GET /api/admin/overview": () => json(totals),
    });
    await renderPage();
    await waitFor(() => text().includes("130"), "overview totals");

    expect(valueNextTo("Users", 42)).toBe(true);
    expect(valueNextTo("Courses", 7)).toBe(true);
    expect(valueNextTo("Published courses", 5)).toBe(true);
    expect(valueNextTo("Active enrollments", 130)).toBe(true);
  });
});
