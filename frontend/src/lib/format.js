export const CATEGORY_LABELS = {
  pothole: "Pothole",
  garbage: "Garbage",
  streetlight: "Streetlight",
  drainage: "Drainage",
  water_leakage: "Water leakage",
  illegal_dumping: "Illegal dumping",
  broken_signal: "Traffic signal",
  damaged_road: "Damaged road",
  other: "Other",
};

export const STATUS_LABELS = {
  reported: "Reported",
  authority_identified: "Authority identified",
  awaiting_action: "Awaiting action",
  in_progress: "Work started",
  resolved: "Resolved",
  rejected: "Closed",
};

export const SEVERITY_LABELS = {
  low: "Low",
  medium: "Medium",
  high: "High",
  critical: "Critical",
};

export function categoryLabel(key) {
  return CATEGORY_LABELS[key] ?? "Civic issue";
}

export function timeAgo(iso) {
  if (!iso) return "just now";
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  const days = Math.floor(seconds / 86400);
  if (days >= 1) return days === 1 ? "1 day ago" : `${days} days ago`;
  const hours = Math.floor(seconds / 3600);
  if (hours >= 1) return hours === 1 ? "1 hour ago" : `${hours} hours ago`;
  const minutes = Math.floor(seconds / 60);
  return minutes < 1 ? "just now" : `${minutes} min ago`;
}

export function metres(value) {
  return value >= 1000 ? `${(value / 1000).toFixed(1)} km` : `${Math.round(value)} m`;
}
