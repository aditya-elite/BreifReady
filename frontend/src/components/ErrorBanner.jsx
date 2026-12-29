import React from "react";
import { Button } from "./ui.jsx";

const TITLES = {
  invalid_input: "Check your request text",
  rate_limit: "Too many requests",
  timeout: "The analysis timed out",
  provider_unavailable: "Analysis service unavailable",
  invalid_model_output: "The analysis couldn\u2019t be validated",
  network: "Can\u2019t reach the server",
  internal: "Something went wrong",
};

const HINTS = {
  invalid_input: "Edit the text and try again.",
  invalid_model_output: "No partial or unverified result is shown.",
};

export function ErrorBanner({ error, onRetry, onLocal, onDismiss, busy = false }) {
  if (!error) return null;
  const title = TITLES[error.kind] ?? TITLES.internal;
  const wait =
    error.kind === "rate_limit" && error.retryAfterSeconds
      ? ` Try again in about ${error.retryAfterSeconds} second${error.retryAfterSeconds === 1 ? "" : "s"}.`
      : "";
  return (
    <div role="alert" data-error-kind={error.kind} className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-rose-900">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-semibold">
            <span aria-hidden="true">{"\u26A0 "}</span>
            {title}
          </p>
          <p className="mt-1 text-sm">
            {error.message}
            {wait}
          </p>
          <p className="mt-1 text-sm text-rose-800">Your text has been kept.</p>
          {HINTS[error.kind] ? <p className="mt-1 text-sm text-rose-800">{HINTS[error.kind]}</p> : null}
        </div>
        <div className="flex flex-wrap gap-2">
          {error.retryable && onRetry ? (
            <Button variant="primary" onClick={onRetry} disabled={busy}>
              Retry
            </Button>
          ) : null}
          {onLocal ? (
            <Button onClick={onLocal} disabled={busy}>
              Use rule-based analysis instead
            </Button>
          ) : null}
          {onDismiss ? (
            <Button variant="ghost" onClick={onDismiss}>
              Dismiss
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
