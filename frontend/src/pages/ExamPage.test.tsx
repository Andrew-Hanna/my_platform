// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ExamPage from "./ExamPage";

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

// Student view of the questions: no is_correct flags.
const single = {
  id: 101,
  text: "Capital of France?",
  type: "single",
  points: 1,
  position: 1,
  options: [
    { id: 11, text: "Paris" },
    { id: 12, text: "Rome" },
  ],
};
const multiple = {
  id: 102,
  text: "Pick the even numbers",
  type: "multiple",
  points: 1,
  position: 2,
  options: [
    { id: 13, text: "2" },
    { id: 14, text: "3" },
    { id: 15, text: "4" },
  ],
};
const trueFalse = {
  id: 103,
  text: "The sun orbits the earth",
  type: "true_false",
  points: 1,
  position: 3,
  options: [
    { id: 16, text: "True" },
    { id: 17, text: "False" },
  ],
};
const essay = {
  id: 104,
  text: "Explain recursion",
  type: "essay",
  points: 1,
  position: 4,
  options: [],
};

const quiz = {
  id: 9,
  lesson_id: 5,
  pass_percent: 50,
  max_attempts: 3,
  show_answers: false,
  time_limit_minutes: null,
  total_points: 4,
  questions: [single, multiple, trueFalse, essay],
};

function attempt(overrides: Record<string, unknown> = {}) {
  return {
    id: 31,
    status: "in_progress",
    deadline: null,
    questions: [single, multiple, trueFalse, essay],
    answers: [],
    result: {
      auto_score: null,
      manual_score: null,
      total_points: 4,
      status: "in_progress",
      result: "pending",
      percent: null,
    },
    ...overrides,
  };
}

function submitted(
  result: "passed" | "failed" | "partial",
  percent: number | null,
) {
  return {
    id: 31,
    status: "submitted",
    result: {
      auto_score: 2,
      manual_score: null,
      total_points: 4,
      status: "submitted",
      result,
      percent,
    },
  };
}

function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/lessons/5/quiz": () => json(quiz),
    "POST /api/lessons/5/attempts": () => json(attempt(), 201),
    "PUT /api/attempts/31/answers": () => json(attempt()),
    "POST /api/attempts/31/answers/104/file": () =>
      json({ question_id: 104, file_name: "notes.pdf" }),
    "POST /api/attempts/31/submit": () => json(submitted("passed", 100)),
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

// Advances the fake clock so pending promises and timers run. Used only by the timer tests.
async function settleFake() {
  await act(async () => {
    for (let i = 0; i < 5; i++) {
      await vi.advanceTimersByTimeAsync(0);
    }
  });
}

async function mount() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/quizzes/5"]}>
        <Routes>
          <Route path="/quizzes/:lessonId" element={<ExamPage />} />
        </Routes>
      </MemoryRouter>,
    );
  });
}

async function renderPage() {
  await mount();
  await settle();
}

function text(): string {
  return container.textContent ?? "";
}

function buttonWithText(label: string): HTMLButtonElement {
  const button = Array.from(container.querySelectorAll("button")).find(
    (el) => el.textContent?.trim() === label,
  );
  if (!button) throw new Error(`No button "${label}"`);
  return button;
}

async function startQuiz() {
  await act(async () => {
    buttonWithText("Start quiz").click();
  });
  await settle();
}

// Finds the radio or checkbox whose <label> text is exactly the option text.
function optionInput(label: string): HTMLInputElement {
  const labelEl = Array.from(container.querySelectorAll("label")).find(
    (el) => el.textContent?.trim() === label,
  );
  const input =
    labelEl?.querySelector("input") ??
    (labelEl?.htmlFor ? document.getElementById(labelEl.htmlFor) : null);
  if (!(input instanceof HTMLInputElement)) {
    throw new Error(`No input for option "${label}"`);
  }
  return input;
}

async function choose(label: string) {
  await act(async () => {
    optionInput(label).click();
  });
  await settle();
}

function essayTextarea(): HTMLTextAreaElement {
  const textarea = container.querySelector("textarea");
  if (!textarea) throw new Error("No essay textarea");
  return textarea;
}

