// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import BookletCatalogPage from "./BookletCatalogPage";

type Handler = (init?: RequestInit) => Response;

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

// Stubs global fetch with a route table keyed by "METHOD /api/path". Unknown routes return 404.
function mockFetch(routes: Record<string, Handler>) {
  const fetchMock = vi.fn(
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const key = `${(init?.method ?? "GET").toUpperCase()} ${String(input)}`;
      const handler =
        routes[key] ?? (() => json({ detail: `No route for ${key}` }, 404));
      return handler(init);
    },
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const catalog = [
  {
    id: 7,
    title: "Intro Booklet",
    description: "Basics",
    file_key: "secret/intro.pdf",
    units: [
      { id: 21, title: "Unit One", position: 1, file_key: "secret/u1.pdf" },
      { id: 22, title: "Unit Two", position: 2 },
    ],
  },
  {
    id: 8,
    title: "Advanced Booklet",
    description: "More",
    units: [{ id: 31, title: "Advanced Unit", position: 1 }],
  },
];

const granted = [{ id: 7, title: "Intro Booklet", description: "Basics" }];

function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/booklets": () => json(catalog),
    "GET /api/me/booklets": () => json(granted),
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
      <MemoryRouter initialEntries={["/booklets"]}>
        <Routes>
          <Route path="/booklets" element={<BookletCatalogPage />} />
        </Routes>
      </MemoryRouter>,
    );
  });
  await settle();
}

function text(): string {
  return container.textContent ?? "";
}

function readLinks(): HTMLAnchorElement[] {
  return Array.from(container.querySelectorAll("a")).filter(
    (link) => link.textContent?.trim() === "Read",
  );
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

describe("BookletCatalogPage", () => {
  it("shows each published booklet title and its unit titles", async () => {
    mockFetch(routes());

    await renderPage();

    expect(text()).toContain("Intro Booklet");
    expect(text()).toContain("Unit One");
    expect(text()).toContain("Unit Two");
    expect(text()).toContain("Advanced Booklet");
    expect(text()).toContain("Advanced Unit");
  });

  it("links a granted booklet to /booklets/:id with a Read link", async () => {
    mockFetch(routes());

    await renderPage();

    const links = readLinks();
    expect(links).toHaveLength(1);
    expect(links[0].getAttribute("href")).toBe("/booklets/7");
  });

  it("shows 'Ask your teacher for access' and no Read link for a booklet without access", async () => {
    mockFetch(routes());

    await renderPage();

    const asks = text().split("Ask your teacher for access").length - 1;
    expect(asks).toBe(1);
    expect(
      readLinks().some((link) => link.getAttribute("href") === "/booklets/8"),
    ).toBe(false);
  });

  it("shows an error message when the catalog request fails with a 500", async () => {
    mockFetch(
      routes({
        "GET /api/booklets": () =>
          json({ detail: "Internal Server Error" }, 500),
      }),
    );

    await renderPage();

    const hasAlert = container.querySelector('[role="alert"]') !== null;
    const hasErrorText = /went wrong|could not|couldn't|error/i.test(text());
    expect(hasAlert || hasErrorText).toBe(true);
    expect(text()).not.toContain("Intro Booklet");
  });

  it("never shows file_key values or the file_key label", async () => {
    mockFetch(routes());

    await renderPage();

    expect(text()).not.toContain("file_key");
    expect(text()).not.toContain("secret/intro.pdf");
    expect(text()).not.toContain("secret/u1.pdf");
  });
});
