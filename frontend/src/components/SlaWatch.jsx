import { useState } from "react";

import { api } from "../lib/api.js";

/** Civic SLA Watch. Renders what the authority itself publishes, and unlocks the
 *  follow-up draft only once that window has actually passed — the backend enforces
 *  the same gate, this just mirrors it so the button is not a lie. */
const TONE = {
  overdue: { bar: "bg-signal", label: "Response overdue" },
  due_soon: { bar: "bg-chevron", label: "Response due soon" },
  within_window: { bar: "bg-chevron", label: "Within response window" },
  closed: { bar: "bg-verdigris", label: "Closed" },
  unknown: { bar: "bg-slate", label: "No published window" },
};

export default function SlaWatch({ issueId, sla }) {
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(false);

  if (!sla) return null;
  const tone = TONE[sla.state] ?? TONE.unknown;

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      setDraft(await api.followUp(issueId));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(`${draft.subject}\n\n${draft.body}`);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      setError("Your browser blocked the clipboard. Select the text and copy it manually.");
    }
  }

  return (
    <section className="mt-8">
      <h2 className="eyebrow">What happens next</h2>

      <div className="plate mt-3 p-4">
        <div className="flex items-center gap-2">
          <span className={`h-2.5 w-2.5 ${tone.bar}`} aria-hidden="true" />
          <p className="font-display text-sm font-bold">{tone.label}</p>
        </div>
        <p className="mt-2 text-sm text-slate">{sla.note}</p>

        {sla.state === "overdue" && !draft && (
          <>
            <button
              type="button"
              className="btn-primary mt-4 w-full"
              disabled={busy}
              onClick={generate}
            >
              {busy ? "Drafting…" : "Generate follow-up"}
            </button>
            <p className="mt-2 font-data text-[10px] uppercase tracking-signage text-slate">
              You send it. AskMyCity never submits on your behalf.
            </p>
          </>
        )}

        {draft && (
          <div className="mt-4 space-y-3">
            <p className="font-data text-[11px] text-slate">
              Drafted by: {draft.provider}
            </p>
            <p className="font-display text-sm font-bold">{draft.subject}</p>
            <pre className="plate max-h-80 overflow-auto whitespace-pre-wrap p-4 font-data text-[12px] leading-relaxed">
              {draft.body}
            </pre>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-dark flex-1" onClick={copy}>
                {copied ? "Copied" : "Copy follow-up"}
              </button>
              {draft.official_url && (
                <a
                  href={draft.official_url}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="btn-ghost flex-1"
                >
                  Open official channel
                </a>
              )}
            </div>
          </div>
        )}

        {error && (
          <p role="alert" className="mt-3 text-sm text-signal">
            {error}
          </p>
        )}
      </div>
    </section>
  );
}
