/** Thin wrapper over the AskMyCity API. Errors carry the server's message. */

async function request(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (body?.detail) detail = typeof body.detail === "string" ? body.detail : detail;
    } catch {
      // Non-JSON error body; the status message is all we have.
    }
    throw new Error(detail);
  }
  return response.json();
}

function json(path, method, body) {
  return request(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const api = {
  health: () => request("/api/health"),

  analyze: ({ file, latitude, longitude, note }) => {
    const form = new FormData();
    form.append("image", file);
    form.append("latitude", latitude);
    form.append("longitude", longitude);
    if (note) form.append("note", note);
    return request("/api/reports/analyze", { method: "POST", body: form });
  },

  createIssue: (payload) => json("/api/issues", "POST", payload),

  listIssues: (params = {}) => {
    const query = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null && v !== "")
    );
    return request(`/api/issues?${query}`);
  },

  getIssue: (id) => request(`/api/issues/${id}`),
  supportIssue: (id, payload) => json(`/api/issues/${id}/support`, "POST", payload),
  getComplaint: (id) => request(`/api/issues/${id}/complaint`),
  followUp: (id) => json(`/api/issues/${id}/follow-up`, "POST", {}),
  pulse: (city) => request(`/api/pulse?city=${encodeURIComponent(city)}`),
  sendFeedback: (payload) => json("/api/feedback", "POST", payload),
  feedbackSummary: () => request("/api/feedback/summary"),
};
