// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import QuizBuilderPage from "./QuizBuilderPage";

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

// Instructor view: options include is_correct.
const capital = {
  id: 101,
  text: "Capital of France?",
  type: "single",
  points: 1,
  position: 1,
  options: [
    { id: 11, text: "Paris", is_correct: true },
    { id: 12, text: "Rome", is_correct: false },
  ],
};
const largest = {
  id: 102,
  text: "Largest planet?",
  type: "single",
  points: 2,
  position: 2,
  options: [
    { id: 13, text: "Jupiter", is_correct: true },
    { id: 14, text: "Mars", is_correct: false },
  ],
};

const settings = {
  id: 9,
  lesson_id: 5,
  pass_percent: 60,
  max_attempts: null,
  show_answers: false,
  time_limit_minutes: null,
};

// Fresh per-test state: the question list changes when questions are added or deleted.
function makeRoutes(
  overrides: Record<string, Handler> = {},
  initialQuestions: Array<{ id: number }> = [largest, capital],
) {
  const state: { questions: Array<{ id: number }> } = {
    questions: [...initialQuestions],
  };
  return {
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/lessons/5/quiz": () =>
      json({
        ...settings,
        total_points: state.questions.length,
        questions: state.questions,
      }),
    "PUT /api/lessons/5/quiz": (init?: RequestInit) =>
      json({ ...settings, ...JSON.parse(String(init?.body)) }),
    "POST /api/lessons/5/quiz/questions": (init?: RequestInit) => {
      const body = JSON.parse(String(init?.body));
      const created = {
        id: 200 + state.questions.length,
        position: state.questions.length + 1,
        ...body,
        options: body.options.map(
          (option: { text: string; is_correct: boolean }, i: number) => ({
            id: 300 + i,
            ...option,
          }),
        ),
      };
      state.questions.push(created);
      return json(created, 201);
    },
    "DELETE /api/lessons/5/quiz/questions/101": () => {
      state.questions = state.questions.filter((q) => q.id !== 101);
      return new Response(null, { status: 204 });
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
      <MemoryRouter initialEntries={["/instructor/quizzes/5"]}>
        <Routes>
          <Route
            path="/instructor/quizzes/:lessonId"
            element={<QuizBuilderPage />}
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

// Finds an input, textarea or select by its <label> text, searching inside root.
function findControl(
  label: RegExp,
): HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement {
  for (const labelEl of Array.from(container.querySelectorAll("label"))) {
    if (!label.test(labelEl.textContent ?? "")) continue;
    const control =
      labelEl.querySelector("input, textarea, select") ??
      (labelEl.htmlFor ? document.getElementById(labelEl.htmlFor) : null);
    if (
      control instanceof HTMLInputElement ||
      control instanceof HTMLTextAreaElement ||
      control instanceof HTMLSelectElement
    ) {
      return control;
    }
  }
  throw new Error(`No field labelled ${label}`);
}

function findField(label: RegExp): HTMLInputElement {
  const control = findControl(label);
  if (!(control instanceof HTMLInputElement)) {
    throw new Error(`Field labelled ${label} is not an input`);
  }
  return control;
}

function findSelect(label: RegExp): HTMLSelectElement {
  const control = findControl(label);
  if (!(control instanceof HTMLSelectElement)) {
    throw new Error(`Field labelled ${label} is not a select`);
  }
  return control;
}

function setValue(field: HTMLInputElement, value: string) {
  Object.getOwnPropertyDescriptor(
    HTMLInputElement.prototype,
    "value",
  )?.set?.call(field, value);
  field.dispatchEvent(new Event("input", { bubbles: true }));
}

function setSelect(select: HTMLSelectElement, value: string) {
  Object.getOwnPropertyDescriptor(
    HTMLSelectElement.prototype,
    "value",
  )?.set?.call(select, value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
}

async function toggle(field: HTMLInputElement) {
  await act(async () => {
    field.click();
  });
  await settle();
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

function buttonIn(scope: ParentNode, label: string): HTMLButtonElement {
  const button = Array.from(scope.querySelectorAll("button")).find(
    (el) => el.textContent?.trim() === label,
  );
  if (!button) throw new Error(`No button "${label}"`);
  return button;
}

function buttonWithText(label: string): HTMLButtonElement {
  return buttonIn(container, label);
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

// Fills the add-question form with one question and two option rows.
function fillQuestion(questionText: string, optionA: string, optionB: string) {
  setValue(findField(/question text/i), questionText);
  setValue(findField(/points/i), "1");
  setValue(findField(/option 1 text/i), optionA);
  setValue(findField(/option 2 text/i), optionB);
}

describe("QuizBuilderPage", () => {
  it("loads the settings and lists questions in position order", async () => {
    mockFetch(makeRoutes());
    await renderPage();

    expect(findField(/pass mark/i).value).toBe("60");
    expect(findField(/max attempts/i).value).toBe("");
    expect(findField(/time limit/i).value).toBe("");
    expect(findField(/show correct answers/i).checked).toBe(false);

    expect(text().indexOf("Capital of France?")).toBeGreaterThan(-1);
    expect(text().indexOf("Capital of France?")).toBeLessThan(
      text().indexOf("Largest planet?"),
    );
  });

  it("saves the settings with PUT and the CSRF header", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();

    setValue(findField(/pass mark/i), "70");
    setValue(findField(/max attempts/i), "2");
    setValue(findField(/time limit/i), "15");
    await toggle(findField(/show correct answers/i));
    await submitFormOf(findField(/pass mark/i));

    const init = callFor(fetchMock, "PUT", "/api/lessons/5/quiz");
    expect(header(init, "X-CSRF-Token")).toBe("t");
    expect(JSON.parse(String(init.body))).toEqual({
      pass_percent: 70,
      max_attempts: 2,
      show_answers: true,
      time_limit_minutes: 15,
    });
  });

  it("sends max_attempts as null when the field is left empty", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();

    setValue(findField(/max attempts/i), "2");
    setValue(findField(/max attempts/i), "");
    await submitFormOf(findField(/pass mark/i));

    const init = callFor(fetchMock, "PUT", "/api/lessons/5/quiz");
    expect(JSON.parse(String(init.body)).max_attempts).toBeNull();
  });

  it("adds a single-choice question and drops the empty option rows", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();

    setValue(findField(/question text/i), "Boiling point of water?");
    setSelect(findSelect(/question type/i), "single");
    setValue(findField(/points/i), "1");
    setValue(findField(/option 1 text/i), "A");
    await toggle(findField(/correct 1/i));
    setValue(findField(/option 2 text/i), "B");
    await submitFormOf(findField(/question text/i));

    const init = callFor(fetchMock, "POST", "/api/lessons/5/quiz/questions");
    expect(header(init, "X-CSRF-Token")).toBe("t");
    expect(JSON.parse(String(init.body))).toEqual({
      text: "Boiling point of water?",
      type: "single",
      points: 1,
      options: [
        { text: "A", is_correct: true },
        { text: "B", is_correct: false },
      ],
    });
    expect(text()).toContain("Boiling point of water?");
  });

  it("sends an empty options list for an essay question", async () => {
    const fetchMock = mockFetch(makeRoutes());
    await renderPage();

    setValue(findField(/question text/i), "Explain recursion");
    setSelect(findSelect(/question type/i), "essay");
    setValue(findField(/points/i), "2");
    await submitFormOf(findField(/question text/i));

    const init = callFor(fetchMock, "POST", "/api/lessons/5/quiz/questions");
    expect(JSON.parse(String(init.body))).toEqual({
      text: "Explain recursion",
      type: "essay",
      points: 2,
      options: [],
    });
  });

  it("shows the server validation message in a role=alert element", async () => {
    mockFetch(
      makeRoutes({
        "POST /api/lessons/5/quiz/questions": () =>
          json(
            {
              detail:
                "A single-choice question needs exactly one correct answer",
            },
            422,
          ),
      }),
    );
    await renderPage();

    fillQuestion("Boiling point of water?", "A", "B");
    await submitFormOf(findField(/question text/i));

    const alert = container.querySelector('[role="alert"]');
    expect(alert?.textContent).toContain(
      "A single-choice question needs exactly one correct answer",
    );
  });

  it("deletes a question with DELETE and the CSRF header", async () => {
    const fetchMock = mockFetch(makeRoutes({}, [capital]));
    await renderPage();
    expect(text()).toContain("Capital of France?");

    await act(async () => {
      buttonWithText("Delete").click();
    });
    await settle();

    const init = callFor(
      fetchMock,
      "DELETE",
      "/api/lessons/5/quiz/questions/101",
    );
    expect(header(init, "X-CSRF-Token")).toBe("t");
    expect(text()).not.toContain("Capital of France?");
  });
});
