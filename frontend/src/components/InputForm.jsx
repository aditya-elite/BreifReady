import React, { useId } from "react";
import { MAX_CHARS, PRIVACY_NOTICE } from "../lib/constants.js";
import { Button, Spinner, inputClass } from "./ui.jsx";

/** Characters as the backend counts them (code points), not UTF-16 units. */
export const countChars = (text) => Array.from(text).length;

export function InputForm({ text, onTextChange, onSubmit, onLocalSubmit, onSample, onCancel, loading }) {
  const id = useId();
  const count = countChars(text);
  const over = count > MAX_CHARS;
  const blank = text.trim().length === 0;
  const disabled = loading || over || blank;

  const submit = (e) => {
    e.preventDefault();
    if (!disabled) onSubmit();
  };

  return (
    <form onSubmit={submit} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6" aria-busy={loading}>
      <label htmlFor={`${id}-text`} className="block text-base font-semibold text-slate-900">
        Paste the client&rsquo;s request
      </label>
      <p id={`${id}-privacy`} className="mt-1 flex items-start gap-2 text-sm text-amber-900">
        <span aria-hidden="true">{"\uD83D\uDD12"}</span>
        <span>{PRIVACY_NOTICE}</span>
      </p>
      <textarea
        id={`${id}-text`}
        value={text}
        onChange={(e) => onTextChange(e.target.value)}
        rows={10}
        disabled={loading}
        aria-describedby={`${id}-privacy ${id}-count`}
        aria-invalid={over}
        placeholder="e.g. Build a modern website with login functionality and an admin dashboard. Complete it ASAP."
        className={`${inputClass} mt-3 min-h-[12rem] resize-y leading-relaxed ${over ? "border-rose-500" : ""}`}
      />
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-sm">
        <p id={`${id}-count`} className={over ? "font-medium text-rose-700" : "text-slate-600"} aria-live="polite">
          {count.toLocaleString("en-US")} / {MAX_CHARS.toLocaleString("en-US")} characters
          {over ? ` \u2014 ${(count - MAX_CHARS).toLocaleString("en-US")} too many` : ""}
        </p>
        <p className="text-slate-500">AI mode sends text to the configured provider; local rules mode requires no provider.</p>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button type="submit" variant="primary" disabled={disabled}>
          {loading ? (
            <>
              <Spinner />
              Analysing&hellip;
            </>
          ) : (
            "Analyse Request"
          )}
        </Button>
        {onLocalSubmit&&<Button onClick={onLocalSubmit} disabled={disabled}>Analyse locally (no API key)</Button>}
        <Button onClick={onSample} disabled={loading}>
          Load Sample Request
        </Button>
        {loading ? (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        ) : null}
      </div>
      <p className="mt-3 text-xs text-slate-600">Local rules mode has limited language and pattern coverage. It does not use an LLM and never silently replaces AI analysis.</p>
      {loading ? (
        <p role="status" className="mt-3 text-sm text-slate-600">
          Analysing the request and verifying every quote &mdash; this usually takes 10&ndash;30 seconds.
        </p>
      ) : null}
    </form>
  );
}
