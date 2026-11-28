// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import QuizGradingPage from "./QuizGradingPage";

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

const ada = {
  id: 201,
  attempt_id: 31,
  student_name: "Ada Lovelace",
  question_text: "Explain recursion",
  max_points: 5,
  text: "Recursion calls itself.",
  file_name: null,
  points: null,
  feedback: null,
  graded: false,
  graded_by: null,
};

const alan = {
  id: 202,
  attempt_id: 32,
  student_name: "Alan Turing",
  question_text: "Explain recursion",
  max_points: 5,
  text: "",
  file_name: "essay.pdf",
  points: 4,
  feedback: "Good",
  graded: true,
  graded_by: "Teacher",
};

// Fresh per-test state: a grade POST updates the item the way the server would.
function makeRoutes(
  overrides: Record<string, Handler> = {},
  items: unknown[] = [ada, alan],
) {
  const state = { items: [...items] as Array<Record<string, unknown>> };
  return {
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/lessons/5/quiz/grading": () => json(state.items),
    "POST /api/attempts/31/answers/201/grade": (init?: RequestInit) => {
      const body = JSON.parse(String(init?.body));
      state.items = state.items.map((item) =>
        item.id === 201
          ? { ...item, ...body, graded: true, graded_by: "Teacher" }
          : item,
      );
      return json(state.items.find((item) => item.id === 201));
    },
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
      <MemoryRouter initialEntries={["/instructor/quizzes/5/grading"]}>
        <Routes>
          <Route
            path="/instructor/quizzes/:lessonId/grading"
            element={<QuizGradingPage />}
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

// Finds an input or textarea by its <label> text, searching inside the container.
function findField(label: RegExp): HTMLInputElement | HTMLTextAreaElement {
  for (const labelEl of Array.from(container.querySelectorAll("label"))) {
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

function buttonIn(scope: ParentNode, label: string): HTMLButtonElement {
  const button = Array.from(scope.querySelectorAll("button")).find(
    (el) => el.textContent?.trim() === label,
  );
  if (!button) throw new Error(`No button "${label}"`);
  return button;
}

// Returns the smallest ancestor of a student's points field that has a "Save grade" button.
function cardFor(studentName: string): HTMLElement {
  let el: HTMLElement | null = findField(
    new RegExp(`Points for ${studentName}`),
  ).parentElement;
  while (
    el &&
    !Array.from(el.querySelectorAll("button")).some(
      (button) => button.textContent?.trim() === "Save grade",
    )
  ) {
    el = el.parentElement;
  }
  if (!el) throw new Error(`No grading card for ${studentName}`);
  return el;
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

describe("QuizGradingPage", () => {
  it("lists each essay with the student, question, typed answer or file name, and a points input capped at max_points", async () => {
    mockFetch(makeRoutes());
    await renderPage();

    expect(text()).toContain("Ada Lovelace");
    expect(text()).toContain("Explain recursion");
    expect(text()).toContain("Recursion calls itself.");
    expect(text()).toContain("essay.pdf");

    const points = findField(/Points for Ada Lovelace/) as HTMLInputElement;
    expect(points.min).toBe("0");
    expect(points.max).toBe("5");
    expect(findField(/Feedback for Ada Lovelace/)).toBeInstanceOf(
      HTMLTextAreaElement,
    );
  });

  it("saves a grade with POST, the CSRF header and {points, feedback}, then shows Graded", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();

    setValue(findField(/Points for Ada Lovelace/), "4");
    setValue(findField(/Feedback for Ada Lovelace/), "Good work");
    await act(async () => {
      buttonIn(cardFor("Ada Lovelace"), "Save grade").click();
    });
    await settle();

    const init = callFor(
      fetchMock,
      "POST",
      "/api/attempts/31/answers/201/grade",
    );
    expect(header(init, "X-CSRF-Token")).toBe("t");
    expect(JSON.parse(String(init.body))).toEqual({
      points: 4,
      feedback: "Good work",
    });
    expect(cardFor("Ada Lovelace").textContent).toContain("Graded");
  });

  it("shows the server range message in a role=alert element", async () => {
    mockFetch(
      makeRoutes({
        "POST /api/attempts/31/answers/201/grade": () =>
          json({ detail: "Points must be between 0 and 5" }, 422),
      }),
    );
    await renderPage();

    setValue(findField(/Points for Ada Lovelace/), "5");
    await act(async () => {
      buttonIn(cardFor("Ada Lovelace"), "Save grade").click();
    });
    await settle();

    const alert = container.querySelector('[role="alert"]');
    expect(alert?.textContent).toContain("Points must be between 0 and 5");
  });

  it("shows 'No essays to grade yet' when the list is empty", async () => {
    mockFetch(makeRoutes({}, []));
    await renderPage();

    expect(text()).toContain("No essays to grade yet");
  });

  it("prefills an already graded essay with its points and feedback and shows Graded", async () => {
    mockFetch(makeRoutes());
    await renderPage();

    expect(findField(/Points for Alan Turing/).value).toBe("4");
    expect(findField(/Feedback for Alan Turing/).value).toBe("Good");
    expect(cardFor("Alan Turing").textContent).toContain("Graded");
  });
});
