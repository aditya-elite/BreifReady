import React from "react";
import { PROJECT_TYPES, projectTypeLabel } from "../lib/constants.js";
import { evidenceSpans } from "../lib/highlight.js";
import { Badge, Panel, Spinner } from "./ui.jsx";

/** A plain refusal is shown as its own group instead of as an open question. */
const groupOf = (r) => (r.is_exclusion ? "EXCLUDED" : r.status);

const VERIFICATION = {
  verified: { tone: "emerald", icon: "\u2713", label: "Verified", title: "Quote existence checked; semantic support is heuristic" },
  partially_verified: { tone: "amber", icon: "\u25D0", label: "Partly verified", title: "Some quotes could not be found and were dropped or flagged" },
  needs_review: { tone: "rose", icon: "\u26A0", label: "Needs review", title: "The evidence may not support this item; check it yourself" },
  unverified: { tone: "rose", icon: "\u26A0", label: "Unverified", title: "No quote could be found in the request" },
};

const CATEGORY_LABELS = {
  visual_design: "Visual design", timeline: "Timeline", performance: "Performance", usability: "Usability",
  budget: "Budget", quality: "Quality", security: "Security", scalability: "Scalability",
  responsive: "Devices", flexibility: "Flexibility", scope_size: "Scope size", scope_quantity: "Quantity",
};

const GROUPS = [
  { status: "CONFIRMED", label: "Confirmed", icon: "\u2713", tone: "emerald", border: "border-l-emerald-500",
    blurb: "Source matched and conservative semantic checks passed; review before committing." },
  { status: "UNCLEAR", label: "Unclear", icon: "?", tone: "amber", border: "border-l-amber-500",
    blurb: "Mentioned, but vague or contradictory." },
  { status: "EXCLUDED", label: "Excluded", icon: "\u2212", tone: "slate", border: "border-l-slate-500",
    blurb: "The client said they do not want these. Recorded as decisions and kept out of scope." },
  { status: "MISSING", label: "Missing", icon: "\u2205", tone: "slate", border: "border-l-slate-400",
    blurb: "Normally needed, but not stated." },
];

function EvidenceQuote({ text, evidence, onEvidence }) {
  const { backend } = evidence;
  const spans = React.useMemo(() => evidenceSpans(text, backend), [text, backend]);
  const [next, setNext] = React.useState(0);
  const clickable = spans.length > 0;
  const shown = clickable ? (next % spans.length) : 0;

  const activate = () => {
    if (!clickable) return;
    onEvidence?.(spans[shown]);
    setNext(shown + 1);
  };

  const body = <>&ldquo;{evidence.quote}&rdquo;</>;
  const cls = `block w-full rounded border-l-4 bg-slate-50 px-3 py-1.5 text-left text-sm text-slate-800 ${
    backend.verified ? "border-slate-300" : "border-rose-400"
  }`;
  return (
    <figure className="mt-2">
      {clickable ? (
        <button
          type="button"
          onClick={activate}
          className={`${cls} hover:bg-indigo-50`}
          title="Highlight this quote in the original request"
          aria-label={`Show in request: ${evidence.quote}`}
        >
          {body}
        </button>
      ) : (
        <blockquote className={cls}>{body}</blockquote>
      )}
      <figcaption className="mt-1 flex flex-wrap gap-1.5">
        {backend.verified ? (
          <Badge tone="slate" icon={"\u2713"} title="Found verbatim in the request">
            Verified
          </Badge>
        ) : (
          <Badge tone="rose" icon={"\u26A0"} title="This quote could not be found in the request">
            Verification warning
          </Badge>
        )}
        {spans.length > 1 ? (
          <Badge tone="sky" title="The quote appears more than once. Click it again to jump to the next match.">
            Match {shown + 1} of {spans.length}
          </Badge>
        ) : backend.multiple_matches ? (
          <Badge tone="sky" title="The quote appears more than once">
            Multiple matches
          </Badge>
        ) : null}
        {backend.verified && !clickable ? (
          <Badge tone="slate" title="Verified, but its position can\u2019t be marked precisely. The quote is shown here only.">
            Can&rsquo;t highlight
          </Badge>
        ) : null}
      </figcaption>
    </figure>
  );
}

