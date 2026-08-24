import { useCallback, useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";

import FeedbackPrompt from "../components/FeedbackPrompt.jsx";
import GhmcAutoFilerModal from "../components/GhmcAutoFilerModal.jsx";
import PriorityMeter from "../components/PriorityMeter.jsx";
import SlaWatch from "../components/SlaWatch.jsx";
import { api } from "../lib/api.js";
import { anonKey } from "../lib/identity.js";
import { shareIssue } from "../lib/share.js";
import { categoryLabel, STATUS_LABELS, timeAgo } from "../lib/format.js";

// The four signals a citizen can send about an issue they can see.
const VERIFICATIONS = [
  { type: "affected", label: "I am affected too" },
  { type: "still_there", label: "Still there" },
  { type: "work_started", label: "Work started" },
  { type: "resolved", label: "Resolved" },
];

export default function Issue() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const [issue, setIssue] = useState(null);
  const [complaint, setComplaint] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);
  const [copied, setCopied] = useState(false);
  const [shared, setShared] = useState(null);
  const [isGhmcModalOpen, setIsGhmcModalOpen] = useState(false);

  const load = useCallback(async () => {
    try {
      setIssue(await api.getIssue(id));
    } catch (err) {
      setError(err.message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  async function verify(type) {
    setBusy(type);
    setError(null);
    try {
      setIssue(await api.supportIssue(id, { verification_type: type, anon_key: anonKey() }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  async function loadComplaint() {
    setBusy("complaint");
    try {
      setComplaint(await api.getComplaint(id));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  async function share() {
    setError(null);
    try {
      const how = await shareIssue({
        title: issue.title,
        text: `${issue.affected_count} citizens affected. ${issue.title}`,
      });
      setShared(how);
      setTimeout(() => setShared(null), 2500);
    } catch {
      setError("Your browser blocked sharing. Copy the address bar link instead.");
    }
  }

  async function copyComplaint() {
    try {
      await navigator.clipboard.writeText(complaint.complaint_text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      setError("Your browser blocked the clipboard. Select the text and copy it manually.");
    }
  }

  function handleOpenOfficialChannel() {
    if (!complaint?.official_url) return;

    // Auto-copy complaint text for instant manual paste fallback
    try {
      navigator.clipboard.writeText(complaint.complaint_text);
      setCopied(true);
      setTimeout(() => setCopied(false), 3000);
    } catch (err) {
      console.warn("Auto-clipboard copy:", err);
    }
  }

  if (error && !issue) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-16">
        <p role="alert" className="border-l-4 border-signal bg-signal/5 px-4 py-3 text-sm">
          {error}
        </p>
      </div>
    );
  }

  if (!issue) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-16">
        <p className="font-data text-sm text-slate">Loading issue…</p>
      </div>
    );
  }

  const justJoined = params.get("joined") === "1";
  const justCreated = params.get("created") === "1";

  return (
    <div className="mx-auto max-w-2xl px-4 py-8">
      {(justJoined || justCreated) && (
        <p className="mb-6 border-l-4 border-verdigris bg-verdigris/5 px-4 py-3 text-sm">
          {justJoined
            ? "You have been added to this issue. Its priority now reflects one more affected citizen."
            : "Your issue is live. Share it so neighbours can confirm they are affected too."}
        </p>
      )}

      <p className="eyebrow">
        {categoryLabel(issue.category)}
        {issue.ward ? ` · ${issue.ward}` : ""}
        {issue.city ? ` · ${issue.city}` : ""}
      </p>

      <h1 className="mt-2 font-display text-3xl font-extrabold leading-tight">{issue.title}</h1>

      <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 font-data text-[11px] text-slate">
        <span>Reported {timeAgo(issue.created_at)}</span>
        <span aria-hidden="true">·</span>
        <span className="tabular-nums">
          {issue.latitude.toFixed(5)}, {issue.longitude.toFixed(5)}
        </span>
        {issue.is_demo && (
          <span className="border border-asphalt/25 px-1.5 py-0.5 uppercase tracking-signage">
            Demo data
          </span>
        )}
      </p>

      {issue.image_url && (
        <img
          src={issue.image_url}
          alt=""
          className="mt-6 max-h-80 w-full border border-asphalt/12 object-cover"
        />
      )}

      <p className="mt-6 leading-relaxed">{issue.description}</p>

      {issue.safety_risk && (
        <p className="mt-4 border-l-4 border-signal bg-signal/5 px-4 py-3 text-sm">
          Flagged as an immediate safety risk.
        </p>
      )}

      {/* ------------------------------------------------- priority */}
      <section className="plate mt-8 p-4">
        <PriorityMeter score={issue.priority_score} breakdown={issue.priority_breakdown} />
        <p className="mt-4 border-t border-asphalt/10 pt-3 text-xs leading-relaxed text-slate">
          Every point above comes from something you can check. Nothing here is a black-box
          ranking.
        </p>
      </section>

      {/* ------------------------------------------------- community */}
      <section className="mt-8">
        <h2 className="font-display text-lg font-extrabold">
          {issue.affected_count} citizens affected
        </h2>
        <p className="mt-1 text-sm text-slate">
          Seeing this problem yourself? Tell everyone what it looks like right now.
        </p>

        <div className="mt-4 grid grid-cols-2 gap-2">
          {VERIFICATIONS.map((option) => (
            <button
              key={option.type}
              type="button"
              className="btn-ghost w-full"
              disabled={busy === option.type}
              onClick={() => verify(option.type)}
            >
              {busy === option.type ? "Sending…" : option.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          className="mt-2 w-full px-2 py-2 font-data text-[11px] uppercase tracking-signage text-slate underline"
          disabled={busy === "incorrect"}
          onClick={() => verify("incorrect")}
        >
          This report is incorrect or outdated
        </button>

        {Object.keys(issue.verification_counts ?? {}).length > 0 && (
          <dl className="mt-4 flex flex-wrap gap-x-5 gap-y-1 font-data text-[11px] text-slate">
            {Object.entries(issue.verification_counts).map(([type, count]) => (
              <div key={type} className="flex gap-1.5">
                <dt className="uppercase tracking-signage">{type.replace(/_/g, " ")}</dt>
                <dd className="tabular-nums text-asphalt">{count}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>

      <button type="button" className="btn-ghost mt-3 w-full" onClick={share}>
        {shared === "copied" ? "Link copied" : shared === "shared" ? "Shared" : "Share this issue"}
      </button>

      {/* ------------------------------------------------- authority */}
      <section className="plate mt-8 p-4">
        <p className="eyebrow">Responsible authority</p>
        {issue.authority ? (
          <>
            <p className="mt-2 font-display text-base font-bold">{issue.authority.department}</p>
            <p className="text-sm text-slate">{issue.authority.authority_name}</p>
            {issue.authority.submission_channel && (
              <p className="mt-2 text-sm">
                Official channel: {issue.authority.submission_channel}
              </p>
            )}
            <div className="mt-3 flex flex-wrap gap-4 font-data text-[11px]">
              {issue.authority.official_url && (
                <a
                  href={issue.authority.official_url}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="underline"
                >
                  Open official portal
                </a>
              )}
              {issue.authority.phone && <span className="text-slate">{issue.authority.phone}</span>}
            </div>
            {/* Plan section 11: show where this row was verified from, or say plainly
                that it is unverified. This must never be hidden on the public page. */}
            <p className="mt-3 border-t border-asphalt/12 pt-3 font-data text-[10px] uppercase tracking-signage text-slate">
              Source: {issue.authority.source} · last checked {issue.authority.last_verified}
            </p>
          </>
        ) : (
          <p className="mt-2 text-sm text-slate">
            No verified authority entry for this location yet. The issue is still public and
            gathering support.
          </p>
        )}
      </section>

      {/* ------------------------------------------------- timeline */}
      <section className="mt-8">
        <h2 className="eyebrow">Status</h2>
        <ol className="mt-3 space-y-3 border-l border-asphalt/15 pl-4">
          {issue.events.map((event, index) => (
            <li key={index} className="relative">
              <span
                className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 bg-chevron"
                aria-hidden="true"
              />
              <p className="font-display text-sm font-bold">
                {STATUS_LABELS[event.status] ?? event.status}
              </p>
              {event.notes && <p className="text-sm text-slate">{event.notes}</p>}
              <p className="font-data text-[10px] uppercase tracking-signage text-slate">
                {timeAgo(event.created_at)} · {event.source}
              </p>
            </li>
          ))}
        </ol>
      </section>

      <SlaWatch issueId={issue.id} sla={issue.sla} />

      {/* ------------------------------------------------- authority filing */}
      <section className="mt-8">
        <h2 className="font-display text-lg font-extrabold">Take it to the authority</h2>

        {/* Hyderabad only. The `|| !issue.city` clause that used to be here offered GHMC
            filing for a Bengaluru or Delhi issue whose city failed to reverse-geocode --
            both are documented beta cities, so that routed citizens to the wrong body. */}
        {(issue.city?.toLowerCase() === "hyderabad" ||
          issue.authority?.authority_name?.toLowerCase().includes("ghmc")) && (
          <div className="plate mt-4 p-5 border-2 border-chevron bg-chalk shadow-sm">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 bg-chevron px-2 py-0.5 font-data text-[10px] font-extrabold uppercase tracking-signage text-asphalt">
                <span>⚡</span> 1-Click GHMC Direct Filing
              </span>
              <span className="font-data text-[10px] uppercase tracking-signage text-slate">
                Official Portal
              </span>
            </div>
            <h3 className="mt-2.5 font-display text-base font-extrabold text-asphalt">
              Auto-File with Greater Hyderabad Municipal Corporation
            </h3>
            <p className="mt-1 text-xs text-slate leading-relaxed">
              Our automated backend agent maps this report to the official GHMC portal (Zone, Circle,
              Category & Photographic Evidence) and returns your official Grievance Reference ID.
            </p>
            <button
              type="button"
              className="btn-primary mt-4 w-full justify-center"
              onClick={() => setIsGhmcModalOpen(true)}
            >
              ⚡ Auto-File with GHMC (Instant SMS OTP)
            </button>
          </div>
        )}

        <div className="mt-6 pt-4 border-t border-asphalt/15">
          <p className="eyebrow mb-2">Manual Submission Option</p>
          {!complaint ? (
            <>
              <p className="mt-1 text-sm text-slate">
                Prefer to submit yourself? We draft the exact complaint text for you to copy or paste into any helpline.
              </p>
              <button
                type="button"
                className="btn-ghost mt-3 w-full"
                disabled={busy === "complaint"}
                onClick={loadComplaint}
              >
                {busy === "complaint" ? "Drafting…" : "Draft complaint text"}
              </button>
            </>
          ) : (
            <div className="mt-4 space-y-4">
              <p className="text-sm text-slate">{complaint.instructions}</p>
              <pre className="plate max-h-80 overflow-auto whitespace-pre-wrap p-4 font-data text-[12px] leading-relaxed">
                {complaint.complaint_text}
              </pre>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn-dark flex-1" onClick={copyComplaint}>
                  {copied ? "Copied" : "Copy complaint"}
                </button>
                {complaint.official_url && (
                  <a
                    href={complaint.official_url}
                    target="_blank"
                    rel="noreferrer noopener"
                    onClick={handleOpenOfficialChannel}
                    className="btn-ghost flex-1 text-center"
                  >
                    Open official channel
                  </a>
                )}
                <button type="button" className="btn-ghost flex-1" onClick={share}>
                  {shared ? "Shared" : "Share"}
                </button>
              </div>
            </div>
          )}
        </div>
      </section>

      {/* GHMC Auto-Filer Interactive Modal */}
      <GhmcAutoFilerModal
        isOpen={isGhmcModalOpen}
        onClose={() => setIsGhmcModalOpen(false)}
        issue={issue}
        onSuccess={() => load()}
      />

      {/* Asked only of the person who just filed or joined -- not every visitor. */}
      {(justCreated || justJoined) && <FeedbackPrompt issueId={issue.id} />}

      {error && (
        <p role="alert" className="mt-6 border-l-4 border-signal bg-signal/5 px-4 py-3 text-sm">
          {error}
        </p>
      )}
    </div>
  );
}
