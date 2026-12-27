import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  MapPin,
  Navigation,
  Layers,
  Plus,
  Minus,
  Link2,
  Loader2,
  Check,
} from 'lucide-react';
import { parseGoogleMapsCoords } from '../utils/googleMapsParser';

export interface MapMarkerItem {
  id: string;
  name: string;
  lat: number;
  lng: number;
  type: 'branch' | 'register';
  status?: string;
  subtitle?: string;
}

export interface LocationMapPickerProps {
  latitude: number;
  longitude: number;
  address?: string;
  onChange?: (coords: { lat: number; lng: number; address?: string }) => void;
  readOnly?: boolean;
  height?: string;
  markers?: MapMarkerItem[];
  selectedMarkerId?: string;
  onMarkerSelect?: (marker: MapMarkerItem) => void;
  autoLocateIfEmpty?: boolean;
}

export const LocationMapPicker: React.FC<LocationMapPickerProps> = ({
  latitude,
  longitude,
  onChange,
  readOnly = false,
  height = '360px',
  markers = [],
  onMarkerSelect,
  autoLocateIfEmpty = false,
}) => {
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const activeMarkerRef = useRef<L.Marker | null>(null);
  const multiMarkersGroupRef = useRef<L.LayerGroup | null>(null);
  const currentTileLayerRef = useRef<L.TileLayer | null>(null);

  const hasValidInitial = Number.isFinite(latitude) && Number.isFinite(longitude) && (latitude !== 0 || longitude !== 0);
  const [currentLat, setCurrentLat] = useState<number>(hasValidInitial ? latitude : 10.6417);
  const [currentLng, setCurrentLng] = useState<number>(hasValidInitial ? longitude : -71.6125);
  const [mapType, setMapType] = useState<'streets' | 'satellite'>('streets');
  const [isLocating, setIsLocating] = useState(false);
  const [mapsLink, setMapsLink] = useState('');
  const [linkStatus, setLinkStatus] = useState<'idle' | 'ok' | 'error'>('idle');
  const [locationError, setLocationError] = useState<string | null>(null);

  const tileLayers = {
    streets: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
    satellite: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
  };

  const createPrimaryPin = () =>
    L.divIcon({
      className: 'triak-map-pin',
      html: `
        <div style="position:relative;transform:translate(-50%,-100%);cursor:pointer;display:flex;flex-direction:column;align-items:center;">
          <svg viewBox="0 0 24 24" width="34" height="34" fill="#FF7315">
            <path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z"/>
          </svg>
        </div>
      `,
      iconSize: [34, 34],
      iconAnchor: [17, 34],
    });

  const createSubMarker = (item: MapMarkerItem) => {
    const isBranch = item.type === 'branch';
    const color = isBranch ? '#FF7315' : '#00A3FF';
    return L.divIcon({
      className: 'triak-sub-marker',
      html: `
        <div style="position:relative;transform:translate(-50%,-100%);cursor:pointer;display:flex;flex-direction:column;align-items:center;">
          <div style="background:${color};color:#fff;width:26px;height:26px;border-radius:50%;display:flex;align-items:center;justify-content:center;border:2px solid #fff;font-size:11px;font-weight:700;">
            ${isBranch ? 'S' : 'C'}
          </div>
          <div style="background:rgba(13,13,13,0.92);color:#fff;font-size:10px;font-weight:600;padding:2px 6px;border-radius:6px;white-space:nowrap;margin-top:2px;border:1px solid rgba(255,255,255,0.15);">
            ${item.name}
          </div>
        </div>
      `,
      iconSize: [26, 26],
      iconAnchor: [13, 26],
    });
  };

  const moveTo = (lat: number, lng: number, zoom = 16, notify = true) => {
    setCurrentLat(lat);
    setCurrentLng(lng);
    if (activeMarkerRef.current) {
      activeMarkerRef.current.setLatLng([lat, lng]);
    }
    if (mapInstanceRef.current) {
      mapInstanceRef.current.setView([lat, lng], zoom, { animate: true });
    }
    if (notify && onChange) {
      onChange({ lat, lng });
    }
  };

  const handleUseCurrentLocation = () => {
    if (!navigator.geolocation) {
      setLocationError('Tu navegador no permite obtener la ubicación.');
      return;
    }
    setIsLocating(true);
    setLocationError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setIsLocating(false);
        moveTo(pos.coords.latitude, pos.coords.longitude, 17, true);
      },
      () => {
        setIsLocating(false);
        setLocationError('Activa el permiso de ubicación en tu navegador.');
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  // Initialize Leaflet map
  useEffect(() => {
    if (!mapContainerRef.current || mapInstanceRef.current) return;

    const map = L.map(mapContainerRef.current, {
      center: [currentLat, currentLng],
      zoom: 15,
      zoomControl: false,
      attributionControl: false,
    });

    const layer = L.tileLayer(tileLayers[mapType], { maxZoom: 19 }).addTo(map);
    currentTileLayerRef.current = layer;

    const marker = L.marker([currentLat, currentLng], {
      icon: createPrimaryPin(),
      draggable: !readOnly,
    }).addTo(map);

    if (!readOnly) {
      marker.on('dragend', () => {
        const pos = marker.getLatLng();
        setCurrentLat(pos.lat);
        setCurrentLng(pos.lng);
        onChange?.({ lat: pos.lat, lng: pos.lng });
      });

      map.on('click', (e: L.LeafletMouseEvent) => {
        const { lat, lng } = e.latlng;
        marker.setLatLng([lat, lng]);
        setCurrentLat(lat);
        setCurrentLng(lng);
        onChange?.({ lat, lng });
      });
    }

    activeMarkerRef.current = marker;
    mapInstanceRef.current = map;
    multiMarkersGroupRef.current = L.layerGroup().addTo(map);

    // Ubicación predeterminada: posición actual del dispositivo si no hay ubicación guardada
    if (!readOnly && autoLocateIfEmpty && !hasValidInitial && navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          moveTo(pos.coords.latitude, pos.coords.longitude, 16, true);
        },
        () => {},
        { enableHighAccuracy: true, timeout: 8000 }
      );
    }

    return () => {
      map.remove();
      mapInstanceRef.current = null;
    };
  }, []);

  // Sync external lat/lng props
  useEffect(() => {
    if (!mapInstanceRef.current || !activeMarkerRef.current) return;
    if (!Number.isFinite(latitude) || !Number.isFinite(longitude) || (latitude === 0 && longitude === 0)) return;
    if (Math.abs(currentLat - latitude) > 0.000001 || Math.abs(currentLng - longitude) > 0.000001) {
      setCurrentLat(latitude);
      setCurrentLng(longitude);
      activeMarkerRef.current.setLatLng([latitude, longitude]);
      mapInstanceRef.current.panTo([latitude, longitude]);
    }
  }, [latitude, longitude]);

  // Sync map layer
  useEffect(() => {
    if (!mapInstanceRef.current) return;
    if (currentTileLayerRef.current) {
      mapInstanceRef.current.removeLayer(currentTileLayerRef.current);
    }
    currentTileLayerRef.current = L.tileLayer(tileLayers[mapType], { maxZoom: 19 }).addTo(mapInstanceRef.current);
  }, [mapType]);

  // Sync multi-markers
  useEffect(() => {
    if (!multiMarkersGroupRef.current || !mapInstanceRef.current) return;
    multiMarkersGroupRef.current.clearLayers();
    markers.forEach((m) => {
      if (!Number.isFinite(m.lat) || !Number.isFinite(m.lng)) return;
      const sub = L.marker([m.lat, m.lng], { icon: createSubMarker(m) });
      sub.bindPopup(
        `<div style="font-family:inherit;font-size:12px;"><b>${m.name}</b>${
          m.subtitle ? `<div style="color:#64748b;margin-top:2px;">${m.subtitle}</div>` : ''
        }</div>`
      );
      if (onMarkerSelect) sub.on('click', () => onMarkerSelect(m));
      multiMarkersGroupRef.current?.addLayer(sub);
    });
  }, [markers]);

  const applyGoogleMapsLink = (value: string) => {
    setMapsLink(value);
    setLocationError(null);
    if (!value.trim()) {
      setLinkStatus('idle');
      return;
    }
    const parsed = parseGoogleMapsCoords(value);
    if (parsed) {
      moveTo(parsed.lat, parsed.lng, 17, true);
      setLinkStatus('ok');
    } else {
      setLinkStatus('error');
    }
  };

  return (
    <div className="space-y-2.5">
      {/* Map Canvas */}
      <div
        className="relative rounded-xl overflow-hidden border border-slate-800 bg-slate-950"
        style={{ height }}
      >
        <div ref={mapContainerRef} className="w-full h-full z-0" />

        {/* Right Controls: Zoom + Layer + My Location */}
        <div className="absolute top-3 right-3 z-[400] flex flex-col gap-1.5">
          {!readOnly && (
            <button
              type="button"
              onClick={handleUseCurrentLocation}
              disabled={isLocating}
              title="Mi ubicación"
              className="px-2.5 py-2 rounded-lg bg-slate-900/95 hover:bg-slate-800 border border-slate-700 text-slate-100 text-xs font-medium flex items-center gap-1.5 shadow-lg transition-colors"
            >
              {isLocating ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[#FF7315]" />
              ) : (
                <Navigation className="w-3.5 h-3.5 text-[#FF7315]" />
              )}
              <span>Mi ubicación</span>
            </button>
          )}

          <div className="flex flex-col bg-slate-900/95 border border-slate-700 rounded-lg overflow-hidden shadow-lg self-end">
            <button
              type="button"
              onClick={() => mapInstanceRef.current?.zoomIn()}
              className="p-2 text-slate-200 hover:bg-slate-800 border-b border-slate-800"
              title="Acercar"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => mapInstanceRef.current?.zoomOut()}
              className="p-2 text-slate-200 hover:bg-slate-800 border-b border-slate-800"
              title="Alejar"
            >
              <Minus className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setMapType((prev) => (prev === 'streets' ? 'satellite' : 'streets'))}
              className="p-2 text-slate-200 hover:bg-slate-800"
              title={mapType === 'streets' ? 'Vista satélite' : 'Vista mapa'}
            >
              <Layers className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Bottom Google Maps Link Input (Interactive mode only, NO search bar) */}
      {!readOnly && (
        <div className="space-y-1.5">
          <div className="flex items-center gap-2">
            <div className="relative flex-1 flex items-center bg-slate-950 border border-slate-800 focus-within:border-[#FF7315] rounded-xl px-3 py-2">
              <Link2 className="w-3.5 h-3.5 text-slate-500 mr-2 shrink-0" />
              <input
                type="text"
                value={mapsLink}
                onChange={(e) => applyGoogleMapsLink(e.target.value)}
                placeholder="Pega el enlace de Google Maps aquí"
                className="w-full bg-transparent text-xs text-slate-100 placeholder-slate-500 focus:outline-none"
              />
              {linkStatus === 'ok' && <Check className="w-3.5 h-3.5 text-emerald-400 ml-1.5 shrink-0" />}
            </div>
            <button
              type="button"
              onClick={() => applyGoogleMapsLink(mapsLink)}
              className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-200 text-xs font-medium shrink-0 flex items-center gap-1.5"
            >
              <MapPin className="w-3.5 h-3.5 text-[#FF7315]" />
              <span>Ubicar</span>
            </button>
          </div>

          {linkStatus === 'error' && (
            <p className="text-[11px] text-amber-400">
              Pega un enlace válido de Google Maps (ej. google.com/maps/@10.63,-71.79,...).
            </p>
          )}
          {locationError && <p className="text-[11px] text-rose-400">{locationError}</p>}
        </div>
      )}
    </div>
  );
};

export default LocationMapPicker;
