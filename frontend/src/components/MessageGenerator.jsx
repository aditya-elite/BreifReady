import React, { useEffect, useRef, useState } from "react";
import { copyText } from "../lib/clipboard.js";
import { formatClientMessage } from "../lib/format.js";
import { Button, Panel, inputClass } from "./ui.jsx";

/**
 * Builds a client message from the questions with a deterministic template. The text is editable and
 * is only ever copied by the user: nothing is sent from here.
 */
export function MessageGenerator({ questions, onToast }) {
  const [style, setStyle] = useState("short");
  const [message, setMessage] = useState(() => formatClientMessage(questions, "short"));
  const [edited, setEdited] = useState(false);
  const questionsKey = JSON.stringify(questions.map((q) => [q.text, q.topic, q.priority]));
  const first = useRef(true);

  // Follow question edits until the user edits the message by hand.
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    if (!edited) setMessage(formatClientMessage(questions, style));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [questionsKey, style]);

  const regenerate = () => {
    setMessage(formatClientMessage(questions, style));
    setEdited(false);
  };
  const copy = async () => {
    const ok = await copyText(message);
    onToast?.(ok ? "Message copied!" : "Copy failed \u2014 select the text and copy it manually", ok);
  };

  return (
    <Panel
      id="panel-message"
      title="Message to the client"
      subtitle="A ready-to-edit draft built from the questions above. It is never sent automatically."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <div role="group" aria-label="Message style" className="inline-flex overflow-hidden rounded-lg border border-slate-300 text-sm">
            {[["short", "Short"], ["detailed", "Detailed"]].map(([value, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={style === value}
                onClick={() => {
                  setStyle(value);
                  setEdited(false);
                }}
                className={`px-3 py-1.5 ${style === value ? "bg-indigo-600 text-white" : "bg-white text-slate-800 hover:bg-slate-50"}`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      }
    >
      {message || edited ? null : <p className="mb-2 text-sm text-slate-500">No questions to turn into a message.</p>}
      <label htmlFor="client-message" className="sr-only">Message to the client</label>
      <textarea
        id="client-message"
        value={message}
        onChange={(e) => {
          setMessage(e.target.value);
          setEdited(true);
        }}
        rows={style === "detailed" ? 12 : 10}
        className={inputClass}
      />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button variant="primary" onClick={copy} disabled={!message.trim()}>
          Copy message
        </Button>
        <Button onClick={regenerate}>Regenerate from questions</Button>
        <span className="text-xs text-slate-600">Review it, then send it yourself. BriefReady never contacts the client.</span>
      </div>
    </Panel>
  );
}
