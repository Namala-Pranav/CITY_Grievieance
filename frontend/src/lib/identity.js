/** A browser-local identity, so one person's vote counts once without forcing
 *  a login. Not security — it stops honest double-clicks, not determined abuse. */
const KEY = "askmycity.anon_key";

export function anonKey() {
  try {
    let value = localStorage.getItem(KEY);
    if (!value) {
      value = crypto.randomUUID();
      localStorage.setItem(KEY, value);
    }
    return value;
  } catch {
    // Private browsing or blocked storage — fall back to a per-session identity.
    return "ephemeral";
  }
}
