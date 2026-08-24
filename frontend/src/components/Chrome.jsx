import { useEffect, useState } from "react";
import { Link, NavLink } from "react-router-dom";

import { api } from "../lib/api.js";

const NAV = [
  { to: "/", label: "Home", end: true },
  { to: "/map", label: "Map" },
  { to: "/pulse", label: "City Pulse" },
];

export function Header() {
  return (
    <header className="border-b border-asphalt/12 bg-paint/95 backdrop-blur sticky top-0 z-[500]">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
        <Link to="/" className="flex items-baseline gap-2">
          <span className="font-display text-lg font-extrabold uppercase tracking-signage">
            AskMyCity
          </span>
          <span className="hidden font-data text-[10px] uppercase tracking-signage text-slate sm:inline">
            Hyderabad
          </span>
        </Link>

        <nav className="flex items-center gap-1">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `px-3 py-2 font-data text-[11px] uppercase tracking-signage transition ${
                  isActive
                    ? "border-b-2 border-chevron text-asphalt"
                    : "border-b-2 border-transparent text-slate hover:text-asphalt"
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
          <Link
            to="/report"
            className="ml-2 bg-chevron px-3 py-2 font-data text-[11px] uppercase tracking-signage text-asphalt transition hover:bg-[#d9a413]"
          >
            Report
          </Link>
        </nav>
      </div>
    </header>
  );
}

export function Footer() {
  // Plan section 11 and the data-honesty rules: the mock provider does no vision at all,
  // so its output must never read as classification. Rather than trust everyone to
  // remember which provider is configured, ask the server and say so on every page.
  const [health, setHealth] = useState(null);

  useEffect(() => {
    api
      .health()
      .then(setHealth)
      .catch(() => setHealth(null)); // an unreachable API is not worth a scary banner
  }, []);

  const mocked = health?.ai_provider === "mock";

  return (
    <footer className="mt-16 border-t border-asphalt/12 bg-asphalt text-paint">
      <div className="mx-auto max-w-5xl px-4 py-10">
        {mocked && (
          <p className="mb-6 border-l-4 border-chevron bg-chevron/10 px-4 py-3 font-body text-sm leading-relaxed text-paint">
            <span className="font-data text-[10px] uppercase tracking-signage text-chevron">
              Demo mode
            </span>
            <br />
            No vision model is connected. Issue categories and severities on this instance
            come from a deterministic stub, not from image analysis, and must not be read as
            classifications.
          </p>
        )}
        <p className="max-w-2xl font-body text-sm leading-relaxed text-paint/70">
          AskMyCity is an independent civic-technology platform. It is not affiliated with any
          government body, does not submit complaints on your behalf, and cannot guarantee a
          civic response. It helps you find the right authority and build a shared record.
        </p>
        <p className="eyebrow mt-6 text-paint/40">
          Authority registry covers Hyderabad · Bengaluru and Delhi in beta
        </p>
        {health && (
          <p className="eyebrow mt-2 text-paint/30">
            AI provider: {health.ai_provider} · storage: {health.storage}
          </p>
        )}
      </div>
    </footer>
  );
}
