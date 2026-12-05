// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../lib/auth";
import ProfilePage from "./ProfilePage";

// H6.7: the profile page links to the student's own data export.
let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response("{}", { status: 401 })),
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

describe("profile page data download", () => {
  it("offers a download link to the export endpoint", async () => {
    await act(async () => {
      root.render(
        <MemoryRouter>
          <AuthProvider>
            <ProfilePage />
          </AuthProvider>
        </MemoryRouter>,
      );
    });

    const link = container.querySelector('a[href="/api/me/export"]');

    expect(link).not.toBeNull();
    expect(link?.textContent).toBe("Download my data");
    expect(link?.hasAttribute("download")).toBe(true);
  });
});
