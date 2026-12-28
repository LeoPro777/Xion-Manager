import { useState, useEffect } from 'react';
import { CurrencyCode, SystemSettings } from '../types';
import { api } from '../services/api';

export interface CurrencyMeta {
  code: CurrencyCode;
  name: string;
  short: string;
  symbol: string;
  decimals: number;
}

export const CURRENCIES: Record<CurrencyCode, CurrencyMeta> = {
  USD: { code: 'USD', name: 'Dólares', short: 'USD', symbol: '$', decimals: 2 },
  VES: { code: 'VES', name: 'Bolívares', short: 'Bs', symbol: 'Bs', decimals: 2 },
  COP: { code: 'COP', name: 'Pesos Colombianos', short: 'COP', symbol: 'COP', decimals: 0 },
};

export const ALL_CURRENCY_CODES: CurrencyCode[] = ['USD', 'VES', 'COP'];

export interface CurrencyState {
  baseCurrency: CurrencyCode;
  enabledCurrencies: CurrencyCode[];
  exchangeRates: Record<CurrencyCode, number>;
}

const STORAGE_KEY = 'triak_currency_state';

function loadCachedCurrencyState(): CurrencyState {
  try {
    const raw = typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null;
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && parsed.baseCurrency && parsed.exchangeRates) {
        return parsed;
      }
    }
  } catch {}
  return {
    baseCurrency: 'USD',
    enabledCurrencies: ['VES'],
    exchangeRates: { USD: 1, VES: 36.5, COP: 4200 },
  };
}

let currentState: CurrencyState = loadCachedCurrencyState();
let initialFetchStarted = false;

export function syncCurrencyStateFromSettings(cfg: Partial<SystemSettings> | null | undefined): CurrencyState {
  if (!cfg) return currentState;
  const base: CurrencyCode =
    cfg.base_currency && ALL_CURRENCY_CODES.includes(cfg.base_currency) ? cfg.base_currency : currentState.baseCurrency || 'USD';

  const bsRate = Number(cfg.current_exchange_rate_bs || cfg.exchange_rates?.VES || currentState.exchangeRates.VES || 36.5);
  const rawRates = cfg.exchange_rates || {};

  const rates: Record<CurrencyCode, number> = {
    USD: Number(rawRates.USD) > 0 ? Number(rawRates.USD) : base === 'USD' ? 1 : currentState.exchangeRates.USD || 1,
    VES: Number(rawRates.VES) > 0 ? Number(rawRates.VES) : bsRate > 0 ? bsRate : 36.5,
    COP: Number(rawRates.COP) > 0 ? Number(rawRates.COP) : currentState.exchangeRates.COP || 4200,
  };
  rates[base] = 1;

  const enabled: CurrencyCode[] = Array.isArray(cfg.enabled_currencies)
    ? (cfg.enabled_currencies.filter((c) => ALL_CURRENCY_CODES.includes(c as CurrencyCode) && c !== base) as CurrencyCode[])
    : currentState.enabledCurrencies.filter((c) => c !== base);

  currentState = {
    baseCurrency: base,
    enabledCurrencies: enabled,
    exchangeRates: rates,
  };

  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(currentState));
    }
  } catch {}

  return currentState;
}

export function formatCurrencyValue(amount: number, code: CurrencyCode): string {
  const safe = Number.isFinite(amount) ? amount : 0;
  if (code === 'USD') {
    return `$${safe.toLocaleString('es-VE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }
  if (code === 'COP') {
    return `${Math.round(safe).toLocaleString('es-CO', { maximumFractionDigits: 0 })} COP`;
  }
  return `${safe.toLocaleString('es-VE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} Bs`;
}

export function convertBaseTo(amountInBase: number, target: CurrencyCode, state: CurrencyState = currentState): number {
  const safe = Number.isFinite(amountInBase) ? amountInBase : 0;
  if (target === state.baseCurrency) return safe;
  const rate = Number(state.exchangeRates[target] || 1);
  return safe * rate;
}

export function formatBaseAmount(amountInBase: number, state: CurrencyState = currentState): string {
  return formatCurrencyValue(amountInBase, state.baseCurrency);
}

export function formatSecondaryAmounts(
  amountInBase: number,
  state: CurrencyState = currentState,
  separator = ' · '
): string {
  if (!state.enabledCurrencies || state.enabledCurrencies.length === 0) return '';
  return state.enabledCurrencies
    .filter((c) => c !== state.baseCurrency)
    .map((c) => formatCurrencyValue(convertBaseTo(amountInBase, c, state), c))
    .join(separator);
}

export function formatRateBadgeSummary(state: CurrencyState = currentState): string {
  const active = state.enabledCurrencies.filter((c) => c !== state.baseCurrency);
  if (active.length === 0) {
    return `Moneda: ${CURRENCIES[state.baseCurrency].short}`;
  }
  return active
    .map((c) => {
      const r = Number(state.exchangeRates[c] || 0);
      if (c === 'COP') {
        return `COP ${Math.round(r).toLocaleString('es-CO')}`;
      }
      if (c === 'USD') {
        return r < 0.01 ? `1 $ = ${Math.round(1 / r).toLocaleString('es-CO')} ${CURRENCIES[state.baseCurrency].short}` : `$ ${r.toFixed(2)}`;
      }
      return `Bs ${r.toLocaleString('es-VE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    })
    .join(' · ');
}

export function useCurrency() {
  const [state, setState] = useState<CurrencyState>(() => currentState);

  useEffect(() => {
    if (!initialFetchStarted) {
      initialFetchStarted = true;
      api
        .getExchangeRate()
        .then((cfg) => {
          const next = syncCurrencyStateFromSettings(cfg);
          setState(next);
        })
        .catch(() => {});
    }

    const onSettingsUpdated = (e: Event) => {
      const detail = (e as CustomEvent).detail;
      if (detail) {
        const next = syncCurrencyStateFromSettings(detail);
        setState({ ...next });
      }
    };

    window.addEventListener('xion:settings-updated', onSettingsUpdated);
    return () => window.removeEventListener('xion:settings-updated', onSettingsUpdated);
  }, []);

  return {
    ...state,
    baseMeta: CURRENCIES[state.baseCurrency],
    formatBase: (amount: number) => formatBaseAmount(amount, state),
    formatIn: (amountInBase: number, target: CurrencyCode) =>
      formatCurrencyValue(convertBaseTo(amountInBase, target, state), target),
    formatSecondaries: (amountInBase: number, sep = ' · ') => formatSecondaryAmounts(amountInBase, state, sep),
    convertTo: (amountInBase: number, target: CurrencyCode) => convertBaseTo(amountInBase, target, state),
  };
}
