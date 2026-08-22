import { divIcon, latLngBounds } from "leaflet";
import { useEffect } from "react";
import { MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import { Link } from "react-router-dom";

import { categoryLabel } from "../lib/format.js";

const HYDERABAD = [17.4065, 78.4772];

/** Markers are painted survey stakes, sized by nothing and coloured by urgency —
 *  the score itself is the label, so the map reads as data, not pins. */
function markerFor(issue) {
  const tone =
    issue.safety_risk || issue.priority_score >= 70
      ? "#C6402C"
      : issue.status === "resolved"
        ? "#2F6E5E"
        : "#E8B21C";

  return divIcon({
    className: "",
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    html: `<div style="width:30px;height:30px;background:${tone};border:2px solid #16181C;
      display:flex;align-items:center;justify-content:center;
      font-family:'JetBrains Mono',monospace;font-size:11px;font-weight:700;
      color:${tone === "#E8B21C" ? "#16181C" : "#FFFFFF"};">${issue.priority_score}</div>`,
  });
}

/** MapContainer reads `center`/`zoom` once, at mount. Issues arrive asynchronously, so a
 *  computed centre passed as a prop would never be applied — refit from inside instead. */
function FitToIssues({ issues }) {
  const map = useMap();
  useEffect(() => {
    if (issues.length === 0) return;
    const bounds = latLngBounds(issues.map((i) => [i.latitude, i.longitude]));
    // maxZoom stops a single marker from zooming to street level.
    map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
  }, [issues, map]);
  return null;
}

export default function IssueMap({ issues, center = HYDERABAD, zoom = 12, className = "" }) {
  return (
    <MapContainer
      center={center}
      zoom={zoom}
      scrollWheelZoom={false}
      className={`z-0 ${className}`}
    >
      <FitToIssues issues={issues} />
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {issues.map((issue) => (
        <Marker key={issue.id} position={[issue.latitude, issue.longitude]} icon={markerFor(issue)}>
          <Popup>
            <p className="font-data text-[10px] uppercase tracking-signage text-slate">
              {categoryLabel(issue.category)}
            </p>
            <p className="font-display text-sm font-bold">{issue.title}</p>
            <p className="mt-1 text-xs text-slate">{issue.affected_count} citizens affected</p>
            <Link to={`/issue/${issue.id}`} className="mt-1 inline-block text-xs underline">
              Open issue
            </Link>
          </Popup>
        </Marker>
      ))}
    </MapContainer>
  );
}
