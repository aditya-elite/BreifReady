import React, { useState } from "react";
import { Panel, Badge, Button, Spinner, inputClass } from "./ui.jsx";
import { interpretText, reconcileMessage } from "../api/workspace.js";
import { activeRequirements, addMessage } from "../lib/workspace.js";
import { uid } from "../lib/draft.js";
import { MAX_CHARS } from "../lib/constants.js";

function Statement({ item, requirements, onPatch, onSend }) {
  const [correction, setCorrection] = useState(item.correction ?? item.normalized);
  return (
    <li className="rounded-lg border border-slate-200 p-3 text-sm" data-testid="statement">
      <div className="flex flex-wrap items-center gap-2">
        <Badge>{item.language}</Badge>
        {item.confirmed ? <Badge tone="emerald">confirmed by reviewer</Badge> : <Badge tone="amber">{item.needs_clarification ? "needs clarification" : "not yet confirmed"}</Badge>}
      </div>
      <p className="mt-2 font-medium" lang={item.language === "tamil" ? "ta" : item.language === "hindi" ? "hi" : undefined}>“{item.original}”</p>
      <p className="mt-1 text-slate-600">Rule-based reading: {item.normalized}</p>
      {item.values.length > 0 && <p className="mt-1 text-slate-600">Values as written: {item.values.map((v) => `${v.raw} (${v.kind.replace("_", " ")})`).join(", ")}</p>}
      {item.ambiguities.length > 0 && <ul className="mt-1 list-disc pl-5 text-amber-900">{item.ambiguities.map((a) => <li key={a}>{a}</li>)}</ul>}
      {item.possible_interpretations.length > 0 && <p className="mt-1 text-slate-600">Could mean: {item.possible_interpretations.join(" Or: ")}</p>}
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        <label>Meaning you confirm
          <input className={inputClass} value={correction} disabled={item.confirmed} onChange={(e) => setCorrection(e.target.value)} />
        </label>
        <label>Linked requirement
          <select className={inputClass} value={item.requirementKey || ""} onChange={(e) => onPatch({ requirementKey: e.target.value || null })}>
            <option value="">Not linked</option>
            {requirements.map((r) => <option key={r.key} value={r.key}>{r.key} · {r.title}</option>)}
          </select>
        </label>
      </div>
      <Button className="mt-2" variant={item.confirmed ? "secondary" : "primary"} disabled={!correction.trim()} onClick={() => onPatch(item.confirmed ? { confirmed: false } : { confirmed: true, correction: correction.trim() })}>
        {item.confirmed ? "Reopen" : "Confirm meaning"}
      </Button>
      {item.confirmed && (item.sent
        ? <span className="ml-2 text-slate-600">Added to the Changes tab for approval.</span>
        : <Button className="ml-2 mt-2" onClick={onSend}>Send to Changes</Button>)}
    </li>
  );
}

export function LanguagesPanel({ workspace, sourceText, onChange }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const read = async (value, source) => {
    setBusy(true); setError("");
    try {
      const statements = await interpretText(value);
      onChange((ws) => ({
        ...ws,
        // Re-reading the same words keeps what the reviewer already confirmed.
        statements: [...ws.statements, ...statements.filter((s) => !ws.statements.some((o) => o.original === s.original && o.source === source)).map((s) => ({ ...s, id: uid("l"), source, confirmed: false, requirementKey: null }))],
      }));
      setText("");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  // A confirmed reading becomes a proposal; it still needs approval, and the client's words stay as evidence.
  const send = async (item) => {
    setError("");
    try {
      const proposals = await reconcileMessage(item.original, activeRequirements(workspace), "rules");
      onChange((ws) => {
        const next = addMessage(ws, item.original, "rules", proposals.map((p) => ({ ...p, target_key: item.requirementKey || p.target_key, previous: ws.requirements.find((r) => r.key === (item.requirementKey || p.target_key))?.title || p.previous,
          // The suggested wording belongs to the requirement the rules chose.
          proposed_wording: item.requirementKey && item.requirementKey !== p.target_key ? null : p.proposed_wording, candidates: item.requirementKey ? [] : p.candidates, normalized: `Confirmed by reviewer: ${item.correction}` })));
        return { ...next, statements: next.statements.map((s) => (s.id === item.id ? { ...s, sent: true } : s)) };
      });
    } catch (err) {
      setError(err.message);
    }
  };

  const confirmed = workspace.statements.filter((s) => s.confirmed);
  const corrected = confirmed.filter((s) => s.correction !== s.normalized).length;
  const patch = (id, change) => onChange((ws) => ({ ...ws, updatedAt: new Date().toISOString(), statements: ws.statements.map((s) => (s.id === id ? { ...s, ...change } : s)) }));

  return (
    <>
      <Panel id="panel-languages" title="Language check" subtitle="Reads English, Hindi, Tamil, Hinglish and Tanglish. Your client's words are kept exactly; readings stay unconfirmed until you confirm them.">
        <label className="block text-sm">
          <span className="font-medium">Text to check</span>
          <textarea className={inputClass + " mt-1"} rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="उदाहरण: पेमेंट नहीं चाहिए" />
        </label>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="primary" disabled={busy || text.trim().length < 2 || text.length > MAX_CHARS} onClick={() => read(text, "Pasted message")}>{busy ? <><Spinner /> Reading…</> : "Check this text"}</Button>
          <Button disabled={busy} onClick={() => read(sourceText, "Original request")}>Check the original request</Button>
        </div>
        {error && <p role="alert" className="mt-3 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
      </Panel>
      <Panel id="panel-statements" title="Statements" subtitle={workspace.statements.length ? `${confirmed.length} of ${workspace.statements.length} confirmed · ${corrected} corrected by you` : "None yet."}>
        <ul className="space-y-3">
          {[...workspace.statements].reverse().map((s) => <Statement key={s.id} item={s} requirements={activeRequirements(workspace)} onPatch={(change) => patch(s.id, change)} onSend={() => send(s)} />)}
        </ul>
      </Panel>
    </>
  );
}
