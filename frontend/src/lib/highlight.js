/**
 * Evidence highlighting logic (pure functions, no React).
 *
 * Offsets from the backend are UTF-16 code units, which is exactly what String.prototype.slice
 * uses, so `text.slice(start, end)` is the correct way to cut the span.
 */

/**
 * Mandatory self-check. A span is only highlighted when the backend marks it verified AND the
 * slice of the exact original text equals the text the backend says it matched. If anything
 * disagrees the highlight is skipped: no highlight is better than a wrong one.
 */
export function isHighlightable(text, backend) {
  if (!backend || typeof text !== "string") return false;
  const { verified, start, end, matched_text: matched } = backend;
  if (verified !== true || start === null || end === null) return false;
  if (!Number.isInteger(start) || !Number.isInteger(end)) return false;
  if (start < 0 || end <= start || end > text.length) return false;
  if (typeof matched !== "string") return false;
  return text.slice(start, end) === matched;
}

/** Collect the verified, self-checked spans of CONFIRMED and UNCLEAR requirements. */
export function collectSpans(text, requirements) {
  const spans = [];
  for (const req of requirements ?? []) {
    if (req.status !== "CONFIRMED" && req.status !== "UNCLEAR") continue;
    (req.evidence ?? []).forEach((ev, evIndex) => {
      if (isHighlightable(text, ev.backend)) {
        spans.push({
          reqId: req.id,
          status: req.is_exclusion ? "EXCLUDED" : req.status,
          evIndex,
          start: ev.backend.start,
          end: ev.backend.end,
        });
      }
    });
  }
  return spans;
}

/**
 * Split `text` into contiguous segments. Each segment records every span covering it, so
 * overlapping spans (e.g. "Build a modern website" and "modern") are handled without nesting
 * markup. `top` is the innermost (shortest) covering span: it decides the colour and the
 * click target. Concatenating segment texts always reproduces `text` exactly.
 */
export function buildSegments(text, requirements, activeSpan = null) {
  const spans = collectSpans(text, requirements);
  const active =
    activeSpan && Number.isInteger(activeSpan.start) && activeSpan.start >= 0 && activeSpan.end > activeSpan.start && activeSpan.end <= text.length
      ? activeSpan
      : null;
  const cuts = new Set([0, text.length]);
  if (active) {
    cuts.add(active.start);
    cuts.add(active.end);
  }
  spans.forEach((s) => {
    cuts.add(s.start);
    cuts.add(s.end);
  });
  const points = [...cuts].sort((a, b) => a - b);

  const segments = [];
  for (let i = 0; i < points.length - 1; i += 1) {
    const from = points[i];
    const to = points[i + 1];
    const covering = spans.filter((s) => s.start <= from && s.end >= to);
    const top =
      covering.length === 0
        ? null
        : covering.reduce((best, s) => (s.end - s.start < best.end - best.start ? s : best));
    const isActive = Boolean(active) && from >= active.start && to <= active.end;
    segments.push({ from, to, text: text.slice(from, to), covering, top, active: isActive });
  }
  return segments;
}

/**
 * Every position of one evidence quote that passes the self-check, in document order. Uses the
 * backend's `occurrences` list when present; otherwise the primary match. Never throws.
 */
export function evidenceSpans(text, backend) {
  if (!backend || backend.verified !== true) return [];
  const seen = new Set();
  const out = [];
  const consider = (start, end, matched_text) => {
    const probe = { verified: true, start, end, matched_text };
    if (!isHighlightable(text, probe) || seen.has(`${start}:${end}`)) return;
    seen.add(`${start}:${end}`);
    out.push({ start, end });
  };
  for (const o of backend.occurrences ?? []) consider(o.start, o.end, o.matched_text);
  if (backend.start != null) consider(backend.start, backend.end, backend.matched_text);
  return out.sort((a, b) => a.start - b.start);
}
