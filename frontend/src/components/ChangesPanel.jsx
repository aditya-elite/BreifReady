import React, { useState, useRef } from "react";
import { Panel, Badge, Button, Spinner, inputClass } from "./ui.jsx";
import { ModeSelect } from "./ModeSelect.jsx";
import { reconcileMessage } from "../api/workspace.js";
import { activeRequirements, addMessage, additionTitle, approvalWarnings, splitProposal, canUndo, clarificationQuestion, decide, impactOf, needsTarget, undoDecision } from "../lib/workspace.js";
import { MAX_CHARS } from "../lib/constants.js";
import { SlowNotice } from "./SlowNotice.jsx";
import { downloadImpactReport } from "../lib/impactReport.js";

const TYPE_TONE = { addition: "sky", modification: "indigo", removal: "rose", contradiction: "rose", clarification: "slate", unclassified: "amber" };
// Realistic follow-ups to paste. They go through the same comparison as any other message.
const FOLLOW_UPS = [
  ["Hinglish", "Payment nahi chahiye. Budget 60,000 kar do. Dashboard optional hai."],
  ["Tanglish", "Payment integration venda, aana wishlist venum."],
  ["Tamil", "பட்ஜெட்டை ₹60,000 ஆக மாற்றுங்கள். ஒருவேளை chat வசதி வேண்டும்."],
];
const DECIDED = { approved: ["emerald", "Approved"], rejected: ["slate", "Rejected"], clarify: ["amber", "Waiting for client"] };

const Links = ({ label, items }) => items.length > 0 && <li><b className="font-medium">{label}:</b> {items.join("; ")}</li>;
const named = (list) => list.map((d) => `${d.key} ${d.title}`);

