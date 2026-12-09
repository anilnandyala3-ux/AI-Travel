import { useEffect } from "react";
import { LoaderCircle, Map } from "lucide-react";
import { Circle, MapContainer, Polyline, Popup, TileLayer, useMap } from "react-leaflet";

function FitMap({ markers, route }) {
  const map = useMap();
  useEffect(() => {
    if (markers.length > 1) {
      map.fitBounds(markers.map((marker) => [marker.lat, marker.lon]), { padding: [40, 40], maxZoom: 10 });
    } else if (markers.length === 1) {
      map.setView([markers[0].lat, markers[0].lon], 11);
    }
  }, [map, markers, route]);
  return null;
}

export default function MapTab({ mapData, onLoadMap, loadingMap }) {
  const markers = mapData?.markers || [];
  const route = mapData?.route;
  return (
    <div className="map-content">
      <div className="itinerary-intro"><div><span className="section-kicker">FIND YOUR WAY</span><h3>A map to get you oriented</h3><p>Only provider-confirmed locations are shown. Loading the map sends place names to Google Maps or OpenStreetMap for lookup.</p></div><button className="secondary-button" onClick={onLoadMap} disabled={loadingMap}>{loadingMap ? <LoaderCircle size={15} className="spin" /> : <Map size={15} />}{mapData?.status === "ok" ? "Refresh locations" : "Load map locations"}</button></div>
      {loadingMap ? <div className="map-loading"><LoaderCircle size={24} className="spin" /><span>Looking up real locations…</span></div> : markers.length > 0 ? <>
        <div className="map-legend"><span><i className="legend-origin" />Starting point</span><span><i className="legend-destination" />Destination & sights</span>{route && <span className="route-summary">Driving route · {route.distance_km} km · about {route.duration_hours} hrs</span>}</div>
        <div className="map-frame"><MapContainer center={[markers[0].lat, markers[0].lon]} zoom={6} scrollWheelZoom={false} className="leaflet-map"><TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" /><FitMap markers={markers} route={route} />{markers.map((marker, index) => <Circle key={`${marker.role}-${marker.label}-${index}`} center={[marker.lat, marker.lon]} radius={marker.role === "origin" ? 850 : 550} pathOptions={{ color: marker.role === "origin" ? "#da8c4c" : "#5477e7", fillColor: marker.role === "origin" ? "#e5a56e" : "#7894ef", fillOpacity: 0.86, weight: 2 }}><Popup><b>{marker.label}</b><br />{marker.display_name}</Popup></Circle>)}{route?.coordinates?.length > 0 && <Polyline positions={route.coordinates} pathOptions={{ color: "#597de5", weight: 4, opacity: 0.78, dashArray: "7 8" }} />}</MapContainer></div>
        <div className="map-locations">{markers.map((marker, index) => <div className="map-location" key={`${marker.label}-${index}`}><span className={marker.role === "origin" ? "location-number origin-number" : "location-number"}>{marker.role === "origin" ? "S" : index}</span><div><b>{marker.label}</b><small>{marker.display_name}</small></div><span className="provider-tag">{marker.source === "google_maps" ? "Google" : "OpenStreetMap"}</span></div>)}</div>
      </> : <div className="map-empty"><div className="map-empty-icon"><Map size={25} /></div><h4>No map locations loaded yet</h4><p>Load the map to find real coordinates for your starting point, destination and top attractions. We never invent map locations.</p><button className="primary-button" onClick={onLoadMap} disabled={loadingMap}><Map size={16} /> Load verified locations</button></div>}
      {mapData?.unresolved_locations?.length > 0 && <p className="unresolved-note">Could not locate: {mapData.unresolved_locations.join(", ")}</p>}
    </div>
  );
}
