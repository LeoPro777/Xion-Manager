/**
 * Extrae latitud y longitud desde cualquier enlace estándar de Google Maps
 * o desde un par de números pegados directamente.
 * Soporta:
 * - https://www.google.com/maps/@10.6325823,-71.7956323,333m/data=...
 * - ...!3d10.6325823!4d-71.7956323...
 * - ...?q=10.6325823,-71.7956323 / ?query=... / ?ll=...
 * - 10.6325823, -71.7956323
 */
export function parseGoogleMapsCoords(input: string): { lat: number; lng: number } | null {
  const raw = (input || '').trim();
  if (!raw) return null;

  const isValid = (lat: number, lng: number) =>
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    lat >= -90 &&
    lat <= 90 &&
    lng >= -180 &&
    lng <= 180;

  // 1. Pin exacto en URL de Google Maps: !3dLAT!4dLNG
  const dataPinMatch = raw.match(/!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)/);
  if (dataPinMatch) {
    const lat = parseFloat(dataPinMatch[1]);
    const lng = parseFloat(dataPinMatch[2]);
    if (isValid(lat, lng)) return { lat, lng };
  }

  // 2. Formato estándar @LAT,LNG (ej. /maps/@10.6325823,-71.7956323,333m)
  const atMatch = raw.match(/@(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)/);
  if (atMatch) {
    const lat = parseFloat(atMatch[1]);
    const lng = parseFloat(atMatch[2]);
    if (isValid(lat, lng)) return { lat, lng };
  }

  // 3. Parámetros ?q=LAT,LNG, ?query=LAT,LNG o ?ll=LAT,LNG
  const paramMatch = raw.match(/[?&](?:q|query|ll)=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)/i);
  if (paramMatch) {
    const lat = parseFloat(paramMatch[1]);
    const lng = parseFloat(paramMatch[2]);
    if (isValid(lat, lng)) return { lat, lng };
  }

  // 4. Coordenadas pegadas directamente: "10.6325823, -71.7956323"
  const rawPair = raw.match(/^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$/);
  if (rawPair) {
    const lat = parseFloat(rawPair[1]);
    const lng = parseFloat(rawPair[2]);
    if (isValid(lat, lng)) return { lat, lng };
  }

  return null;
}
