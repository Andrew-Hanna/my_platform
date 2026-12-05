// H6.5: browser error tracking is off without a DSN; reset and invite tokens never reach the report.
import { describe, expect, it, vi } from "vitest";

const { init } = vi.hoisted(() => ({ init: vi.fn() }));
vi.mock("@sentry/react", () => ({ init }));

import { redactUrl, startErrorTracking } from "./errorTracking";

describe("browser error tracking (H6.5)", () => {
  it("does nothing without a DSN", () => {
    init.mockClear();

    expect(startErrorTracking(undefined, "production")).toBe(false);
    expect(init).not.toHaveBeenCalled();
  });

  it("starts with the DSN and the environment name when a DSN is set", () => {
    init.mockClear();

    expect(
      startErrorTracking(
        "https://key@example.ingest.sentry.test/2",
        "production",
      ),
    ).toBe(true);
    expect(init).toHaveBeenCalledWith(
      expect.objectContaining({
        dsn: "https://key@example.ingest.sentry.test/2",
        environment: "production",
      }),
    );
  });

  it("replaces reset and invite tokens in URLs", () => {
    expect(redactUrl("https://lms.example.test/reset-password/abc123XYZ")).toBe(
      "https://lms.example.test/reset-password/[token]",
    );
    expect(redactUrl("https://lms.example.test/invite/secret-token?x=1")).toBe(
      "https://lms.example.test/invite/[token]?x=1",
    );
  });

  it("leaves ordinary URLs alone", () => {
    expect(redactUrl("https://lms.example.test/courses/5")).toBe(
      "https://lms.example.test/courses/5",
    );
  });
});
