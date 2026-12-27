import React, { useEffect, useRef, useState, useCallback } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  MapPin,
  Navigation,
  X,
  Check,
  Loader2,
  Plus,
  Minus,
  Link2,
} from 'lucide-react';
import { parseGoogleMapsCoords } from '../utils/googleMapsParser';

export interface LocationResult {
  lat: number;
  lng: number;
  address?: string;
}

export interface LocationPickerModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: (location: LocationResult) => void;
  initialLat?: number;
  initialLng?: number;
  initialAddress?: string;
  title?: string;
}

export const LocationPickerModal: React.FC<LocationPickerModalProps> = ({
  isOpen,
  onClose,
  onConfirm,
  initialLat,
  initialLng,
  initialAddress,
  title = 'Ubicación',
}) => {
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);

  const hasSavedInitial =
    Number.isFinite(initialLat) &&
    Number.isFinite(initialLng) &&
    initialLat !== 0 &&
    initialLng !== 0;

  const [coords, setCoords] = useState<{ lat: number; lng: number }>({
    lat: hasSavedInitial ? initialLat! : 10.6417,
    lng: hasSavedInitial ? initialLng! : -71.6125,
  });
  const [isLocating, setIsLocating] = useState(false);
  const [isMapMoving, setIsMapMoving] = useState(false);
  const [mapsLink, setMapsLink] = useState('');
  const [linkStatus, setLinkStatus] = useState<'idle' | 'ok' | 'error'>('idle');
  const [locationError, setLocationError] = useState<string | null>(null);

  const isValidCoords =
    Number.isFinite(coords.lat) &&
    Number.isFinite(coords.lng) &&
    (coords.lat !== 0 || coords.lng !== 0);

  const handleUseCurrentLocation = useCallback(() => {
    if (!navigator.geolocation) {
      setLocationError('Tu navegador no permite obtener la ubicación.');
      return;
    }

    setIsLocating(true);
    setLocationError(null);

    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setIsLocating(false);
        const { latitude, longitude } = pos.coords;
        setCoords({ lat: latitude, lng: longitude });
        if (mapInstanceRef.current) {
          mapInstanceRef.current.setView([latitude, longitude], 17, { animate: true });
        }
      },
      () => {
        setIsLocating(false);
        setLocationError('Activa el permiso de ubicación en tu navegador.');
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  }, []);

  useEffect(() => {
    if (!isOpen) {
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }
      return;
    }

    const startLat = hasSavedInitial ? initialLat! : 10.6417;
    const startLng = hasSavedInitial ? initialLng! : -71.6125;
    setCoords({ lat: startLat, lng: startLng });
    setMapsLink('');
    setLinkStatus('idle');
    setLocationError(null);

    const timer = setTimeout(() => {
      if (!mapContainerRef.current) return;
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
      }

      const map = L.map(mapContainerRef.current, {
        center: [startLat, startLng],
        zoom: 16,
        zoomControl: false,
        attributionControl: false,
      });

      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
      }).addTo(map);

      map.on('movestart', () => setIsMapMoving(true));
      map.on('move', () => {
        const c = map.getCenter();
        setCoords({ lat: c.lat, lng: c.lng });
      });
      map.on('moveend', () => {
        setIsMapMoving(false);
        const c = map.getCenter();
        setCoords({ lat: c.lat, lng: c.lng });
      });

      mapInstanceRef.current = map;
      map.invalidateSize();

      // Si no hay ubicación previa guardada, centrar automáticamente en la ubicación actual del dispositivo
      if (!hasSavedInitial && navigator.geolocation) {
        setIsLocating(true);
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            setIsLocating(false);
            const { latitude, longitude } = pos.coords;
            setCoords({ lat: latitude, lng: longitude });
            map.setView([latitude, longitude], 17, { animate: true });
          },
          () => setIsLocating(false),
          { enableHighAccuracy: true, timeout: 8000 }
        );
      }
    }, 120);

    return () => {
      clearTimeout(timer);
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }
    };
  }, [isOpen, initialLat, initialLng, hasSavedInitial]);

  const handleApplyMapsLink = (value: string) => {
    setMapsLink(value);
    setLocationError(null);
    if (!value.trim()) {
      setLinkStatus('idle');
      return;
    }
    const parsed = parseGoogleMapsCoords(value);
    if (parsed) {
      setCoords(parsed);
      setLinkStatus('ok');
      if (mapInstanceRef.current) {
        mapInstanceRef.current.setView([parsed.lat, parsed.lng], 17, { animate: true });
      }
    } else {
      setLinkStatus('error');
    }
  };

  const handleConfirm = () => {
    if (!isValidCoords) return;
    onConfirm({
      lat: coords.lat,
      lng: coords.lng,
      address: initialAddress || undefined,
    });
    onClose();
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-[70] bg-black/80 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
      <div className="w-full max-w-xl rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl flex flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3.5 border-b border-slate-800">
          <div className="flex items-center gap-2">
            <MapPin className="w-4 h-4 text-[#FF7315]" />
            <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Map Canvas with Centered Pin & Mode 1 (Mi ubicación) */}
        <div className="relative w-full h-[340px] sm:h-[380px] bg-slate-950">
          <div ref={mapContainerRef} className="w-full h-full z-0" />

          {/* Centered Pin */}
          <div className="pointer-events-none absolute inset-0 z-[400] flex items-center justify-center">
            <div className={`transition-transform duration-150 ${isMapMoving ? '-translate-y-4 scale-105' : '-translate-y-2'}`}>
              <svg viewBox="0 0 24 24" width="38" height="38" fill="#FF7315">
                <path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z" />
              </svg>
            </div>
          </div>

          {/* Mode 1: Mi ubicación actual */}
          <button
            type="button"
            onClick={handleUseCurrentLocation}
            disabled={isLocating}
            className="absolute top-3 left-3 z-[400] px-3 py-2 rounded-xl bg-slate-900/95 hover:bg-slate-800 border border-slate-700 text-slate-100 text-xs font-medium flex items-center gap-1.5 shadow-lg"
          >
            {isLocating ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-[#FF7315]" />
            ) : (
              <Navigation className="w-3.5 h-3.5 text-[#FF7315]" />
            )}
            <span>Mi ubicación</span>
          </button>

          {/* Zoom Controls */}
          <div className="absolute top-3 right-3 z-[400] flex flex-col bg-slate-900/95 border border-slate-700 rounded-xl overflow-hidden shadow-lg">
            <button
              type="button"
              onClick={() => mapInstanceRef.current?.zoomIn()}
              className="p-2 text-slate-200 hover:bg-slate-800 border-b border-slate-800"
              title="Acercar"
            >
              <Plus className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => mapInstanceRef.current?.zoomOut()}
              className="p-2 text-slate-200 hover:bg-slate-800"
              title="Alejar"
            >
              <Minus className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Mode 2: Enlace de Google Maps (Campo abajo) */}
        <div className="p-4 space-y-3 border-t border-slate-800 bg-slate-900">
          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-slate-300">
              Enlace de Google Maps
            </label>
            <div className="flex items-center gap-2">
              <div className="flex-1 flex items-center bg-slate-950 border border-slate-800 focus-within:border-[#FF7315] rounded-xl px-3 py-2">
                <Link2 className="w-3.5 h-3.5 text-slate-500 mr-2 shrink-0" />
                <input
                  type="text"
                  value={mapsLink}
                  onChange={(e) => handleApplyMapsLink(e.target.value)}
                  placeholder="Pega el enlace de Google Maps aquí"
                  className="w-full bg-transparent text-xs text-slate-100 placeholder-slate-500 focus:outline-none"
                />
                {linkStatus === 'ok' && <Check className="w-3.5 h-3.5 text-emerald-400 ml-1.5 shrink-0" />}
              </div>
              <button
                type="button"
                onClick={() => handleApplyMapsLink(mapsLink)}
                className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium shrink-0"
              >
                Ubicar
              </button>
            </div>
            {linkStatus === 'error' && (
              <p className="text-[11px] text-amber-400">
                Pega un enlace válido de Google Maps.
              </p>
            )}
            {locationError && <p className="text-[11px] text-rose-400">{locationError}</p>}
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-800/80">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium"
            >
              Cancelar
            </button>
            <button
              type="button"
              disabled={!isValidCoords}
              onClick={handleConfirm}
              className="px-4 py-2 rounded-xl bg-[#FF7315] hover:bg-[#e5620c] disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <Check className="w-3.5 h-3.5" />
              <span>Guardar ubicación</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default LocationPickerModal;
