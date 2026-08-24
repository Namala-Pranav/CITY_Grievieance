import { LngLatBounds } from "maplibre-gl";
import { Map, Marker, NavigationControl, Popup } from "@vis.gl/react-maplibre";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { categoryLabel } from "../lib/format.js";

const HYDERABAD = { longitude: 78.4772, latitude: 17.4065 };

/** OpenFreeMap: no API key, no rate limit, but donation-funded with no SLA, so the raster
 *  fallback below is the geocode.py pattern applied to tiles — a tile outage degrades the
 *  map instead of blanking it. Their terms require attribution; every style carries its own
 *  in the style JSON, so adding it again via customAttribution printed it twice.
 *
 *  There is no `3d` style endpoint despite the one on their homepage picker — it 404s.
 *  Liberty is the style that ships a `building-3d` fill-extrusion layer, so "3d" here is
 *  Liberty plus a camera pitch. That layer is minzoom 14 and reads `render_height` straight
 *  from the tile, and only ~1% of central Hyderabad buildings carry a height tag, so most
 *  extrude to a default and the city reads as a uniform carpet rather than a skyline. */
const BASEMAPS = {
  light: { url: "https://tiles.openfreemap.org/styles/positron", pitch: 0, fitZoom: 15 },
  street: { url: "https://tiles.openfreemap.org/styles/liberty", pitch: 0, fitZoom: 15 },
  "3d": { url: "https://tiles.openfreemap.org/styles/liberty", pitch: 55, fitZoom: 16.5 },
};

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

const BASEMAP_LABELS = [
  ["light", "Light"],
  ["street", "Street"],
  ["3d", "3D"],
];

function toneFor(issue) {
  if (issue.safety_risk || issue.priority_score >= 70) return "#C6402C"; // signal
  if (issue.status === "resolved") return "#2F6E5E"; // verdigris
  return "#E8B21C"; // chevron
}

/** The basemap is a stock OpenFreeMap style, so its neutrals are not ours. Repainting the
 *  background on load is cheaper than forking the style JSON, and pulls the paper the map
 *  sits on onto the same off-white as the rest of the page. */
function retint(map) {
  for (const layer of map.getStyle()?.layers ?? []) {
    try {
      if (layer.type === "background") {
        map.setPaintProperty(layer.id, "background-color", "#F2F4F1"); // paint
      }
    } catch {
      // A style we did not author may not expose every paint property. Skip and move on.
    }
  }
}

export default function IssueMap({
  issues,
  center = HYDERABAD,
  zoom = 12,
  basemap = "light",
  className = "",
}) {
  const [active, setActive] = useState(basemap);
  const base = BASEMAPS[active] ?? BASEMAPS.light;
  const is3d = active === "3d";
  const mapRef = useRef(null);
  const [style, setStyle] = useState(base.url);
  const [selected, setSelected] = useState(null);

  // Switching basemap swaps the style URL, but not if the raster fallback is already in
  // play -- that would loop straight back into the failure that triggered it.
  useEffect(() => {
    setStyle((current) => (typeof current === "string" ? base.url : current));
  }, [base.url]);

  /** Frame the camera for the active basemap. Flat modes fit every marker; 3D cannot --
   *  the extrusion layer is minzoom 14 and a city-wide fit sits around z12, so framing all
   *  the issues would show a tilted horizon and no buildings at all. 3D is a detail view by
   *  construction, so it flies to the highest-priority issue at building scale instead. */
  const frame = useCallback(
    (map, rows) => {
      if (!map || rows.length === 0) return;
      if (is3d) {
        const worst = rows.reduce((a, b) => (b.priority_score > a.priority_score ? b : a));
        map.jumpTo({
          center: [worst.longitude, worst.latitude],
          zoom: base.fitZoom,
          pitch: base.pitch,
          bearing: -20,
        });
        return;
      }
      const bounds = new LngLatBounds();
      for (const issue of rows) bounds.extend([issue.longitude, issue.latitude]);
      // maxZoom stops a single marker from diving to street level.
      map.fitBounds(bounds, { padding: 48, maxZoom: base.fitZoom, pitch: 0, duration: 0 });
    },
    [is3d, base.fitZoom, base.pitch]
  );

  const onLoad = useCallback(
    (event) => {
      const map = event.target;
      retint(map);
      frame(map, issues);
    },
    [frame, issues]
  );

  // Swapping style resets paint, so the background has to be retinted again -- onLoad only
  // fires for the first style, not for later ones.
  const onStyleData = useCallback((event) => retint(event.target), []);

  // A tile 404 also raises `error`; only a style that never loaded should trigger fallback.
  const onError = useCallback(() => {
    if (!mapRef.current?.isStyleLoaded()) setStyle(RASTER_FALLBACK);
  }, []);

  // Issues load asynchronously after mount, so the onLoad reframe above can run against an
  // empty list. MapRef proxies the Map methods, so it is safe to pass straight to frame().
  useEffect(() => {
    if (mapRef.current?.isStyleLoaded()) frame(mapRef.current, issues);
  }, [issues, frame]);

  return (
    // Map takes `id` and `style`, not `className` -- react-leaflet's MapContainer accepted
    // one, so passing it straight through silently dropped the caller's height and the
    // container collapsed to 0px. The wrapper keeps IssueMap's props contract unchanged.
    <div className={`relative z-0 ${className}`}>
      {/* Switching the basemap used to mean editing this component's props, which is not a
          thing a citizen can do. The control sits over the map rather than in MapPage so
          IssueMap stays self-contained. */}
      <div className="absolute left-3 top-3 z-10 flex border-2 border-asphalt bg-chalk">
        {BASEMAP_LABELS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setActive(key)}
            aria-pressed={active === key}
            className={`px-2.5 py-1 font-data text-[10px] uppercase tracking-signage transition-colors ${
              active === key ? "bg-asphalt text-chalk" : "text-asphalt hover:bg-asphalt/12"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {is3d && (
        <p className="absolute bottom-3 left-3 z-10 max-w-[15rem] border-2 border-asphalt bg-chalk px-2.5 py-1.5 font-data text-[10px] leading-snug text-asphalt">
          3D shows the highest-priority issue at street level. Only ~1% of Hyderabad
          buildings carry a height in OpenStreetMap, so most extrude to a default.
        </p>
      )}

      <Map
        ref={mapRef}
        initialViewState={{ ...center, zoom }}
        mapStyle={style}
        scrollZoom={false}
        dragRotate={is3d}
        touchPitch={is3d}
        pitchWithRotate={is3d}
        maxPitch={is3d ? 60 : 0}
        onLoad={onLoad}
        onStyleData={onStyleData}
        onError={onError}
        style={{ width: "100%", height: "100%" }}
      >
        {/* Scroll zoom is off so the page still scrolls over the map, which leaves no way
            to zoom at all -- and 3D buildings never appear below z14. */}
        <NavigationControl position="top-right" showCompass={is3d} visualizePitch={is3d} />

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
