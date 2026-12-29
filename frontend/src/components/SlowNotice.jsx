import React, { useEffect, useState } from "react";

/** After a while, says why a request may be slow. It shows elapsed time only, never invented progress. */
export function SlowNotice({ active, after = 8 }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    setSeconds(0);
    if (!active) return undefined;
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [active]);
  if (!active || seconds < after) return null;
  return <p className="mt-2 text-sm text-slate-700">Still waiting after {seconds} seconds. If the server was asleep it can take about a minute to start. Your text is kept, and you can cancel.</p>;
}
