// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderPdf } from "../lib/pdfViewer";
import BookletReadPage from "./BookletReadPage";

// The page hands the viewer container and PDF bytes to renderPdf(container, data): Promise<number>.
vi.mock("../lib/pdfViewer", () => ({
  renderPdf: vi.fn(),
}));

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
    units: [
      { id: 21, title: "Unit 1", position: 1 },
      { id: 22, title: "Unit 2", position: 2 },
    ],
  },
];

function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/booklets": () => json(catalog),
    "GET /api/me/booklets": () =>
      json([{ id: 7, title: "Intro Booklet", description: "Basics" }]),
    "POST /api/booklets/7/units/21/read-link": () =>
      json({ url: "/booklets/7/units/21/view/abc", expires_in: 300 }),
    "GET /api/booklets/7/units/21/view/abc": () =>
      new Response(new Uint8Array([37, 80, 68, 70]), {
        status: 200,
        headers: { "Content-Type": "application/pdf" },
      }),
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
      <MemoryRouter initialEntries={["/booklets/7"]}>
        <Routes>
          <Route path="/booklets/:id" element={<BookletReadPage />} />
        </Routes>
      </MemoryRouter>,
    );
  });
  await settle();
}

function text(): string {
  return container.textContent ?? "";
}

function openButtons(): HTMLButtonElement[] {
  return Array.from(container.querySelectorAll("button")).filter(
    (button) => button.textContent?.trim() === "Open",
  );
}

// Clicks the first unit's Open button and waits for the read-link and view requests to settle.
async function openUnitOne() {
  const [first] = openButtons();
  if (!first) throw new Error("No Open button rendered");
  await act(async () => {
    first.click();
  });
  await settle();
}

beforeEach(() => {
  (
    globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }
  ).IS_REACT_ACT_ENVIRONMENT = true;
  vi.mocked(renderPdf).mockReset();
  vi.mocked(renderPdf).mockResolvedValue(3);
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

describe("BookletReadPage", () => {
  it("requests a read link with the CSRF header, fetches the view URL and renders the PDF", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();

    await openUnitOne();

    const readLinkCall = fetchMock.mock.calls.find(
      ([input]) => String(input) === "/api/booklets/7/units/21/read-link",
    );
    expect(readLinkCall).toBeDefined();
    const headers = readLinkCall?.[1]?.headers as Record<string, string>;
    expect(readLinkCall?.[1]?.method).toBe("POST");
    expect(headers["X-CSRF-Token"]).toBe("t");

    expect(
      fetchMock.mock.calls.some(
        ([input]) => String(input) === "/api/booklets/7/units/21/view/abc",
      ),
    ).toBe(true);

    expect(renderPdf).toHaveBeenCalledTimes(1);
    const [container, data] = vi.mocked(renderPdf).mock.calls[0];
    expect(container).toBeInstanceOf(HTMLElement);
    expect(Object.prototype.toString.call(data)).toBe("[object ArrayBuffer]");
  });

  it("shows no download, print or save control", async () => {
    mockFetch(routes());
    await renderPage();

    await openUnitOne();

    const controls = Array.from(
      container.querySelectorAll("button, a, [aria-label]"),
    );
    const labels = controls.map(
      (el) => `${el.textContent ?? ""} ${el.getAttribute("aria-label") ?? ""}`,
    );
    for (const label of labels) {
      expect(label).not.toMatch(/download|print|save/i);
    }
  });

  it("prevents the context menu on the viewer container", async () => {
    mockFetch(routes());
    await renderPage();
    await openUnitOne();

    const viewer = vi.mocked(renderPdf).mock.calls[0][0];
    const event = new MouseEvent("contextmenu", {
      bubbles: true,
      cancelable: true,
    });
    viewer.dispatchEvent(event);

    expect(event.defaultPrevented).toBe(true);
  });

  it("shows the server detail when the view fetch returns 403 for an expired link", async () => {
    mockFetch(
      routes({
        "GET /api/booklets/7/units/21/view/abc": () =>
          json(
            { detail: "This link has expired. Open the booklet again." },
            403,
          ),
      }),
    );
    await renderPage();

    await openUnitOne();

    expect(text()).toContain("This link has expired. Open the booklet again.");
    expect(renderPdf).not.toHaveBeenCalled();
  });

  it("shows 'This booklet is not available' when booklet 7 is not in the catalog", async () => {
    mockFetch(
      routes({
        "GET /api/booklets": () =>
          json([{ id: 8, title: "Other", description: "", units: [] }]),
      }),
    );

    await renderPage();

    expect(text()).toContain("This booklet is not available");
  });
});
