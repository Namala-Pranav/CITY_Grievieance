/** Share an issue. Uses the Web Share API where the browser offers it — that is the
 *  WhatsApp hand-off the plan's viral loop depends on — and falls back to copying the
 *  link, which is what desktop browsers can actually do.
 *
 *  Returns "shared" | "copied", or throws so the caller can surface a real message.
 *  A user dismissing the share sheet is not an error; it resolves as "shared". */
export async function shareIssue({ title, text, url = window.location.href }) {
  if (navigator.share) {
    try {
      await navigator.share({ title, text, url });
      return "shared";
    } catch (err) {
      // The user closing the sheet lands here too — do not treat that as a failure.
      if (err?.name === "AbortError") return "shared";
      // Anything else (no permission, insecure context): fall through to copying.
    }
  }

  await navigator.clipboard.writeText(url);
  return "copied";
}
