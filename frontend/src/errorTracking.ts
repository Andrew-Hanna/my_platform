import * as Sentry from "@sentry/react";

// Replace the token in the path of reset and invite links, so it never reaches a report.
export function redactUrl(url: string): string {
  return url.replace(/(\/(?:reset-password|invite)\/)[^/?#]+/, "$1[token]");
}

// Turns error tracking on only when a DSN is configured. Returns true when it is on.
export function startErrorTracking(
  dsn: string | undefined,
  environment: string,
): boolean {
  if (!dsn) return false;
  Sentry.init({
    dsn,
    environment,
    beforeSend(event) {
      if (event.request?.url) event.request.url = redactUrl(event.request.url);
      return event;
    },
  });
  return true;
}
