import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api.js";

const PREP_STEPS = [
  "Verifying OTP with the GHMC portal…",
  "Resolving Zone, Circle & department taxonomy…",
  "Entering location, description & photo evidence…",
  "Capturing the filled form for your review…",
];

export default function GhmcAutoFilerModal({ isOpen, onClose, issue, onSuccess }) {
  // 'mobile' | 'otp' | 'preparing' | 'review' | 'submitting' | 'done'
  const [step, setStep] = useState("mobile");
  const [mobile, setMobile] = useState("");
  const [otp, setOtp] = useState("");
  const [sessionId, setSessionId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [prepared, setPrepared] = useState(null);
  const [availableWards, setAvailableWards] = useState([]);
  const [citizenName, setCitizenName] = useState("");
  const [ward, setWard] = useState("");
  const [rejectionImage, setRejectionImage] = useState(null);
  const [previewImage, setPreviewImage] = useState(null);
  const [isMock, setIsMock] = useState(false);
  const [result, setResult] = useState(null);
  const [progressIndex, setProgressIndex] = useState(0);
  const [countdown, setCountdown] = useState(60);
  const [copied, setCopied] = useState(false);
  const [handoff, setHandoff] = useState(null);
  const [handoffLoading, setHandoffLoading] = useState(false);
  const [manualId, setManualId] = useState("");
  const [recorded, setRecorded] = useState(null);
  const [copiedField, setCopiedField] = useState(null);
  const errorRef = useRef(null);

  // Reset state when opening
  useEffect(() => {
    if (isOpen) {
      setStep("mobile");
      setMobile("");
      setOtp("");
      setSessionId(null);
      setLoading(false);
      setError(null);
      setPrepared(null);
      setAvailableWards([]);
      setCitizenName("");
      setWard("");
      setRejectionImage(null);
      setPreviewImage(null);
      setIsMock(false);
      setResult(null);
      setProgressIndex(0);
      setCountdown(60);
      setCopied(false);
      setHandoff(null);
      setHandoffLoading(false);
      setManualId("");
      setRecorded(null);
      setCopiedField(null);
    }
  }, [isOpen]);

  // Resend OTP countdown timer
  useEffect(() => {
    let timer;
    if (step === "otp" && countdown > 0) {
      timer = setInterval(() => {
        setCountdown((prev) => prev - 1);
      }, 1000);
    }
    return () => clearInterval(timer);
  }, [step, countdown]);

  // Animated progress text while the form is being filled
  useEffect(() => {
    let interval;
    if (step === "preparing") {
      interval = setInterval(() => {
        setProgressIndex((prev) => (prev < PREP_STEPS.length - 1 ? prev + 1 : prev));
      }, 1800);
    }
    return () => clearInterval(interval);
  }, [step]);

  if (!isOpen || !issue) return null;

  const isValidPhone = /^\d{10}$/.test(mobile.trim());
  const isValidOtp = /^\d{4,8}$/.test(otp.trim());
  const ticketId = result?.ghmc_ticket_id || null;
  const canSubmit =
    Boolean(citizenName.trim()) && (availableWards.length === 0 || Boolean(ward));

  async function handleSendOtp(e) {
    if (e) e.preventDefault();
    if (!isValidPhone) {
      setError("Please enter a valid 10-digit mobile number.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const res = await api.sendGhmcOtp(issue.id, mobile.trim());
      setSessionId(res.session_id);
      setStep("otp");
      setCountdown(60);
    } catch (err) {
      setError(err.message || "Failed to initiate GHMC OTP. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function handleVerifyOtp(e) {
    if (e) e.preventDefault();
    if (!isValidOtp) {
      setError("Please enter the OTP received via SMS.");
      return;
    }

    setLoading(true);
    setError(null);
    setStep("preparing");
    setProgressIndex(0);

    try {
      const res = await api.verifyGhmcOtp(issue.id, { sessionId, otp: otp.trim() });
      setPrepared(res.prepared);
      setAvailableWards(res.available_wards || []);
      setCitizenName(res.prepared.citizen_name || "");
      setWard(res.prepared.ward || "");
      setPreviewImage(res.preview_image || null);
      setIsMock(Boolean(res.is_mock));
      setStep("review");
    } catch (err) {
      setStep("otp");
      setError(err.message || "Verification failed. Please check the OTP and try again.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit() {
    setLoading(true);
    setError(null);
    setRejectionImage(null);
    setStep("submitting");
    try {
      const res = await api.submitGhmc(issue.id, {
        sessionId,
        citizenName: citizenName.trim(),
        ward,
      });

      if (res.status === "rejected") {
        // GHMC bounced the form. Nothing was filed; the session is still open.
        setError(res.message);
        setRejectionImage(res.result_image || null);
        setStep("review");
        // GHMC's reason sits above a tall screenshot — make sure it is seen.
        requestAnimationFrame(() =>
          errorRef.current?.scrollIntoView({ behavior: "smooth", block: "center" })
        );
        return;
      }

      setResult(res);
      setStep("done");
      if (onSuccess) onSuccess(res.ghmc_ticket_id);
    } catch (err) {
      setStep("review");
      setError(err.message || "Submission failed on the GHMC portal. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  // The handoff needs no browser session, so it works before OTP, after a
  // refusal, and when the portal itself is down.
  async function openHandoff() {
    setHandoffLoading(true);
    setError(null);
    try {
      const res = await api.ghmcHandoff(issue.id);
      setHandoff(res);
      setStep("handoff");
    } catch (err) {
      setError(err.message || "Could not prepare the GHMC filing details.");
    } finally {
      setHandoffLoading(false);
    }
  }

  async function copyField(name, value) {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(name);
      setTimeout(() => setCopiedField(null), 2500);
    } catch {
      // Clipboard unavailable — the text is on screen to select by hand.
    }
  }

  async function handleRecordId(e) {
    if (e) e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.recordGhmcId(issue.id, manualId.trim());
      setRecorded(res);
      if (onSuccess) onSuccess(res.complaint_id);
    } catch (err) {
      setError(err.message || "Could not record that complaint ID.");
    } finally {
      setLoading(false);
    }
  }

  async function handleCopyTicket() {
    if (!ticketId) return;
    try {
      await navigator.clipboard.writeText(ticketId);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // Clipboard unavailable — the ID is on screen anyway.
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-asphalt/80 backdrop-blur-sm p-4 overflow-y-auto">
      <div className="plate max-w-lg w-full bg-paint p-6 shadow-2xl relative border-2 border-asphalt/20 my-8">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-asphalt/15 pb-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center bg-chevron text-asphalt font-black text-sm">
              ⚡
            </span>
            <div>
              <h3 className="font-display text-lg font-extrabold uppercase tracking-signage text-asphalt">
                GHMC Grievance Auto-Filler
              </h3>
              <p className="font-data text-[10px] uppercase tracking-signage text-slate">
                Fills the official form — you press submit
              </p>
            </div>
          </div>
          {step !== "preparing" && step !== "submitting" && (
            <button
              type="button"
              onClick={onClose}
              className="text-slate hover:text-asphalt p-1 font-bold"
              aria-label="Close modal"
            >
              ✕
            </button>
          )}
        </div>

        {error && (
          <div
            ref={errorRef}
            role="alert"
            className="mt-4 border-l-4 border-signal bg-signal/10 p-3 text-xs text-asphalt"
          >
            <p className="font-bold text-signal">Attention</p>
            <p className="mt-0.5">{error}</p>
          </div>
        )}

        {/* STEP 1: MOBILE NUMBER */}
        {step === "mobile" && (
          <form onSubmit={handleSendOtp} className="mt-5 space-y-4">
            <p className="text-sm text-slate leading-relaxed">
              We fill this complaint into the official GHMC portal (
              <span className="font-data text-xs text-asphalt">igs.ghmc.gov.in</span>) with your location and
              category details. You review everything and submit it yourself — we never submit on your behalf.
            </p>

            <div className="plate p-3.5 bg-chalk space-y-1.5 text-xs text-slate border border-asphalt/10">
              <div className="flex justify-between">
                <span className="font-semibold text-asphalt">Issue:</span>
                <span className="font-medium truncate max-w-[240px] text-asphalt">{issue.title}</span>
              </div>
              <div className="flex justify-between">
                <span className="font-semibold text-asphalt">Ward / Location:</span>
                <span>{issue.ward || issue.city || "Hyderabad"}</span>
              </div>
              <div className="flex justify-between">
                <span className="font-semibold text-asphalt">Category:</span>
                <span className="capitalize">{issue.category.replace(/_/g, " ")}</span>
              </div>
            </div>

            <div>
              <label htmlFor="ghmc-mobile" className="block eyebrow mb-1.5">
                Citizen Mobile Number
              </label>
              <div className="flex">
                <span className="inline-flex items-center px-3.5 border border-r-0 border-asphalt/30 bg-asphalt/5 font-data text-sm text-asphalt font-semibold">
                  +91
                </span>
                <input
                  id="ghmc-mobile"
                  type="tel"
                  inputMode="numeric"
                  maxLength={10}
                  placeholder="9876543210"
                  value={mobile}
                  onChange={(e) => setMobile(e.target.value.replace(/\D/g, ""))}
                  className="w-full border border-asphalt/30 bg-chalk px-3.5 py-2.5 font-data text-sm text-asphalt placeholder:text-slate/50 focus:border-asphalt focus:outline-none"
                  autoFocus
                />
              </div>
              <p className="mt-1.5 font-data text-[10px] text-slate">
                GHMC sends a verification SMS OTP to this number. It is never stored permanently.
              </p>
            </div>

            <div className="pt-2 flex flex-col sm:flex-row gap-2">
              <button
                type="submit"
                disabled={!isValidPhone || loading}
                className="btn-primary flex-1 justify-center"
              >
                {loading ? "Connecting to GHMC…" : "Send Official OTP"}
              </button>
              <button
                type="button"
                className="btn-ghost flex-1 justify-center border border-asphalt/20"
                onClick={onClose}
              >
                Cancel
              </button>
            </div>
            <button
              type="button"
              onClick={openHandoff}
              disabled={handoffLoading}
              className="w-full text-center font-data text-[11px] underline text-slate hover:text-asphalt"
            >
              {handoffLoading ? "Preparing details…" : "Prefer to file it yourself on GHMC? →"}
            </button>
          </form>
        )}

        {/* STEP 2: OTP INPUT */}
        {step === "otp" && (
          <form onSubmit={handleVerifyOtp} className="mt-5 space-y-4">
            <div className="border-l-4 border-chevron bg-chevron/10 p-3 text-xs text-asphalt">
              <p className="font-semibold">SMS OTP Sent</p>
              <p className="mt-0.5 text-slate">
                GHMC sent an OTP to <span className="font-data font-bold text-asphalt">+91 {mobile}</span>.
              </p>
            </div>

            <div>
              <label htmlFor="ghmc-otp" className="block eyebrow mb-1.5">
                Enter GHMC SMS OTP
              </label>
              <input
                id="ghmc-otp"
                type="text"
                inputMode="numeric"
                maxLength={8}
                placeholder="Enter OTP"
                value={otp}
                onChange={(e) => setOtp(e.target.value.trim())}
                className="w-full border border-asphalt/30 bg-chalk px-3.5 py-2.5 font-data text-base text-center tracking-widest text-asphalt focus:border-asphalt focus:outline-none"
                autoFocus
              />
            </div>

            <div className="flex items-center justify-between text-xs font-data">
              <span className="text-slate">
                {countdown > 0 ? (
                  `Resend code in ${countdown}s`
                ) : (
                  <button
                    type="button"
                    onClick={handleSendOtp}
                    disabled={loading}
                    className="underline text-asphalt font-bold hover:text-chevron"
                  >
                    Resend OTP
                  </button>
                )}
              </span>
              <button
                type="button"
                onClick={() => setStep("mobile")}
                className="underline text-slate hover:text-asphalt"
              >
                Change mobile number
              </button>
            </div>

            <div className="pt-2 flex flex-col sm:flex-row gap-2">
              <button
                type="submit"
                disabled={!isValidOtp || loading}
                className="btn-primary flex-1 justify-center"
              >
                Verify & Fill Form
              </button>
              <button
                type="button"
                className="btn-ghost flex-1 justify-center border border-asphalt/20"
                onClick={onClose}
              >
                Cancel
              </button>
            </div>
            <p className="font-data text-[10px] text-slate text-center">
              Nothing is filed yet — you get a review screen before anything is submitted.
            </p>
          </form>
        )}

        {/* STEP 3: FILLING THE FORM */}
        {(step === "preparing" || step === "submitting") && (
          <div className="mt-6 py-6 text-center space-y-5">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-chevron/20 border-2 border-chevron animate-pulse">
              <span className="text-2xl">⚡</span>
            </div>

            <div>
              <h4 className="font-display text-base font-extrabold text-asphalt uppercase tracking-signage">
                {step === "preparing" ? "Filling the GHMC Form" : "Submitting to GHMC"}
              </h4>
              <p className="mt-1 font-data text-xs text-slate transition-all duration-300">
                {step === "preparing"
                  ? PREP_STEPS[progressIndex]
                  : "Sending the form you approved and reading GHMC's response…"}
              </p>
            </div>

            {step === "preparing" && (
              <div className="plate p-3 text-left space-y-2 text-xs font-data border border-asphalt/15 bg-chalk/60">
                {PREP_STEPS.map((stepText, idx) => {
                  const isDone = idx < progressIndex;
                  const isCurrent = idx === progressIndex;
                  return (
                    <div
                      key={idx}
                      className={`flex items-center gap-2.5 transition-opacity duration-300 ${
                        isDone ? "text-verdigris font-semibold" : isCurrent ? "text-asphalt font-bold" : "text-slate/40"
                      }`}
                    >
                      <span>{isDone ? "✓" : isCurrent ? "▶" : "○"}</span>
                      <span className="truncate">{stepText.replace("…", "")}</span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* STEP 4: REVIEW BEFORE SUBMITTING */}
        {step === "review" && prepared && (
          <div className="mt-5 space-y-4">
            <div className="border-l-4 border-chevron bg-chevron/10 p-3 text-xs text-asphalt">
              <p className="font-semibold">Nothing has been filed yet</p>
              <p className="mt-0.5 text-slate">
                The GHMC form is filled and waiting. Check the details, then submit it yourself.
              </p>
            </div>

            {isMock && (
              <div className="border-l-4 border-signal bg-signal/10 p-3 text-xs text-asphalt">
                <p className="font-bold text-signal">Simulation mode</p>
                <p className="mt-0.5">
                  <span className="font-data">GHMC_MOCK_MODE</span> is on. No browser touched the GHMC portal
                  and submitting will not file a real complaint.
                </p>
              </div>
            )}

            {previewImage && (
              <div>
                <p className="eyebrow mb-1.5">Proof — the filled GHMC form, not yet submitted</p>
                <img
                  src={previewImage}
                  alt="Screenshot of the filled, unsubmitted GHMC grievance form"
                  className="w-full border border-asphalt/20"
                />
              </div>
            )}

            {rejectionImage && (
              <div>
                <p className="eyebrow mb-1.5">GHMC's response to the last attempt</p>
                <p className="mb-2 font-data text-[10px] text-slate">
                  If GHMC keeps refusing, you can file it by hand — the link below carries
                  the same values across.
                </p>
                <img
                  src={rejectionImage}
                  alt="Screenshot of the GHMC page after a rejected submission"
                  className="w-full border border-signal/40"
                />
              </div>
            )}

            <div className="plate p-3.5 bg-chalk space-y-1.5 text-xs text-slate border border-asphalt/10">
              {[
                ["Mobile", prepared.mobile_number],
                ["Zone", prepared.zone],
                ["Circle", prepared.circle],
                ["Category", prepared.category],
                ["Subcategory", prepared.subcategory],
                ["Landmark", prepared.landmark],
              ]
                .filter(([, value]) => value)
                .map(([label, value]) => (
                  <div key={label} className="flex justify-between gap-4">
                    <span className="font-semibold text-asphalt whitespace-nowrap">{label}:</span>
                    <span className="text-right text-asphalt">{value}</span>
                  </div>
                ))}
              <div className="flex justify-between gap-4">
                <span className="font-semibold text-asphalt whitespace-nowrap">Photo:</span>
                <span className="text-right">
                  {prepared.photo_attached ? "Attached" : prepared.photo_note || "Not attached"}
                </span>
              </div>
            </div>

            <div>
              <label htmlFor="ghmc-name" className="block eyebrow mb-1.5">
                Citizen Name (required by GHMC)
              </label>
              <input
                id="ghmc-name"
                type="text"
                maxLength={120}
                placeholder="Name as you want it on the complaint"
                value={citizenName}
                onChange={(e) => setCitizenName(e.target.value)}
                className="w-full border border-asphalt/30 bg-chalk px-3.5 py-2.5 font-data text-sm text-asphalt placeholder:text-slate/50 focus:border-asphalt focus:outline-none"
              />
            </div>

            {availableWards.length > 0 && (
              <div>
                <label htmlFor="ghmc-ward" className="block eyebrow mb-1.5">
                  Ward (required by GHMC)
                </label>
                <select
                  id="ghmc-ward"
                  value={ward}
                  onChange={(e) => setWard(e.target.value)}
                  className="w-full border border-asphalt/30 bg-chalk px-3.5 py-2.5 font-data text-sm text-asphalt focus:border-asphalt focus:outline-none"
                >
                  <option value="">Select your ward…</option>
                  {availableWards.map((w) => (
                    <option key={w} value={w}>
                      {w}
                    </option>
                  ))}
                </select>
                <p className="mt-1.5 font-data text-[10px] text-slate">
                  These are the wards GHMC itself lists for {prepared.circle || "this circle"}. We do not
                  guess this — pick the one your location falls in.
                </p>
              </div>
            )}

            <div>
              <p className="eyebrow mb-1.5">Complaint text</p>
              <pre className="plate max-h-32 overflow-y-auto whitespace-pre-wrap bg-chalk p-3 font-data text-[11px] leading-relaxed text-asphalt border border-asphalt/10">
                {prepared.description}
              </pre>
            </div>

            <div className="pt-1 flex flex-col sm:flex-row gap-2">
              <button
                type="button"
                disabled={loading || !canSubmit}
                onClick={handleSubmit}
                className="btn-primary flex-1 justify-center"
              >
                Submit to GHMC
              </button>
              <button
                type="button"
                className="btn-ghost flex-1 justify-center border border-asphalt/20"
                onClick={onClose}
              >
                Don't submit
              </button>
            </div>
            <button
              type="button"
              onClick={openHandoff}
              disabled={handoffLoading}
              className="w-full text-center font-data text-[11px] underline text-slate hover:text-asphalt"
            >
              {handoffLoading ? "Preparing details…" : "File it myself on GHMC instead →"}
            </button>
            <p className="font-data text-[10px] text-slate text-center">
              AskMyCity is not affiliated with GHMC and cannot promise a resolution.
            </p>
          </div>
        )}

        {/* STEP 4b: FILE IT YOURSELF */}
        {step === "handoff" && handoff && (
          <div className="mt-5 space-y-4">
            {recorded ? (
              <>
                <div className="border-l-4 border-verdigris bg-verdigris/10 p-4">
                  <h4 className="font-display text-base font-bold text-asphalt">
                    Complaint ID recorded
                  </h4>
                  <p className="mt-1 text-xs text-slate">{recorded.message}</p>
                </div>
                <div className="plate p-4 bg-chalk border border-asphalt/20 space-y-2 text-center">
                  <p className="eyebrow text-slate">Reported by you — not verified by us</p>
                  <div className="font-data text-xl font-black text-asphalt tracking-wider bg-asphalt/5 py-2.5 px-4 border border-asphalt/15">
                    {recorded.complaint_id}
                  </div>
                </div>
                <button type="button" className="btn-dark w-full justify-center" onClick={onClose}>
                  Done & View Timeline
                </button>
              </>
            ) : (
              <>
                <div className="border-l-4 border-chevron bg-chevron/10 p-3 text-xs text-asphalt">
                  <p className="font-semibold">File it on GHMC yourself</p>
                  <p className="mt-0.5 text-slate">
                    GHMC's form cannot be pre-filled from here — their portal has no prefill
                    link and the session lives on their side. Here is exactly what to enter.
                  </p>
                </div>

                <ol className="space-y-2 text-xs text-slate">
                  <li>
                    <span className="font-semibold text-asphalt">1.</span> Open the portal and
                    verify your mobile number with GHMC's OTP.
                  </li>
                  <li>
                    <span className="font-semibold text-asphalt">2.</span> Set the dropdowns to
                    the values below, and pick your Ward.
                  </li>
                  <li>
                    <span className="font-semibold text-asphalt">3.</span> Paste the complaint
                    text, attach your photo, and press Submit.
                  </li>
                </ol>

                <div className="plate p-3.5 bg-chalk space-y-1.5 text-xs text-slate border border-asphalt/10">
                  {[
                    ["Zone", handoff.zone],
                    ["Circle", handoff.circle],
                    ["Category", handoff.category],
                    ["Sub Category", handoff.subcategory],
                  ].map(([label, value]) => (
                    <div key={label} className="flex justify-between gap-4">
                      <span className="font-semibold text-asphalt whitespace-nowrap">{label}:</span>
                      <span className="text-right text-asphalt">{value}</span>
                    </div>
                  ))}
                  <div className="flex justify-between gap-4 border-t border-asphalt/10 pt-1.5">
                    <span className="font-semibold text-asphalt whitespace-nowrap">Ward:</span>
                    <span className="text-right text-signal font-semibold">You choose</span>
                  </div>
                </div>

                <p className="font-data text-[10px] text-slate">{handoff.ward_note}</p>

                <div>
                  <p className="eyebrow mb-1.5">Grievance description</p>
                  <pre className="plate max-h-32 overflow-y-auto whitespace-pre-wrap bg-chalk p-3 font-data text-[11px] leading-relaxed text-asphalt border border-asphalt/10">
                    {handoff.description}
                  </pre>
                </div>

                <div className="flex flex-col sm:flex-row gap-2">
                  <button
                    type="button"
                    onClick={() => copyField("description", handoff.description)}
                    className="btn-ghost flex-1 justify-center text-xs py-2 border border-asphalt/20"
                  >
                    {copiedField === "description" ? "✓ Copied" : "Copy complaint text"}
                  </button>
                  <button
                    type="button"
                    onClick={() => copyField("landmark", handoff.landmark)}
                    className="btn-ghost flex-1 justify-center text-xs py-2 border border-asphalt/20"
                  >
                    {copiedField === "landmark" ? "✓ Copied" : "Copy landmark"}
                  </button>
                </div>

                <a
                  href={handoff.portal_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-primary w-full justify-center"
                >
                  Open GHMC portal ↗
                </a>

                <form onSubmit={handleRecordId} className="border-t border-asphalt/10 pt-3 space-y-2">
                  <label htmlFor="ghmc-manual-id" className="block eyebrow">
                    Filed it? Enter the complaint ID GHMC gave you
                  </label>
                  <div className="flex gap-2">
                    <input
                      id="ghmc-manual-id"
                      type="text"
                      placeholder="2408266087001"
                      value={manualId}
                      onChange={(e) => setManualId(e.target.value.trim())}
                      className="w-full border border-asphalt/30 bg-chalk px-3.5 py-2.5 font-data text-sm text-asphalt placeholder:text-slate/50 focus:border-asphalt focus:outline-none"
                    />
                    <button
                      type="submit"
                      disabled={loading || !/^[A-Za-z0-9/_-]{6,20}$/.test(manualId)}
                      className="btn-dark px-4 justify-center whitespace-nowrap"
                    >
                      Record
                    </button>
                  </div>
                  <p className="font-data text-[10px] text-slate">{handoff.disclaimer}</p>
                </form>
              </>
            )}
          </div>
        )}

        {/* STEP 5: RESULT */}
        {step === "done" && result && (
          <div className="mt-5 space-y-5">
            {result.status === "success" && (
              <div className="border-l-4 border-verdigris bg-verdigris/10 p-4">
                <div className="flex items-center gap-2 text-verdigris">
                  <span className="text-xl font-bold">✓</span>
                  <h4 className="font-display text-base font-bold text-asphalt">Grievance submitted</h4>
                </div>
                <p className="mt-1 text-xs text-slate">{result.message}</p>
              </div>
            )}

            {result.status === "submitted_unconfirmed" && (
              <div className="border-l-4 border-signal bg-signal/10 p-4">
                <h4 className="font-display text-base font-bold text-asphalt">Submitted, not confirmed</h4>
                <p className="mt-1 text-xs text-slate">{result.message}</p>
              </div>
            )}

            {result.status === "simulated" && (
              <div className="border-l-4 border-signal bg-signal/10 p-4">
                <h4 className="font-display text-base font-bold text-asphalt">Simulated only</h4>
                <p className="mt-1 text-xs text-slate">{result.message}</p>
              </div>
            )}

            {ticketId && (
              <div className="plate p-4 bg-chalk border border-asphalt/20 space-y-3 text-center">
                <p className="eyebrow text-slate">
                  {result.is_mock ? "Simulated reference (not a real ID)" : "GHMC Complaint ID"}
                </p>
                <div className="font-data text-xl sm:text-2xl font-black text-asphalt tracking-wider bg-asphalt/5 py-2.5 px-4 border border-asphalt/15">
                  {ticketId}
                </div>
                <button
                  type="button"
                  onClick={handleCopyTicket}
                  className="btn-ghost text-xs py-1.5 px-3 uppercase tracking-signage w-full justify-center"
                >
                  {copied ? "✓ Copied to Clipboard" : "Copy Complaint ID"}
                </button>
              </div>
            )}

            {result.result_image && (
              <details className="plate border border-asphalt/10 bg-chalk p-3">
                <summary className="cursor-pointer eyebrow">View GHMC's response page</summary>
                <img
                  src={result.result_image}
                  alt="Screenshot of the GHMC page after submission"
                  className="mt-2 w-full border border-asphalt/15"
                />
              </details>
            )}

            {result.status === "submitted_unconfirmed" && (
              <button
                type="button"
                onClick={openHandoff}
                disabled={handoffLoading}
                className="btn-ghost w-full justify-center border border-asphalt/20 text-xs"
              >
                {handoffLoading ? "Preparing details…" : "File it myself on GHMC instead →"}
              </button>
            )}

            {!result.is_mock && (
              <div className="text-xs text-slate leading-relaxed border-t border-asphalt/10 pt-3">
                <p>
                  Verify it yourself at{" "}
                  <span className="font-data text-asphalt">igs.ghmc.gov.in</span> → Grievance Status, searching
                  by complaint ID or by your mobile number.
                </p>
              </div>
            )}

            <div className="pt-2">
              <button type="button" className="btn-dark w-full justify-center" onClick={onClose}>
                Done & View Timeline
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
