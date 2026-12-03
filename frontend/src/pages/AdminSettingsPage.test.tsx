// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminSettingsPage from "./AdminSettingsPage";

type Handler = (init?: RequestInit, url?: URL) => Response;
type FetchMock = ReturnType<typeof mockFetch>;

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

function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "GET /api/admin/settings": () =>
      json({ recording_access_days: 7, invite_days: 3 }),
    "PUT /api/admin/settings": (init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
      return json(body);
    },
    ...overrides,
  };
}

let container: HTMLDivElement;
let root: Root;

async function renderPage() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/admin/settings"]}>
        <Routes>
          <Route path="/admin/settings" element={<AdminSettingsPage />} />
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

// Finds an input by the text of its <label>, searching inside the container.
function findField(label: RegExp): HTMLInputElement {
  for (const labelEl of Array.from(container.querySelectorAll("label"))) {
    if (!label.test(labelEl.textContent ?? "")) continue;
    const control =
      labelEl.querySelector("input") ??
      (labelEl.htmlFor ? document.getElementById(labelEl.htmlFor) : null);
    if (control instanceof HTMLInputElement) return control;
  }
  throw new Error(`No field labelled ${label}`);
}

function setValue(field: HTMLInputElement, value: string) {
  Object.getOwnPropertyDescriptor(
    HTMLInputElement.prototype,
    "value",
  )?.set?.call(field, value);
  field.dispatchEvent(new Event("input", { bubbles: true }));
}

// The save button, whatever its exact wording ("Save", "Save settings", ...).
function saveButton(): HTMLButtonElement {
  const button = Array.from(container.querySelectorAll("button")).find((el) =>
    /save/i.test(el.textContent ?? ""),
  );
  if (!button) throw new Error("No save button");
  return button;
}

function callFor(
  fetchMock: FetchMock,
  method: string,
  pathname: string,
): RequestInit {
  const call = fetchMock.mock.calls.find(([input, init]) => {
    const url = new URL(String(input), "http://localhost");
    return (
      url.pathname === pathname &&
      (init?.method ?? "GET").toUpperCase() === method
    );
  });
  if (!call) throw new Error(`No ${method} ${pathname} call`);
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

describe("AdminSettingsPage", () => {
  it("loads the saved recording access days and invite days into their inputs", async () => {
    mockFetch(routes());
    await renderPage();
    await waitFor(
      () => findField(/recording/i).value === "7",
      "recording access days",
    );

    expect(findField(/recording/i).value).toBe("7");
    expect(findField(/invite/i).value).toBe("3");
  });

  it("saving PUTs both values as numbers", async () => {
    const fetchMock = mockFetch(routes());
    await renderPage();
    await waitFor(() => findField(/recording/i).value === "7", "loaded values");

    await act(async () => {
      setValue(findField(/recording/i), "14");
    });
    await act(async () => {
      saveButton().click();
    });
    await waitFor(
      () =>
        fetchMock.mock.calls.some(
          ([input, init]) =>
            new URL(String(input), "http://localhost").pathname ===
              "/api/admin/settings" && init?.method === "PUT",
        ),
      "PUT call",
    );

    const init = callFor(fetchMock, "PUT", "/api/admin/settings");
    expect(header(init, "X-CSRF-Token")).toBe("t");
    expect(JSON.parse(String(init.body))).toEqual({
      recording_access_days: 14,
      invite_days: 3,
    });
  });

  it("shows the server message when the save is refused with 422", async () => {
    mockFetch(
      routes({
        "PUT /api/admin/settings": () =>
          json(
            { detail: "Recording access must be between 1 and 365 days" },
            422,
          ),
      }),
    );
    await renderPage();
    await waitFor(() => findField(/recording/i).value === "7", "loaded values");

    await act(async () => {
      setValue(findField(/recording/i), "0");
    });
    await act(async () => {
      saveButton().click();
    });
    await waitFor(
      () => text().includes("Recording access must be between 1 and 365 days"),
      "422 message",
    );

    expect(text()).toContain("Recording access must be between 1 and 365 days");
  });
});