function Proposal({ workspace, response, proposal, onDecide, onUndo, onCopy, onSplit }) {
  const [targetKey, setTargetKey] = useState(proposal.target_key || "");
  const [wording, setWording] = useState(proposal.type === "addition" && !proposal.target_key ? (proposal.language === "english" ? additionTitle(proposal.instruction) : proposal.normalized) : proposal.proposed_wording || "");
  const [accepted, setAccepted] = useState(false);
  const [meaningConfirmed, setMeaningConfirmed] = useState(false);
  const [type, setType] = useState(proposal.type);
  const open = proposal.decision === "pending" || proposal.decision === "clarify";
  const impact = impactOf(workspace, response, { ...proposal, type }, targetKey || null);
  const warnings = open ? approvalWarnings(workspace, proposal, { targetKey: targetKey || null, type, wording }) : [];
  const stopped = warnings.some((w) => w.blocks);
  const blocked = stopped || (warnings.length > 0 && !accepted) || (proposal.confidence === "uncertain" && !meaningConfirmed) || (needsTarget(type) && !targetKey) || type === "unclassified";
  const state = DECIDED[proposal.decision];
  // Show the requirement the reviewer picked, not only the one first detected.
  const picked = workspace.requirements.find((r) => r.key === targetKey);
  const previous = proposal.decision === "approved" ? proposal.undo?.previous
    : targetKey === (proposal.target_key || "") ? (proposal.previous ? { key: proposal.target_key, title: proposal.previous, quotes: proposal.previous_evidence } : null)
    : picked;

  return (
    <li className="rounded-lg border border-slate-200 p-3 sm:p-4" data-testid="proposal">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={TYPE_TONE[type]}>{type}</Badge>
        {(proposal.detectedType || type !== proposal.type) && <Badge>type corrected by reviewer</Badge>}
        <Badge tone={proposal.confidence === "clear" ? "emerald" : "amber"}>{proposal.confidence === "clear" ? "Clear wording" : "Uncertain"}</Badge>
        <Badge>{proposal.language}</Badge>
        {proposal.source === "ai" && <Badge tone="sky">AI interpretation</Badge>}
        {proposal.duplicate && <Badge tone="amber">seen before</Badge>}
        {state && <Badge tone={state[0]} className="ml-auto">{state[1]}</Badge>}
      </div>
      <div className="mt-3 grid gap-3 md:grid-cols-2">
        <div className="rounded-lg bg-slate-50 p-3 text-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Previous {previous?.key ? `(${previous.key})` : ""}</p>
          <p className="mt-1 font-medium">{previous?.title || "Nothing recorded"}</p>
          {(previous?.quotes || []).map((q) => <p key={q} className="mt-1 text-slate-600">“{q}”</p>)}
        </div>
        <div className="rounded-lg bg-indigo-50 p-3 text-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">New instruction (original words)</p>
          <p className="mt-1 font-medium">“{proposal.instruction}”</p>
          <p className="mt-1 text-slate-600">Interpretation: {proposal.normalized}</p>
        </div>
      </div>
      <p className="mt-2 text-sm text-slate-700"><span className="font-medium">Why:</span> {proposal.reason}</p>
      {proposal.ambiguities.length > 0 && (
        <ul className="mt-2 list-disc rounded-lg bg-amber-50 py-2 pl-7 pr-3 text-sm text-amber-950">{proposal.ambiguities.map((a) => <li key={a}>{a}</li>)}</ul>
      )}
      <div className="mt-2 text-sm">
        <p className="font-medium">Impact</p>
        <ul className="list-disc pl-5 text-slate-700">
          {impact.flags.map((f) => <li key={f}>{f}</li>)}
          <Links label="Directly affected" items={named(impact.direct)} />
          <Links label="Possibly affected (inferred, check it)" items={named(impact.inferred)} />
          <Links label="Deliverables" items={impact.deliverables} />
          <Links label="Acceptance criteria to re-check" items={impact.criteria} />
          <Links label="Tests to re-check" items={impact.tests} />
          {!impact.flags.length && !impact.deliverables.length && !impact.dependents.length && !impact.tasks.length && <li>No recorded links. Review manually.</li>}
        </ul>
      </div>
      {proposal.decision === "clarify" && (
        <div className="mt-2 flex flex-wrap items-center gap-2 rounded-lg bg-slate-50 p-2 text-sm">
          <span className="min-w-0 flex-1">{clarificationQuestion(proposal)}</span>
          <Button onClick={() => onCopy(clarificationQuestion(proposal))}>Copy question</Button>
        </div>
      )}
      {open && (
        <div className="mt-3 space-y-2 border-t border-slate-100 pt-3">
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            <label className="text-sm">
              <span className="font-medium">Type of change (check this)</span>
              <select className={inputClass + " mt-1"} value={type} onChange={(e) => { setType(e.target.value); setAccepted(false); }}>
                {Object.keys(TYPE_TONE).map((t) => <option key={t} value={t} disabled={t === "unclassified"}>{t}</option>)}
              </select>
            </label>
            <label className="text-sm">
              <span className="font-medium">Applies to</span>
              <select className={inputClass + " mt-1"} value={targetKey} onChange={(e) => { setTargetKey(e.target.value); setAccepted(false); }}>
                <option value="">{needsTarget(type) ? "Choose a requirement" : "A new requirement"}</option>
                {activeRequirements(workspace).map((r) => <option key={r.key} value={r.key}>{r.key} · {r.title}</option>)}
              </select>
            </label>
            {type !== "removal" && (
              <label className="text-sm">
                <span className="font-medium">Requirement wording after approval</span>
                <input className={inputClass + " mt-1"} value={wording} onChange={(e) => setWording(e.target.value)} placeholder={targetKey ? "Leave blank to keep the current title" : "Short description"} />
                {proposal.proposed_wording && wording === proposal.proposed_wording && <span className="text-xs text-slate-600">Suggested from the client’s message. Edit it if needed.</span>}
              </label>
            )}
          </div>
          {(proposal.candidates || []).length > 1 && (
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span>This may refer to {proposal.candidates.join(", ")}.</span>
              <Button onClick={onSplit}>Split into {proposal.candidates.length} changes</Button>
            </div>
          )}
          {warnings.length > 0 && (
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-2 text-sm text-amber-950" data-testid="approval-warnings">
              <ul className="list-disc pl-5">{warnings.map((w) => <li key={w.text}>{w.text}</li>)}</ul>
              {!stopped && <label className="mt-1 flex items-start gap-2"><input type="checkbox" className="mt-1" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />I have checked this and still want to approve.</label>}
            </div>
          )}
          {proposal.confidence === "uncertain" && (
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={meaningConfirmed} onChange={(e) => setMeaningConfirmed(e.target.checked)} />
              I have checked what the client meant.
            </label>
          )}
        </div>
      )}
      {proposal.decision !== "pending" && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          <Button variant="ghost" disabled={!canUndo(workspace, proposal)} onClick={onUndo}>Undo decision</Button>
          {!canUndo(workspace, proposal) && <span className="text-slate-600">Undo the later change to this requirement first.</span>}
        </div>
      )}
      {open && (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="primary" disabled={blocked} onClick={() => onDecide("approved", { targetKey, wording: type === "removal" ? "" : wording, meaningConfirmed, type, warningsAccepted: accepted })}>Approve change</Button>
          <Button onClick={() => onDecide("rejected")}>Reject</Button>
          {proposal.decision === "pending" && <Button variant="ghost" onClick={() => onDecide("clarify")}>Ask the client</Button>}
        </div>
      )}
    </li>
  );
}

