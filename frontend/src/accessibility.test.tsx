// @vitest-environment jsdom
import axe from "axe-core";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "./lib/auth";
import ForgotPasswordPage from "./pages/ForgotPasswordPage";
import LoginPage from "./pages/LoginPage";
import ResetPasswordPage from "./pages/ResetPasswordPage";

// H6.8: automated accessibility checks with axe on the screens a learner sees before signing in.
// jsdom cannot measure colour contrast reliably, so that rule is off here and checked by hand.
// Only critical and serious problems fail the test; the full list is printed when one fails.

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  // The auth provider asks the server who is signed in; a 401 means nobody is.
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async () =>
        new Response(JSON.stringify({ detail: "Not logged in" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
    ),
  );
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

async function render(path: string, pattern: string) {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <Routes>
            <Route path={pattern} element={<PageUnderTest path={pattern} />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>,
    );
  });
}

function PageUnderTest({ path }: { path: string }) {
  if (path === "/login") return <LoginPage />;
  if (path === "/forgot-password") return <ForgotPasswordPage />;
  return <ResetPasswordPage />;
}

async function seriousProblems() {
  const results = await axe.run(container, {
    rules: { "color-contrast": { enabled: false } },
  });
  return results.violations.filter(
    (v) => v.impact === "critical" || v.impact === "serious",
  );
}

describe("accessibility of public screens (H6.8)", () => {
  it("login screen has no critical or serious axe problems", async () => {
    await render("/login", "/login");

    const problems = await seriousProblems();

    expect(problems.map((p) => `${p.id}: ${p.help}`)).toEqual([]);
  });

  it("forgot-password screen has no critical or serious axe problems", async () => {
    await render("/forgot-password", "/forgot-password");

    const problems = await seriousProblems();

    expect(problems.map((p) => `${p.id}: ${p.help}`)).toEqual([]);
  });

  it("reset-password screen has no critical or serious axe problems", async () => {
    await render("/reset-password/abc", "/reset-password/:token");

    const problems = await seriousProblems();

    expect(problems.map((p) => `${p.id}: ${p.help}`)).toEqual([]);
  });
});

describe("the accessibility check itself (control)", () => {
  it("flags an image with no text alternative, so a passing result means something", async () => {
    await act(async () => {
      root.render(<img src="/logo.png" />);
    });

    const problems = await seriousProblems();

    expect(problems.map((p) => p.id)).toContain("image-alt");
  });
});
