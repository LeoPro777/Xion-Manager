/**
 * Utilidades para "Cobro Amable por WhatsApp" (Cuentas por Cobrar / FIAO).
 * Sanitización de teléfonos venezolanos, plantilla cordial con cálculo dinámico USD/Bs
 * y apertura compatible con Navegador Web y Electron Desktop.
 */

export interface FriendlyReminderParams {
  clientName: string;
  businessName: string;
  debtUsd: number;
  bcvRate: number;
  phone?: string | null;
  pagoMovilDetails?: string | null;
}

/**
 * Limpia un número de teléfono venezolano para enlaces https://wa.me/.
 * - Elimina espacios, guiones, paréntesis, '+' y cualquier carácter no numérico.
 * - Si empieza por '0' (ej. 0414-1234567), elimina el '0' inicial y antepone '58' -> 584141234567.
 * - Si ya empieza por '58', lo mantiene intacto.
 * - Retorna null si está vacío o es inválido (< 10 dígitos o > 15 dígitos).
 */
export function sanitizeVenezuelanWhatsAppPhone(rawPhone?: string | null): string | null {
  if (!rawPhone || typeof rawPhone !== 'string') return null;
  let digits = rawPhone.replace(/\D/g, '');
  if (!digits) return null;

  if (digits.startsWith('00')) {
    digits = digits.slice(2);
  }

  if (digits.startsWith('0')) {
    digits = `58${digits.slice(1)}`;
  }

  // Validar longitud razonable (Venezuela: 58 + 10 dígitos = 12; internacional E.164: 10-15)
  if (digits.startsWith('58')) {
    if (digits.length < 11 || digits.length > 13) return null;
  } else if (digits.length < 10 || digits.length > 15) {
    return null;
  }

  return digits;
}

/**
 * Construye el texto cordial con formato WhatsApp (*negritas*) y calcula el equivalente
 * dinámico en Bolívares multiplicando la deuda en USD por la tasa BCV vigente.
 */
export function buildFriendlyReminderMessage(params: Omit<FriendlyReminderParams, 'phone'>): string {
  const safeClient = (params.clientName || 'Cliente').trim();
  const safeBusiness = (params.businessName || 'nuestra tienda').trim();
  const safeDebtUsd = Number.isFinite(params.debtUsd) && params.debtUsd > 0 ? params.debtUsd : 0;
  const safeBcvRate = Number.isFinite(params.bcvRate) && params.bcvRate > 0 ? params.bcvRate : 1;

  const usdFormatted = safeDebtUsd.toFixed(2);
  const vesAmount = safeDebtUsd * safeBcvRate;
  const vesFormatted = vesAmount.toLocaleString('es-VE', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  const lines: string[] = [
    `Hola *${safeClient}*, te saludamos de *${safeBusiness}*. 👋`,
    '',
    `Te escribimos amablemente para recordarte que mantienes un saldo pendiente de *$${usdFormatted}* (equivalente a *Bs. ${vesFormatted}* a tasa BCV del día).`,
    '',
    'Puedes pasar por nuestra tienda o realizar tu pago por nuestros canales habituales. ¡Muchas gracias por tu preferencia!',
  ];

  const cleanPagoMovil = (params.pagoMovilDetails || '').trim();
  if (cleanPagoMovil) {
    lines.push('', `📲 *Pago Móvil:* ${cleanPagoMovil}`);
  }

  return lines.join('\n');
}

/**
 * Construye la URL completa https://wa.me/<telefono_limpio>?text=<mensaje_codificado>.
 * Retorna null si el teléfono no es válido o si la deuda es <= 0.
 */
export function buildFriendlyReminderUrl(params: FriendlyReminderParams): string | null {
  const cleanPhone = sanitizeVenezuelanWhatsAppPhone(params.phone);
  if (!cleanPhone) return null;
  if (!Number.isFinite(params.debtUsd) || params.debtUsd <= 0) return null;

  const message = buildFriendlyReminderMessage(params);
  return `https://wa.me/${cleanPhone}?text=${encodeURIComponent(message)}`;
}

/**
 * Abre el enlace de WhatsApp de forma segura tanto en navegadores web como en Electron Desktop.
 */
export function openWhatsAppUrl(url: string): void {
  if (typeof window === 'undefined') return;
  const win = window as any;
  if (win.electronAPI && typeof win.electronAPI.openExternal === 'function') {
    win.electronAPI.openExternal(url);
    return;
  }
  window.open(url, '_blank', 'noopener,noreferrer');
}

/**
 * Formatea una fecha ISO del último aviso enviado en texto humano corto (ej. "Último aviso: hoy", "hace 2 días").
 */
export function formatLastReminderLabel(isoDate?: string | null): string | null {
  if (!isoDate) return null;
  const parsed = new Date(isoDate.endsWith('Z') ? isoDate : `${isoDate}Z`);
  if (Number.isNaN(parsed.getTime())) return null;

  const diffMs = Date.now() - parsed.getTime();
  if (diffMs < 0) return 'Último aviso: hoy';

  const diffMinutes = Math.floor(diffMs / 60000);
  if (diffMinutes < 60) {
    return diffMinutes <= 1 ? 'Último aviso: hace un momento' : `Último aviso: hace ${diffMinutes} min`;
  }
  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) {
    return `Último aviso: hace ${diffHours} h`;
  }
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays === 1) return 'Último aviso: ayer';
  return `Último aviso: hace ${diffDays} días`;
}