export function ChangesPanel({ workspace, response, onChange, onCopy, blocked }) {
  const [message, setMessage] = useState("");
  const [mode, setMode] = useState("rules");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const over = message.length > MAX_CHARS;
  const request = useRef(null);
  const running = useRef(false); // set at once, so a double click cannot send the message twice

  const submit = async (e) => {
    e.preventDefault();
    if (running.current) return;
    running.current = true;
    setBusy(true); setError(""); setNotice("");
    try {
      request.current = new AbortController();
      const proposals = await reconcileMessage(message, activeRequirements(workspace), mode, request.current.signal);
      // A reply that arrives after another project was opened must not be added to it.
      onChange((ws) => (ws.id === workspace.id ? addMessage(ws, message, mode, proposals, workspace.requirements) : ws));
      setNotice(proposals.length ? `${proposals.length} proposed change(s) added below. Nothing has changed yet.` : "No statements were found in that message.");
      setMessage("");
    } catch (err) {
      setError(err.message);
    } finally {
      running.current = false;
      setBusy(false);
    }
  };

  const proposals = [...workspace.proposals].reverse();
  const waiting = proposals.filter((p) => p.decision === "pending").length;

  return (
    <>
      <Panel id="panel-changes" title="Requirement changes" subtitle="Paste the client's next message. You approve or reject each change; nothing is overwritten automatically.">
        {blocked ? <p className="text-sm text-amber-900">Finish reviewing the new analysis on the Advanced tab first.</p> : (
          <form onSubmit={submit} className="space-y-3">
            <label className="block text-sm">
              <span className="font-medium">New client message</span>
              <textarea className={inputClass + " mt-1"} rows={3} value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Example: Payment nahi chahiye. Budget 60,000 kar do." />
              <span className="text-xs text-slate-500">English, Hindi, Tamil, Hinglish or Tanglish. {over && <span className="text-rose-700">Too long (maximum {MAX_CHARS} characters).</span>}</span>
            </label>
            {!message && (
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="text-slate-600">Fill in an example:</span>
                {FOLLOW_UPS.map(([name, value]) => <Button key={name} variant="ghost" className="border border-slate-200" onClick={() => setMessage(value)}>{name}</Button>)}
              </div>
            )}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <ModeSelect value={mode} onChange={setMode} />
              {busy && <Button type="button" onClick={() => request.current?.abort()}>Cancel</Button>}
              <Button type="submit" variant="primary" disabled={busy || over || message.trim().length < 2}>{busy ? <><Spinner /> Comparing…</> : "Compare with requirements"}</Button>
            </div>
            <SlowNotice active={busy} />
          </form>
        )}
        {error && <p role="alert" className="mt-3 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error} Your message has been kept.{mode === "ai" ? " You can also switch the method to built-in rules and compare again." : ""}</p>}
        {notice && <p role="status" className="mt-3 text-sm text-slate-700">{notice}</p>}
      </Panel>

      <Panel id="panel-proposals" title="Proposed changes" subtitle={proposals.length ? `${waiting} waiting for your decision` : "None yet. Changes found in a client message appear here for you to approve or reject."}>
        {proposals.length > 0 && (
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <Button onClick={() => downloadImpactReport(workspace, response)}>Download impact report</Button>
            <span className="text-xs text-slate-500">HTML file with evidence, decisions and impact. Open it and print to save a PDF.</span>
          </div>
        )}
        {proposals.length > 0 && <p className="mb-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-950">The type of change is a proposal and can be wrong. Read the client's words and correct it before you approve.</p>}
        <ul className="space-y-3">
          {proposals.map((p) => (
            <Proposal key={p.id} workspace={workspace} response={response} proposal={p} onCopy={onCopy} onSplit={() => onChange((ws) => splitProposal(ws, p.id))} onDecide={(decision, options) => onChange((ws) => decide(ws, p.id, decision, options))} onUndo={() => onChange((ws) => undoDecision(ws, p.id))} />
          ))}
        </ul>
      </Panel>

      <Panel id="panel-history" title="Requirement register and history" subtitle="The current record, with every earlier version kept.">
        <ul className="divide-y divide-slate-100">
          {workspace.requirements.map((r) => (
            <li key={r.key} className="py-2 text-sm">
              <details>
                <summary className="cursor-pointer">
                  <span className="font-semibold">{r.key}</span> {r.title}{" "}
                  <Badge tone={r.removed ? "rose" : r.status === "CONFIRMED" ? "emerald" : "amber"}>{r.removed ? "removed" : r.exclusion ? "excluded" : r.status.toLowerCase()}</Badge>{" "}
                  {r.changed && <Badge tone="indigo">changed</Badge>} {!r.inLatest && <Badge>not in latest analysis</Badge>}
                </summary>
                <ol className="mt-2 space-y-1 border-l-2 border-slate-200 pl-3 text-slate-700">
                  {r.versions.map((v, i) => (
                    <li key={v.at + i}>
                      <p>{v.source}: {v.title} ({v.status.toLowerCase()})</p>
                      {v.quotes.map((q) => <p key={q} className="text-slate-500">“{q}”</p>)}
                      <p className="text-xs text-slate-500">{new Date(v.at).toLocaleString()}</p>
                    </li>
                  ))}
                </ol>
              </details>
            </li>
          ))}
        </ul>
        {workspace.audit.length > 0 && (
          <details className="mt-3 text-sm">
            <summary className="cursor-pointer font-medium">Activity log ({workspace.audit.length})</summary>
            <ul className="mt-2 max-h-64 overflow-auto text-slate-600">{[...workspace.audit].reverse().map((a, i) => <li key={i}>{new Date(a.at).toLocaleString()} · {a.action.replaceAll("_", " ")} · {a.detail}</li>)}</ul>
          </details>
        )}
      </Panel>
    </>
  );
}
