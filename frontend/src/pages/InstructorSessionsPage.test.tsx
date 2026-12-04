// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import InstructorSessionsPage from "./InstructorSessionsPage";

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const sessions = [
  {
    id: 11,
    title: "Week 1 live",
    starts_at: "2026-11-02T09:00:00+00:00",
    access_days: null,
  },
  {
    id: 12,
    title: "Week 2 live",
    starts_at: "2026-11-09T09:00:00+00:00",
    access_days: 21,
  },
];

let container: HTMLDivElement;
let root: Root;
let patches: { url: string; body: unknown }[];

function mockApi(list = sessions) {
  patches = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      const method = (init?.method ?? "GET").toUpperCase();
      if (method === "GET" && url.pathname === "/api/courses/7/sessions") {
        return json(list);
      }
      if (method === "PATCH" && url.pathname.startsWith("/api/sessions/")) {
        const body = JSON.parse(String(init?.body));
        patches.push({ url: url.pathname, body });
        const current = list.find(
          (s) => `/api/sessions/${s.id}` === url.pathname,
        );
        return json({ ...current, access_days: body.access_days });
      }
      return json({ detail: "No route" }, 404);
    }),
  );
}

async function renderPage() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/instructor/courses/7/sessions"]}>
        <Routes>
          <Route
            path="/instructor/courses/:id/sessions"
            element={<InstructorSessionsPage />}
          />
        </Routes>
      </MemoryRouter>,
    );
  });
}

async function waitFor(check: () => boolean, label: string) {
  for (let i = 0; i < 50; i++) {
    if (check()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(`Timed out waiting for ${label}`);
}

function recordingInput(title: string): HTMLInputElement {
  const found = container.querySelector(
    `input[aria-label="Recording days for ${title}"]`,
  );
  if (!(found instanceof HTMLInputElement))
    throw new Error(`No input for ${title}`);
  return found;
}

function setValue(input: HTMLInputElement, value: string) {
  const setter = Object.getOwnPropertyDescriptor(
    HTMLInputElement.prototype,
    "value",
  )?.set;
  act(() => {
    setter?.call(input, value);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

function saveButton(title: string): HTMLButtonElement {
  const found = container.querySelector(
    `button[aria-label="Save recording days for ${title}"]`,
  );
  if (!(found instanceof HTMLButtonElement)) throw new Error("No save button");
  return found;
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

describe("InstructorSessionsPage recording days", () => {
  it("shows each session's recording days, blank when it uses the course default", async () => {
    mockApi();
    await renderPage();
    await waitFor(() => recordingInput("Week 2 live").value === "21", "values");

    expect(recordingInput("Week 1 live").value).toBe("");
    expect(recordingInput("Week 2 live").value).toBe("21");
  });

  it("saves a session's recording days with PATCH", async () => {
    mockApi();
    await renderPage();
    await waitFor(
      () => container.textContent?.includes("Week 1 live") ?? false,
      "list",
    );

    setValue(recordingInput("Week 1 live"), "14");
    await act(async () => saveButton("Week 1 live").click());
    await waitFor(() => patches.length === 1, "patch");

    expect(patches[0]).toEqual({
      url: "/api/sessions/11",
      body: { access_days: 14 },
    });
  });

  it("clears a session's recording days to use the course default", async () => {
    mockApi();
    await renderPage();
    await waitFor(() => recordingInput("Week 2 live").value === "21", "values");

    setValue(recordingInput("Week 2 live"), "");
    await act(async () => saveButton("Week 2 live").click());
    await waitFor(() => patches.length === 1, "patch");

    expect(patches[0].body).toEqual({ access_days: null });
  });

  it("shows the server message when the value is out of range", async () => {
    mockApi();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        if ((init?.method ?? "GET") === "PATCH") {
          return json(
            { detail: "Recording access must be between 1 and 365 days" },
            422,
          );
        }
        return json(sessions);
      }),
    );
    await renderPage();
    await waitFor(
      () => container.textContent?.includes("Week 1 live") ?? false,
      "list",
    );

    setValue(recordingInput("Week 1 live"), "400");
    await act(async () => saveButton("Week 1 live").click());
    await waitFor(
      () => (container.textContent ?? "").includes("between 1 and 365"),
      "error",
    );
  });
});
