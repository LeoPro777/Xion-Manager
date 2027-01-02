import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowLeftRight,
  Banknote,
  Building2,
  Calculator,
  Camera,
  CheckCircle2,
  CreditCard,
  DollarSign,
  KeyRound,
  RefreshCw,
  ShieldCheck,
  ShoppingBag,
  Smartphone,
  Wallet,
  X,
  AlertCircle,
} from 'lucide-react';
import { api } from '../services/api';
import { CurrencyCode, PaymentMethod } from '../types';
import { useCurrency } from '../utils/currency';

interface SellerDashboardPageProps {
  onNavigate?: (tab: string) => void;
}

function formatCrockfordInput(raw: string): string {
  const clean = raw.replace(/[^A-Za-z0-9]/g, '').toUpperCase();
  if (/^\d{1,4}$/.test(clean) && raw.indexOf('-') === -1) return clean;
  const trimmed = clean.slice(0, 10);
  if (trimmed.length <= 4) return trimmed;
  if (trimmed.length <= 8) return `${trimmed.slice(0, 4)}-${trimmed.slice(4)}`;
  return `${trimmed.slice(0, 4)}-${trimmed.slice(4, 8)}-${trimmed.slice(8)}`;
}

export const SellerDashboardPage: React.FC<SellerDashboardPageProps> = ({ onNavigate }) => {
  const { baseCurrency, enabledCurrencies, exchangeRates, formatBase, formatIn } = useCurrency();

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [mobileRegister, setMobileRegister] = useState<any | null>(null);
  const [paymentMethods, setPaymentMethods] = useState<PaymentMethod[]>([]);
  const [cashDenoms, setCashDenoms] = useState<{ USD: number[]; VES: number[]; COP: number[] }>({
    USD: [1, 2, 5, 10, 20, 50, 100],
    VES: [5, 10, 20, 50, 100, 200, 500],
    COP: [2000, 5000, 10000, 20000, 50000, 100000],
  });
  const [summary, setSummary] = useState<{
    active: boolean;
    session: any | null;
    by_method: Record<string, { code: string; total_usd: number; total_bs: number; count: number }>;
    totals: { total_usd: number; total_bs: number };
  }>({
    active: false,
    session: null,
    by_method: {},
    totals: { total_usd: 0, total_bs: 0 },
  });

  // Modal 1: Apertura de Caja
  const [showOpenModal, setShowOpenModal] = useState(false);
  const [openingUsd, setOpeningUsd] = useState<string>('0');
  const [openingBs, setOpeningBs] = useState<string>('0');
  const [openingCop, setOpeningCop] = useState<string>('0');

  // Modal 2: Contar Billetes por Denominación
  const [billCounterCurrency, setBillCounterCurrency] = useState<CurrencyCode | null>(null);
  const [billCounts, setBillCounts] = useState<Record<number, number>>({});

  // Modal 3: Autorización de Supervisor (QR / Código Crockford / PIN)
  const [showSupervisorModal, setShowSupervisorModal] = useState(false);
  const [supCode, setSupCode] = useState('');
  const [supError, setSupError] = useState('');
  const [verifyingSup, setVerifyingSup] = useState(false);
  const [showQrScanner, setShowQrScanner] = useState(false);
  const [qrScanError, setQrScanError] = useState('');
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [toast, setToast] = useState<{ text: string; type: 'success' | 'error' | 'warning' } | null>(null);
  const showToast = (text: string, type: 'success' | 'error' | 'warning' = 'success') => {
    setToast({ text, type });
    setTimeout(() => setToast(null), 3500);
  };

  const activeCurrencies = useMemo<CurrencyCode[]>(
    () => [baseCurrency, ...enabledCurrencies.filter((c) => c !== baseCurrency)],
    [baseCurrency, enabledCurrencies]
  );

  const loadData = async (silent = false) => {
    if (!silent) setLoading(true);
    else setRefreshing(true);
    try {
      const [mobRes, pms, denoms] = await Promise.all([
        api.getMyMobileRegister().catch(() => ({ authorized: false, registers: [] })),
        api.getPaymentMethods(true).catch(() => []),
        api.getCashDenominations().catch(() => ({
          USD: [1, 2, 5, 10, 20, 50, 100],
          VES: [5, 10, 20, 50, 100, 200, 500],
          COP: [2000, 5000, 10000, 20000, 50000, 100000],
        })),
      ]);
      const assigned = mobRes.authorized && mobRes.registers.length > 0 ? mobRes.registers[0] : null;
      setMobileRegister(assigned);
      setPaymentMethods(pms.filter((m) => m.is_active));
      setCashDenoms(denoms);

      const sumRes = await api.getCashSessionSummary(assigned?.branch_id);
      setSummary(sumRes);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadData(false);
  }, []);

  // Filtrar estrictamente los métodos de pago activos del sistema (monedas activas + caja asignada)
  const visibleMethods = useMemo(() => {
    const allowedCodes: string[] = Array.isArray(mobileRegister?.payment_methods)
      ? mobileRegister.payment_methods.map((c: string) => String(c).toLowerCase())
      : [];
    return paymentMethods.filter((pm) => {
      if (!pm.is_active) return false;
      const curr = (pm.currency || 'VES').toUpperCase() as CurrencyCode;
      if (!activeCurrencies.includes(curr)) return false;
      if (allowedCodes.length > 0 && !allowedCodes.includes(String(pm.code || '').toLowerCase())) {
        return false;
      }
      return true;
    });
  }, [paymentMethods, activeCurrencies, mobileRegister]);

  // Fecha formateada en español
  const formattedNow = useMemo(() => {
    const d = new Date();
    const datePart = d.toLocaleDateString('es-VE', {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    });
    const timePart = d.toLocaleTimeString('es-VE', { hour: '2-digit', minute: '2-digit', hour12: true });
    return `${datePart.charAt(0).toUpperCase() + datePart.slice(1)} · ${timePart}`;
  }, []);

  const renderMethodIcon = (pm: PaymentMethod) => {
    const code = (pm.code || '').toUpperCase();
    if (code.includes('PAGO_MOVIL') || code.includes('MOVIL')) {
      return (
        <div className="w-7 h-7 rounded-lg bg-purple-500/15 text-purple-400 flex items-center justify-center shrink-0">
          <Smartphone className="w-4 h-4" />
        </div>
      );
    }
    if (code.includes('TRANSF')) {
      return (
        <div className="w-7 h-7 rounded-lg bg-sky-500/15 text-sky-400 flex items-center justify-center shrink-0">
          <Building2 className="w-4 h-4" />
        </div>
      );
    }
    if (code.includes('DEBIT') || code.includes('TARJETA') || code.includes('PUNTO')) {
      return (
        <div className="w-7 h-7 rounded-lg bg-pink-500/15 text-pink-400 flex items-center justify-center shrink-0">
          <CreditCard className="w-4 h-4" />
        </div>
      );
    }
    if (code.includes('EFECTIVO') || code.includes('CASH')) {
      return (
        <div className="w-7 h-7 rounded-lg bg-emerald-500/15 text-emerald-400 flex items-center justify-center shrink-0">
          <Banknote className="w-4 h-4" />
        </div>
      );
    }
    return (
      <div className="w-7 h-7 rounded-lg bg-[#FF7315]/15 text-[#FF7315] flex items-center justify-center shrink-0">
        <DollarSign className="w-4 h-4" />
      </div>
    );
  };

  // Abrir contador de billetes para una moneda
  const openBillCounter = (curr: CurrencyCode) => {
    const denoms = cashDenoms[curr] || [];
    const init: Record<number, number> = {};
    denoms.forEach((d) => {
      init[d] = 0;
    });
    setBillCounts(init);
    setBillCounterCurrency(curr);
  };

  const billCounterTotal = useMemo(() => {
    if (!billCounterCurrency) return 0;
    return Object.entries(billCounts).reduce((acc, [denom, qty]) => acc + Number(denom) * (Number(qty) || 0), 0);
  }, [billCounts, billCounterCurrency]);

  const applyBillCounterTotal = () => {
    if (!billCounterCurrency) return;
    if (billCounterCurrency === 'USD') setOpeningUsd(String(billCounterTotal));
    else if (billCounterCurrency === 'VES') setOpeningBs(String(billCounterTotal));
    else if (billCounterCurrency === 'COP') setOpeningCop(String(billCounterTotal));
    setBillCounterCurrency(null);
  };

  // Paso 2 -> Paso 3 (Solicitar Autorización de Supervisor)
  const handleProceedToSupervisorAuth = (e: React.FormEvent) => {
    e.preventDefault();
    setSupCode('');
    setSupError('');
    setShowSupervisorModal(true);
  };

  // Cámara QR Scanner para Carnet de Supervisor
  const stopQrScanner = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setShowQrScanner(false);
    setQrScanError('');
  };

  const startQrScanner = async () => {
    setQrScanError('');
    setShowQrScanner(true);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
        audio: false,
      });
      streamRef.current = stream;
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play().catch(() => {});
        }
      }, 100);

      if ('BarcodeDetector' in window) {
        const detector = new (window as any).BarcodeDetector({ formats: ['qr_code'] });
        const scanLoop = async () => {
          if (!streamRef.current || !videoRef.current) return;
          try {
            const codes = await detector.detect(videoRef.current);
            if (codes && codes.length > 0 && codes[0].rawValue) {
              const rawVal = String(codes[0].rawValue);
              stopQrScanner();
              await verifyAndOpenSession(rawVal);
              return;
            }
          } catch {
            // continuar escaneando
          }
          if (streamRef.current) requestAnimationFrame(scanLoop);
        };
        requestAnimationFrame(scanLoop);
      } else {
        setQrScanError('Tu navegador no soporta lectura automática de QR. Ingresa el código manualmente.');
      }
    } catch {
      setQrScanError('No se pudo acceder a la cámara. Ingresa el código de supervisor manualmente.');
    }
  };

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
    };
  }, []);

  const verifyAndOpenSession = async (rawCredential?: string) => {
    const codeToVerify = (rawCredential ?? supCode).trim();
    if (!codeToVerify) {
      setSupError('Ingresa el código de 10 caracteres, PIN de 4 dígitos o escanea el QR.');
      return;
    }
    setVerifyingSup(true);
    setSupError('');
    try {
      const authRes = await api.verifySupervisorAuthCode({
        code: codeToVerify,
        actionRequired: 'CASH_SESSION_OPEN',
        reason: `Apertura de caja: $${Number(openingUsd || 0).toFixed(2)} USD y Bs ${Number(openingBs || 0).toFixed(2)}`,
      });
      if (!authRes.authorized) {
        setSupError(authRes.detail || 'Credencial de supervisor inválida o revocada.');
        return;
      }

      await api.openCashSession({
        branch_id: mobileRegister?.branch_id,
        cash_register_id: mobileRegister?.id,
        opening_balance_usd: parseFloat(openingUsd) || 0,
        opening_balance_bs: parseFloat(openingBs) || 0,
      });

      setShowSupervisorModal(false);
      setShowOpenModal(false);
      showToast(`Caja abierta (Autorizó: ${authRes.supervisor_name || 'Supervisor'})`, 'success');
      await loadData(true);
    } catch (err: any) {
      setSupError(err?.message || 'No se pudo abrir la caja.');
    } finally {
      setVerifyingSup(false);
    }
  };

  const vesRate = Number(exchangeRates.VES || 1);

  return (
    <div className="w-full max-w-3xl mx-auto pb-8 space-y-4">
      {/* Toast */}
      {toast && (
        <div
          className={`fixed top-16 left-1/2 -translate-x-1/2 z-50 px-4 py-2.5 rounded-xl border text-xs font-semibold shadow-2xl flex items-center gap-2 max-w-[92vw] ${
            toast.type === 'error'
              ? 'bg-rose-950/95 border-rose-500/40 text-rose-200'
              : toast.type === 'warning'
              ? 'bg-amber-950/95 border-amber-500/40 text-amber-200'
              : 'bg-emerald-950/95 border-emerald-500/40 text-emerald-200'
          }`}
        >
          {toast.type === 'success' ? (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 shrink-0" />
          )}
          <span>{toast.text}</span>
        </div>
      )}

      {/* Encabezado: Caja + Fecha */}
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold text-white leading-tight">Caja</h1>
          <p className="text-[11px] text-slate-400 mt-0.5">{formattedNow}</p>
        </div>
        <button
          type="button"
          onClick={() => loadData(true)}
          disabled={refreshing}
          aria-label="Actualizar"
          className="min-w-[44px] min-h-[44px] rounded-xl bg-[#121214] border border-white/[0.08] text-slate-300 hover:text-white flex items-center justify-center active:scale-95 transition"
        >
          <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {/* Barra de Estado y Apertura de Caja */}
      <div className="rounded-2xl bg-[#121214] border border-white/[0.08] p-3 flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex items-center gap-2 text-xs font-semibold">
          <span
            className={`w-2.5 h-2.5 rounded-full ${
              summary.active ? 'bg-emerald-400 animate-pulse' : 'bg-slate-500'
            }`}
          />
          <span className={summary.active ? 'text-emerald-300' : 'text-slate-300'}>
            {summary.active ? 'Caja Abierta' : 'Caja Cerrada'}
          </span>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {!summary.active ? (
            <button
              type="button"
              disabled={!mobileRegister}
              onClick={() => setShowOpenModal(true)}
              className="min-h-[44px] px-4 rounded-xl bg-[#FF7315] hover:bg-[#e5630c] disabled:opacity-40 text-white text-xs font-bold transition active:scale-95"
            >
              Abrir Caja
            </button>
          ) : (
            <button
              type="button"
              onClick={() => onNavigate?.('pos')}
              className="min-h-[44px] px-4 rounded-xl bg-[#FF7315] hover:bg-[#e5630c] text-white text-xs font-bold inline-flex items-center gap-1.5 transition active:scale-95"
            >
              <ShoppingBag className="w-4 h-4" />
              <span>Ir a Vender</span>
            </button>
          )}

          <button
            type="button"
            disabled={!summary.active}
            onClick={() => showToast('Avance de efectivo disponible durante turno activo.', 'warning')}
            className="min-h-[44px] px-3.5 rounded-xl bg-slate-900 border border-slate-800 hover:border-slate-700 disabled:opacity-40 text-slate-200 text-xs font-semibold inline-flex items-center gap-1.5 transition"
          >
            <ArrowLeftRight className="w-3.5 h-3.5 text-[#FF7315]" />
            <span>Avance de Efectivo</span>
          </button>
        </div>
      </div>

      {/* Cuadrícula 2x de Métodos de Pago Activos del Sistema */}
      {loading ? (
        <div className="grid grid-cols-2 gap-3">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="h-24 rounded-2xl bg-[#121214] border border-white/[0.06] animate-pulse" />
          ))}
        </div>
      ) : visibleMethods.length === 0 ? (
        <div className="rounded-2xl bg-[#121214] border border-white/[0.08] p-6 text-center text-xs text-slate-400">
          No hay métodos de pago activos asignados a tu caja.
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-3">
          {visibleMethods.map((pm, idx) => {
            const key = String(pm.code || '').toUpperCase();
            const stat = summary.by_method[key];
            const amtUsd = stat?.total_usd || 0;
            const amtBs = stat?.total_bs || amtUsd * vesRate;
            const isLastOdd = visibleMethods.length % 2 === 1 && idx === visibleMethods.length - 1;

            return (
              <div
                key={pm.id}
                className={`rounded-2xl bg-[#121214] border border-white/[0.08] p-3.5 space-y-2 ${
                  isLastOdd ? 'col-span-2' : ''
                }`}
              >
                <div className="flex items-center gap-2 min-w-0">
                  {renderMethodIcon(pm)}
                  <span className="text-xs font-semibold text-slate-200 truncate">{pm.name}</span>
                </div>
                <div>
                  <div className="text-lg font-bold font-mono text-white leading-tight">
                    {formatBase(amtUsd)}
                  </div>
                  {activeCurrencies.includes('VES') && (
                    <div className="text-[11px] font-mono text-slate-400 mt-0.5">
                      {formatIn(amtBs / (vesRate || 1), 'VES')}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Tarjeta de Totales Globales */}
      <div className="rounded-2xl bg-[#121214] border border-white/[0.08] p-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-xl bg-[#FF7315] text-white flex items-center justify-center shrink-0">
            <DollarSign className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-sm font-bold text-white">Totales Globales</div>
            <div className="text-[11px] text-slate-400 truncate">Suma de todos los métodos de pago</div>
          </div>
        </div>

        <div className="text-right shrink-0">
          <div className="text-[10px] font-semibold uppercase text-slate-500">TOTAL {baseCurrency}:</div>
          <div className="text-base font-black font-mono text-white">
            {formatBase(summary.totals.total_usd)}
          </div>
          {activeCurrencies.includes('VES') && (
            <>
              <div className="text-[10px] font-semibold uppercase text-slate-500 mt-1">TOTAL BS:</div>
              <div className="text-xs font-bold font-mono text-slate-300">
                {summary.totals.total_bs.toLocaleString('es-VE', {
                  minimumFractionDigits: 2,
                  maximumFractionDigits: 2,
                })}
              </div>
            </>
          )}
        </div>
      </div>

      {/* =================================================================
          MODAL 1: APERTURA DE CAJA (FONDOS INICIALES)
      ================================================================= */}
      {showOpenModal && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
          <form
            onSubmit={handleProceedToSupervisorAuth}
            className="w-full sm:max-w-md rounded-t-3xl sm:rounded-2xl bg-[#121214] border border-white/10 p-5 space-y-4 max-h-[90vh] overflow-y-auto"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-white">Apertura de Caja</h2>
                <p className="text-xs text-slate-400 mt-1">
                  Ingresa el efectivo inicial con el que inicia tu turno.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowOpenModal(false)}
                className="p-2 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-3">
              {/* Efectivo Inicial USD */}
              {activeCurrencies.includes('USD') && (
                <div className="rounded-2xl bg-slate-950/70 border border-white/[0.08] p-3.5 space-y-2">
                  <label className="block text-[11px] font-bold uppercase tracking-wide text-slate-300">
                    EFECTIVO INICIAL (USD)
                  </label>
                  <div className="flex items-center gap-2">
                    <div className="flex-1 flex items-center bg-slate-900 border border-slate-800 rounded-xl px-3 min-h-[44px] focus-within:border-[#FF7315]">
                      <span className="text-xs font-bold text-slate-400 mr-2">$</span>
                      <input
                        type="text"
                        inputMode="numeric"
                        value={openingUsd}
                        onChange={(e) => setOpeningUsd(e.target.value.replace(/[^0-9]/g, ''))}
                        className="w-full bg-transparent text-right font-mono font-bold text-sm text-white focus:outline-none"
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => openBillCounter('USD')}
                      className="min-h-[44px] px-3 rounded-xl bg-slate-900 border border-slate-800 hover:border-[#FF7315]/50 text-xs font-semibold text-slate-200 inline-flex items-center gap-1.5 shrink-0"
                    >
                      <Calculator className="w-4 h-4 text-[#FF7315]" />
                      <span>Contar billetes</span>
                    </button>
                  </div>
                </div>
              )}

              {/* Efectivo Inicial VES */}
              {activeCurrencies.includes('VES') && (
                <div className="rounded-2xl bg-slate-950/70 border border-white/[0.08] p-3.5 space-y-2">
                  <label className="block text-[11px] font-bold uppercase tracking-wide text-slate-300">
                    EFECTIVO INICIAL (BS)
                  </label>
                  <div className="flex items-center gap-2">
                    <div className="flex-1 flex items-center bg-slate-900 border border-slate-800 rounded-xl px-3 min-h-[44px] focus-within:border-[#FF7315]">
                      <span className="text-xs font-bold text-slate-400 mr-2">Bs</span>
                      <input
                        type="text"
                        inputMode="decimal"
                        value={openingBs}
                        onChange={(e) => setOpeningBs(e.target.value.replace(/[^0-9.]/g, ''))}
                        className="w-full bg-transparent text-right font-mono font-bold text-sm text-white focus:outline-none"
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => openBillCounter('VES')}
                      className="min-h-[44px] px-3 rounded-xl bg-slate-900 border border-slate-800 hover:border-[#FF7315]/50 text-xs font-semibold text-slate-200 inline-flex items-center gap-1.5 shrink-0"
                    >
                      <Calculator className="w-4 h-4 text-[#FF7315]" />
                      <span>Contar billetes</span>
                    </button>
                  </div>
                </div>
              )}

              {/* Efectivo Inicial COP (si está activa) */}
              {activeCurrencies.includes('COP') && (
                <div className="rounded-2xl bg-slate-950/70 border border-white/[0.08] p-3.5 space-y-2">
                  <label className="block text-[11px] font-bold uppercase tracking-wide text-slate-300">
                    EFECTIVO INICIAL (COP)
                  </label>
                  <div className="flex items-center gap-2">
                    <div className="flex-1 flex items-center bg-slate-900 border border-slate-800 rounded-xl px-3 min-h-[44px] focus-within:border-[#FF7315]">
                      <span className="text-xs font-bold text-slate-400 mr-2">COP</span>
                      <input
                        type="text"
                        inputMode="numeric"
                        value={openingCop}
                        onChange={(e) => setOpeningCop(e.target.value.replace(/[^0-9]/g, ''))}
                        className="w-full bg-transparent text-right font-mono font-bold text-sm text-white focus:outline-none"
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => openBillCounter('COP')}
                      className="min-h-[44px] px-3 rounded-xl bg-slate-900 border border-slate-800 hover:border-[#FF7315]/50 text-xs font-semibold text-slate-200 inline-flex items-center gap-1.5 shrink-0"
                    >
                      <Calculator className="w-4 h-4 text-[#FF7315]" />
                      <span>Contar billetes</span>
                    </button>
                  </div>
                </div>
              )}
            </div>

            <p className="text-[11px] text-slate-400 leading-relaxed">
              Los fondos iniciales se sumarán de forma independiente por moneda en el arqueo de cierre. Requiere
              validación QR/PIN de supervisor.
            </p>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-white/[0.08]">
              <button
                type="button"
                onClick={() => setShowOpenModal(false)}
                className="min-h-[44px] px-4 rounded-xl bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-300"
              >
                Cancelar
              </button>
              <button
                type="submit"
                className="min-h-[44px] px-5 rounded-xl bg-[#FF7315] hover:bg-[#e5630c] text-white text-xs font-bold inline-flex items-center gap-1.5"
              >
                <ShieldCheck className="w-4 h-4" />
                <span>Abrir Turno</span>
              </button>
            </div>
          </form>
        </div>
      )}

      {/* =================================================================
          MODAL 2: CONTAR BILLETES POR DENOMINACIÓN CONFIGURADA
      ================================================================= */}
      {billCounterCurrency && (
        <div className="fixed inset-0 z-[60] bg-black/85 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
          <div className="w-full sm:max-w-md rounded-t-3xl sm:rounded-2xl bg-[#121214] border border-white/10 p-5 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="text-base font-bold text-white">
                  Efectivo Inicial — Billetes ({billCounterCurrency})
                </h3>
                <p className="text-xs text-slate-400 mt-1">
                  Ingresa la cantidad de billetes por denominación con la que abre la caja.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setBillCounterCurrency(null)}
                className="p-2 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-2">
              {(cashDenoms[billCounterCurrency] || []).map((denom) => {
                const qty = billCounts[denom] || 0;
                const rowSum = denom * qty;
                const prefix = billCounterCurrency === 'USD' ? '$' : billCounterCurrency === 'VES' ? 'Bs ' : 'COP ';
                return (
                  <div
                    key={denom}
                    className="rounded-xl bg-slate-950/70 border border-white/[0.08] px-3.5 py-2.5 flex items-center justify-between gap-3"
                  >
                    <span className="text-sm font-bold font-mono text-white min-w-[72px]">
                      {prefix}
                      {denom}
                    </span>
                    <input
                      type="number"
                      min={0}
                      step={1}
                      inputMode="numeric"
                      value={qty === 0 ? '' : qty}
                      placeholder="0"
                      onChange={(e) => {
                        const v = Math.max(0, parseInt(e.target.value || '0', 10) || 0);
                        setBillCounts((prev) => ({ ...prev, [denom]: v }));
                      }}
                      className="w-24 min-h-[40px] rounded-lg bg-slate-900 border border-slate-800 focus:border-[#FF7315] text-center font-mono font-bold text-sm text-white focus:outline-none"
                    />
                    <span className="text-xs font-mono text-slate-300 min-w-[84px] text-right">
                      {prefix}
                      {rowSum.toFixed(billCounterCurrency === 'COP' ? 0 : 2)}
                    </span>
                  </div>
                );
              })}
            </div>

            <div className="rounded-xl bg-[#FF7315]/10 border border-[#FF7315]/30 px-4 py-3 flex items-center justify-between">
              <span className="text-xs font-bold uppercase text-[#FF9248]">TOTAL INICIAL</span>
              <span className="text-lg font-black font-mono text-[#FF9248]">
                {billCounterCurrency === 'USD' ? '$' : billCounterCurrency === 'VES' ? 'Bs ' : 'COP '}
                {billCounterTotal.toFixed(billCounterCurrency === 'COP' ? 0 : 2)}
              </span>
            </div>

            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setBillCounterCurrency(null)}
                className="min-h-[44px] px-4 rounded-xl bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-300"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={applyBillCounterTotal}
                className="min-h-[44px] px-5 rounded-xl bg-[#FF7315] hover:bg-[#e5630c] text-white text-xs font-bold"
              >
                Aplicar Fondo
              </button>
            </div>
          </div>
        </div>
      )}

      {/* =================================================================
          MODAL 3: AUTORIZAR APERTURA DE CAJA (SUPERVISOR QR / CROCKFORD / PIN)
      ================================================================= */}
      {showSupervisorModal && (
        <div className="fixed inset-0 z-[70] bg-black/85 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
          <div className="w-full sm:max-w-md rounded-t-3xl sm:rounded-2xl bg-[#121214] border border-white/10 p-5 space-y-4">
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => {
                  stopQrScanner();
                  setShowSupervisorModal(false);
                }}
                className="p-1.5 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="text-center space-y-2 -mt-2">
              <div className="w-12 h-12 rounded-2xl bg-[#FF7315]/15 text-[#FF7315] flex items-center justify-center mx-auto">
                <Wallet className="w-6 h-6" />
              </div>
              <div className="inline-block px-3 py-1 rounded-full bg-[#FF7315]/15 text-[#FF9248] text-[10px] font-bold uppercase tracking-wider">
                EVENTO CRÍTICO REQUERIDO
              </div>
              <h3 className="text-lg font-bold text-white">Autorizar Apertura de Caja</h3>
              <p className="text-xs text-slate-400">
                Autorizar apertura de caja con fondo inicial de ${Number(openingUsd || 0).toFixed(2)} USD y Bs{' '}
                {Number(openingBs || 0).toFixed(2)}.
              </p>
            </div>

            <div className="space-y-3">
              <label className="flex items-center justify-center gap-1.5 text-xs font-semibold text-slate-300">
                <KeyRound className="w-3.5 h-3.5 text-[#FF7315]" />
                <span>Escanee QR, Ingrese Código (10 caracteres) o PIN (4 dígitos)</span>
              </label>

              <input
                type="text"
                value={supCode}
                onChange={(e) => {
                  setSupCode(formatCrockfordInput(e.target.value));
                  setSupError('');
                }}
                placeholder="K7X9-M2W4-PQ"
                className="w-full min-h-[52px] rounded-xl bg-slate-950 border-2 border-[#FF7315]/50 focus:border-[#FF7315] text-center font-mono text-lg font-bold tracking-widest text-white placeholder-slate-600 focus:outline-none"
              />

              {supError && (
                <div className="text-xs text-rose-400 text-center bg-rose-500/10 border border-rose-500/20 rounded-xl p-2.5">
                  {supError}
                </div>
              )}

              <div className="flex items-center gap-2 text-[11px] text-slate-500">
                <div className="flex-1 h-px bg-white/[0.08]" />
                <span>o</span>
                <div className="flex-1 h-px bg-white/[0.08]" />
              </div>

              {showQrScanner ? (
                <div className="space-y-2">
                  <div className="relative rounded-xl overflow-hidden bg-black aspect-video border border-white/10">
                    <video ref={videoRef} playsInline muted className="w-full h-full object-cover" />
                  </div>
                  {qrScanError && <p className="text-[11px] text-amber-400 text-center">{qrScanError}</p>}
                  <button
                    type="button"
                    onClick={stopQrScanner}
                    className="w-full min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-300"
                  >
                    Cerrar Cámara
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={startQrScanner}
                  className="w-full min-h-[48px] rounded-xl bg-slate-900 border border-slate-800 hover:border-[#FF7315]/50 text-xs font-semibold text-[#FF9248] inline-flex items-center justify-center gap-2"
                >
                  <Camera className="w-4 h-4" />
                  <span>Escanear Credencial QR con Cámara</span>
                </button>
              )}

              <button
                type="button"
                disabled={verifyingSup || !supCode.trim()}
                onClick={() => verifyAndOpenSession()}
                className="w-full min-h-[48px] rounded-xl bg-[#FF7315] hover:bg-[#e5630c] disabled:opacity-40 text-white text-xs font-bold uppercase tracking-wide"
              >
                {verifyingSup ? 'Validando...' : 'Autorizar y Abrir Caja'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
