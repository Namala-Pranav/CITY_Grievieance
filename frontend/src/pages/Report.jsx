import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../lib/api.js";
import { anonKey } from "../lib/identity.js";
import { CATEGORY_LABELS, SEVERITY_LABELS, metres, timeAgo } from "../lib/format.js";
import { compressImage } from "../lib/imageCompressor.js";
import CameraCapture from "../components/CameraCapture.jsx";
import LocationAlertModal from "../components/LocationAlertModal.jsx";

// Falls back to the pilot city centre only as an emergency preview reference.
const FALLBACK_POSITION = {
  latitude: 17.4948,
  longitude: 78.3996,
  label: "Hyderabad (approximate - GPS not granted)",
};

const STEPS = ["Photo", "Location", "What it is", "Who owns it"];

function Stepper({ current }) {
  return (
    <ol className="flex flex-wrap gap-x-5 gap-y-1">
      {STEPS.map((label, index) => {
        const state = index < current ? "done" : index === current ? "active" : "todo";
        return (
          <li key={label} className="flex items-center gap-1.5">
            <span
              className={`font-data text-[10px] tabular-nums ${
                state === "todo" ? "text-slate/50" : "text-asphalt"
              }`}
            >
              {String(index + 1).padStart(2, "0")}
            </span>
            <span
              className={`font-data text-[10px] uppercase tracking-signage ${
                state === "active"
                  ? "border-b-2 border-chevron text-asphalt"
                  : state === "done"
                    ? "text-slate"
                    : "text-slate/50"
              }`}
            >
              {label}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export default function Report() {
  const navigate = useNavigate();
  const fileInput = useRef(null);

  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [note, setNote] = useState("");
  const [position, setPosition] = useState(null);
  const [locating, setLocating] = useState(true);
  const [isLocationTraced, setIsLocationTraced] = useState(false);
  const [showLocationModal, setShowLocationModal] = useState(false);

  const [result, setResult] = useState(null);
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  // Step 03 means "the interpreter is deciding what this is". `busy` cannot express
  // that: it is also set while compressing an upload, and on a *re-upload* the previous
  // file is still in state, so `busy && file` lit step 03 during compression.
  const [analysing, setAnalysing] = useState(false);
  const [error, setError] = useState(null);

  function requestLocation() {
    setLocating(true);
    if (!navigator.geolocation) {
      setPosition(FALLBACK_POSITION);
      setIsLocationTraced(false);
      setLocating(false);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setPosition({
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          label: null,
        });
        setIsLocationTraced(true);
        setLocating(false);
      },
      (err) => {
        console.warn("Geolocation acquisition failed:", err);
        setPosition(FALLBACK_POSITION);
        setIsLocationTraced(false);
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  }

  useEffect(() => {
    requestLocation();
  }, []);

  useEffect(() => {
    if (!file) {
      setPreview(null);
      return undefined;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  async function handleFileInputChange(event) {
    const rawFile = event.target.files?.[0];
    if (!rawFile) return;
    try {
      setBusy(true);
      const compressed = await compressImage(rawFile, 1600, 0.85);
      setFile(compressed);
    } catch (err) {
      console.error("Compression error:", err);
      setFile(rawFile);
    } finally {
      setBusy(false);
    }
  }

  async function analyze() {
    if (!file) return;

    // Check if location is traced
    if (!position || !isLocationTraced) {
      setShowLocationModal(true);
      return;
    }

    setBusy(true);
    setAnalysing(true);
    setError(null);
    try {
      const data = await api.analyze({
        file,
        latitude: position.latitude,
        longitude: position.longitude,
        note,
      });
      setResult(data);
      setDraft({
        category: data.analysis.category,
        title: data.analysis.title,
        description: data.analysis.description,
        severity: data.analysis.severity,
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
      setAnalysing(false);
    }
  }

  async function joinExisting(issueId) {
    setBusy(true);
    setError(null);
    try {
      await api.supportIssue(issueId, { verification_type: "affected", anon_key: anonKey() });
      navigate(`/issue/${issueId}?joined=1`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  async function createIssue() {
    setBusy(true);
    setError(null);
    try {
      const issue = await api.createIssue({
        ...draft,
        latitude: result.location.latitude,
        longitude: result.location.longitude,
        image_url: result.image_url,
        address: result.location.address,
        city: result.location.city,
        ward: result.location.ward,
        ai_confidence: result.analysis.confidence,
        ai_provider: result.analysis.provider,
        safety_risk: result.analysis.safety_risk,
        anon_key: anonKey(),
      });
      navigate(`/issue/${issue.id}?created=1`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  const step = file ? 1 : 0;

  return (
    <div className="mx-auto max-w-2xl px-4 py-8">
      {/* 02 is chosen, 03 is being determined by the analyze call, 04 is the answer. */}
      <Stepper current={result ? 3 : analysing ? 2 : step} />

      <h1 className="mt-6 font-display text-3xl font-extrabold leading-tight">
        {result ? "Here is what we found" : "What is wrong with your city?"}
      </h1>

      {!result && (
        <p className="mt-2 max-w-md text-slate">
          One live photo. We identify the problem, find the responsible authority, and check whether
          your neighbours have already reported it.
        </p>
      )}

      {error && (
        <p
          role="alert"
          className="mt-6 border-l-4 border-signal bg-signal/5 px-4 py-3 text-sm text-asphalt"
        >
          {error}
        </p>
      )}

      {!result && (
        <section className="mt-8 space-y-6">
          {/* Camera Viewfinder or Frozen Snapshot Preview */}
          {!preview ? (
            <div>
              <p className="eyebrow mb-2">Live Camera Viewfinder</p>
              <CameraCapture
                onCapture={(compressedFile) => setFile(compressedFile)}
                position={position}
                locating={locating}
                onRequestLocation={requestLocation}
              />
              <div className="mt-2 flex items-center justify-between">
                <span className="font-data text-[11px] uppercase tracking-signage text-slate">
                  High-res capture · Auto-compressed
                </span>
                <button
                  type="button"
                  onClick={() => fileInput.current?.click()}
                  className="font-data text-[11px] uppercase tracking-signage text-slate underline hover:text-asphalt"
                >
                  Upload file fallback
                </button>
              </div>
              <input
                ref={fileInput}
                type="file"
                accept="image/*"
                className="sr-only"
                onChange={handleFileInputChange}
              />
            </div>
          ) : (
            <div className="space-y-3">
              <div className="plate overflow-hidden border-2 border-asphalt relative">
                <img
                  src={preview}
                  alt="Captured civic issue"
                  className="max-h-80 w-full object-cover"
                />
                <div className="absolute top-3 left-3 bg-asphalt/80 backdrop-blur-sm px-2.5 py-1 text-[11px] font-data text-paint border border-paint/20 rounded">
                  ✓ Photo Captured & Compressed
                </div>
              </div>

              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setFile(null);
                    setPreview(null);
                  }}
                  className="btn-ghost flex-1 justify-center border border-asphalt/20 text-xs py-2"
                >
                  🔄 Retake Photo
                </button>
              </div>
            </div>
          )}

          <div>
            <label htmlFor="note" className="eyebrow">
              Anything to add <span className="normal-case tracking-normal">(optional)</span>
            </label>
            <input
              id="note"
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder="e.g. gets worse when it rains"
              className="plate mt-2 w-full px-3 py-2.5 text-sm outline-none placeholder:text-slate/60"
            />
          </div>

          <div className="plate px-4 py-3">
            <div className="flex items-center justify-between">
              <p className="eyebrow">Location Tracking</p>
              <button
                type="button"
                onClick={requestLocation}
                className="font-data text-[10px] uppercase text-slate underline hover:text-asphalt"
              >
                {locating ? "Refreshing…" : "Refresh GPS"}
              </button>
            </div>
            <p className="mt-1 font-data text-sm tabular-nums flex items-center gap-2">
              <span
                className={`h-2 w-2 rounded-full ${
                  locating
                    ? "bg-chevron animate-pulse"
                    : isLocationTraced
                    ? "bg-verdigris"
                    : "bg-signal"
                }`}
              />
              {locating
                ? "Locating your device…"
                : position
                ? `${position.latitude.toFixed(5)}, ${position.longitude.toFixed(5)}`
                : "No location available"}
            </p>
            {!isLocationTraced && !locating && (
              <p className="mt-1 text-xs text-signal font-semibold">
                ⚠️ Exact location not traced. Tap &quot;Refresh GPS&quot; or enable location permissions.
              </p>
            )}
          </div>

          <button
            type="button"
            className="btn-primary w-full"
            disabled={!file || locating || busy}
            onClick={analyze}
          >
            {busy ? "Reading the photo…" : "Identify this problem"}
          </button>
        </section>
      )}

      {result && (
        <section className="mt-8 space-y-8">
          <ConfirmPanel result={result} draft={draft} setDraft={setDraft} preview={preview} />

          {result.duplicates.length > 0 ? (
            <DuplicatePanel
              duplicates={result.duplicates}
              busy={busy}
              onJoin={joinExisting}
              onCreate={createIssue}
            />
          ) : (
            <div className="space-y-3">
              <button
                type="button"
                className="btn-primary w-full"
                disabled={busy}
                onClick={createIssue}
              >
                {busy ? "Creating…" : "Create this civic issue"}
              </button>
              <p className="text-center font-data text-[11px] text-slate">
                No matching issue nearby — this will be a new one.
              </p>
            </div>
          )}
        </section>
      )}

      {/* Location Warning Alert Modal */}
      <LocationAlertModal
        isOpen={showLocationModal}
        onClose={() => setShowLocationModal(false)}
        onRetry={requestLocation}
      />
    </div>
  );
}

function ConfirmPanel({ result, draft, setDraft, preview }) {
  const [editing, setEditing] = useState(false);
  const { analysis, location, authority, authority_note: authorityNote } = result;
  const confidence = Math.round(analysis.confidence * 100);

  return (
    <div className="space-y-6">
      <div className="plate overflow-hidden">
        {preview && <img src={preview} alt="" className="max-h-56 w-full object-cover" />}

        <div className="p-4">
          <div className="flex items-baseline justify-between gap-3">
            <p className="eyebrow">AI civic interpreter</p>
            <p className="font-data text-[11px] tabular-nums text-slate">
              {confidence}% confident · {analysis.provider}
            </p>
          </div>

          {editing ? (
            <div className="mt-3 space-y-3">
              <div>
                <label htmlFor="category" className="eyebrow">
                  Category
                </label>
                <select
                  id="category"
                  value={draft.category}
                  onChange={(e) => setDraft({ ...draft, category: e.target.value })}
                  className="plate mt-1 w-full px-3 py-2 text-sm"
                >
                  {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="title" className="eyebrow">
                  Title
                </label>
                <input
                  id="title"
                  value={draft.title}
                  onChange={(e) => setDraft({ ...draft, title: e.target.value })}
                  className="plate mt-1 w-full px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="description" className="eyebrow">
                  Description
                </label>
                <textarea
                  id="description"
                  rows={4}
                  value={draft.description}
                  onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                  className="plate mt-1 w-full px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="severity" className="eyebrow">
                  Severity
                </label>
                <select
                  id="severity"
                  value={draft.severity}
                  onChange={(e) => setDraft({ ...draft, severity: e.target.value })}
                  className="plate mt-1 w-full px-3 py-2 text-sm"
                >
                  {Object.entries(SEVERITY_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <button type="button" className="btn-ghost" onClick={() => setEditing(false)}>
                Done
              </button>
            </div>
          ) : (
            <>
              <h2 className="mt-2 font-display text-xl font-extrabold">{draft.title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-slate">{draft.description}</p>
              <p className="mt-3 font-data text-[11px] uppercase tracking-signage text-slate">
                {CATEGORY_LABELS[draft.category]} · {SEVERITY_LABELS[draft.severity]} severity
                {analysis.safety_risk ? " · Safety risk" : ""}
              </p>
              <button
                type="button"
                onClick={() => setEditing(true)}
                className="mt-3 font-data text-[11px] uppercase tracking-signage underline"
              >
                Not right? Edit it
              </button>
            </>
          )}
        </div>
      </div>

      <div className="plate p-4">
        <p className="eyebrow">Civic portal finder</p>
        {authority ? (
          <>
            <p className="mt-2 font-display text-base font-bold">{authority.department}</p>
            <p className="text-sm text-slate">{authority.authority_name}</p>
            <p className="mt-2 font-data text-[11px] text-slate">
              {location.city}
              {location.ward ? ` · ${location.ward}` : ""}
            </p>
            <p className="mt-2 text-xs text-slate">{authorityNote}</p>
          </>
        ) : (
          <p className="mt-2 text-sm text-slate">{authorityNote}</p>
        )}
      </div>
    </div>
  );
}

function DuplicatePanel({ duplicates, busy, onJoin, onCreate }) {
  // The engine returns up to five ranked candidates. Showing only the first meant a
  // citizen whose problem was the second-best match had no way to join it, and would
  // file the duplicate the whole feature exists to prevent.
  const [selected, setSelected] = useState(0);
  const chosen = duplicates[selected];
  const others = duplicates.length - 1;

  return (
    <div className="border-2 border-asphalt bg-chevron/10 p-4">
      <p className="eyebrow">This may already be reported</p>
      <h2 className="mt-2 font-display text-xl font-extrabold leading-snug">{chosen.title}</h2>
      <p className="mt-1 font-data text-[11px] text-slate">
        {metres(chosen.distance_m)} away · {timeAgo(chosen.created_at)} · {chosen.reason}
      </p>

      <p className="mt-4 font-data text-3xl font-bold tabular-nums">
        {chosen.affected_count}
        <span className="ml-2 font-body text-sm font-normal text-slate">citizens affected</span>
      </p>

      {others > 0 && (
        <fieldset className="mt-4 border-t border-asphalt/15 pt-3">
          <legend className="eyebrow">
            {others} other nearby {others === 1 ? "match" : "matches"}
          </legend>
          <div className="mt-2 space-y-1">
            {duplicates.map((candidate, index) => (
              <label
                key={candidate.issue_id}
                className="flex cursor-pointer items-baseline gap-2 text-sm"
              >
                <input
                  type="radio"
                  name="duplicate-choice"
                  checked={index === selected}
                  onChange={() => setSelected(index)}
                  disabled={busy}
                />
                <span className={index === selected ? "font-semibold" : ""}>
                  {candidate.title}
                </span>
                <span className="font-data text-[10px] text-slate">
                  {metres(candidate.distance_m)}
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      )}

      <p className="mt-4 text-sm leading-relaxed">
        Joining adds your voice to one strong issue instead of filing a duplicate complaint.
      </p>

      <div className="mt-5 space-y-2">
        <button
          type="button"
          className="btn-dark w-full"
          disabled={busy}
          onClick={() => onJoin(chosen.issue_id)}
        >
          {busy ? "Adding you…" : "I am affected too"}
        </button>
        <button type="button" className="btn-ghost w-full" disabled={busy} onClick={onCreate}>
          This is a different problem
        </button>
      </div>
    </div>
  );
}
