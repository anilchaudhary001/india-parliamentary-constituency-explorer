import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";

type BoundaryCollection = GeoJSON.FeatureCollection<GeoJSON.MultiPolygon | GeoJSON.Polygon>;

interface Props {
  data: BoundaryCollection | null;
  onSelect: (id: string) => void;
  comparison?: boolean;
}

export default function MapView({ data, onSelect, comparison = false }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const selectRef = useRef(onSelect);
  const dataRef = useRef(data);
  selectRef.current = onSelect;
  dataRef.current = data;

  useEffect(() => {
    if (!container.current) return;
    const map = new maplibregl.Map({
      container: container.current,
      attributionControl: false,
      style: {
        version: 8,
        sources: {},
        layers: [{ id: "background", type: "background", paint: { "background-color": "#f4f6f5" } }],
      },
      center: [79, 22],
      zoom: 3.2,
      minZoom: 2,
      maxZoom: 12,
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.on("load", () => {
      map.addSource("constituencies", {
        type: "geojson",
        data: dataRef.current ?? { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "constituency-fill",
        type: "fill",
        source: "constituencies",
        paint: {
          "fill-color": comparison
            ? [
                "match",
                ["get", "change"],
                "old_boundary",
                "#59768c",
                "new_boundary",
                "#d39250",
                "added",
                "#4e987c",
                "removed",
                "#c5615c",
                "#6685a0",
              ]
            : ["match", ["get", "reservation"], "SC", "#dd9d61", "ST", "#668b77", "#6685a0"],
          "fill-opacity": comparison ? 0.6 : 0.48,
        },
      });
      map.addLayer({
        id: "constituency-outline",
        type: "line",
        source: "constituencies",
        paint: { "line-color": "#33434b", "line-width": 1.1 },
      });
      if (!comparison) {
        map.on("click", "constituency-fill", (event) => {
          const feature = event.features?.[0];
          if (feature?.id) selectRef.current(String(feature.id));
        });
        map.on("mouseenter", "constituency-fill", () => (map.getCanvas().style.cursor = "pointer"));
        map.on("mouseleave", "constituency-fill", () => (map.getCanvas().style.cursor = ""));
      }
    });
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [comparison]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    const source = map.getSource("constituencies") as maplibregl.GeoJSONSource | undefined;
    if (!source || !data) return;
    source.setData(data);
    if (data.features.length > 0) {
      const bounds = new maplibregl.LngLatBounds();
      data.features.forEach((feature) => {
        if (feature.geometry.type === "Polygon") {
          feature.geometry.coordinates[0]?.forEach((position) => bounds.extend(position as [number, number]));
        } else {
          feature.geometry.coordinates.forEach((polygon) =>
            polygon[0]?.forEach((position) => bounds.extend(position as [number, number])),
          );
        }
      });
      if (!bounds.isEmpty()) map.fitBounds(bounds, { padding: 36, maxZoom: 6 });
    }
  }, [data]);

  return <div className="map-canvas" ref={container} aria-label="Verified parliamentary constituency boundaries map" />;
}
