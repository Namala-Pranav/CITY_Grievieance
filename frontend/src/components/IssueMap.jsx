import { LngLatBounds } from "maplibre-gl";
import { Map, Marker, Popup } from "@vis.gl/react-maplibre";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { categoryLabel } from "../lib/format.js";

const HYDERABAD = { longitude: 78.4772, latitude: 17.4065 };

/** OpenFreeMap: no API key, no rate limit, but donation-funded with no SLA, so the raster
 *  fallback below is the geocode.py pattern applied to tiles — a tile outage degrades the
 *  map instead of blanking it. Their terms require attribution; both styles carry their own
 *  in the style JSON, so adding it again via customAttribution printed it twice. */
const VECTOR_STYLE = "https://tiles.openfreemap.org/styles/dark";

/** Single-host OSM: the {s}.tile subdomain scheme is deprecated — tile.openstreetmap.org
 *  speaks HTTP/2, so the a|b|c aliases buy nothing and hurt cache hit rate. */
const RASTER_FALLBACK = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      maxzoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    },
  },
  layers: [{ id: "osm", type: "raster", source: "osm" }],
};

function toneFor(issue) {
  if (issue.safety_risk || issue.priority_score >= 70) return "#C6402C"; // signal
  if (issue.status === "resolved") return "#2F6E5E"; // verdigris
  return "#E8B21C"; // chevron
}

/** The basemap is a stock OpenFreeMap style, so its greys are not ours. Repainting
 *  background and water on load is cheaper than forking the whole style JSON, and keeps
 *  the map reading as asphalt rather than generic dark-mode grey. */
function retint(map) {
  for (const layer of map.getStyle()?.layers ?? []) {
    try {
      if (layer.type === "background") {
        map.setPaintProperty(layer.id, "background-color", "#16181C"); // asphalt
      } else if (layer.type === "fill" && layer.id.includes("water")) {
        map.setPaintProperty(layer.id, "fill-color", "#2A2E35"); // kerb
      }
    } catch {
      // A style we did not author may not expose every paint property. Skip and move on.
    }
  }
}

export default function IssueMap({ issues, center = HYDERABAD, zoom = 12, className = "" }) {
  const mapRef = useRef(null);
  const [style, setStyle] = useState(VECTOR_STYLE);
  const [selected, setSelected] = useState(null);

  // fitBounds needs a loaded map, and issues arrive after mount, so refit on both events
  // rather than passing a computed centre that initialViewState would read once.
  const fit = useCallback((map, rows) => {
    if (!map || rows.length === 0) return;
    const bounds = new LngLatBounds();
    for (const issue of rows) bounds.extend([issue.longitude, issue.latitude]);
    // maxZoom stops a single marker from diving to street level.
    map.fitBounds(bounds, { padding: 48, maxZoom: 15, duration: 0 });
  }, []);

  const onLoad = useCallback(
    (event) => {
      const map = event.target;
      retint(map);
      fit(map, issues);
    },
    [fit, issues]
  );

  // A tile 404 also raises `error`; only a style that never loaded should trigger fallback.
  const onError = useCallback(() => {
    if (!mapRef.current?.isStyleLoaded()) setStyle(RASTER_FALLBACK);
  }, []);

  // Issues load asynchronously after mount, so the onLoad refit above can run against an
  // empty list. MapRef proxies the Map methods, so it is safe to pass straight to fit().
  useEffect(() => {
    if (mapRef.current?.isStyleLoaded()) fit(mapRef.current, issues);
  }, [issues, fit]);

  return (
    // Map takes `id` and `style`, not `className` -- react-leaflet's MapContainer accepted
    // one, so passing it straight through silently dropped the caller's height and the
    // container collapsed to 0px. The wrapper keeps IssueMap's props contract unchanged.
    <div className={`relative z-0 ${className}`}>
      <Map
        ref={mapRef}
        initialViewState={{ ...center, zoom }}
        mapStyle={style}
        scrollZoom={false}
        dragRotate={false}
        touchPitch={false}
        pitchWithRotate={false}
        onLoad={onLoad}
        onError={onError}
        style={{ width: "100%", height: "100%" }}
      >
        {issues.map((issue) => {
          const tone = toneFor(issue);
          return (
            <Marker
              key={issue.id}
              longitude={issue.longitude}
              latitude={issue.latitude}
              anchor="center"
              onClick={(event) => {
                // Without this the click reaches the map and closes the popup immediately.
                event.originalEvent.stopPropagation();
                setSelected(issue);
              }}
            >
              <div
                className="flex h-[30px] w-[30px] cursor-pointer items-center justify-center border-2 border-asphalt font-data text-[11px] font-bold"
                style={{ background: tone, color: tone === "#E8B21C" ? "#16181C" : "#FFFFFF" }}
              >
                {issue.priority_score}
              </div>
            </Marker>
          );
        })}

        {selected && (
          <Popup
            longitude={selected.longitude}
            latitude={selected.latitude}
            // No fixed anchor: a marker near the top edge would put the popup outside the
            // container, which clips it. Leaflet auto-panned to fit; MapLibre does not, so
            // let it pick the side with room instead.
            offset={22}
            maxWidth="260px"
            closeButton={false}
            onClose={() => setSelected(null)}
          >
            <p className="font-data text-[10px] uppercase tracking-signage text-slate">
              {categoryLabel(selected.category)}
            </p>
            <p className="font-display text-sm font-bold">{selected.title}</p>
            <p className="mt-1 text-xs text-slate">{selected.affected_count} citizens affected</p>
            <Link to={`/issue/${selected.id}`} className="mt-1 inline-block text-xs underline">
              Open issue
            </Link>
          </Popup>
        )}
      </Map>
    </div>
  );
}
