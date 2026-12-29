import React, { useEffect, useMemo, useRef } from "react";
import { buildSegments, isHighlightable } from "../lib/highlight.js";
import { Badge, Panel } from "./ui.jsx";

const MARK_BASE =
  "cursor-pointer rounded-sm px-0.5 border-b-2 transition-colors focus-visible:outline-indigo-600";
const MARK_STYLES = {
  CONFIRMED: "bg-emerald-100 border-emerald-600 hover:bg-emerald-200",
  EXCLUDED: "bg-slate-200 border-dotted border-slate-600 hover:bg-slate-300",
  UNCLEAR: "bg-amber-100 border-dashed border-amber-600 hover:bg-amber-200",
};
const MARK_LABELS = { CONFIRMED: "Confirmed", UNCLEAR: "Unclear", EXCLUDED: "Excluded" };
const MARK_FOCUSED = "ring-2 ring-indigo-500 ring-offset-1 !bg-indigo-100";

/**
 * Panel A. Renders the ORIGINAL text unmodified (as React text nodes only) and wraps verified,
 * self-checked spans. Overlaps are handled by cutting the text at every span boundary: each
 * piece is coloured by its innermost covering span and clicking it selects that requirement.
 */
export function RequestHighlighter({ text, requirements, focusedId, pinnedId, onSelect, onHover, activeSpan = null }) {
  const containerRef = useRef(null);
  const segments = useMemo(() => buildSegments(text, requirements, activeSpan), [text, requirements, activeSpan]);
  const byId = useMemo(() => new Map(requirements.map((r) => [r.id, r])), [requirements]);

  const skipped = useMemo(() => {
    let n = 0;
    for (const r of requirements) {
      if (r.status === "MISSING") continue;
      for (const ev of r.evidence ?? []) if (!isHighlightable(text, ev.backend)) n += 1;
    }
    return n;
  }, [text, requirements]);

  // Bring the pinned requirement's highlight into view (click / keyboard only, not hover).
  useEffect(() => {
    if (!pinnedId || !containerRef.current) return;
    const el = [...containerRef.current.querySelectorAll("[data-covers]")].find((n) =>
      n.getAttribute("data-covers").split(" ").includes(pinnedId),
    );
    el?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  }, [pinnedId]);

  // Clicking an evidence quote scrolls its exact occurrence into view.
  useEffect(() => {
    if (!activeSpan || !containerRef.current) return;
    containerRef.current.querySelector("[data-active='true']")?.scrollIntoView?.({ block: "center", behavior: "smooth" });
  }, [activeSpan]);

  return (
    <Panel
      id="panel-request"
      title="Original request"
      subtitle="Highlights show where each item was found. Select one to see its requirement."
    >
      <div
        ref={containerRef}
        data-testid="request-text"
        className="max-h-[28rem] overflow-auto whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-slate-50 p-3 text-[0.95rem] leading-7 text-slate-900"
      >
        {segments.map((seg) => {
          if (!seg.top) {
            if (!seg.active) return <React.Fragment key={seg.from}>{seg.text}</React.Fragment>;
            return (
              <mark key={seg.from} data-active="true" className="rounded-sm bg-indigo-200 px-0.5 ring-2 ring-indigo-600">
                {seg.text}
              </mark>
            );
          }
          const req = byId.get(seg.top.reqId);
          const ids = seg.covering.map((s) => s.reqId);
          const focused = focusedId != null && ids.includes(focusedId);
          const select = () => onSelect(seg.top.reqId);
          return (
            <mark
              key={seg.from}
              role="button"
              tabIndex={0}
              data-covers={[...new Set(ids)].join(" ")}
              data-status={seg.top.status}
              data-focused={focused ? "true" : undefined}
              data-active={seg.active ? "true" : undefined}
              aria-pressed={pinnedId != null && ids.includes(pinnedId)}
              aria-label={`${MARK_LABELS[seg.top.status]}: ${req?.title ?? seg.top.reqId}`}
              title={`${MARK_LABELS[seg.top.status]}: ${req?.title ?? ""}`}
              className={`${MARK_BASE} ${MARK_STYLES[seg.top.status]} ${focused || seg.active ? MARK_FOCUSED : ""} ${
                seg.covering.length > 1 ? "outline outline-1 outline-slate-400" : ""
              }`}
              onClick={select}
              onMouseEnter={() => onHover?.(seg.top.reqId)}
              onMouseLeave={() => onHover?.(null)}
              onFocus={() => onHover?.(seg.top.reqId)}
              onBlur={() => onHover?.(null)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  select();
                }
              }}
            >
              {seg.text}
            </mark>
          );
        })}
      </div>

      <ul className="mt-3 flex flex-wrap items-center gap-2 text-xs" aria-label="Highlight legend">
        <li>
          <Badge tone="emerald" icon={"\u2713"}>
            Confirmed &middot; solid underline
          </Badge>
        </li>
        <li>
          <Badge tone="amber" icon="?">
            Unclear &middot; dashed underline
          </Badge>
        </li>
        {requirements.some((r) => r.is_exclusion) && (
          <li>
            <Badge tone="slate" icon={"\u2212"}>
              Excluded &middot; dotted underline
            </Badge>
          </li>
        )}
        <li>
          <Badge tone="slate" icon={"\u2205"}>
            Missing &middot; nothing to highlight
          </Badge>
        </li>
      </ul>
      {skipped > 0 ? (
        <p className="mt-2 text-xs text-slate-600">
          {skipped} quote{skipped === 1 ? "" : "s"} can&rsquo;t be highlighted precisely and
          {skipped === 1 ? " is" : " are"} shown only in the requirements list.
        </p>
      ) : null}
    </Panel>
  );
}
