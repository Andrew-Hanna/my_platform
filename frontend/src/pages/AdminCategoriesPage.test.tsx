// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminCategoriesPage from "./AdminCategoriesPage";

type Handler = (init?: RequestInit, url?: URL) => Response;
type FetchMock = ReturnType<typeof mockFetch>;
type Category = { id: number; name: string; slug: string };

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

// The category list the fake server holds. Each test starts from a fresh copy.
let categories: Category[] = [];

function freshCategories(): Category[] {
  return [
    { id: 1, name: "Design", slug: "design" },
    { id: 2, name: "Programming", slug: "programming" },
  ];
}

// The list answers alphabetically, as the server does.
function listResponse() {
  const sorted = [...categories].sort((a, b) => a.name.localeCompare(b.name));
  return json(sorted);
}

function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/categories": () => listResponse(),
    "POST /api/categories": (init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as { name: string };
      const created = {
        id: categories.length + 1,
        name: body.name,
        slug: body.name.toLowerCase().replace(/\s+/g, "-"),
      };
      categories.push(created);
      return json(created, 201);
    },
    ...overrides,
  };
}

let container: HTMLDivElement;
let root: Root;

async function renderPage() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/admin/categories"]}>
        <Routes>
          <Route path="/admin/categories" element={<AdminCategoriesPage />} />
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

// The smallest element that shows a category's name (or holds it in an input) and has a button.
function rowFor(name: string): HTMLElement {
  const rows = Array.from(container.querySelectorAll("li, tr, div")).filter(
    (el) =>
      (el.textContent?.includes(name) ||
        Array.from(el.querySelectorAll("input")).some(
          (input) => input.value === name,
        )) &&
      el.querySelector("button"),
  );
  const row = rows[rows.length - 1];
  if (!row) throw new Error(`No row for ${name}`);
  return row as HTMLElement;
}

// The form that holds the "Add category" button.
function addForm(): HTMLFormElement {
  const form = Array.from(container.querySelectorAll("form")).find((f) =>
    Boolean(buttonIn(f, /add category/i)),
  );
  if (!form) throw new Error("No add category form");
  return form;
}

function buttonIn(
  scope: ParentNode,
  label: RegExp,
): HTMLButtonElement | undefined {
  return Array.from(scope.querySelectorAll("button")).find((button) =>
    label.test(button.textContent ?? ""),
  );
}

function clickButton(scope: ParentNode, label: RegExp) {
  const button = buttonIn(scope, label);
  if (!button) throw new Error(`No button matching ${label}`);
  button.click();
}

// The select labelled "Move courses to", whether the label wraps it or points at it.
function moveSelect(): HTMLSelectElement {
  const found = Array.from(container.querySelectorAll("select")).find(
    (select) =>
      (select.getAttribute("aria-label") ?? "").includes("Move courses to") ||
      Array.from(select.labels ?? []).some((label) =>
        (label.textContent ?? "").includes("Move courses to"),
      ),
  );
  if (!found) throw new Error("No Move courses to select");
  return found;
}

// Sets a select's value the way a user would pick an option, so React sees the change event.
function pickOption(select: HTMLSelectElement, value: string) {
  Object.getOwnPropertyDescriptor(
    HTMLSelectElement.prototype,
    "value",
  )?.set?.call(select, value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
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
  categories = freshCategories();
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

describe("AdminCategoriesPage", () => {
  it("lists each category by name", async () => {
    mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Programming"), "category rows");

    expect(text()).toContain("Design");
    expect(text()).toContain("Programming");
  });

  it("Add category POSTs the name with the CSRF header and shows the new category", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();
    await waitFor(() => text().includes("Programming"), "category rows");

    const input = addForm().querySelector("input") as HTMLInputElement;
    await act(async () => {
      typeInto(input, "Art");
    });
    await act(async () => {
      clickButton(addForm(), /add category/i);
    });
    await waitFor(() => text().includes("Art"), "new category name");

    const [, init] = callsTo(fetchMock, "POST", "/api/categories")[0];
    const request = init as RequestInit;
    expect(header(request, "X-CSRF-Token")).toBe("t");
    expect(JSON.parse(String(request.body))).toEqual({ name: "Art" });
  });

  it("Edit then Save PATCHes /api/categories/:id with the new name", async () => {
    const fetchMock = mockFetch(
      routes({
        "PATCH /api/categories/2": (init?: RequestInit) => {
          const body = JSON.parse(String(init?.body)) as { name: string };
          return json({ id: 2, name: body.name, slug: "web-development" });
        },
      }),
    );
    await renderPage();
    await waitFor(() => text().includes("Programming"), "category rows");

    await act(async () => {
      clickButton(rowFor("Programming"), /edit/i);
    });
    const input = rowFor("Programming").querySelector("input");
    if (!input) throw new Error("No name input after Edit");
    await act(async () => {
      typeInto(input, "Web Development");
    });
    await act(async () => {
      clickButton(container, /^save$/i);
    });
    await waitFor(
      () => callsTo(fetchMock, "PATCH", "/api/categories/2").length > 0,
      "PATCH call",
    );

    const [, init] = callsTo(fetchMock, "PATCH", "/api/categories/2")[0];
    const request = init as RequestInit;
    expect(header(request, "X-CSRF-Token")).toBe("t");
    expect(JSON.parse(String(request.body))).toEqual({
      name: "Web Development",
    });
  });

  it("deleting a category in use shows the reassign message and a Move courses to select", async () => {
    mockFetch(
      routes({
        "DELETE /api/categories/2": (_init?: RequestInit, url?: URL) =>
          url?.searchParams.get("move_to")
            ? new Response(null, { status: 204 })
            : json(
                {
                  detail:
                    "Reassign the courses in this category first, then delete it",
                },
                409,
              ),
      }),
    );
    await renderPage();
    await waitFor(() => text().includes("Programming"), "category rows");

    await act(async () => {
      clickButton(rowFor("Programming"), /delete/i);
    });
    await waitFor(
      () =>
        text().includes(
          "Reassign the courses in this category first, then delete it",
        ),
      "409 message",
    );

    expect(moveSelect()).toBeTruthy();
  });

  it("choosing a target and confirming DELETEs with move_to set to that target", async () => {
    const fetchMock = mockFetch(
      routes({
        "DELETE /api/categories/2": (_init?: RequestInit, url?: URL) =>
          url?.searchParams.get("move_to")
            ? new Response(null, { status: 204 })
            : json(
                {
                  detail:
                    "Reassign the courses in this category first, then delete it",
                },
                409,
              ),
      }),
    );
    await renderPage();
    await waitFor(() => text().includes("Programming"), "category rows");
    await act(async () => {
      clickButton(rowFor("Programming"), /delete/i);
    });
    await waitFor(() => moveSelectExists(), "move select");

    await act(async () => {
      pickOption(moveSelect(), "1");
    });
    await act(async () => {
      const select = moveSelect();
      const scope = select.closest("form, section, div, li, tr") ?? container;
      clickButton(scope, /confirm|delete/i);
    });
    await waitFor(
      () =>
        callsTo(fetchMock, "DELETE", "/api/categories/2").some(
          ([input]) =>
            new URL(String(input), "http://localhost").searchParams.get(
              "move_to",
            ) === "1",
        ),
      "DELETE with move_to=1",
    );

    expect(
      callsTo(fetchMock, "DELETE", "/api/categories/2").length,
    ).toBeGreaterThan(0);
  });
});

function moveSelectExists(): boolean {
  try {
    moveSelect();
    return true;
  } catch {
    return false;
  }
}
