import React, { useState, useEffect } from 'react';
import { DollarSign, Save, CheckCircle2, Percent, Monitor, KeyRound, ShieldAlert, Copy } from 'lucide-react';
import { api } from '../services/api';
import { QrCodeSvg } from '../components/QrCodeSvg';
import { BcvRateInfo, BsRateMode, CurrencyCode, SystemSettings } from '../types';
import { CURRENCIES, ALL_CURRENCY_CODES, syncCurrencyStateFromSettings } from '../utils/currency';

/**
 * Para que el comerciante jamás tenga que escribir decimales diminutos (ej. 0.000238),
 * mostramos siempre la relación natural entre el par de monedas:
 * - Si base='COP' y otra='USD': el usuario escribe cuántos COP vale 1 $ (ej. 4200) -> rate = 1 / 4200.
 * - Si base='COP' y otra='VES': el usuario escribe cuántos COP vale 1 Bs (ej. 80) -> rate = 1 / 80.
 * - Si base='VES' y otra='USD': el usuario escribe cuántos Bs vale 1 $ (ej. 52) -> rate = 1 / 52.
 * - En los demás casos (ej. base='USD' -> VES o COP; base='VES' -> COP): multiplicador directo -> rate = input.
 */
function isInversePair(base: CurrencyCode, target: CurrencyCode): boolean {
  if (base === 'COP' && (target === 'USD' || target === 'VES')) return true;
  if (base === 'VES' && target === 'USD') return true;
  return false;
}

function getNaturalInputLabel(base: CurrencyCode, target: CurrencyCode): string {
  if (isInversePair(base, target)) {
    return `1 ${CURRENCIES[target].short} equivale a`;
  }
  return `1 ${CURRENCIES[base].short} equivale a`;
}

function getNaturalInputUnit(base: CurrencyCode, target: CurrencyCode): string {
  return isInversePair(base, target) ? CURRENCIES[base].short : CURRENCIES[target].short;
}

function storedRateToDisplayInput(base: CurrencyCode, target: CurrencyCode, storedRate: number): string {
  if (!storedRate || storedRate <= 0) return '';
  const val = isInversePair(base, target) ? 1 / storedRate : storedRate;
  return target === 'COP' || (base === 'COP' && isInversePair(base, target))
    ? String(Math.round(val * 100) / 100)
    : String(Math.round(val * 10000) / 10000);
}

function displayInputToStoredRate(base: CurrencyCode, target: CurrencyCode, inputStr: string): number {
  const num = parseFloat(inputStr);
  if (!Number.isFinite(num) || num <= 0) return 0;
  return isInversePair(base, target) ? 1 / num : num;
}

