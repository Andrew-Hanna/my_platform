// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../lib/auth";
import NavBar from "./NavBar";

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

function user(role: string) {
  return { id: 1, name: "Ada", email: "ada@example.com", role };
}

const loggedOut = () => json({ detail: "Please log in" }, 401);

function routes(overrides: Record<string, Handler> = {}) {
  return {
    "GET /api/auth/me": loggedOut,
    "GET /api/auth/csrf": () => json({ csrf_token: "t" }),
    "POST /api/auth/logout": () => new Response(null, { status: 204 }),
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

async function renderApp() {
  await act(async () => {
    root.render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/courses"]}>
          <NavBar />
          <Routes>
            <Route path="/courses" element={<p>Catalog page</p>} />
            <Route path="/login" element={<p>Login page</p>} />
            <Route path="/" element={<p>Home</p>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    );
  });
  await settle();
}

function text(): string {
  return container.textContent ?? "";
}

function navElement(): HTMLElement | null {
  return container.querySelector('nav[aria-label="Main"]');
}

function navLinkLabels(): string[] {
  const nav = navElement();
  if (!nav) return [];
  return Array.from(nav.querySelectorAll("a")).map(
    (link) => link.textContent?.trim() ?? "",
  );
}

function buttonByText(label: string): HTMLButtonElement | undefined {
  return Array.from(container.querySelectorAll("button")).find(
    (button) => button.textContent?.trim() === label,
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

describe("NavBar", () => {
  it("renders the nav with aria-label Main", async () => {
    mockFetch(routes({ "GET /api/auth/me": () => json(user("student")) }));

    await renderApp();

    expect(navElement()).not.toBeNull();
  });

  it("shows a student My booklets and not Course editor", async () => {
    mockFetch(routes({ "GET /api/auth/me": () => json(user("student")) }));

    await renderApp();

    const labels = navLinkLabels();
    expect(labels).toContain("My booklets");
    expect(labels).not.toContain("Course editor");
  });

  it("shows an instructor Course editor, Booklets and Profile", async () => {
    mockFetch(routes({ "GET /api/auth/me": () => json(user("instructor")) }));

    await renderApp();

    const labels = navLinkLabels();
    expect(labels).toContain("Course editor");
    expect(labels).toContain("Booklets");
    expect(labels).toContain("Profile");
  });

  it("shows a visitor Log in, no Log out button and no Profile link", async () => {
    mockFetch(routes());

    await renderApp();

    const labels = navLinkLabels();
    expect(labels).toContain("Log in");
    expect(labels).not.toContain("Profile");
    expect(buttonByText("Log out")).toBeUndefined();
  });

  it("logs out with the CSRF header and then shows the login page", async () => {
    const fetchMock = mockFetch(
      routes({ "GET /api/auth/me": () => json(user("student")) }),
    );

    await renderApp();

    const logoutButton = buttonByText("Log out");
    expect(logoutButton).toBeDefined();
    await act(async () => {
      logoutButton?.click();
    });
    await settle();

    const logoutCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input) === "/api/auth/logout" &&
        (init?.method ?? "GET").toUpperCase() === "POST",
    );
    expect(logoutCall).toBeDefined();
    const headers = new Headers(logoutCall?.[1]?.headers);
    expect(headers.get("X-CSRF-Token")).toBe("t");
    expect(text()).toContain("Login page");
  });
});
