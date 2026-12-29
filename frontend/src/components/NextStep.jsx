import React, { useState } from "react";
import { Button } from "./ui.jsx";
import { testableRequirements } from "../lib/workspace.js";

/** The one most useful thing to do now, worked out from the project itself. It never blocks other actions. */
export function nextStep(workspace, reviewed = true) {
  if (!workspace) return null;
  if (!reviewed) return { tab: "advanced", text: "The new analysis changed some items. Review them before you share anything.", action: "Review the new analysis" };
  const pending = workspace.proposals.filter((p) => p.decision === "pending").length;
  if (pending) return { tab: "changes", text: `${pending} proposed change${pending === 1 ? " is" : "s are"} waiting. Nothing changes until you decide.`, action: "Decide changes" };
  const active = new Set(testableRequirements(workspace).map((r) => r.key));
  const stale = workspace.tests.filter((t) => t.stale && active.has(t.requirementKey)).length;
  if (stale) return { tab: "tests", text: `${stale} test${stale === 1 ? " is" : "s are"} outdated because a requirement changed.`, action: "Update tests" };
  if (active.size && !workspace.tests.length) return { tab: "tests", text: `${active.size} confirmed requirement${active.size === 1 ? " has" : "s have"} no acceptance criteria yet.`, action: "Create criteria and tests" };
  if (!workspace.messages.length) return { tab: "changes", text: "When the client replies, paste the message to see what it would change.", action: "Compare a client message" };
  return { tab: "scope", text: "Everything proposed so far has been decided. The current scope is ready to check and export.", action: "Open current scope" };
}

const LABELS = [
  ["Confirmed / Verified", "The client's own words were found in the message and support the item."],
  ["Unclear", "Mentioned, but vague, optional, conditional or contradictory. Ask the client."],
  ["Excluded", "The client said they do not want it. It stays out of scope."],
  ["Missing", "Usually needed for this kind of project, but not mentioned."],
  ["Suggested", "Proposed by BriefReady, not by the client. It needs your approval."],
  ["Pending", "A proposed change or test you have not decided on."],
  ["Outdated", "Written for an earlier version of a requirement. Check it again."],
];

export function NextStep({ workspace, reviewed, active, onGo }) {
  const [hidden, setHidden] = useState(false);
  const step = nextStep(workspace, reviewed);
  return (
    <div className="rounded-xl border border-indigo-200 bg-indigo-50 p-3 text-sm text-indigo-950" data-testid="next-step">
      {step && !hidden && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="min-w-0 flex-1 basis-56"><b>Next:</b> {step.text}</p>
          {step.tab !== active && <Button variant="primary" onClick={() => onGo(step.tab)}>{step.action}</Button>}
          <Button variant="ghost" onClick={() => setHidden(true)}>Hide</Button>
        </div>
      )}
      <details className={hidden || !step ? "" : "mt-1"}>
        <summary className="cursor-pointer py-1 font-medium">What the labels mean</summary>
        <dl className="mt-1 grid gap-x-4 gap-y-1 sm:grid-cols-[max-content_1fr]">
          {LABELS.map(([name, meaning]) => <React.Fragment key={name}><dt className="font-semibold">{name}</dt><dd>{meaning}</dd></React.Fragment>)}
        </dl>
      </details>
    </div>
  );
}
