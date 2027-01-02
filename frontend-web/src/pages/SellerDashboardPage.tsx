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
  Lock,
  RefreshCw,
  ShieldCheck,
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

type SupervisorActionType = 'OPEN_SESSION' | 'CLOSE_SESSION' | 'CASH_ADVANCE';

function formatCrockfordInput(raw: string): string {
  const clean = raw.replace(/[^A-Za-z0-9]/g, '').toUpperCase();
  if (/^\d{1,4}$/.test(clean) && raw.indexOf('-') === -1) return clean;
  const trimmed = clean.slice(0, 10);
  if (trimmed.length <= 4) return trimmed;
  if (trimmed.length <= 8) return `${trimmed.slice(0, 4)}-${trimmed.slice(4)}`;
  return `${trimmed.slice(0, 4)}-${trimmed.slice(4, 8)}-${trimmed.slice(8)}`;
}

function isCashPaymentMethod(pm: PaymentMethod): boolean {
  const c = String(pm.code || '').toUpperCase();
  return c.includes('EFECTIVO') || c.includes('CASH');
}

export const SellerDashboardPage: React.FC<SellerDashboardPageProps> = () => {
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
    cash_advances_summary?: {
      count: number;
      total_cash_usd: number;
      total_cash_ves: number;
      total_exchanged_usd: number;
      total_commission_usd: number;
      total_received_usd: number;
      by_payment_method: Record<string, number>;
    };
    cash_advance_config?: {
      enabled: boolean;
      commission_type: 'none' | 'percentage' | 'fixed';
      commission_value: number;
      require_supervisor: boolean;
    };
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

  // Modal 1B: Cierre de Caja
  const [showCloseModal, setShowCloseModal] = useState(false);
  const [closingUsd, setClosingUsd] = useState<string>('0');
  const [closingBs, setClosingBs] = useState<string>('0');
  const [closingNotes, setClosingNotes] = useState<string>('');

  // Modal 2: Contar Billetes por Denominación (Apertura)
  const [billCounterCurrency, setBillCounterCurrency] = useState<CurrencyCode | null>(null);
  const [billCounts, setBillCounts] = useState<Record<number, number>>({});

  // Modal 3: Avance de Efectivo (Canje de Métodos de Pago)
  const [showAdvanceModal, setShowAdvanceModal] = useState(false);
  const [caCurrency, setCaCurrency] = useState<'USD' | 'VES'>('USD');
  const [caBillCounts, setCaBillCounts] = useState<Record<number, number>>({});
  const [caMethodId, setCaMethodId] = useState<string>('');
  const [caReference, setCaReference] = useState<string>('');
  const [caNotes, setCaNotes] = useState<string>('');
  const [submittingAdvance, setSubmittingAdvance] = useState(false);

  // Modal 4: Autorización de Supervisor (QR / Código Crockford / PIN)
  const [supervisorAction, setSupervisorAction] = useState<SupervisorActionType | null>(null);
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

  // Métodos digitales (NO efectivo) para entrada de Avance de Efectivo
  const digitalInputMethods = useMemo(
    () => visibleMethods.filter((pm) => !isCashPaymentMethod(pm)),
    [visibleMethods]
  );

  const selectedDigitalMethod = useMemo(
    () => digitalInputMethods.find((m) => m.code === caMethodId) || digitalInputMethods[0] || null,
    [digitalInputMethods, caMethodId]
  );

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

  const vesRate = Number(exchangeRates.VES || 36.5);
  const copRate = Number(exchangeRates.COP || 4200);
  const advCfg = summary.cash_advance_config || {
    enabled: true,
    commission_type: 'percentage' as const,
    commission_value: 0,
    require_supervisor: false,
  };

  // Cálculos en vivo para Modal de Avance de Efectivo
  const caCashAmount = useMemo(
    () => Object.entries(caBillCounts).reduce((acc, [d, q]) => acc + Number(d) * (Number(q) || 0), 0),
    [caBillCounts]
  );

  const caAvailableCash = useMemo(() => {
    if (!summary.session) return 0;
    return caCurrency === 'USD'
      ? Number(summary.session.expected_cash_usd ?? summary.session.opening_balance_usd ?? 0)
      : Number(summary.session.expected_cash_ves ?? summary.session.opening_balance_bs ?? 0);
  }, [summary.session, caCurrency]);

  const caInsufficientFunds = caCashAmount > caAvailableCash + 1e-6;

  const caCalc = useMemo(() => {
    const cashUsd = caCurrency === 'USD' ? caCashAmount : caCashAmount / (vesRate || 1);
    let commCash = 0;
    let commUsd = 0;
    const rateVal = Number(advCfg.commission_value || 0);
    if (advCfg.commission_type === 'percentage' && rateVal > 0) {
      commCash = Number((caCashAmount * (rateVal / 100)).toFixed(2));
      commUsd = caCurrency === 'USD' ? commCash : Number((commCash / (vesRate || 1)).toFixed(2));
    } else if (advCfg.commission_type === 'fixed' && rateVal > 0 && caCashAmount > 0) {
      commUsd = Number(rateVal.toFixed(2));
      commCash = caCurrency === 'USD' ? commUsd : Number((commUsd * vesRate).toFixed(2));
    }
    const receivedUsd = Number((cashUsd + commUsd).toFixed(2));
    const pmCurr = (selectedDigitalMethod?.currency || 'VES').toUpperCase();
    let receivedAmount = receivedUsd;
    if (pmCurr === caCurrency) receivedAmount = Number((caCashAmount + commCash).toFixed(2));
    else if (pmCurr === 'VES') receivedAmount = Number((receivedUsd * vesRate).toFixed(2));
    else if (pmCurr === 'COP') receivedAmount = Math.round(receivedUsd * copRate);
    return { commCash, commUsd, receivedUsd, receivedAmount, pmCurr };
  }, [caCashAmount, caCurrency, vesRate, copRate, advCfg, selectedDigitalMethod]);

  const openAdvanceModal = () => {
    const defaultCurr: 'USD' | 'VES' = activeCurrencies.includes('USD') ? 'USD' : 'VES';
    setCaCurrency(defaultCurr);
    const init: Record<number, number> = {};
    (cashDenoms[defaultCurr] || []).forEach((d) => {
      init[d] = 0;
    });
    setCaBillCounts(init);
    setCaMethodId(digitalInputMethods[0]?.code || '');
    setCaReference('');
    setCaNotes('');
    setShowAdvanceModal(true);
  };

  const handleSwitchCaCurrency = (curr: 'USD' | 'VES') => {
    setCaCurrency(curr);
    const init: Record<number, number> = {};
    (cashDenoms[curr] || []).forEach((d) => {
      init[d] = 0;
    });
    setCaBillCounts(init);
  };

  const openCloseModal = () => {
    setClosingUsd(String(Number(summary.session?.expected_cash_usd ?? 0).toFixed(2)));
    setClosingBs(String(Number(summary.session?.expected_cash_ves ?? 0).toFixed(2)));
    setClosingNotes('');
    setShowCloseModal(true);
  };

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

  // Contador de billetes (Apertura)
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

  // Enviar Avance de Efectivo
  const submitCashAdvance = async (supervisorName?: string, supervisorCode?: string) => {
    if (!selectedDigitalMethod) {
      showToast('Selecciona un método digital de entrada.', 'error');
      return;
    }
    setSubmittingAdvance(true);
    try {
      const breakdown: Record<string, number> = {};
      Object.entries(caBillCounts).forEach(([k, v]) => {
        if (v > 0) breakdown[k] = v;
      });
      await api.createCashAdvance({
        branch_id: mobileRegister?.branch_id,
        cash_session_id: summary.session?.id,
        cash_currency: caCurrency,
        bill_breakdown: breakdown,
        payment_method_id: selectedDigitalMethod.code,
        payment_method_label: selectedDigitalMethod.name,
        payment_currency: selectedDigitalMethod.currency,
        exchange_rate_snapshot: vesRate,
        reference_code: caReference.trim(),
        notes: caNotes.trim() || undefined,
        supervisor_name: supervisorName,
        supervisor_code: supervisorCode,
      });
      setShowAdvanceModal(false);
      setSupervisorAction(null);
      showToast('Avance de Efectivo registrado correctamente.', 'success');
      await loadData(true);
    } catch (err: any) {
      showToast(err?.message || 'No se pudo registrar el Avance de Efectivo.', 'error');
    } finally {
      setSubmittingAdvance(false);
    }
  };

  const handleConfirmAdvanceClick = (e: React.FormEvent) => {
    e.preventDefault();
    if (caCashAmount <= 0 || caInsufficientFunds || !caReference.trim() || !selectedDigitalMethod) return;
    if (advCfg.require_supervisor) {
      setSupCode('');
      setSupError('');
      setSupervisorAction('CASH_ADVANCE');
    } else {
      submitCashAdvance();
    }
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
              await verifyAndExecuteAction(rawVal);
              return;
            }
          } catch {
            // seguir escaneando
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

  const verifyAndExecuteAction = async (rawCredential?: string) => {
    const codeToVerify = (rawCredential ?? supCode).trim();
    if (!codeToVerify) {
      setSupError('Ingresa el código de 10 caracteres, PIN de 4 dígitos o escanea el QR.');
      return;
    }
    setVerifyingSup(true);
    setSupError('');
    try {
      const actionMap: Record<SupervisorActionType, string> = {
        OPEN_SESSION: 'CASH_SESSION_OPEN',
        CLOSE_SESSION: 'CASH_SESSION_CLOSE',
        CASH_ADVANCE: 'CASH_ADVANCE',
      };
      const authRes = await api.verifySupervisorAuthCode({
        code: codeToVerify,
        actionRequired: supervisorAction ? actionMap[supervisorAction] : 'SUPERVISOR_OVERRIDE',
      });
      if (!authRes.authorized) {
        setSupError(authRes.detail || 'Credencial de supervisor inválida o revocada.');
        return;
      }

      if (supervisorAction === 'OPEN_SESSION') {
        await api.openCashSession({
          branch_id: mobileRegister?.branch_id,
          cash_register_id: mobileRegister?.id,
          opening_balance_usd: parseFloat(openingUsd) || 0,
          opening_balance_bs: parseFloat(openingBs) || 0,
        });
        setSupervisorAction(null);
        setShowOpenModal(false);
        showToast(`Caja abierta (Autorizó: ${authRes.supervisor_name || 'Supervisor'})`, 'success');
        await loadData(true);
      } else if (supervisorAction === 'CLOSE_SESSION') {
        await api.closeCashSession({
          branch_id: mobileRegister?.branch_id,
          session_id: summary.session?.id,
          closing_balance_usd: parseFloat(closingUsd) || 0,
          closing_balance_bs: parseFloat(closingBs) || 0,
          notes: closingNotes.trim() || undefined,
        });
        setSupervisorAction(null);
        setShowCloseModal(false);
        showToast(`Caja cerrada (Autorizó: ${authRes.supervisor_name || 'Supervisor'})`, 'success');
        await loadData(true);
      } else if (supervisorAction === 'CASH_ADVANCE') {
        await submitCashAdvance(authRes.supervisor_name, codeToVerify);
      }
    } catch (err: any) {
      setSupError(err?.message || 'No se pudo completar la operación.');
    } finally {
      setVerifyingSup(false);
    }
  };

  const advSummary = summary.cash_advances_summary;

  return (
    <div className="w-full max-w-3xl mx-auto pb-8 space-y-4">
      {/* Toast */}
      {toast && (
        <div
          className={`fixed top-16 left-1/2 -translate-x-1/2 z-[90] px-4 py-2.5 rounded-xl border text-xs font-semibold shadow-2xl flex items-center gap-2 max-w-[92vw] ${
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

      {/* Barra de Estado y Apertura / Cierre de Caja (MISMO BOTÓN) + Avance de Efectivo */}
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
              onClick={openCloseModal}
              className="min-h-[44px] px-4 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 text-rose-300 text-xs font-bold inline-flex items-center gap-1.5 transition active:scale-95"
            >
              <Lock className="w-3.5 h-3.5" />
              <span>Cerrar Caja</span>
            </button>
          )}

          {advCfg.enabled && (
            <button
              type="button"
              disabled={!summary.active}
              title={!summary.active ? 'Abre la caja primero para registrar un Avance de Efectivo' : 'Avance de Efectivo'}
              onClick={openAdvanceModal}
              className="min-h-[44px] px-3.5 rounded-xl bg-slate-900 border border-slate-800 hover:border-[#FF7315]/50 disabled:opacity-40 text-slate-200 text-xs font-semibold inline-flex items-center gap-1.5 transition"
            >
              <ArrowLeftRight className="w-3.5 h-3.5 text-[#FF7315]" />
              <span>Avance de Efectivo</span>
            </button>
          )}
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

      {/* Bloque Dedicado: Avances de Efectivo (Separado de Ventas) */}
      {advSummary && advSummary.count > 0 && (
        <div className="rounded-2xl bg-[#121214] border border-[#FF7315]/25 p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-[#FF7315]/15 text-[#FF7315] flex items-center justify-center shrink-0">
              <ArrowLeftRight className="w-4 h-4" />
            </div>
            <div>
              <div className="font-bold text-white">Avances de Efectivo ({advSummary.count})</div>
              <div className="text-[11px] text-slate-400">
                Canjeado: ${advSummary.total_exchanged_usd.toFixed(2)} · Comisión: $
                {advSummary.total_commission_usd.toFixed(2)}
              </div>
            </div>
          </div>
          <div className="text-right font-mono">
            <div className="text-[10px] text-slate-500 uppercase">Ingreso por Servicio</div>
            <div className="text-sm font-bold text-emerald-400">
              +${advSummary.total_commission_usd.toFixed(2)}
            </div>
          </div>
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
            onSubmit={(e) => {
              e.preventDefault();
              setSupCode('');
              setSupError('');
              setSupervisorAction('OPEN_SESSION');
            }}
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
          MODAL 1B: CIERRE DE CAJA (ARQUEO + AVANCES DE EFECTIVO)
      ================================================================= */}
      {showCloseModal && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setSupCode('');
              setSupError('');
              setSupervisorAction('CLOSE_SESSION');
            }}
            className="w-full sm:max-w-md rounded-t-3xl sm:rounded-2xl bg-[#121214] border border-white/10 p-5 space-y-4 max-h-[90vh] overflow-y-auto"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-white">Cierre de Caja</h2>
                <p className="text-xs text-slate-400 mt-1">
                  Verifica el efectivo contado en gaveta y concilia los avances del turno.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowCloseModal(false)}
                className="p-2 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="rounded-xl bg-slate-950/70 border border-white/[0.08] p-3.5 space-y-1.5 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-400">Esperado Efectivo USD:</span>
                <span className="font-mono font-bold text-white">
                  ${Number(summary.session?.expected_cash_usd ?? 0).toFixed(2)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Esperado Efectivo Bs.:</span>
                <span className="font-mono font-bold text-white">
                  Bs {Number(summary.session?.expected_cash_ves ?? 0).toFixed(2)}
                </span>
              </div>
              {advSummary && advSummary.count > 0 && (
                <div className="pt-2 mt-2 border-t border-white/[0.06] space-y-1">
                  <div className="text-[11px] font-bold text-[#FF9248]">
                    Avances de Efectivo ({advSummary.count} operaciones)
                  </div>
                  <div className="flex justify-between text-[11px]">
                    <span className="text-slate-400">Total canjeado:</span>
                    <span className="font-mono text-slate-200">${advSummary.total_exchanged_usd.toFixed(2)}</span>
                  </div>
                  <div className="flex justify-between text-[11px]">
                    <span className="text-slate-400">Ingreso por Servicio / Comisión:</span>
                    <span className="font-mono text-emerald-400">+${advSummary.total_commission_usd.toFixed(2)}</span>
                  </div>
                </div>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-semibold text-slate-400 mb-1">Contado USD ($)</label>
                <input
                  type="text"
                  inputMode="decimal"
                  value={closingUsd}
                  onChange={(e) => setClosingUsd(e.target.value.replace(/[^0-9.]/g, ''))}
                  className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-right font-mono font-bold text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-400 mb-1">Contado Bs.</label>
                <input
                  type="text"
                  inputMode="decimal"
                  value={closingBs}
                  onChange={(e) => setClosingBs(e.target.value.replace(/[^0-9.]/g, ''))}
                  className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-right font-mono font-bold text-sm text-white"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-400 mb-1">Observaciones (Opcional)</label>
              <input
                type="text"
                value={closingNotes}
                onChange={(e) => setClosingNotes(e.target.value)}
                placeholder="Nota de cierre del turno..."
                className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-white/[0.08]">
              <button
                type="button"
                onClick={() => setShowCloseModal(false)}
                className="min-h-[44px] px-4 rounded-xl bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-300"
              >
                Cancelar
              </button>
              <button
                type="submit"
                className="min-h-[44px] px-5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold inline-flex items-center gap-1.5"
              >
                <ShieldCheck className="w-4 h-4" />
                <span>Cerrar Turno</span>
              </button>
            </div>
          </form>
        </div>
      )}

      {/* =================================================================
          MODAL 2: CONTAR BILLETES POR DENOMINACIÓN CONFIGURADA (APERTURA)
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
          MODAL 3: AVANCE DE EFECTIVO (CANJE DE MÉTODOS DE PAGO)
      ================================================================= */}
      {showAdvanceModal && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
          <form
            onSubmit={handleConfirmAdvanceClick}
            className="w-full sm:max-w-2xl rounded-t-3xl sm:rounded-2xl bg-[#121214] border border-white/10 p-5 space-y-4 max-h-[92vh] overflow-y-auto"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-white flex items-center gap-2">
                  <ArrowLeftRight className="w-4 h-4 text-[#FF7315]" />
                  <span>Avance de Efectivo</span>
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Canje de Métodos de Pago — Registra la salida exacta de billetes y el ingreso en el método digital.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowAdvanceModal(false)}
                className="p-2 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {/* Columna Izquierda: Moneda de Salida + Billetes a Entregar */}
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold uppercase text-slate-300">
                    1. MONEDA DE SALIDA (EFECTIVO)
                  </span>
                  <span className="px-2 py-0.5 rounded-lg bg-slate-900 border border-slate-800 text-[10px] font-mono text-slate-300">
                    Disponible:{' '}
                    {caCurrency === 'USD'
                      ? `$${caAvailableCash.toFixed(2)}`
                      : `Bs ${caAvailableCash.toFixed(2)}`}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  {activeCurrencies.includes('USD') && (
                    <button
                      type="button"
                      onClick={() => handleSwitchCaCurrency('USD')}
                      className={`min-h-[44px] rounded-xl border text-xs font-bold flex items-center justify-center gap-1.5 transition ${
                        caCurrency === 'USD'
                          ? 'bg-[#FF7315] border-[#FF7315] text-white'
                          : 'bg-slate-950 border-slate-800 text-slate-300'
                      }`}
                    >
                      <Banknote className="w-4 h-4" />
                      <span>Efectivo USD ($)</span>
                    </button>
                  )}
                  {activeCurrencies.includes('VES') && (
                    <button
                      type="button"
                      onClick={() => handleSwitchCaCurrency('VES')}
                      className={`min-h-[44px] rounded-xl border text-xs font-bold flex items-center justify-center gap-1.5 transition ${
                        caCurrency === 'VES'
                          ? 'bg-[#FF7315] border-[#FF7315] text-white'
                          : 'bg-slate-950 border-slate-800 text-slate-300'
                      }`}
                    >
                      <Banknote className="w-4 h-4" />
                      <span>Efectivo Bs.</span>
                    </button>
                  )}
                </div>

                <div className="text-[11px] font-bold uppercase text-slate-300 pt-1">
                  2. BILLETES A ENTREGAR
                </div>
                <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                  {(cashDenoms[caCurrency] || []).map((denom) => {
                    const qty = caBillCounts[denom] || 0;
                    const rowSum = denom * qty;
                    const prefix = caCurrency === 'USD' ? '$' : 'Bs ';
                    return (
                      <div
                        key={denom}
                        className="rounded-xl bg-slate-950/70 border border-white/[0.08] px-3 py-2 flex items-center justify-between gap-2"
                      >
                        <span className="text-xs font-bold font-mono text-white min-w-[58px]">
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
                            setCaBillCounts((prev) => ({ ...prev, [denom]: v }));
                          }}
                          className="w-20 min-h-[38px] rounded-lg bg-slate-900 border border-slate-800 focus:border-[#FF7315] text-center font-mono font-bold text-xs text-white focus:outline-none"
                        />
                        <span className="text-xs font-mono text-slate-300 min-w-[74px] text-right">
                          {prefix}
                          {rowSum.toFixed(2)}
                        </span>
                      </div>
                    );
                  })}
                </div>

                <div className="rounded-xl bg-[#FF7315]/10 border border-[#FF7315]/30 px-3.5 py-2.5 flex items-center justify-between">
                  <span className="text-[11px] font-bold uppercase text-[#FF9248]">
                    EFECTIVO A ENTREGAR (SALIDA)
                  </span>
                  <span className="text-base font-black font-mono text-[#FF9248]">
                    {caCurrency === 'USD' ? `$${caCashAmount.toFixed(2)}` : `Bs ${caCashAmount.toFixed(2)}`}
                  </span>
                </div>
              </div>

              {/* Columna Derecha: Método Digital + Desglose + Referencia */}
              <div className="space-y-3">
                <div>
                  <label className="block text-[11px] font-bold uppercase text-slate-300 mb-1.5">
                    3. MÉTODO DE ENTRADA (DIGITAL)
                  </label>
                  <select
                    value={selectedDigitalMethod?.code || ''}
                    onChange={(e) => setCaMethodId(e.target.value)}
                    className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-xs font-semibold text-white"
                  >
                    {digitalInputMethods.map((pm) => (
                      <option key={pm.id} value={pm.code}>
                        {pm.name} ({pm.currency})
                      </option>
                    ))}
                  </select>
                </div>

                {/* Desglose en Vivo */}
                <div className="rounded-2xl bg-slate-950/70 border border-white/[0.08] p-3.5 space-y-2 text-xs">
                  <div className="flex justify-between">
                    <span className="text-slate-400">Efectivo a entregar (Salida)</span>
                    <span className="font-mono font-bold text-white">
                      {caCurrency === 'USD' ? `$${caCashAmount.toFixed(2)}` : `Bs ${caCashAmount.toFixed(2)}`}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">
                      Comisión aplicada (
                      {advCfg.commission_type === 'none' || advCfg.commission_value === 0
                        ? 'Sin comisión'
                        : advCfg.commission_type === 'percentage'
                        ? `${advCfg.commission_value}%`
                        : `$${advCfg.commission_value} fijo`}
                      )
                    </span>
                    <span className="font-mono font-bold text-emerald-400">
                      {caCurrency === 'USD'
                        ? `$${caCalc.commCash.toFixed(2)}`
                        : `Bs ${caCalc.commCash.toFixed(2)}`}
                    </span>
                  </div>
                  <div className="flex justify-between text-[11px]">
                    <span className="text-slate-500">Tasa BCV aplicada</span>
                    <span className="font-mono text-slate-300">Bs {vesRate.toFixed(2)} / $</span>
                  </div>
                  <div className="pt-2 border-t border-white/[0.08] flex items-center justify-between">
                    <span className="text-[11px] font-bold uppercase text-white">
                      TOTAL A RECIBIR ({selectedDigitalMethod?.name || 'DIGITAL'})
                    </span>
                    <span className="text-lg font-black font-mono text-[#FF9248]">
                      {caCalc.pmCurr === 'USD'
                        ? `$${caCalc.receivedAmount.toFixed(2)}`
                        : caCalc.pmCurr === 'COP'
                        ? `${caCalc.receivedAmount.toLocaleString('es-CO')} COP`
                        : `Bs ${caCalc.receivedAmount.toFixed(2)}`}
                    </span>
                  </div>
                </div>

                {caInsufficientFunds && (
                  <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 p-2.5 text-[11px] text-rose-300 font-medium">
                    Fondos insuficientes en gaveta para entregar ese monto en efectivo.
                  </div>
                )}

                <div>
                  <label className="block text-[11px] font-bold uppercase text-slate-300 mb-1">
                    4. N° DE REFERENCIA / LOTE *
                  </label>
                  <input
                    type="text"
                    required
                    value={caReference}
                    onChange={(e) => setCaReference(e.target.value)}
                    placeholder="Ej: 00482917 o Lote #12"
                    className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 focus:border-[#FF7315] text-xs font-mono text-white focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">Nota (Opcional)</label>
                  <input
                    type="text"
                    value={caNotes}
                    onChange={(e) => setCaNotes(e.target.value)}
                    placeholder="Observación breve del canje"
                    className="w-full min-h-[42px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white focus:outline-none"
                  />
                </div>
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 pt-3 border-t border-white/[0.08]">
              <button
                type="button"
                onClick={() => setShowAdvanceModal(false)}
                className="min-h-[44px] px-4 rounded-xl bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-300"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={
                  submittingAdvance ||
                  caCashAmount <= 0 ||
                  caInsufficientFunds ||
                  !caReference.trim() ||
                  !selectedDigitalMethod
                }
                className="min-h-[44px] px-5 rounded-xl bg-[#FF7315] hover:bg-[#e5630c] disabled:opacity-40 text-white text-xs font-bold"
              >
                {submittingAdvance ? 'Procesando...' : 'Confirmar Avance de Efectivo'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* =================================================================
          MODAL 4: AUTORIZACIÓN DE SUPERVISOR (QR / CROCKFORD / PIN)
      ================================================================= */}
      {supervisorAction && (
        <div className="fixed inset-0 z-[70] bg-black/85 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
          <div className="w-full sm:max-w-md rounded-t-3xl sm:rounded-2xl bg-[#121214] border border-white/10 p-5 space-y-4">
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => {
                  stopQrScanner();
                  setSupervisorAction(null);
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
              <h3 className="text-lg font-bold text-white">
                {supervisorAction === 'OPEN_SESSION'
                  ? 'Autorizar Apertura de Caja'
                  : supervisorAction === 'CLOSE_SESSION'
                  ? 'Autorizar Cierre de Caja'
                  : 'Autorizar Avance de Efectivo'}
              </h3>
              <p className="text-xs text-slate-400">
                {supervisorAction === 'OPEN_SESSION'
                  ? `Fondo inicial de $${Number(openingUsd || 0).toFixed(2)} USD y Bs ${Number(openingBs || 0).toFixed(2)}.`
                  : supervisorAction === 'CLOSE_SESSION'
                  ? `Cierre con $${Number(closingUsd || 0).toFixed(2)} USD y Bs ${Number(closingBs || 0).toFixed(2)}.`
                  : `Canje de ${caCurrency === 'USD' ? `$${caCashAmount.toFixed(2)}` : `Bs ${caCashAmount.toFixed(2)}`} por ${selectedDigitalMethod?.name || 'método digital'}.`}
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
                onClick={() => verifyAndExecuteAction()}
                className="w-full min-h-[48px] rounded-xl bg-[#FF7315] hover:bg-[#e5630c] disabled:opacity-40 text-white text-xs font-bold uppercase tracking-wide"
              >
                {verifyingSup ? 'Validando...' : 'Autorizar y Continuar'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