export const SettingsPage: React.FC = () => {
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [baseCurrency, setBaseCurrency] = useState<CurrencyCode>('USD');
  const [enabledCurrencies, setEnabledCurrencies] = useState<CurrencyCode[]>(['VES']);
  const [rateInputs, setRateInputs] = useState<Record<CurrencyCode, string>>({
    USD: '1',
    VES: '36.50',
    COP: '4200',
  });
  const [bsRateMode, setBsRateMode] = useState<BsRateMode>('MANUAL');
  const [bcvRates, setBcvRates] = useState<BcvRateInfo | null>(null);
  const [taxRate, setTaxRate] = useState<string>('16');
  const [enableTaxes, setEnableTaxes] = useState<boolean>(true);
  const [autoSync, setAutoSync] = useState<boolean>(true);
  const [caEnabled, setCaEnabled] = useState<boolean>(true);
  const [caAllowUsd, setCaAllowUsd] = useState<boolean>(false);
  const [caCommissionType, setCaCommissionType] = useState<'none' | 'percentage' | 'fixed'>('percentage');
  const [caCommissionValue, setCaCommissionValue] = useState<string>('0');
  const [caRequireSupervisor, setCaRequireSupervisor] = useState<boolean>(false);
  const [saving, setSaving] = useState(false);
  const [successMsg, setSuccessMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  // Credencial de Supervisor (Crockford Base32 + Carnet QR)
  const [supStatus, setSupStatus] = useState<{
    hasCode: boolean;
    prefix: string | null;
    created_at: string | null;
    times_used: number;
    is_active: boolean;
  } | null>(null);
  const [generatedCred, setGeneratedCred] = useState<{
    raw_code: string;
    formatted_code: string;
    prefix: string;
    qr_payload: string;
  } | null>(null);
  const [supBusy, setSupBusy] = useState(false);

  useEffect(() => {
    api.getBcvRates().then(setBcvRates).catch(() => {});
    api.getSupervisorAuthStatus().then(setSupStatus).catch(() => {});
    api
      .getExchangeRate()
      .then((cfg) => {
        setSettings(cfg);
        const base: CurrencyCode = (cfg.base_currency as CurrencyCode) || 'USD';
        const enabled: CurrencyCode[] = Array.isArray(cfg.enabled_currencies)
          ? (cfg.enabled_currencies.filter((c) => c !== base) as CurrencyCode[])
          : base === 'VES'
          ? ['USD']
          : ['VES'];
        const rawRates = cfg.exchange_rates || { USD: 1, VES: cfg.current_exchange_rate_bs || 36.5, COP: 4200 };

        setBaseCurrency(base);
        setEnabledCurrencies(enabled);
        setBsRateMode((cfg.bs_rate_mode as BsRateMode) || 'MANUAL');
        setRateInputs({
          USD: storedRateToDisplayInput(base, 'USD', Number(rawRates.USD || 1)),
          VES: storedRateToDisplayInput(base, 'VES', Number(rawRates.VES || cfg.current_exchange_rate_bs || 36.5)),
          COP: storedRateToDisplayInput(base, 'COP', Number(rawRates.COP || 4200)),
        });
        setTaxRate(String(cfg.tax_rate ?? 16));
        setEnableTaxes(Boolean(cfg.enable_taxes));
        setAutoSync(Boolean(cfg.auto_sync_pos));
        setCaEnabled(cfg.cash_advance_enabled !== false);
        setCaAllowUsd(Boolean(cfg.cash_advance_allow_usd));
        setCaCommissionType((cfg.cash_advance_commission_type as any) || 'percentage');
        setCaCommissionValue(String(cfg.cash_advance_commission_value ?? 0));
        setCaRequireSupervisor(Boolean(cfg.cash_advance_require_supervisor));
      })
      .catch(() => {
        setErrorMsg('No se pudieron cargar los ajustes.');
      });
  }, []);

  const handleSelectBsRateMode = (nextMode: BsRateMode, targetCode: CurrencyCode) => {
    setBsRateMode(nextMode);
    if (nextMode === 'BCV_USD' && bcvRates?.usd_rate) {
      setRateInputs((prev) => ({ ...prev, [targetCode]: bcvRates.usd_rate.toFixed(4) }));
    } else if (nextMode === 'BCV_EUR' && bcvRates?.eur_rate) {
      setRateInputs((prev) => ({ ...prev, [targetCode]: bcvRates.eur_rate.toFixed(4) }));
    }
  };

  const handleSelectBaseCurrency = (nextBase: CurrencyCode) => {
    if (nextBase === baseCurrency) return;
    setBaseCurrency(nextBase);
    setEnabledCurrencies((prev) => prev.filter((c) => c !== nextBase));
    // Prellenar valores naturales amigables al cambiar moneda principal
    setRateInputs((prev) => ({
      USD: prev.USD && Number(prev.USD) > 1 ? prev.USD : nextBase === 'COP' ? '4200' : '52',
      VES: prev.VES && Number(prev.VES) > 0 ? prev.VES : nextBase === 'COP' ? '80' : '52',
      COP: prev.COP && Number(prev.COP) > 0 ? prev.COP : nextBase === 'VES' ? '80' : '4200',
    }));
  };

  const toggleSecondaryCurrency = (code: CurrencyCode) => {
    if (code === baseCurrency) return;
    setEnabledCurrencies((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');

    const computedRates: Record<string, number> = { [baseCurrency]: 1 };
    for (const code of ALL_CURRENCY_CODES) {
      if (code === baseCurrency) continue;
      const stored = displayInputToStoredRate(baseCurrency, code, rateInputs[code]);
      if (enabledCurrencies.includes(code) && (!stored || stored <= 0)) {
        setErrorMsg(`Ingresa una tasa válida mayor a 0 para ${CURRENCIES[code].name}.`);
        return;
      }
      computedRates[code] = stored > 0 ? stored : code === 'COP' ? 4200 : 36.5;
    }

    setSaving(true);
    try {
      const updated = await api.updateExchangeRate({
        base_currency: baseCurrency,
        enabled_currencies: enabledCurrencies,
        exchange_rates: computedRates,
        current_exchange_rate_bs: computedRates.VES || 36.5,
        bs_rate_mode: bsRateMode,
        currency_symbol: CURRENCIES[baseCurrency].symbol,
        tax_rate: parseFloat(taxRate) || 0,
        enable_taxes: enableTaxes,
        auto_sync_pos: autoSync,
        cash_advance_enabled: caEnabled,
        cash_advance_allow_usd: caAllowUsd,
        cash_advance_commission_type: caCommissionType,
        cash_advance_commission_value: Math.max(0, parseFloat(caCommissionValue) || 0),
        cash_advance_require_supervisor: caRequireSupervisor,
      });
      setSettings(updated);
      syncCurrencyStateFromSettings(updated);
      setSuccessMsg('Ajustes guardados y enviados a tus cajas.');
      setTimeout(() => setSuccessMsg(''), 3500);
    } catch (err: any) {
      setErrorMsg(err?.message || 'No se pudieron guardar los cambios.');
    } finally {
      setSaving(false);
    }
  };

  if (!settings && !errorMsg) {
    return <div className="text-center py-12 text-xs text-slate-400">Cargando ajustes...</div>;
  }

  const secondaryOptions = ALL_CURRENCY_CODES.filter((c) => c !== baseCurrency);

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h2 className="text-lg sm:text-xl font-bold text-slate-100 tracking-tight">Monedas e Impuestos</h2>
        <p className="text-xs text-slate-400 mt-0.5">
          Elige tu moneda principal y las tasas de las otras monedas que recibes.
        </p>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs">
          {errorMsg}
        </div>
      )}

      {successMsg && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-medium flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      <form onSubmit={handleSaveSettings} className="space-y-5">
        {/* 1. Base Currency */}
        <div className="bg-slate-900 border border-slate-800/80 rounded-2xl p-5 space-y-3.5">
          <div className="flex items-center gap-2">
            <DollarSign className="w-4 h-4 text-[#FF7315]" />
            <h3 className="text-sm font-semibold text-slate-100">Moneda principal</h3>
          </div>
          <p className="text-xs text-slate-400">
            Todos los precios de tus productos se manejan en esta moneda.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            {ALL_CURRENCY_CODES.map((code) => {
              const meta = CURRENCIES[code];
              const active = baseCurrency === code;
              return (
                <button
                  key={code}
                  type="button"
                  onClick={() => handleSelectBaseCurrency(code)}
                  className={`p-3.5 rounded-xl border text-left transition-all ${
                    active
                      ? 'bg-[#FF7315]/15 border-[#FF7315] text-slate-100'
                      : 'bg-slate-950 border-slate-800 text-slate-400 hover:border-slate-700'
                  }`}
                >
                  <div className="text-sm font-bold">{meta.name}</div>
                  <div className="text-xs font-mono text-slate-400 mt-0.5">{meta.symbol} ({meta.code})</div>
                </button>
              );
            })}
          </div>
        </div>

        {/* 2. Secondary Currencies & Rates */}
        <div className="bg-slate-900 border border-slate-800/80 rounded-2xl p-5 space-y-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">Otras monedas que recibes</h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Activa las monedas adicionales para mostrar precios y cobrar en caja.
            </p>
          </div>

          <div className="space-y-3">
            {secondaryOptions.map((code) => {
              const meta = CURRENCIES[code];
              const isEnabled = enabledCurrencies.includes(code);
              const label = getNaturalInputLabel(baseCurrency, code);
              const unit = getNaturalInputUnit(baseCurrency, code);

              return (
                <div
                  key={code}
                  className={`p-4 rounded-xl border transition-colors ${
                    isEnabled ? 'bg-slate-950 border-slate-700' : 'bg-slate-950/50 border-slate-800/70'
                  }`}
                >
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <div className="text-xs sm:text-sm font-semibold text-slate-100">
                        {meta.name} ({meta.short})
                      </div>
                      <div className="text-[11px] text-slate-500">
                        {isEnabled ? 'Activa en precios, catálogo y cajas' : 'Desactivada'}
                      </div>
                    </div>

                    <button
                      type="button"
                      role="switch"
                      aria-checked={isEnabled}
                      onClick={() => toggleSecondaryCurrency(code)}
                      className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors shrink-0 ${
                        isEnabled ? 'bg-[#FF7315]' : 'bg-slate-700'
                      }`}
                    >
                      <span
                        className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
                          isEnabled ? 'translate-x-6' : 'translate-x-1'
                        }`}
                      />
                    </button>
                  </div>

                  {isEnabled && (
                    <div className="mt-3 pt-3 border-t border-slate-800 space-y-3">
                      {((baseCurrency === 'USD' && code === 'VES') || (baseCurrency === 'VES' && code === 'USD')) && (
                        <div className="space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-xs text-slate-400 font-medium">Origen de la tasa</span>
                            <div className="inline-flex items-center bg-slate-900 border border-slate-800 rounded-lg p-0.5 text-[11px]">
                              {(
                                [
                                  { id: 'MANUAL', label: 'Manual' },
                                  { id: 'BCV_USD', label: 'BCV Dólar' },
                                  { id: 'BCV_EUR', label: 'BCV Euro' },
                                ] as Array<{ id: BsRateMode; label: string }>
                              ).map((opt) => (
                                <button
                                  key={opt.id}
                                  type="button"
                                  onClick={() => handleSelectBsRateMode(opt.id, code)}
                                  className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
                                    bsRateMode === opt.id
                                      ? 'bg-[#FF7315] text-white'
                                      : 'text-slate-400 hover:text-slate-200'
                                  }`}
                                >
                                  {opt.label}
                                </button>
                              ))}
                            </div>
                          </div>

                          {bsRateMode !== 'MANUAL' && (
                            <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-[#FF7315]/10 border border-[#FF7315]/25 text-[11px] text-slate-300">
                              <span>
                                Actualización automática ({bsRateMode === 'BCV_USD' ? 'BCV Dólar' : 'BCV Euro'})
                              </span>
                              {bcvRates ? (
                                <span className="font-mono text-[#FF9248] font-semibold">
                                  {(bsRateMode === 'BCV_USD' ? bcvRates.usd_rate : bcvRates.eur_rate).toLocaleString('es-VE', {
                                    minimumFractionDigits: 4,
                                    maximumFractionDigits: 4,
                                  })}{' '}
                                  Bs{bcvRates.value_date ? ` · ${bcvRates.value_date}` : ''}
                                </span>
                              ) : (
                                <span className="text-slate-400">Esperando tasa BCV</span>
                              )}
                            </div>
                          )}
                        </div>
                      )}

                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
                        <span className="text-xs text-slate-300 font-medium">{label}</span>
                        <div className="relative sm:w-52">
                          <input
                            type="number"
                            step="any"
                            min="0.0001"
                            required
                            disabled={
                              ((baseCurrency === 'USD' && code === 'VES') || (baseCurrency === 'VES' && code === 'USD')) &&
                              bsRateMode !== 'MANUAL'
                            }
                            value={rateInputs[code]}
                            onChange={(e) =>
                              setRateInputs((prev) => ({ ...prev, [code]: e.target.value }))
                            }
                            className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-3 pr-14 py-2 text-sm font-mono font-bold text-slate-100 focus:outline-none focus:border-[#FF7315] disabled:opacity-60 disabled:cursor-not-allowed"
                          />
                          <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs font-semibold text-slate-400">
                            {unit}
                          </span>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* 3. Taxes & Auto-update boxes */}
        <div className="bg-slate-900 border border-slate-800/80 rounded-2xl p-5 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5 flex items-center gap-1.5">
                <Percent className="w-3.5 h-3.5 text-[#FF7315]" />
                <span>IVA (%)</span>
              </label>
              <input
                type="number"
                step="0.1"
                min="0"
                max="100"
                disabled={!enableTaxes}
                value={taxRate}
                onChange={(e) => setTaxRate(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs font-mono font-bold text-slate-100 disabled:opacity-40"
              />
            </div>

            <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-950 border border-slate-800">
              <span className="text-xs font-medium text-slate-200">Cobrar IVA en ventas</span>
              <input
                type="checkbox"
                checked={enableTaxes}
                onChange={(e) => setEnableTaxes(e.target.checked)}
                className="w-4 h-4 accent-[#FF7315] cursor-pointer"
              />
            </div>
          </div>

          <div className="pt-3 border-t border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Monitor className="w-4 h-4 text-emerald-400 shrink-0" />
              <span className="text-xs text-slate-300">Actualizar tasas automáticamente en las cajas</span>
            </div>
            <input
              type="checkbox"
              checked={autoSync}
              onChange={(e) => setAutoSync(e.target.checked)}
              className="w-4 h-4 accent-[#FF7315] cursor-pointer"
            />
          </div>
        </div>

        {/* Avance de Efectivo (Canje de Métodos de Pago) */}
        <div className="rounded-2xl bg-[#121214] border border-white/[0.08] p-5 space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-white">Avance de Efectivo (Canje de Métodos de Pago)</h2>
              <p className="text-[11px] text-slate-400">
                Configura comisiones y control de supervisor para entregar efectivo a cambio de pagos digitales.
              </p>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={caEnabled}
              onClick={() => setCaEnabled((prev) => !prev)}
              className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors shrink-0 ${
                caEnabled ? 'bg-[#FF7315]' : 'bg-slate-700'
              }`}
            >
              <span
                className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
                  caEnabled ? 'translate-x-6' : 'translate-x-1'
                }`}
              />
            </button>
          </div>

          {caEnabled && (
            <div className="space-y-3 pt-2 border-t border-white/[0.06]">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">Tipo de comisión</label>
                  <select
                    value={caCommissionType}
                    onChange={(e) => setCaCommissionType(e.target.value as 'none' | 'percentage' | 'fixed')}
                    className="w-full min-h-[42px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-100"
                  >
                    <option value="none">Sin Comisión (0)</option>
                    <option value="percentage">Porcentaje (%)</option>
                    <option value="fixed">Monto Fijo ($)</option>
                  </select>
                </div>

                {caCommissionType !== 'none' && (
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      {caCommissionType === 'percentage' ? 'Comisión (%)' : 'Comisión Fija ($ USD)'}
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={caCommissionValue}
                      onChange={(e) => setCaCommissionValue(e.target.value)}
                      className="w-full min-h-[42px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-xs font-mono text-white"
                    />
                  </div>
                )}
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-white/[0.06]">
                <div>
                  <div className="text-xs font-semibold text-slate-200">Permitir avance en Dólares ($)</div>
                  <div className="text-[11px] text-slate-500">Bloqueado por defecto (solo Bolívares)</div>
                </div>
                <input
                  type="checkbox"
                  checked={caAllowUsd}
                  onChange={(e) => setCaAllowUsd(e.target.checked)}
                  className="w-4 h-4 accent-[#FF7315] cursor-pointer"
                />
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-white/[0.06]">
                <div>
                  <div className="text-xs font-semibold text-slate-200">Exigir PIN / QR de supervisor</div>
                  <div className="text-[11px] text-slate-500">Solicitar autorización antes de confirmar el canje</div>
                </div>
                <input
                  type="checkbox"
                  checked={caRequireSupervisor}
                  onChange={(e) => setCaRequireSupervisor(e.target.checked)}
                  className="w-4 h-4 accent-[#FF7315] cursor-pointer"
                />
              </div>
            </div>
          )}
        </div>

        <button
          type="submit"
          disabled={saving}
          className="w-full py-3 rounded-xl bg-[#FF7315] hover:bg-[#e5620c] disabled:opacity-50 text-white font-semibold text-xs transition-colors flex items-center justify-center gap-2"
        >
          <Save className="w-4 h-4" />
          <span>{saving ? 'Guardando...' : 'Guardar cambios'}</span>
        </button>
      </form>

      {/* Credencial de Supervisor (Carnet QR / Código 10 caracteres) */}
      <div className="rounded-2xl bg-[#121214] border border-white/[0.08] p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-[#FF7315]/15 text-[#FF7315] flex items-center justify-center shrink-0">
              <KeyRound className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-white">Credencial de Supervisor</h2>
              <p className="text-[11px] text-slate-400">
                Autoriza apertura de caja y operaciones críticas con código o carnet QR en caja y móvil.
              </p>
            </div>
          </div>
          {supStatus?.hasCode && (
            <span className="px-2.5 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-[10px] font-bold shrink-0">
              Activa ({supStatus.prefix}•••••••)
            </span>
          )}
        </div>

        {generatedCred && (
          <div className="rounded-2xl bg-slate-950 border border-[#FF7315]/40 p-4 space-y-3 text-center">
            <div className="text-[11px] font-semibold text-[#FF9248]">
              Guarda este código ahora. Por seguridad solo se muestra una vez.
            </div>
            <div className="flex justify-center">
              <div className="p-3 rounded-2xl bg-white inline-block">
                <QrCodeSvg value={generatedCred.qr_payload} size={160} logoText="T" />
              </div>
            </div>
            <div className="flex items-center justify-center gap-2">
              <span className="text-lg font-black font-mono tracking-widest text-white">
                {generatedCred.formatted_code}
              </span>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard?.writeText(generatedCred.formatted_code);
                  setSuccessMsg('Código copiado al portapapeles.');
                  setTimeout(() => setSuccessMsg(''), 2500);
                }}
                className="p-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white"
              >
                <Copy className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={supBusy}
            onClick={async () => {
              setSupBusy(true);
              setErrorMsg('');
              try {
                const res = await api.generateSupervisorAuthCode();
                setGeneratedCred(res);
                const fresh = await api.getSupervisorAuthStatus();
                setSupStatus(fresh);
                setSuccessMsg('Credencial de supervisor generada y lista para sincronizar.');
                setTimeout(() => setSuccessMsg(''), 3500);
              } catch (err: any) {
                setErrorMsg(err?.message || 'No se pudo generar la credencial.');
              } finally {
                setSupBusy(false);
              }
            }}
            className="min-h-[42px] px-4 rounded-xl bg-[#FF7315] hover:bg-[#e5620c] disabled:opacity-50 text-white text-xs font-bold inline-flex items-center gap-2"
          >
            <KeyRound className="w-3.5 h-3.5" />
            <span>{supStatus?.hasCode ? 'Rotar Código y QR' : 'Generar Código y QR'}</span>
          </button>

          {supStatus?.hasCode && (
            <button
              type="button"
              disabled={supBusy}
              onClick={async () => {
                setSupBusy(true);
                try {
                  await api.revokeSupervisorAuthCode();
                  setGeneratedCred(null);
                  const fresh = await api.getSupervisorAuthStatus();
                  setSupStatus(fresh);
                  setSuccessMsg('Credencial revocada inmediatamente.');
                  setTimeout(() => setSuccessMsg(''), 3000);
                } catch (err: any) {
                  setErrorMsg(err?.message || 'No se pudo revocar la credencial.');
                } finally {
                  setSupBusy(false);
                }
              }}
              className="min-h-[42px] px-4 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/30 text-rose-400 text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <ShieldAlert className="w-3.5 h-3.5" />
              <span>Revocar</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

export default SettingsPage;