function setTextarea(field: HTMLTextAreaElement, value: string) {
  Object.getOwnPropertyDescriptor(
    HTMLTextAreaElement.prototype,
    "value",
  )?.set?.call(field, value);
  field.dispatchEvent(new Event("input", { bubbles: true }));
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
  vi.useRealTimers();
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

describe("ExamPage", () => {
  it("shows each question type with the matching input after starting the attempt", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();

    expect(buttonWithText("Start quiz")).toBeTruthy();
    await startQuiz();

    expect(callFor(fetchMock, "POST", "/api/lessons/5/attempts")).toBeDefined();
    expect(text()).toContain("Capital of France?");
    expect(text()).toContain("Pick the even numbers");
    expect(text()).toContain("The sun orbits the earth");
    expect(text()).toContain("Explain recursion");

    expect(optionInput("Paris").type).toBe("radio");
    expect(optionInput("2").type).toBe("checkbox");
    expect(optionInput("True").type).toBe("radio");

    expect(essayTextarea()).toBeInstanceOf(HTMLTextAreaElement);
    const files = fileInputs();
    expect(files).toHaveLength(1);
    expect(files[0].getAttribute("accept")).toContain("application/pdf");
    expect(files[0].getAttribute("accept")).toContain("image/png");
  });

  it("saves choice answers and essay text with PUT and the CSRF header", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();
    await startQuiz();

    await choose("Paris");
    await choose("2");
    await choose("4");
    await choose("True");
    await act(async () => {
      setTextarea(essayTextarea(), "Recursion calls itself.");
    });
    await settle();

    await act(async () => {
      buttonWithText("Save answers").click();
    });
    await settle();

    const init = callFor(fetchMock, "PUT", "/api/attempts/31/answers");
    expect(header(init, "X-CSRF-Token")).toBe("t");
    const body = JSON.parse(String(init.body));
    expect(body.answers).toHaveLength(4);
    expect(body.answers).toEqual(
      expect.arrayContaining([
        { question_id: 101, option_ids: [11] },
        { question_id: 102, option_ids: [13, 15] },
        { question_id: 103, option_ids: [16] },
        { question_id: 104, text: "Recursion calls itself." },
      ]),
    );
  });

  it("uploads a chosen essay PDF as FormData field 'file' and shows the file name", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();
    await startQuiz();

    await chooseFile(
      fileInputs()[0],
      new File(["%PDF-1.4"], "notes.pdf", { type: "application/pdf" }),
    );

    const init = callFor(
      fetchMock,
      "POST",
      "/api/attempts/31/answers/104/file",
    );
    expect(init.body).toBeInstanceOf(FormData);
    const sent = (init.body as FormData).get("file") as File;
    expect(sent.name).toBe("notes.pdf");
    expect(header(init, "X-CSRF-Token")).toBe("t");
    expect(text()).toContain("notes.pdf");
  });

  it("shows the server message when an essay file is refused with 415", async () => {
    mockFetch(
      routes({
        "POST /api/attempts/31/answers/104/file": () =>
          json({ detail: "Only PDF or image files are allowed" }, 415),
      }),
    );
    await renderPage();
    await startQuiz();

    await chooseFile(
      fileInputs()[0],
      new File(["hello"], "notes.docx", {
        type: "application/msword",
      }),
    );

    expect(text()).toContain("Only PDF or image files are allowed");
  });

  it("submits and shows Passed with the percentage for a passed attempt", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();
    await startQuiz();

    await act(async () => {
      buttonWithText("Submit").click();
    });
    await settle();

    callFor(fetchMock, "POST", "/api/attempts/31/submit");
    expect(text()).toContain("Passed");
    expect(text()).toMatch(/100%/);
  });

  it("shows Not passed for a failed attempt", async () => {
    mockFetch(
      routes({
        "POST /api/attempts/31/submit": () => json(submitted("failed", 25)),
      }),
    );
    await renderPage();
    await startQuiz();

    await act(async () => {
      buttonWithText("Submit").click();
    });
    await settle();

    expect(text()).toContain("Not passed");
  });

  it("tells the student to wait for the teacher when the attempt is partial", async () => {
    mockFetch(
      routes({
        "POST /api/attempts/31/submit": () => json(submitted("partial", null)),
      }),
    );
    await renderPage();
    await startQuiz();

    await act(async () => {
      buttonWithText("Submit").click();
    });
    await settle();

    expect(text()).toContain("waiting for your teacher");
    expect(text()).not.toContain("Passed");
    expect(text()).not.toContain("Not passed");
  });

  it("shows Time is up and the stored result when submit comes after the deadline", async () => {
    const fetchMock = mockFetch(
      routes({
        "POST /api/attempts/31/submit": () =>
          json({ detail: "Time is up" }, 409),
        "GET /api/attempts/31": () => json(submitted("passed", 100)),
      }),
    );
    await renderPage();
    await startQuiz();

    await act(async () => {
      buttonWithText("Submit").click();
    });
    await settle();

    expect(text()).toContain("Time is up");
    callFor(fetchMock, "GET", "/api/attempts/31");
    expect(text()).toContain("Passed");
    expect(text()).toMatch(/100%/);
  });

  it("still shows the questions when starting returns 200 for an existing open attempt", async () => {
    mockFetch(
      routes({
        "POST /api/lessons/5/attempts": () => json(attempt(), 200),
      }),
    );
    await renderPage();
    await startQuiz();

    expect(text()).toContain("Explain recursion");
    expect(optionInput("Paris").type).toBe("radio");
  });

  it("shows 'This quiz is not available' when the quiz request returns 404", async () => {
    mockFetch(
      routes({
        "GET /api/lessons/5/quiz": () => json({ detail: "Not found" }, 404),
      }),
    );
    await renderPage();

    expect(text()).toContain("This quiz is not available");
  });
});

// Timer tests: the attempt deadline is 10 minutes after a fixed fake "now".
const BASE_TIME = new Date("2026-11-28T12:00:00Z");

async function startTimedQuiz() {
  vi.useFakeTimers({ now: BASE_TIME });
  const deadline = new Date(BASE_TIME.getTime() + 10 * 60_000).toISOString();
  mockFetch(
    routes({
      "POST /api/lessons/5/attempts": () => json(attempt({ deadline }), 201),
    }),
  );
  await mount();
  await settleFake();
  await act(async () => {
    buttonWithText("Start quiz").click();
  });
  await settleFake();
}

function statusText(): string {
  return container.querySelector('[role="status"]')?.textContent ?? "";
}

describe("ExamPage timer", () => {
  it("shows Time left counting down as mm:ss from the attempt deadline", async () => {
    await startTimedQuiz();

    expect(text()).toContain("Time left");

    await act(async () => {
      vi.advanceTimersByTime(9 * 60_000 + 30_000);
    });

    expect(text()).toMatch(/0?0:30/);
  });

  it("shows a 'minute left' warning once 60 seconds or fewer remain", async () => {
    await startTimedQuiz();

    await act(async () => {
      vi.advanceTimersByTime(5 * 60_000);
    });
    expect(statusText()).not.toMatch(/minute left/);

    await act(async () => {
      vi.advanceTimersByTime(4 * 60_000 + 1_000);
    });
    expect(statusText()).toMatch(/1 minute left/);
  });
});
