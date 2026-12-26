import React from "react";

const TONES = {
  emerald: "bg-emerald-50 text-emerald-800 ring-emerald-600/30",
  amber: "bg-amber-50 text-amber-900 ring-amber-600/30",
  slate: "bg-slate-100 text-slate-700 ring-slate-500/30",
  rose: "bg-rose-50 text-rose-800 ring-rose-600/30",
  sky: "bg-sky-50 text-sky-800 ring-sky-600/30",
  indigo: "bg-indigo-50 text-indigo-800 ring-indigo-600/30",
};

/** Small status pill. Always carries text (never colour alone); `icon` is decorative. */
export function Badge({ tone = "slate", icon, children, title, className = "" }) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 [overflow-wrap:normal] rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]} ${className}`}
    >
      {icon ? <span aria-hidden="true">{icon}</span> : null}
      {children}
    </span>
  );
}

export function Panel({ id, title, subtitle, actions, children, className = "" }) {
  return (
    <section
      aria-labelledby={`${id}-title`}
      className={`rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 ${className}`}
    >
      <header className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id={`${id}-title`} className="text-base font-semibold text-slate-900">
            {title}
          </h2>
          {subtitle ? <p className="mt-0.5 text-sm text-slate-600">{subtitle}</p> : null}
        </div>
        {actions}
      </header>
      {children}
    </section>
  );
}

export function Spinner({ className = "h-4 w-4" }) {
  return (
    <svg className={`animate-spin ${className}`} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="10" stroke="currentColor" strokeOpacity="0.25" strokeWidth="4" />
      <path d="M22 12a10 10 0 0 0-10-10" stroke="currentColor" strokeWidth="4" strokeLinecap="round" />
    </svg>
  );
}

const BTN_BASE =
  "inline-flex items-center justify-center gap-2 [overflow-wrap:normal] rounded-lg px-3 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50";
const BTN_VARIANTS = {
  primary: "bg-indigo-600 text-white hover:bg-indigo-700 active:bg-indigo-800",
  secondary: "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 active:bg-slate-100",
  ghost: "text-slate-700 hover:bg-slate-100",
  danger: "text-rose-700 hover:bg-rose-50",
};

export function Button({ variant = "secondary", className = "", type = "button", ...props }) {
  return <button type={type} className={`${BTN_BASE} ${BTN_VARIANTS[variant]} ${className}`} {...props} />;
}

export const inputClass =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm placeholder:text-slate-400 disabled:cursor-not-allowed disabled:bg-slate-50 disabled:text-slate-500";
