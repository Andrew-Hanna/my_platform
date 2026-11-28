// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import InstructorBookletsPage from "./InstructorBookletsPage";

type Handler = (init?: RequestInit) => Response;
type FetchMock = ReturnType<typeof mockFetch>;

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

// Fresh per-test state: POST /api/booklets appends to the teacher's list.
function makeRoutes(overrides: Record<string, Handler> = {}) {
  const state = {
    mine: [
      { id: 7, title: "Intro Booklet", description: "Basics", status: "draft" },
      { id: 8, title: "Live Booklet", description: "", status: "published" },
    ],
  };
  const detail = {
    id: 7,
    title: "Intro Booklet",
    description: "Basics",
    status: "draft",
    units: [
      { id: 22, title: "Unit 2", position: 2 },
      { id: 21, title: "Unit 1", position: 1 },
    ],
  };
  return {
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/booklets/mine": () => json(state.mine),
    "GET /api/booklets/7": () => json(detail),
    "POST /api/booklets": (init?: RequestInit) => {
      const body = JSON.parse(String(init?.body));
      const created = { id: 9, status: "draft", units: [], ...body };
      state.mine.push(created);
      return json(created, 201);
    },
    "POST /api/booklets/7/publish": () =>
      json({ ...detail, status: "published" }),
    "POST /api/booklets/7/units": (init?: RequestInit) =>
      json({ id: 23, ...JSON.parse(String(init?.body)) }, 201),
    "POST /api/booklets/7/units/21/file": () => json({ id: 21 }),
    "POST /api/booklets/7/access": () =>
      json({ booklet_id: 7, user_id: 42, reason: "manual" }, 201),
    "POST /api/booklets/7/staff": () =>
      json({ booklet_id: 7, user_id: 55 }, 201),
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
      <MemoryRouter initialEntries={["/instructor/booklets"]}>
        <Routes>
          <Route
            path="/instructor/booklets"
            element={<InstructorBookletsPage />}
          />
        </Routes>
      </MemoryRouter>,
    );
  });
  await settle();
}

function text(): string {
  return container.textContent ?? "";
}

// Finds the innermost element whose text contains the given string.
function elementWithText(needle: string): HTMLElement {
  const hit = Array.from(container.querySelectorAll<HTMLElement>("*")).find(
    (el) =>
      el.textContent?.includes(needle) &&
      !Array.from(el.children).some((child) =>
        child.textContent?.includes(needle),
      ),
  );
  if (!hit) throw new Error(`No element containing "${needle}"`);
  return hit;
}

// Finds an input or textarea by its <label> text, searching inside root.
function findField(
  label: RegExp,
  root: ParentNode = container,
): HTMLInputElement | HTMLTextAreaElement {
  for (const labelEl of Array.from(root.querySelectorAll("label"))) {
    if (!label.test(labelEl.textContent ?? "")) continue;
    const control =
      labelEl.querySelector("input, textarea") ??
      (labelEl.htmlFor ? document.getElementById(labelEl.htmlFor) : null);
    if (
      control instanceof HTMLInputElement ||
      control instanceof HTMLTextAreaElement
    ) {
      return control;
    }
  }
  throw new Error(`No field labelled ${label}`);
}

function setValue(
  field: HTMLInputElement | HTMLTextAreaElement,
  value: string,
) {
  const proto =
    field instanceof HTMLTextAreaElement
      ? HTMLTextAreaElement.prototype
      : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value")?.set?.call(field, value);
  field.dispatchEvent(new Event("input", { bubbles: true }));
}

// Submits the form that contains the given field, the way a browser would.
async function submitFormOf(field: HTMLElement) {
  const form = field.closest("form");
  if (!form) throw new Error("Field is not inside a form");
  await act(async () => {
    form.requestSubmit();
  });
  await settle();
}

async function selectBooklet(title: string) {
  await act(async () => {
    elementWithText(title).click();
  });
  await settle();
}

function buttonWithText(label: string): HTMLButtonElement {
  const button = Array.from(container.querySelectorAll("button")).find(
    (el) => el.textContent?.trim() === label,
  );
  if (!button) throw new Error(`No button "${label}"`);
  return button;
}

function fileInputs(): HTMLInputElement[] {
  return Array.from(
    container.querySelectorAll<HTMLInputElement>('input[type="file"]'),
  );
}