function RequirementCard({ notes, requirement, text, focusedId, pinnedId, onHover, onPin, onEvidence }) {
  const vstatus = VERIFICATION[requirement.verification_status];
  const group = GROUPS.find((g) => g.status === groupOf(requirement));
  const focused = focusedId === requirement.id;
  const pinned = pinnedId === requirement.id;
  return (
    <li
      data-requirement-id={requirement.id}
      data-focused={focused ? "true" : undefined}
      onMouseEnter={() => onHover(requirement.id)}
      onMouseLeave={() => onHover(null)}
      className={`rounded-lg border border-l-4 bg-white p-3 ${group.border} ${
        focused ? "border-indigo-400 ring-2 ring-indigo-300" : "border-slate-200"
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h4 className="text-sm font-semibold text-slate-900">
          <button
            type="button"
            onClick={() => onPin(requirement.id)}
            onFocus={() => onHover(requirement.id)}
            onBlur={() => onHover(null)}
            aria-pressed={pinned}
            className="min-h-6 text-left hover:underline"
            title="Show in the original request"
          >
            {requirement.title}
          </button>
        </h4>
        <div className="flex flex-wrap gap-1.5">
          <Badge tone={group.tone} icon={group.icon}>
            {group.label}
          </Badge>
          {vstatus && requirement.status !== "MISSING" && !requirement.is_exclusion ? (
            <Badge tone={vstatus.tone} icon={vstatus.icon} title={vstatus.title}>{vstatus.label}</Badge>
          ) : null}
          {requirement.ambiguity_category ? (
            <Badge tone="amber" title="What kind of clarification this needs">
              {CATEGORY_LABELS[requirement.ambiguity_category] ?? requirement.ambiguity_category}
            </Badge>
          ) : null}
          {requirement.demoted ? <Badge tone="rose" icon={"\u2193"}>Demoted</Badge> : null}
          {requirement.is_contradiction ? <Badge tone="amber" icon={"\u21C4"}>Contradiction</Badge> : null}
          {requirement.status === "MISSING" ? (
            requirement.source === "checklist" ? (
              <Badge tone="slate" title="From the standard checklist for this project type">Checklist</Badge>
            ) : (
              <Badge tone="indigo" title="Suggested by the AI model, not on the standard checklist">
                Model-suggested
              </Badge>
            )
          ) : null}
        </div>
      </div>

      {notes?.map((n) => <p key={n} className="mt-2 rounded bg-indigo-50 px-2 py-1 text-sm font-medium text-indigo-900">{n}</p>)}

      {requirement.reason ? (
        <p className="mt-1 text-sm text-slate-700" data-testid="requirement-reason">
          <span className="font-medium text-slate-900">Why: </span>
          {requirement.reason}
        </p>
      ) : null}

      {requirement.verification_warning && !requirement.is_exclusion ? (
        <p className="mt-2 text-sm font-medium text-rose-800">
          <span aria-hidden="true">{"\u26A0 "}</span>
          {requirement.verification_warning}
        </p>
      ) : null}

      {requirement.status === "MISSING" ? (
        <div className="mt-2 text-sm text-slate-700">
          <p className="font-medium text-slate-900">Not stated in request</p>
          {requirement.why_relevant ? <p className="mt-0.5">{requirement.why_relevant}</p> : null}
        </div>
      ) : (
        <>
          {(requirement.evidence ?? []).map((ev, i) => (
            <EvidenceQuote key={i} text={text} evidence={ev} onEvidence={onEvidence} />
          ))}
          {requirement.status === "UNCLEAR" && !requirement.is_exclusion ? (
            <dl className="mt-2 space-y-1 text-sm">
              {requirement.vague_term ? (
                <div className="flex flex-wrap gap-1">
                  <dt className="font-medium text-slate-900">Vague term:</dt>
                  <dd className="text-slate-800">&ldquo;{requirement.vague_term}&rdquo;</dd>
                </div>
              ) : null}
              {requirement.clarification_needed ? (
                <div className="flex flex-wrap gap-1">
                  <dt className="font-medium text-slate-900">Clarification needed:</dt>
                  <dd className="text-slate-800">{requirement.clarification_needed}</dd>
                </div>
              ) : null}
            </dl>
          ) : null}
        </>
      )}
    </li>
  );
}

export function RequirementGroups({
  response,
  text,
  focusedId,
  pinnedId,
  onHover,
  onPin,
  onEvidence,
  onProjectTypeChange,
  canReanalyse,
  busy,
  notes = {},
  changed = false,
}) {
  const selectId = "project-type-select";
  const [expanded,setExpanded] = React.useState(false);
  React.useEffect(()=>setExpanded(false),[response]);
  React.useEffect(()=>{
    if(response.requirements.some(r=>r.id===pinnedId && r.status==="MISSING")) setExpanded(true);
  },[pinnedId,response]);
  const priority = new Map();
  for(const q of response.questions) for(const id of q.requirement_ids)
    priority.set(id, Math.min(priority.get(id) ?? 3, {HIGH:0,MEDIUM:1,LOW:2}[q.priority] ?? 3));
  const [query, setQuery] = React.useState("");
  const [filter, setFilter] = React.useState("ALL");
  const options = PROJECT_TYPES.some((t) => t.value === response.project_type)
    ? PROJECT_TYPES
    : [...PROJECT_TYPES, { value: response.project_type, label: projectTypeLabel(response.project_type) }];

  return (
    <Panel id="panel-requirements" title="Requirements" subtitle={changed ? "The original analysis, kept as it was. Items changed since then are marked; the Current scope tab shows the project as it stands." : "Grouped by how well the request supports them."}>
      <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg bg-slate-50 p-3">
        <label htmlFor={selectId} className="text-sm font-medium text-slate-900">
          Detected project type
        </label>
        <select
          id={selectId}
          value={response.project_type}
          disabled={!canReanalyse || busy}
          onChange={(e) => onProjectTypeChange(e.target.value)}
          aria-describedby={`${selectId}-hint`}
          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm"
        >
          {options.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </select>
        {busy ? (
          <span role="status" className="inline-flex items-center gap-1 text-sm text-slate-600">
            <Spinner /> Re-analysing&hellip;
          </span>
        ) : null}
        {response.project_type_overridden ? <Badge tone="indigo">Set by you</Badge> : null}
        <p id={`${selectId}-hint`} className="w-full text-xs text-slate-600">
          {canReanalyse
            ? "Wrong type? Pick the right one to re-run the analysis with its checklist."
            : "Re-analysis isn\u2019t available for sample data."}
        </p>
      </div>

      {response.notice ? (
        <p role="note" className="mb-4 rounded-lg border border-sky-200 bg-sky-50 p-3 text-sm text-sky-900">
          {response.notice}
        </p>
      ) : null}

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor="req-search">Search requirements</label>
        <input id="req-search" className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder="Search requirements and evidence" value={query} onChange={e=>setQuery(e.target.value)} />
        <label className="sr-only" htmlFor="req-filter">Filter requirements</label>
        <select id="req-filter" className="rounded-lg border border-slate-300 px-2 py-2 text-sm" value={filter} onChange={e=>setFilter(e.target.value)}>
          <option value="ALL">All statuses</option><option value="CONFIRMED">Confirmed</option><option value="UNCLEAR">Unclear</option><option value="EXCLUDED">Excluded</option><option value="MISSING">Missing</option><option value="CONFLICT">Conflicts only</option>
        </select>
      </div>
      <div className="space-y-5">
        {GROUPS.filter(g => filter === "ALL" || filter === "CONFLICT" || filter === g.status).map((group) => {
          const items = response.requirements.filter(r => groupOf(r) === group.status && (filter !== "CONFLICT" || r.is_contradiction) && [r.id,r.title,r.description,r.reason,...(r.evidence || []).map(e=>e.quote)].filter(Boolean).join(" ").toLowerCase().includes(query.trim().toLowerCase()));
          // An empty "Excluded" group says nothing useful, so it is left out.
          if(group.status==="EXCLUDED" && !items.length) return null;
          const missing=group.status==="MISSING";
          if(missing) items.sort((a,b)=>(priority.get(a.id)??3)-(priority.get(b.id)??3));
          const visible=missing && !expanded ? items.slice(0,5) : items;
          const headingId = `group-${group.status.toLowerCase()}`;
          return (
            <section key={group.status} aria-labelledby={headingId}>
              <h3 id={headingId} className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-800">
                <span aria-hidden="true">{group.icon}</span>
                {group.label} ({items.length})
              </h3>
              <p className="mb-2 text-xs text-slate-600">{group.blurb}</p>
              {items.length === 0 ? (
                <p className="text-sm text-slate-500">None.</p>
              ) : (
                <ul className="space-y-2">
                  {visible.map((r) => (
                    <RequirementCard
                      key={r.id}
                      notes={notes[r.id]}
                      requirement={r}
                      text={text}
                      focusedId={focusedId}
                      pinnedId={pinnedId}
                      onHover={onHover}
                      onPin={onPin}
                      onEvidence={onEvidence}
                    />
                  ))}
                </ul>
              )}
              {missing && items.length>5 && <button type="button" aria-expanded={expanded}
                className="mt-3 rounded-lg border px-3 py-2 text-sm font-medium text-indigo-800"
                onClick={()=>setExpanded(v=>!v)}>{expanded?"Show fewer":"Show "+(items.length-5)+" more"}</button>}
            </section>
          );
        })}
      </div>
    </Panel>
  );
}
