import React, { useId } from "react";
import { MAX_CHARS, PRIVACY_NOTICE } from "../lib/constants.js";
import { Button, Spinner, inputClass } from "./ui.jsx";
import { SlowNotice } from "./SlowNotice.jsx";

/** Example requests. They are only typed into the box; the result comes from a real analysis. */
export const EXAMPLES = [
  ["Bakery website", "Build a bakery website with login, payment and order tracking. It should look modern. Budget ₹50,000. Deliver by 25 January 2027. No mobile app is needed."],
  ["Clinic, in Hinglish", "Clinic ke liye website banani hai jisme login, appointment booking aur reports ho. Payment nahi chahiye. Budget 80,000 hai. Shayad chat bhi chahiye."],
];

/** Characters as the backend counts them (code points), not UTF-16 units. */
export const countChars = (text) => Array.from(text).length;

export function InputForm({ text, onTextChange, onSubmit, onLocalSubmit, onSample, onCancel, loading }) {
  const id = useId();
  const count = countChars(text);
  const over = count > MAX_CHARS;
  const blank = text.trim().length === 0;
  const disabled = loading || over || blank;

  // Ctrl/Cmd+Enter submits from the textarea, as in most chat and email tools.
  const onKeyDown = (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit(e);
  };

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
        onKeyDown={onKeyDown}
        disabled={loading}
        aria-describedby={`${id}-privacy ${id}-count`}
        aria-invalid={over}
        placeholder="e.g. Build a modern website with login functionality and an admin dashboard. Complete it ASAP."
        className={`${inputClass} mt-3 min-h-[12rem] resize-y leading-relaxed ${over ? "!border-rose-500" : ""}`}
      />
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-sm">
        <p id={`${id}-count`} className={over ? "font-medium text-rose-700" : "text-slate-600"} aria-live="polite">
          {count.toLocaleString("en-US")} / {MAX_CHARS.toLocaleString("en-US")} characters
          {over ? ` \u2014 ${(count - MAX_CHARS).toLocaleString("en-US")} too many` : ""}
        </p>
        <p className="text-slate-500">AI mode sends text to the configured provider; local rules mode requires no provider.</p>
      </div>

      <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center sm:gap-3">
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
      {!loading ? (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          <span className="text-slate-600">Or fill in an example to analyse:</span>
          {EXAMPLES.map(([name, value]) => <Button key={name} variant="ghost" className="border border-slate-200" onClick={() => onTextChange(value)}>{name}</Button>)}
        </div>
      ) : null}
      {blank && !loading ? <p className="mt-2 text-sm text-slate-600">Paste or type a request to enable analysis, or load the sample to try it.</p> : null}
      {!disabled ? <p className="mt-2 hidden text-xs text-slate-600 sm:block">Tip: press Ctrl+Enter (&#8984;+Enter on Mac) to analyse.</p> : null}
      <p className="mt-3 text-xs text-slate-600">Local rules mode has limited language and pattern coverage. It does not use an LLM and never silently replaces AI analysis.</p>
      {loading ? (
        <p role="status" className="mt-3 text-sm text-slate-600">
          Analysing the request and verifying every quote &mdash; AI analysis often takes 10&ndash;30 seconds.
        </p>
      ) : null}
      <SlowNotice active={loading} />
    </form>
  );
}