async function chooseFile(input: HTMLInputElement, file: File) {
  Object.defineProperty(input, "files", { value: [file], configurable: true });
  await act(async () => {
    input.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await settle();
}

function callFor(
  fetchMock: FetchMock,
  method: string,
  url: string,
): RequestInit {
  const call = fetchMock.mock.calls.find(
    ([input, init]) =>
      String(input) === url && (init?.method ?? "GET") === method,
  );
  if (!call) throw new Error(`No ${method} ${url} call`);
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

describe("InstructorBookletsPage", () => {
  it("lists the teacher's booklets with Draft or Published status labels", async () => {
    mockFetch(makeRoutes());

    await renderPage();

    expect(text()).toContain("Intro Booklet");
    expect(text()).toContain("Draft");
    expect(text()).toContain("Live Booklet");
    expect(text()).toContain("Published");
  });

  it("creates a booklet with JSON {title, description} and shows it in the list", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();

    setValue(findField(/title/i), "New Course Booklet");
    setValue(findField(/description/i), "Starter pages");
    await submitFormOf(findField(/title/i));

    const init = callFor(fetchMock, "POST", "/api/booklets");
    expect(header(init, "X-CSRF-Token")).toBe("t");
    expect(JSON.parse(String(init.body))).toEqual({
      title: "New Course Booklet",
      description: "Starter pages",
    });
    expect(text()).toContain("New Course Booklet");
  });

  it("selecting a booklet loads its detail and shows units in position order with a PDF file input each", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();

    await selectBooklet("Intro Booklet");

    callFor(fetchMock, "GET", "/api/booklets/7");
    expect(text().indexOf("Unit 1")).toBeGreaterThan(-1);
    expect(text().indexOf("Unit 1")).toBeLessThan(text().indexOf("Unit 2"));
    const inputs = fileInputs();
    expect(inputs).toHaveLength(2);
    for (const input of inputs) {
      expect(input.getAttribute("accept")).toBe("application/pdf");
    }
  });

  it("uploads a chosen PDF as FormData field 'file' with the CSRF header", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();
    await selectBooklet("Intro Booklet");

    await chooseFile(
      fileInputs()[0],
      new File(["%PDF-1.4"], "unit1.pdf", { type: "application/pdf" }),
    );

    const init = callFor(fetchMock, "POST", "/api/booklets/7/units/21/file");
    expect(init.body).toBeInstanceOf(FormData);
    const sent = (init.body as FormData).get("file") as File;
    expect(sent.name).toBe("unit1.pdf");
    expect(header(init, "X-CSRF-Token")).toBe("t");
  });

  it("shows the server message when a unit upload is refused with 415", async () => {
    mockFetch(
      makeRoutes({
        "POST /api/booklets/7/units/21/file": () =>
          json({ detail: "Only PDF files are allowed" }, 415),
      }),
    );
    await renderPage();
    await selectBooklet("Intro Booklet");

    await chooseFile(
      fileInputs()[0],
      new File(["hello"], "notes.txt", { type: "text/plain" }),
    );

    expect(text()).toContain("Only PDF files are allowed");
  });

  it("adds a unit with JSON {title, position}", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();
    await selectBooklet("Intro Booklet");

    const positionField = findField(/position/i);
    const form = positionField.closest("form") as HTMLFormElement;
    setValue(findField(/title/i, form), "Unit 3");
    setValue(positionField, "3");
    await submitFormOf(positionField);

    const init = callFor(fetchMock, "POST", "/api/booklets/7/units");
    expect(header(init, "X-CSRF-Token")).toBe("t");
    expect(JSON.parse(String(init.body))).toEqual({
      title: "Unit 3",
      position: 3,
    });
  });

  it("Publish calls POST /api/booklets/{id}/publish", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();
    await selectBooklet("Intro Booklet");

    await act(async () => {
      buttonWithText("Publish").click();
    });
    await settle();

    callFor(fetchMock, "POST", "/api/booklets/7/publish");
  });

  it("grants access with {user_id, reason: 'manual'} and shows 'Access granted' on 201", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();
    await selectBooklet("Intro Booklet");

    const studentField = findField(/student/i);
    setValue(studentField, "42");
    await submitFormOf(studentField);

    const init = callFor(fetchMock, "POST", "/api/booklets/7/access");
    expect(JSON.parse(String(init.body))).toEqual({
      user_id: 42,
      reason: "manual",
    });
    expect(text()).toContain("Access granted");
  });

  it("adds a staff assistant with {user_id}", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();
    await selectBooklet("Intro Booklet");

    const assistantField = findField(/assistant/i);
    setValue(assistantField, "55");
    await submitFormOf(assistantField);

    const init = callFor(fetchMock, "POST", "/api/booklets/7/staff");
    expect(JSON.parse(String(init.body))).toEqual({ user_id: 55 });
  });
});
