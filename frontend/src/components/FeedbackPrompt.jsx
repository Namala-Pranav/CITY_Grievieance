import { useState } from "react";

import { api } from "../lib/api.js";
import { anonKey } from "../lib/identity.js";

/** Section 16 of the plan: asked once, right after the citizen files a report.
 *  Deliberately two clicks deep at most — the comment box only appears after an
 *  answer, so declining to elaborate costs nothing. */
export default function FeedbackPrompt({ issueId }) {
  const [useful, setUseful] = useState(null);
  const [comment, setComment] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function send(value, note) {
    setBusy(true);
    setError(null);
    try {
      await api.sendFeedback({
        issue_id: issueId,
        anon_key: anonKey(),
        useful: value,
        comment: note || null,
      });
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function answer(value) {
    setUseful(value);
    // Record the answer immediately — a comment is a bonus, not a precondition.
    await send(value, null);
  }

  async function submitComment() {
    if (await send(useful, comment.trim())) setDone(true);
  }

  if (done) {
    return (
      <section className="plate mt-8 p-4">
        <p className="text-sm">Thank you — that helps us fix the right things.</p>
      </section>
    );
  }

  return (
    <section className="plate mt-8 p-4">
      <p className="eyebrow">One question</p>
      <h2 className="mt-2 font-display text-base font-bold">Was AskMyCity useful?</h2>

      <div className="mt-3 flex gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => answer(true)}
          aria-pressed={useful === true}
          className={`btn flex-1 ${useful === true ? "btn-dark" : "btn-ghost"}`}
        >
          Yes
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => answer(false)}
          aria-pressed={useful === false}
          className={`btn flex-1 ${useful === false ? "btn-dark" : "btn-ghost"}`}
        >
          No
        </button>
      </div>

      {useful !== null && (
        <div className="mt-4">
          <label htmlFor="feedback-comment" className="font-data text-[11px] text-slate">
            What should we improve? (optional)
          </label>
          <textarea
            id="feedback-comment"
            rows={3}
            value={comment}
            maxLength={2000}
            onChange={(e) => setComment(e.target.value)}
            className="plate mt-2 w-full px-3 py-2.5 text-sm outline-none placeholder:text-slate/60"
            placeholder="e.g. it picked the wrong department"
          />
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              className="btn-dark flex-1"
              disabled={busy}
              onClick={submitComment}
            >
              {busy ? "Sending…" : "Send"}
            </button>
            <button type="button" className="btn-ghost" onClick={() => setDone(true)}>
              Skip
            </button>
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="mt-3 text-sm text-signal">
          {error}
        </p>
      )}
    </section>
  );
}
