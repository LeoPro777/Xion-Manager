import { 
  AccountStatus, 
  Branch, 
  CashRegister,
  CashRegisterPairingRequest,
  DashboardMetrics, 
  ProductInventory, 
  User, 
  UserPreference,
  UserSession,
  AuditLogItem, 
  CashSessionSyncItem, 
  NotificationItem, 
  SystemSettings, 
  Role,
  RoleAccess,
  SupplierItem,
  PurchaseRecord,
  InventoryShrinkage,
  StockTransfer,
  PaymentMethod,
  CreatePaymentMethodDTO,
  UpdatePaymentMethodDTO,
  SystemPreferences,
  PaymentReportItem,
  CreatePaymentReportDTO,
  BankItem,
  CompanyDestinationAccount,
  XionPayConfig,
  XionPayPlan,
  XionPaySyncPayload,
  XionPaySyncResponse,
  CategoryItem,
  StockAdjustmentDTO,
  SupplierPayableLedgerItem,
  Client,
  CatalogConfig,
  PublicCatalogResponse,
  ClientReceivableLedgerItem,
  InventoryTransaction
} from '../types';

function authHeaders(extraHeaders: Record<string, string> = {}): Record<string, string> {
  const token = typeof localStorage !== 'undefined' ? localStorage.getItem('xion_access_token') : null;
  return {
    ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
    ...extraHeaders
  };
}

function authFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const token = typeof localStorage !== 'undefined' ? localStorage.getItem('xion_access_token') : null;
  const headers = new Headers(init.headers || {});
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  return fetch(input, { ...init, headers });
}

let mockInventory: ProductInventory[] = [];

let mockSuppliers: SupplierItem[] = [];

let mockPurchases: PurchaseRecord[] = [];

let mockTransfers: StockTransfer[] = [];

let mockShrinkages: InventoryShrinkage[] = [];

let mockCategories: CategoryItem[] = [];

let mockSupplierLedger: Record<string, SupplierPayableLedgerItem[]> = {};

let mockClients: Client[] = [
  {
    id: 'cli-001',
    name: 'Inversiones Los Andes C.A.',
    email: 'contacto@losandes.com',
    phone: '+58 414-1234567',
    address: 'Av. Las Delicias, Maracay',
    identification_type: 'RIF',
    identification_number: 'J-30123456-7',
    credit_limit: 500.0,
    credit_limit_usd: 500.0,
    current_debt: 120.50,
    is_active: true,
    created_at: new Date().toISOString()
  },
  {
    id: 'cli-002',
    name: 'Carlos Mendoza',
    email: 'carlos.m@gmail.com',
    phone: '+58 424-9876543',
    address: 'Calle 4, Casa 12',
    identification_type: 'CI',
    identification_number: '18456789',
    credit_limit: 250.0,
    credit_limit_usd: 250.0,
    current_debt: 0.0,
    is_active: true,
    created_at: new Date().toISOString()
  }
];

let mockClientLedger: Record<string, ClientReceivableLedgerItem[]> = {
  'cli-001': [
    {
      id: 'cxc-881',
      client_id: 'cli-001',
      sale_id: 'sale-5521',
      tx_type: 'CHARGE',
      amount_usd: 120.50,
      exchange_rate: 36.50,
      reference: 'Venta a Crédito Factura #1042',
      created_at: new Date().toISOString()
    }
  ]
};

let mockBranches: Branch[] = [];

let mockCashRegisters: CashRegister[] = [];

let mockPaymentMethods: PaymentMethod[] = [
  {
    id: 1,
    name: 'Pago Móvil',
    code: 'pago_movil',
    currency: 'VES',
    is_digital: true,
    applies_igtf: false,
    requires_reference: true,
    allow_decimals: true,
    is_system: true,
    is_active: true,
    image_url: '65cc43a8116c',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z'
  },
  {
    id: 2,
    name: 'Transferencia',
    code: 'transferencia_nacional',
    currency: 'VES',
    is_digital: true,
    applies_igtf: false,
    requires_reference: true,
    allow_decimals: true,
    is_system: true,
    is_active: true,
    image_url: 'c95398b571ef',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z'
  },
  {
    id: 3,
    name: 'Débito',
    code: 'tarjeta_debito',
    currency: 'VES',
    is_digital: true,
    applies_igtf: false,
    requires_reference: true,
    allow_decimals: true,
    is_system: true,
    is_active: true,
    image_url: '61149c1c2ed4',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z'
  },
  {
    id: 4,
    name: 'Biopago',
    code: 'biopago',
    currency: 'VES',
    is_digital: true,
    applies_igtf: false,
    requires_reference: false,
    allow_decimals: true,
    is_system: true,
    is_active: true,
    image_url: 'd52c08dd0253',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z'
  },
  {
    id: 5,
    name: 'Efectivo BS',
    code: 'efectivo_bs',
    currency: 'VES',
    is_digital: false,
    applies_igtf: false,
    requires_reference: false,
    allow_decimals: false,
    is_system: true,
    is_active: true,
    image_url: '4129e9c224a2',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z'
  },
  {
    id: 6,
    name: 'Efectivo USD',
    code: 'efectivo_usd',
    currency: 'USD',
    is_digital: false,
    applies_igtf: true,
    requires_reference: false,
    allow_decimals: false,
    is_system: true,
    is_active: true,
    image_url: 'd51e15debbbe',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z'
  },
  {
    id: 7,
    name: 'Zelle',
    code: 'zelle',
    currency: 'USD',
    is_digital: true,
    applies_igtf: false,
    requires_reference: true,
    allow_decimals: true,
    is_system: true,
    is_active: true,
    image_url: '3ff1409737f8',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z'
  },
  {
    id: 8,
    name: 'Binance Pay',
    code: 'binance',
    currency: 'USD',
    is_digital: true,
    applies_igtf: false,
    requires_reference: true,
    allow_decimals: true,
    is_system: true,
    is_active: true,
    image_url: '5c4937a497c5',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z'
  }
];

let mockBanks: BankItem[] = [
  { code: '0102', name: 'Banco de Venezuela' },
  { code: '0134', name: 'Banesco Banco Universal' },
  { code: '0105', name: 'Banco Mercantil' },
  { code: '0108', name: 'Banco Provincial (BBVA)' },
  { code: '0114', name: 'Bancaribe' },
  { code: '0172', name: 'Bancamiga' },
  { code: '0116', name: 'Banco Occidental de Descuento (BOD)' },
  { code: '0163', name: 'Banco del Tesoro' },
  { code: '0175', name: 'Banco Bicentenario' },
  { code: '0191', name: 'Banco Nacional de Crédito (BNC)' }
];

let mockDestinationAccounts: CompanyDestinationAccount[] = [
  {
    id: 'dest-01',
    method: 'pago_movil',
    bank_code: '0134',
    bank_name: 'Banesco Banco Universal',
    account_holder: 'Xion Inversiones C.A.',
    tax_id: 'J-50123456-7',
    phone: '04141234567'
  },
  {
    id: 'dest-02',
    method: 'pago_movil',
    bank_code: '0102',
    bank_name: 'Banco de Venezuela',
    account_holder: 'Xion Inversiones C.A.',
    tax_id: 'J-50123456-7',
    phone: '04129876543'
  },
  {
    id: 'dest-03',
    method: 'transferencia_ves',
    bank_code: '0134',
    bank_name: 'Banesco Banco Universal',
    account_holder: 'Xion Inversiones C.A.',
    account_number: '01340001234567890123',
    tax_id: 'J-50123456-7'
  },
  {
    id: 'dest-04',
    method: 'zelle',
    account_holder: 'Xion Technologies LLC',
    email: 'pagos@xiontechnologies.com'
  },
  {
    id: 'dest-05',
    method: 'binance_pay',
    account_holder: 'XionPay_Official',
    email: 'binance@xion.io'
  }
];

let mockXionPayConfig: XionPayConfig = {
  official_exchange_rate: 37.50,
  currency: 'USD',
  base_currency: 'VES',
  api_status: 'ONLINE',
  last_synced_at: new Date().toISOString(),
  notes: 'Tasa oficial provista por Xion-Pay para la liquidación de planes de suscripción y renovaciones.'
};

let mockXionPayPlans: XionPayPlan[] = [
  {
    id: 'plan-trial',
    code: 'TRIAL',
    name: 'Plan Gratuito (Prueba 30 Días)',
    description: 'Acceso total sin costo durante 30 días para evaluar la plataforma multi-sucursal y sincronización POS',
    max_branches: 2,
    max_cash_registers: 3,
    price_monthly: 0.00,
    price_semiannual: 0.00,
    price_annual: 0.00,
    is_active: true
  },
  {
    id: 'plan-basic',
    code: 'BASIC',
    name: 'Plan Básico (Xion-Pay)',
    description: 'Ideal para pequeños comercios y negocios iniciales',
    max_branches: 1,
    max_cash_registers: 1,
    price_monthly: 29.00,
    price_semiannual: 156.60,
    price_annual: 278.40,
    is_active: true
  },
  {
    id: 'plan-pro',
    code: 'PRO',
    name: 'Plan Profesional (Xion-Pay)',
    description: 'Negocios consolidados con control multisucursal y cajas simultáneas',
    max_branches: 3,
    max_cash_registers: 5,
    price_monthly: 49.00,
    price_semiannual: 264.60,
    price_annual: 470.40,
    is_active: true
  },
  {
    id: 'plan-enterprise',
    code: 'ENTERPRISE',
    name: 'Plan Corporativo (Xion-Pay)',
    description: 'Capacidad enterprise para franquicias y grandes cadenas de retail',
    max_branches: 10,
    max_cash_registers: 20,
    price_monthly: 99.00,
    price_semiannual: 534.60,
    price_annual: 950.40,
    is_active: true
  }
];

let mockPaymentReports: PaymentReportItem[] = [];

export const api = {

  // Exchange Rate & System Settings
  async getExchangeRate(): Promise<SystemSettings> {
    const res = await authFetch('/api/v1/settings/exchange-rate', {
      headers: authHeaders()
    });
    if (!res.ok) {
      const cached = typeof window !== 'undefined' ? localStorage.getItem('xion_cached_settings') : null;
      if (cached) {
        try { return JSON.parse(cached); } catch { /* ignore */ }
      }
      throw new Error(`No se pudo cargar la tasa cambiaria (${res.status})`);
    }
    const data = await res.json();
    const parsed: SystemSettings = {
      id: data.id,
      business_id: data.business_id,
      base_currency: data.base_currency || 'USD',
      enabled_currencies: Array.isArray(data.enabled_currencies) ? data.enabled_currencies : ['VES'],
      exchange_rates: data.exchange_rates || { USD: 1, VES: Number(data.current_exchange_rate_bs || 36.5), COP: 4200 },
      current_exchange_rate_bs: Number(data.current_exchange_rate_bs),
      bs_rate_mode: data.bs_rate_mode || 'MANUAL',
      tax_rate: Number(data.tax_rate ?? 16.0),
      enable_taxes: Boolean(data.enable_taxes),
      auto_sync_pos: Boolean(data.auto_sync_pos),
      enable_pos_module: Boolean(data.enable_pos_module),
      currency_symbol: data.currency_symbol || '$',
      cash_denominations: data.cash_denominations,
      updated_at: data.updated_at || new Date().toISOString()
    };
    if (typeof window !== 'undefined') {
      localStorage.setItem('xion_cached_settings', JSON.stringify(parsed));
    }
    return parsed;
  },

  async updateExchangeRate(rateData: Partial<SystemSettings>): Promise<SystemSettings> {
    const baseCurr = rateData.base_currency || 'USD';
    const ratesMap = rateData.exchange_rates || {};
    const bsRateCandidate = Number(ratesMap.VES ?? rateData.current_exchange_rate_bs ?? 36.5);
    const rateVal = Number.isFinite(bsRateCandidate) && bsRateCandidate > 0 ? bsRateCandidate : 1;

    const payload: Record<string, any> = {
      base_currency: baseCurr,
      enabled_currencies: rateData.enabled_currencies,
      exchange_rates: rateData.exchange_rates,
      current_exchange_rate_bs: rateVal,
      ...(rateData.bs_rate_mode ? { bs_rate_mode: rateData.bs_rate_mode } : {}),
      tax_rate: Number(rateData.tax_rate ?? 16.0),
      enable_taxes: rateData.enable_taxes ?? true,
      auto_sync_pos: rateData.auto_sync_pos ?? true,
      ...(typeof rateData.enable_pos_module === 'boolean' ? { enable_pos_module: rateData.enable_pos_module } : {}),
      ...(rateData.currency_symbol ? { currency_symbol: rateData.currency_symbol } : {}),
    };

    const res = await authFetch('/api/v1/settings/exchange-rate', {
      method: 'PUT',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err?.detail || `No se pudieron guardar las monedas (${res.status})`);
    }

    const data = await res.json();
    const updated: SystemSettings = {
      id: data.id,
      business_id: data.business_id,
      base_currency: data.base_currency || baseCurr,
      enabled_currencies: Array.isArray(data.enabled_currencies) ? data.enabled_currencies : (rateData.enabled_currencies || ['VES']),
      exchange_rates: data.exchange_rates || rateData.exchange_rates || { USD: 1, VES: Number(data.current_exchange_rate_bs), COP: 4200 },
      current_exchange_rate_bs: Number(data.current_exchange_rate_bs),
      bs_rate_mode: data.bs_rate_mode || rateData.bs_rate_mode || 'MANUAL',
      tax_rate: Number(data.tax_rate ?? payload.tax_rate),
      enable_taxes: Boolean(data.enable_taxes),
      auto_sync_pos: Boolean(data.auto_sync_pos),
      enable_pos_module: Boolean(data.enable_pos_module),
      currency_symbol: data.currency_symbol || '$',
      cash_denominations: data.cash_denominations,
      updated_at: data.updated_at || new Date().toISOString()
    };
    if (typeof window !== 'undefined') {
      localStorage.setItem('xion_cached_settings', JSON.stringify(updated));
      window.dispatchEvent(new CustomEvent('xion:settings-updated', { detail: updated }));
    }
    return updated;
  },

  async getBcvRates(): Promise<{
    usd_rate: number;
    eur_rate: number;
    value_date?: string | null;
    source: string;
    is_fallback_cache: boolean;
    synced_at: string;
  } | null> {
    try {
      const res = await fetch('/api/v1/rates/bcv');
      if (!res.ok) return null;
      const data = await res.json();
      return {
        usd_rate: Number(data.usd_rate),
        eur_rate: Number(data.eur_rate),
        value_date: data.value_date || null,
        source: data.source || 'BCV_SCRAPING',
        is_fallback_cache: Boolean(data.is_fallback_cache),
        synced_at: data.synced_at || new Date().toISOString(),
      };
    } catch {
      return null;
    }
  },

  async getCashDenominations(): Promise<{ USD: number[]; VES: number[]; COP: number[] }> {
    const defaults = {
      USD: [1, 2, 5, 10, 20, 50, 100],
      VES: [5, 10, 20, 50, 100, 200, 500],
      COP: [2000, 5000, 10000, 20000, 50000, 100000]
    };
    try {
      const res = await authFetch('/api/v1/settings/cash-denominations', {
        headers: authHeaders()
      });
      if (res.ok) {
        const data = await res.json();
        const denoms = data.cash_denominations || data;
        if (Array.isArray(denoms?.USD) && Array.isArray(denoms?.VES)) {
          return {
            USD: denoms.USD,
            VES: denoms.VES,
            COP: Array.isArray(denoms?.COP) && denoms.COP.length > 0 ? denoms.COP : defaults.COP
          };
        }
      }
    } catch {
      // fallback
    }
    return defaults;
  },

  async updateCashDenominations(denoms: { USD: number[]; VES: number[]; COP?: number[] }): Promise<{ USD: number[]; VES: number[]; COP: number[] }> {
    const res = await authFetch('/api/v1/settings/cash-denominations', {
      method: 'PUT',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(denoms)
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err?.detail || `Error al guardar billetes (${res.status})`);
    }
    const data = await res.json();
    const defaultCop = [2000, 5000, 10000, 20000, 50000, 100000];
    return {
      USD: data.USD || data.cash_denominations?.USD || denoms.USD,
      VES: data.VES || data.cash_denominations?.VES || denoms.VES,
      COP: data.COP || data.cash_denominations?.COP || denoms.COP || defaultCop
    };
  },

  // Auth & Session
  async loginWithGoogle(idToken: string): Promise<User> {
    try {
      const res = await authFetch('/api/v1/auth/google', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id_token: idToken })
      });
      if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(errorData.detail || 'Error al autenticar con Google OAuth');
      }
      const data = await res.json();
      if (data.access_token) {
        localStorage.setItem('xion_access_token', data.access_token);
        localStorage.setItem('xion_user', JSON.stringify(data.user));
      }
      if (data.preferences) {
        localStorage.setItem('xion_user_preferences', JSON.stringify(data.preferences));
      }
      return data.user as User;
    } catch (err: any) {
      console.error('Google OAuth API error:', err);
      throw err;
    }
  },

  async loginWithCredentials(email: string, password: string): Promise<User> {
    try {
      const res = await authFetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password })
      });
      if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(errorData.detail || 'Credenciales de acceso inválidas');
      }
      const data = await res.json();
      if (data.access_token) {
        localStorage.setItem('xion_access_token', data.access_token);
        localStorage.setItem('xion_user', JSON.stringify(data.user));
      }
      if (data.preferences) {
        localStorage.setItem('xion_user_preferences', JSON.stringify(data.preferences));
      }
      return data.user as User;
    } catch (err: any) {
      console.error('Credentials login error:', err);
      throw err;
    }
  },

  async registerUser(data: { full_name: string; email: string; password: string; phone?: string }): Promise<User> {
    try {
      const res = await authFetch('/api/v1/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      });
      if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(errorData.detail || 'Error al registrar usuario');
      }
      const responseData = await res.json();
      if (responseData.access_token) {
        localStorage.setItem('xion_access_token', responseData.access_token);
        localStorage.setItem('xion_user', JSON.stringify(responseData.user));
      }
      if (responseData.preferences) {
        localStorage.setItem('xion_user_preferences', JSON.stringify(responseData.preferences));
      }
      return responseData.user as User;
    } catch (err: any) {
      console.error('Registration API error:', err);
      throw err;
    }
  },

  async completeOnboarding(payload: any): Promise<any> {
    const res = await authFetch('/api/v1/onboarding/complete', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    });
    if (!res.ok) {
      const errorData = await res.json().catch(() => ({}));
      throw new Error(errorData.detail || `Error al registrar el usuario en la base de datos (${res.status}).`);
    }
    const data = await res.json();
    const persistedUserId = data?.user?.id;
    if (!data?.access_token || !persistedUserId || String(persistedUserId).startsWith('tmp-') || !data?.user?.business_id) {
      throw new Error('El servidor no confirmó el registro del usuario en la base de datos. Intenta de nuevo.');
    }
    return data;
  },

  async loginBypass(role: Role = 'OWNER'): Promise<User> {
    try {
      const res = await authFetch('/api/v1/auth/login-bypass', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role })
      });
      if (res.ok) {
        const data = await res.json();
        if (data.access_token) {
          localStorage.setItem('xion_access_token', data.access_token);
          localStorage.setItem('xion_user', JSON.stringify(data));
        }
        if (data.preferences) {
          localStorage.setItem('xion_user_preferences', JSON.stringify(data.preferences));
        }
      }
    } catch (e) {
      // Fallback silently if offline dev
    }

    const roleLabels: Record<Role, string> = {
      OWNER: 'Propietario / Dueño',
      ADMIN: 'Administrador',
      BRANCH_MANAGER: 'Gerente de Sucursal',
      SUPERVISOR: 'Supervisor / Almacén',
      AUDITOR: 'Auditor Fiscal',
      CASHIER: 'Cajero POS'
    };
    return {
      id: `usr-${role.toLowerCase()}-01`,
      business_id: 'biz-101',
      branch_id: role === 'BRANCH_MANAGER' || role === 'CASHIER' ? 'branch-2' : undefined,
      branch_name: role === 'BRANCH_MANAGER' || role === 'CASHIER' ? 'Sucursal Norte - CC Lago Mall' : 'Sede Corporativa',
      email: `${role.toLowerCase()}@xion.com`,
      full_name: roleLabels[role] || 'Usuario Xion',
      phone: '+58 414-9988776',
      role,
      approval_status: 'APPROVED',
      is_active: true,
      created_at: '2026-01-10T08:00:00Z'
    };
  },

  // Perfil, Preferencias del Usuario y Gestión de Sesiones JWT
  async getUserProfile(): Promise<{ user: User; preferences: UserPreference; session?: UserSession; access?: RoleAccess }> {
    const token = localStorage.getItem('xion_access_token');
    const res = await authFetch('/api/v1/users/me', {
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {})
      }
    });
    if (!res.ok) {
      const err: any = new Error('Error al obtener perfil y preferencias');
      err.status = res.status;
      throw err;
    }
    return await res.json();
  },

  async getCurrentUser(): Promise<User | null> {
    try {
      const data = await this.getUserProfile();
      return data?.user || null;
    } catch {
      return null;
    }
  },

  isTokenExpired(token?: string | null): boolean {
    if (!token) return true;
    try {
      const parts = token.split('.');
      if (parts.length !== 3) {
        // Token dev sin estructura JWT estándar
        return false;
      }
      const base64Url = parts[1];
      const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/');
      const jsonPayload = decodeURIComponent(
        atob(base64)
          .split('')
          .map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
          .join('')
      );
      const decoded = JSON.parse(jsonPayload);
      if (decoded.exp) {
        return Date.now() >= decoded.exp * 1000;
      }
      return false;
    } catch {
      return false;
    }
  },

  async getUserPreferences(): Promise<UserPreference> {
    const token = localStorage.getItem('xion_access_token');
    const res = await authFetch('/api/v1/users/me/preferences', {
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {})
      }
    });
    if (!res.ok) throw new Error('Error al obtener preferencias');
    const data = await res.json();
    localStorage.setItem('xion_user_preferences', JSON.stringify(data));
    return data;
  },

  async updateUserPreferences(preferences: Partial<UserPreference>): Promise<UserPreference> {
    const token = localStorage.getItem('xion_access_token');
    const res = await authFetch('/api/v1/users/me/preferences', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {})
      },
      body: JSON.stringify(preferences)
    });
    if (!res.ok) throw new Error('Error al actualizar preferencias');
    const data = await res.json();
    localStorage.setItem('xion_user_preferences', JSON.stringify(data));
    return data;
  },

  async getUserSessions(): Promise<UserSession[]> {
    const token = localStorage.getItem('xion_access_token');
    const res = await authFetch('/api/v1/auth/sessions', {
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {})
      }
    });
    if (!res.ok) throw new Error('Error al obtener sesiones');
    return await res.json();
  },

  async revokeSession(sessionId: string): Promise<void> {
    const token = localStorage.getItem('xion_access_token');
    const res = await authFetch(`/api/v1/auth/sessions/${sessionId}`, {
      method: 'DELETE',
      headers: {
        ...(token ? { 'Authorization': `Bearer ${token}` } : {})
      }
    });
    if (!res.ok) throw new Error('Error al revocar sesión');
  },

  async logout(): Promise<void> {
    const token = localStorage.getItem('xion_access_token');
    try {
      if (token) {
        await authFetch('/api/v1/auth/logout', {
          method: 'POST',
          headers: { 'Authorization': `Bearer ${token}` }
        });
      }
    } catch (_) {}
    localStorage.removeItem('xion_access_token');
    localStorage.removeItem('xion_user');
    localStorage.removeItem('xion_user_preferences');
    localStorage.removeItem('xion_cached_settings');
    localStorage.removeItem('triak_currency_state');
    mockInventory = [];
    mockSuppliers = [];
    mockPurchases = [];
    mockTransfers = [];
    mockShrinkages = [];
    mockCategories = [];
    mockSupplierLedger = {};
    mockClients = [];
    mockClientLedger = {};
  },

  // 1. Dashboard
  async getDashboardMetrics(branchId?: string, days: number = 7): Promise<DashboardMetrics> {
    try {
      const params = new URLSearchParams();
      if (branchId && branchId !== 'all') params.append('branch_id', branchId);
      if (days) params.append('days', String(days));
      const qs = params.toString();
      const url = qs ? `/api/v1/dashboard/metrics?${qs}` : '/api/v1/dashboard/metrics';
      const res = await authFetch(url, {
        headers: authHeaders()
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return {
      total_sales: 0,
      total_sales_bs: 0,
      gross_income: 0,
      gross_income_bs: 0,
      month_transaction_count: 0,
      avg_margin: 0,
      transaction_count: 0,
      avg_ticket_usd: 0,
      sales_change_pct: 0,
      transactions_change_pct: 0,
      branch_performance: [],
      sales_trend: []
    };
  },

  // 2. Branches & Cash Registers
  async getBranches(): Promise<Branch[]> {
    try {
      const res = await authFetch('/api/v1/branches', {
        headers: authHeaders()
      });
      if (res.ok) {
        const data = await res.json();
        mockBranches = data;
        return data;
      }
    } catch {
      // offline fallback
    }
    return [...mockBranches];
  },

  async createBranch(branchData: Partial<Branch>): Promise<Branch> {
    try {
      const res = await authFetch('/api/v1/branches', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(branchData)
      });
      if (res.ok) {
        const newBranch = await res.json();
        mockBranches = [...mockBranches, newBranch];
        return newBranch;
      }
    } catch {
      // offline fallback
    }
    const newBranch: Branch = {
      id: `branch-${Date.now()}`,
      business_id: 'biz-101',
      name: branchData.name || 'Nueva Sucursal',
      address: branchData.address || 'Dirección Comercial',
      latitude: branchData.latitude || 10.6417,
      longitude: branchData.longitude || -71.6125,
      phone: branchData.phone || '+58 414-0000000',
      manager_user_id: branchData.manager_user_id || 'usr-m1',
      manager_name: branchData.manager_name || 'Gerente General',
      active_cash_registers_count: 0,
      is_active: branchData.is_active ?? true,
      created_at: new Date().toISOString()
    };
    mockBranches = [...mockBranches, newBranch];
    return newBranch;
  },

  async updateBranch(id: string, branchData: Partial<Branch>): Promise<Branch> {
    try {
      const res = await authFetch(`/api/v1/branches/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(branchData)
      });
      if (res.ok) {
        const updated = await res.json();
        mockBranches = mockBranches.map(b => b.id === id ? { ...b, ...updated } : b);
        return updated;
      }
    } catch {
      // offline fallback
    }
    mockBranches = mockBranches.map(b => b.id === id ? { ...b, ...branchData } : b);
    return mockBranches.find(b => b.id === id) || (mockBranches[0] as Branch);
  },

  async deleteBranch(id: string): Promise<void> {
    try {
      await authFetch(`/api/v1/branches/${id}`, { method: 'DELETE' });
    } catch {
      // offline fallback
    }
    mockBranches = mockBranches.filter(b => b.id !== id);
    mockCashRegisters = mockCashRegisters.filter(r => r.branch_id !== id);
  },

  async getCashRegisters(branchId?: string): Promise<CashRegister[]> {
    try {
      const url = branchId && branchId !== 'all' ? `/api/v1/cash-registers?branch_id=${branchId}` : '/api/v1/cash-registers';
      const res = await authFetch(url, {
        headers: authHeaders()
      });
      if (res.ok) {
        const data = await res.json();
        mockCashRegisters = data;
        return data;
      }
    } catch {
      // offline fallback
    }
    if (branchId && branchId !== 'all') {
      return mockCashRegisters.filter(r => r.branch_id === branchId);
    }
    return [...mockCashRegisters];
  },

  async createCashRegister(registerData: Partial<CashRegister>): Promise<CashRegister> {
    try {
      const res = await authFetch('/api/v1/cash-registers', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(registerData)
      });
      if (res.ok) {
        const created = await res.json();
        mockCashRegisters = [...mockCashRegisters, created];
        return created;
      }
    } catch {
      // offline fallback
    }
    const branch = mockBranches.find(b => b.id === registerData.branch_id);
    const newRegister: CashRegister = {
      id: `reg-${Date.now()}`,
      branch_id: registerData.branch_id || 'branch-1',
      branch_name: branch?.name || 'Sucursal Principal',
      name: registerData.name || 'Nueva Caja Registradora',
      hardware_uuid: registerData.hardware_uuid || `HW-POS-${Date.now().toString().slice(-4)}`,
      status: 'CLOSED',
      is_active: true,
      current_operator: undefined,
      today_sales_total: 0.0,
      allowed_user_ids: registerData.allowed_user_ids || ['usr-admin-01', 'usr-cashier-01'],
      payment_methods: registerData.payment_methods || ['CASH_USD', 'CASH_BS', 'PAGO_MOVIL', 'DEBIT_CARD'],
      latitude: registerData.latitude ?? branch?.latitude ?? 10.6417,
      longitude: registerData.longitude ?? branch?.longitude ?? -71.6125,
      location_name: registerData.location_name || '',
      created_at: new Date().toISOString()
    };
    mockCashRegisters = [...mockCashRegisters, newRegister];
    return newRegister;
  },

  async updateCashRegister(id: string, registerData: Partial<CashRegister>): Promise<CashRegister> {
    try {
      const res = await authFetch(`/api/v1/cash-registers/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(registerData)
      });
      if (res.ok) {
        const updated = await res.json();
        mockCashRegisters = mockCashRegisters.map(r => r.id === id ? { ...r, ...updated } : r);
        return updated;
      }
    } catch {
      // offline fallback
    }
    mockCashRegisters = mockCashRegisters.map(r => {
      if (r.id === id) {
        const branch = mockBranches.find(b => b.id === (registerData.branch_id || r.branch_id));
        return {
          ...r,
          ...registerData,
          branch_name: branch ? branch.name : r.branch_name
        };
      }
      return r;
    });
    return mockCashRegisters.find(r => r.id === id) || (mockCashRegisters[0] as CashRegister);
  },

  async deleteCashRegister(id: string): Promise<void> {
    try {
      await authFetch(`/api/v1/cash-registers/${id}`, { method: 'DELETE' });
    } catch {
      // offline fallback
    }
    mockCashRegisters = mockCashRegisters.filter(r => r.id !== id);
  },

  async toggleCashRegisterStatus(id: string, operatorName: string = 'Operador POS'): Promise<CashRegister> {
    try {
      const res = await authFetch(`/api/v1/cash-registers/${id}/toggle-status?operator_name=${encodeURIComponent(operatorName)}`, {
        method: 'POST'
      });
      if (res.ok) {
        const updated = await res.json();
        mockCashRegisters = mockCashRegisters.map(r => r.id === id ? updated : r);
        return updated;
      }
    } catch {
      // offline fallback
    }
    const reg = mockCashRegisters.find(r => r.id === id);
    if (reg) {
      if (reg.status === 'OPEN') {
        reg.status = 'CLOSED';
        reg.current_operator = undefined;
      } else {
        reg.status = 'OPEN';
        reg.current_operator = operatorName;
      }
      return reg;
    }
    return mockCashRegisters[0];
  },

  // ========================================================
  // Flujo de Vinculación de Cajas / Terminales POS (6 Dígitos)
  // ========================================================

  async requestCashRegisterPairing(payload: {
    pairing_code?: string;
    hardware_uuid?: string;
    device_name?: string;
    client_version?: string;
    branch_id?: string;
  }): Promise<{ pairing_code: string; expires_in_seconds: number; qr_payload: string; request?: any }> {
    try {
      const res = await authFetch('/api/v1/cash-registers/request-pairing', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {}

    const code = payload.pairing_code || `${Math.floor(100000 + Math.random() * 900000)}`;
    return {
      pairing_code: code,
      expires_in_seconds: 900,
      qr_payload: `xion://pair-pos?code=${code}`
    };
  },

  async getCashRegisterPairingStatus(pairingCode: string): Promise<{
    status: 'PENDING' | 'APPROVED' | 'EXPIRED' | 'REJECTED';
    pairing_code?: string;
    cash_register_id?: string;
    device_token?: string;
    branch_id?: string;
    branch_name?: string;
    business_id?: string;
    name?: string;
    hardware_uuid?: string;
    message?: string;
  }> {
    const cleanCode = pairingCode.replace(/\D/g, '').trim() || pairingCode.trim();
    try {
      const res = await authFetch(`/api/v1/cash-registers/pairing-status/${cleanCode}`);
      if (res.ok) {
        return await res.json();
      }
    } catch {}

    const cached = localStorage.getItem(`xion_pos_paired_${cleanCode}`);
    if (cached) {
      return JSON.parse(cached);
    }
    return { status: 'PENDING', pairing_code: cleanCode };
  },

  async getPendingCashRegisterRequests(): Promise<CashRegisterPairingRequest[]> {
    try {
      const res = await authFetch('/api/v1/cash-registers/pending-requests', {
        headers: authHeaders()
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {}
    return [];
  },

  async approveCashRegisterRequest(
    pairingCode: string,
    branchId: string,
    name?: string,
    businessId?: string
  ): Promise<{ status: string; message: string; cash_register: CashRegister; device_token_preview?: string }> {
    const cleanCode = pairingCode.replace(/\D/g, '').trim();
    const res = await authFetch('/api/v1/cash-registers/approve-request', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        pairing_code: cleanCode,
        branch_id: branchId,
        name: name?.trim(),
        business_id: businessId
      })
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      const err: any = new Error(errData.detail || 'Error al autorizar la terminal POS');
      err.status = res.status;
      throw err;
    }
    const data = await res.json();
    return data;
  },

  async rejectCashRegisterRequest(pairingCode: string): Promise<{ message: string; status: string }> {
    const cleanCode = pairingCode.replace(/\D/g, '').trim();
    const res = await authFetch('/api/v1/cash-registers/reject-request', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ pairing_code: cleanCode })
    });
    if (res.ok) {
      return await res.json();
    }
    return { message: 'Solicitud descartada', status: 'REJECTED' };
  },

  async revokeCashRegisterDevice(registerId: string): Promise<CashRegister> {
    try {
      const res = await authFetch(`/api/v1/cash-registers/${registerId}/revoke-device`, {
        method: 'POST',
        headers: authHeaders()
      });
      if (res.ok) {
        const data = await res.json();
        return data.cash_register;
      }
    } catch {}

    // Fallback local en memoria
    mockCashRegisters = mockCashRegisters.map(r => {
      if (r.id === registerId) {
        return {
          ...r,
          device_paired: false,
          device_token_preview: undefined,
          paired_at: undefined,
          status: 'CLOSED',
          current_operator: undefined
        };
      }
      return r;
    });
    return mockCashRegisters.find(r => r.id === registerId) || (mockCashRegisters[0] as CashRegister);
  },

  // Flujo Smart TV / 6 Dígitos (Retrocompatibilidad transparente)
  async pairTerminalWithCode(pairingCode: string, branchId: string, name: string): Promise<CashRegister> {
    try {
      const result = await this.approveCashRegisterRequest(pairingCode, branchId, name);
      return result.cash_register;
    } catch {
      // Fallback local si el backend no responde
      const cleanCode = pairingCode.replace(/\D/g, '').trim() || pairingCode.toUpperCase().trim();
      const branch = mockBranches.find(b => b.id === branchId) || mockBranches[0];
      const newRegister: CashRegister = {
        id: `reg-${Date.now()}`,
        branch_id: branch.id,
        branch_name: branch.name,
        name: name.trim() || `Caja ${cleanCode}`,
        hardware_uuid: `HW-POS-${cleanCode}-${Date.now().toString().slice(-4)}`,
        status: 'CLOSED',
        is_active: true,
        today_sales_total: 0.0,
        allowed_user_ids: ['usr-admin-01', 'usr-cashier-01'],
        payment_methods: ['CASH_USD', 'CASH_BS', 'PAGO_MOVIL', 'DEBIT_CARD'],
        latitude: branch.latitude || 10.6417,
        longitude: branch.longitude || -71.6125,
        location_name: `Terminal Autorizada (${cleanCode})`,
        created_at: new Date().toISOString(),
        device_paired: true,
        device_token_preview: `xion_dev_${cleanCode}`,
        paired_at: new Date().toISOString()
      };
      mockCashRegisters = [...mockCashRegisters, newRegister];
      return newRegister;
    }
  },

  // Revocación Remota con 1 Clic (Retrocompatibilidad transparente)
  async revokeTerminalDevice(id: string): Promise<CashRegister> {
    return await this.revokeCashRegisterDevice(id);
  },

  // Flujo de Vinculación de Personal con Código Numérico de 6 Dígitos y QR
  async requestStaffPairing(payload: { user_id?: string; email?: string; full_name?: string; role?: Role; pairing_code?: string }): Promise<{ pairing_code: string; expires_in_seconds: number; qr_payload: string }> {
    try {
      const res = await authFetch('/api/v1/staff/request-pairing', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {}
    
    // Offline / fallback numérico de 6 dígitos
    const code = payload.pairing_code || `${Math.floor(100000 + Math.random() * 900000)}`;
    return {
      pairing_code: code,
      expires_in_seconds: 900,
      qr_payload: `xion://pair-staff?code=${code}`
    };
  },

  async getStaffPairingStatus(pairingCode: string): Promise<{ status: 'PENDING' | 'APPROVED' | 'EXPIRED' | 'REJECTED'; message?: string; role?: Role; branch_id?: string; branch_name?: string }> {
    const cleanCode = pairingCode.replace(/[^0-9]/g, '').trim() || pairingCode.trim();
    try {
      const res = await authFetch(`/api/v1/staff/pairing-status/${cleanCode}`);
      if (res.ok) {
        return await res.json();
      }
    } catch {}

    const cached = localStorage.getItem(`xion_staff_paired_${cleanCode}`);
    if (cached) {
      return JSON.parse(cached);
    }
    return { status: 'PENDING' };
  },

  async confirmStaffPairing(payload: { pairing_code: string; branch_id?: string; role?: Role; user_id?: string }): Promise<{ status: string; message: string; role?: Role; branch_id?: string; branch_name?: string; onboarding_completed: boolean }> {
    try {
      const res = await authFetch('/api/v1/staff/confirm-pairing', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        const err: any = new Error(errData.detail || 'Error al procesar el código de vinculación');
        err.status = res.status;
        throw err;
      }
      return await res.json();
    } catch (e: any) {
      if (e?.status) {
        throw e;
      }
      // Offline fallback: registrar solicitud en PENDING (requiere aprobación del dueño)
      const branch = mockBranches.find(b => b.id === payload.branch_id) || mockBranches[0];
      return {
        status: 'PENDING',
        message: 'Código recibido. Esperando aprobación y asignación de rol del Dueño desde el panel de Usuarios.',
        role: payload.role || 'CASHIER',
        branch_id: branch?.id || '',
        branch_name: branch?.name || 'Sucursal Asignada',
        onboarding_completed: false
      };
    }
  },

  async getPendingStaffPairingRequests(): Promise<any[]> {
    try {
      const res = await authFetch('/api/v1/staff/pending-requests');
      if (res.ok) {
        return await res.json();
      }
    } catch {}
    return [];
  },

  async approveStaffPairingRequest(pairingCode: string, branchId?: string, role?: Role, businessId?: string): Promise<{ message: string; business_id?: string; request?: any }> {
    try {
      const res = await authFetch('/api/v1/staff/approve-request', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ pairing_code: pairingCode, branch_id: branchId, role, business_id: businessId })
      });
      if (res.ok) {
        return await res.json();
      }
      const errData = await res.json().catch(() => ({}));
      const err: any = new Error(errData.detail || 'Error al autorizar el código de vinculación');
      err.status = res.status;
      throw err;
    } catch (e: any) {
      if (e?.status) throw e;
    }
    return { message: 'Solicitud aprobada y colaborador vinculado' };
  },

  async rejectStaffPairingRequest(pairingCode: string): Promise<{ message: string }> {
    try {
      const res = await authFetch('/api/v1/staff/reject-request', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pairing_code: pairingCode })
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {}
    return { message: 'Solicitud descartada' };
  },

  async selectCollaboratorRole(userId?: string, basicInfo?: { full_name?: string; phone?: string }): Promise<{
    status: string;
    pairing_code: string;
    expires_in_seconds: number;
    qr_payload: string;
    user: User;
  }> {
    try {
      const payload: any = { user_id: userId };
      if (basicInfo?.full_name) payload.full_name = basicInfo.full_name;
      if (basicInfo?.phone) payload.phone = basicInfo.phone;
      const res = await authFetch('/api/v1/staff/select-collaborator-role', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err?.detail || `No se pudo registrar el colaborador en la base de datos (${res.status}).`);
      }
      const data = await res.json();
      if (!data?.user?.id || String(data.user.id).startsWith('tmp-')) {
        throw new Error('El servidor no confirmó el registro del colaborador en la base de datos.');
      }
      localStorage.setItem('xion_user', JSON.stringify(data.user));
      return data;
    } catch (err: any) {
      throw new Error(err?.message || 'Error de conexión al registrar tu cuenta de colaborador.');
    }
  },

  async preloadCoreModules(onProgress?: (percent: number, label: string) => void): Promise<{
    metrics?: DashboardMetrics;
    branches?: Branch[];
    cashRegisters?: CashRegister[];
    exchangeRate?: SystemSettings;
    plans?: XionPayPlan[];
    paymentMethods?: PaymentMethod[];
  }> {
    onProgress?.(15, 'Verificando credenciales y sesión...');
    await new Promise(r => setTimeout(r, 80));

    onProgress?.(35, 'Cargando perfil y roles RBAC...');
    const userPromise = this.getCurrentUser().catch(() => null);

    onProgress?.(60, 'Sincronizando tasa oficial y configuraciones...');
    const ratePromise = this.getExchangeRate().catch(() => null);
    const plansPromise = this.getXionPayPlans().catch(() => []);

    onProgress?.(80, 'Precargando sucursales, cajas y catálogo...');
    const branchesPromise = this.getBranches().catch(() => []);
    const registersPromise = this.getCashRegisters().catch(() => []);
    const metricsPromise = this.getDashboardMetrics().catch(() => null);
    const pmPromise = this.getPaymentMethods().catch(() => []);

    const [user, rate, plans, branches, registers, metrics, paymentMethods] = await Promise.all([
      userPromise,
      ratePromise,
      plansPromise,
      branchesPromise,
      registersPromise,
      metricsPromise,
      pmPromise
    ]);

    onProgress?.(100, '¡Entorno listo! Accediendo a Xion Manager...');
    await new Promise(r => setTimeout(r, 150));

    return {
      metrics: metrics || undefined,
      branches: branches || [],
      cashRegisters: registers || [],
      exchangeRate: rate || undefined,
      plans: plans || [],
      paymentMethods: paymentMethods || []
    };
  },


  // 3. Inventory, Products, Shrinkage & Transfers
  async getCategories(): Promise<CategoryItem[]> {
    try {
      const res = await authFetch('/api/v1/inventory/categories');
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return [...mockCategories];
  },

  async createCategory(catData: Partial<CategoryItem>): Promise<CategoryItem> {
    try {
      const res = await authFetch('/api/v1/inventory/categories', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(catData)
      });
      if (res.ok) {
        const created = await res.json();
        mockCategories = [...mockCategories, created];
        return created;
      }
    } catch {
      // offline fallback
    }
    const parent = catData.parent_id ? mockCategories.find(c => c.id === catData.parent_id) : null;
    const fullPath = parent ? `${parent.full_path || parent.name} > ${catData.name}` : (catData.name || 'Categoría');
    const newCat: CategoryItem = {
      id: `cat-${Date.now()}`,
      name: catData.name || 'Nueva Categoría',
      parent_id: catData.parent_id,
      description: catData.description || '',
      color: catData.color || '#3B82F6',
      icon: catData.icon || 'Folder',
      is_active: true,
      full_path: fullPath
    };
    mockCategories = [...mockCategories, newCat];
    return newCat;
  },

  async getInventory(branchId?: string): Promise<ProductInventory[]> {
    try {
      const url = branchId ? `/api/v1/inventory?branch_id=${branchId}` : '/api/v1/inventory';
      const res = await authFetch(url);
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    if (branchId) {
      return mockInventory.filter(p => !p.branch_id || p.branch_id === branchId);
    }
    return [...mockInventory];
  },

  async createProduct(productData: Partial<ProductInventory>): Promise<ProductInventory> {
    try {
      const res = await authFetch('/api/v1/inventory/products', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(productData)
      });
      if (res.ok) {
        const created = await res.json();
        mockInventory = [created, ...mockInventory];
        return created;
      }
    } catch {
      // offline fallback
    }
    const newProd: ProductInventory = {
      id: `inv-${Date.now()}`,
      product_id: `p-${Date.now()}`,
      barcode: productData.barcode || `759${Math.floor(Math.random() * 1000000000)}`,
      sku: productData.sku || `SKU-${Date.now()}`,
      name: productData.name || 'Nuevo Producto',
      description: productData.description || '',
      category: productData.category || 'General',
      cost_price: Number(productData.cost_price) || 0,
      sale_price: Number(productData.sale_price) || 0,
      wholesale_price: Number(productData.wholesale_price) || 0,
      package_quantity: Number(productData.package_quantity) || 1,
      product_type: productData.product_type || 'physical',
      tax_type: productData.tax_type || 'vat',
      unit_measure: productData.unit_measure || 'UND',
      current_stock: Number(productData.current_stock) || 0,
      min_stock_alert: Number(productData.min_stock_alert) || 5,
      image_url: productData.image_url || '',
      combo_items: productData.combo_items || [],
      branch_id: productData.branch_id || 'branch-1',
      branch_name: productData.branch_id === 'branch-2' ? 'Sucursal Norte - CC Lago Mall' : 'Sucursal Principal - Centro'
    };
    mockInventory = [newProd, ...mockInventory];
    return newProd;
  },

  async bulkImportProducts(
    items: Record<string, any>[],
    branchId?: string
  ): Promise<{ status: string; imported_count: number; kardex_entries_created: number; product_ids: string[] }> {
    const res = await authFetch('/api/v1/inventory/products/bulk-import', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        branch_id: branchId && branchId !== 'all' ? branchId : undefined,
        items
      })
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => null);
      if (errData?.detail && typeof errData.detail === 'object') {
        const errList = Array.isArray(errData.detail.errors) ? errData.detail.errors : [];
        const formatted = errList
          .slice(0, 8)
          .map((e: any) => `Fila ${e.row} [${e.field}]: ${e.message}`)
          .join('\n');
        throw new Error(`${errData.detail.message || 'Errores de validación'}\n${formatted}`);
      }
      throw new Error(errData?.detail || `Error al importar productos (${res.status})`);
    }
    return await res.json();
  },

  async updateProduct(id: string, productData: Partial<ProductInventory>): Promise<ProductInventory> {
    try {
      const res = await authFetch(`/api/v1/inventory/products/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(productData)
      });
      if (res.ok) {
        const updated = await res.json();
        mockInventory = mockInventory.map(p => (p.id === id || p.product_id === id) ? updated : p);
        return updated;
      }
    } catch {
      // offline fallback
    }
    mockInventory = mockInventory.map(p => {
      if (p.id === id || p.product_id === id) {
        return { ...p, ...productData };
      }
      return p;
    });
    const found = mockInventory.find(p => p.id === id || p.product_id === id);
    return found || ({ id, name: productData.name || 'Producto', ...productData } as ProductInventory);
  },

  async deleteProduct(id: string): Promise<void> {
    try {
      await authFetch(`/api/v1/inventory/products/${id}`, { method: 'DELETE' });
    } catch {
      // offline fallback
    }
    mockInventory = mockInventory.filter(p => p.id !== id && p.product_id !== id);
  },

  async adjustStock(dto: StockAdjustmentDTO): Promise<ProductInventory> {
    try {
      const res = await authFetch('/api/v1/inventory/adjust-stock', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(dto)
      });
      if (res.ok) {
        const updated = await res.json();
        mockInventory = mockInventory.map(p => (p.id === dto.product_id || p.product_id === dto.product_id) ? { ...p, current_stock: updated.current_stock } : p);
        return mockInventory.find(p => p.id === dto.product_id || p.product_id === dto.product_id)!;
      }
    } catch {
      // offline fallback
    }
    const prod = mockInventory.find(p => p.id === dto.product_id || p.product_id === dto.product_id);
    if (prod) {
      if (dto.new_stock !== undefined && dto.new_stock !== null) {
        prod.current_stock = Math.max(0, Number(dto.new_stock));
      } else if (dto.quantity_change !== undefined) {
        prod.current_stock = Math.max(0, prod.current_stock + Number(dto.quantity_change));
      }
      return prod;
    }
    return { id: dto.product_id, name: 'Producto', current_stock: dto.new_stock || 0 } as ProductInventory;
  },

  async registerShrinkage(data: Partial<InventoryShrinkage>): Promise<InventoryShrinkage> {
    try {
      const res = await authFetch('/api/v1/inventory/shrinkage', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      });
      if (res.ok) {
        const created = await res.json();
        mockShrinkages = [created, ...mockShrinkages];
        return created;
      }
    } catch {
      // offline fallback
    }
    const prod = mockInventory.find(p => p.id === data.product_id || p.product_id === data.product_id);
    if (prod && data.quantity) {
      prod.current_stock = Math.max(0, prod.current_stock - Number(data.quantity));
    }
    const shrinkage: InventoryShrinkage = {
      id: `shk-${Date.now()}`,
      product_id: data.product_id || '',
      product_name: data.product_name || prod?.name || 'Producto',
      branch_id: data.branch_id || 'branch-1',
      quantity: Number(data.quantity) || 1,
      reason: data.reason || 'Dañado/Vencido',
      justification: data.justification || '',
      date: new Date().toISOString().replace('T', ' ').substring(0, 16)
    };
    mockShrinkages = [shrinkage, ...mockShrinkages];
    return shrinkage;
  },

  async getShrinkage(): Promise<InventoryShrinkage[]> {
    try {
      const res = await authFetch('/api/v1/inventory/shrinkage');
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return [...mockShrinkages];
  },

  async getInventoryTransactions(productId?: string): Promise<InventoryTransaction[]> {
    try {
      const url = productId ? `/api/v1/inventory/transactions?product_id=${productId}` : '/api/v1/inventory/transactions';
      const res = await authFetch(url);
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return [];
  },

  async getTransfers(): Promise<StockTransfer[]> {
    return [...mockTransfers];
  },

  async createTransfer(transferData: Partial<StockTransfer>): Promise<StockTransfer> {
    const prod = mockInventory.find(p => p.id === transferData.product_id || p.product_id === transferData.product_id);
    if (prod && transferData.quantity) {
      prod.current_stock = Math.max(0, prod.current_stock - Number(transferData.quantity));
    }
    const newTr: StockTransfer = {
      id: `tr-${Date.now()}`,
      transfer_code: `TR-${100 + mockTransfers.length + 1}`,
      origin_branch_id: transferData.origin_branch_id || 'branch-1',
      origin_branch_name: transferData.origin_branch_name || 'Sucursal Principal - Centro',
      destination_branch_id: transferData.destination_branch_id || 'branch-2',
      destination_branch_name: transferData.destination_branch_name || 'Sucursal Norte - CC Lago Mall',
      product_id: transferData.product_id || '',
      product_name: transferData.product_name || prod?.name || 'Producto',
      quantity: Number(transferData.quantity) || 1,
      status: 'COMPLETED',
      notes: transferData.notes || 'Traslado entre sedes despachado',
      created_at: new Date().toISOString().replace('T', ' ').substring(0, 16)
    };
    mockTransfers = [newTr, ...mockTransfers];
    return newTr;
  },

  // 4. Purchases & Suppliers
  async getSuppliers(): Promise<SupplierItem[]> {
    try {
      const res = await authFetch('/api/v1/suppliers');
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return [...mockSuppliers];
  },

  async createSupplier(data: Partial<SupplierItem>): Promise<SupplierItem> {
    try {
      const res = await authFetch('/api/v1/suppliers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      });
      if (res.ok) {
        const created = await res.json();
        mockSuppliers = [created, ...mockSuppliers];
        return created;
      }
    } catch {
      // offline fallback
    }
    const newSup: SupplierItem = {
      id: `sup-${Date.now()}`,
      name: data.name || 'Nuevo Proveedor',
      rif: data.rif || 'J-00000000-0',
      email: data.email || '',
      phone: data.phone || '',
      address: data.address || '',
      category: data.category || 'Varios',
      payment_terms_days: Number(data.payment_terms_days) || 15,
      current_balance_usd: 0,
      is_active: data.is_active ?? true,
      created_at: new Date().toISOString().split('T')[0]
    };
    mockSuppliers = [newSup, ...mockSuppliers];
    return newSup;
  },

  async updateSupplier(id: string, data: Partial<SupplierItem>): Promise<SupplierItem> {
    try {
      const res = await authFetch(`/api/v1/suppliers/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      });
      if (res.ok) {
        const updated = await res.json();
        mockSuppliers = mockSuppliers.map(s => s.id === id ? updated : s);
        return updated;
      }
    } catch {
      // offline fallback
    }
    mockSuppliers = mockSuppliers.map(s => s.id === id ? { ...s, ...data } : s);
    return mockSuppliers.find(s => s.id === id) || ({ id, name: data.name || 'Proveedor' } as SupplierItem);
  },

  async deleteSupplier(id: string): Promise<void> {
    try {
      await authFetch(`/api/v1/suppliers/${id}`, { method: 'DELETE' });
    } catch {
      // offline fallback
    }
    mockSuppliers = mockSuppliers.filter(s => s.id !== id);
  },

  async getSupplierLedger(supplierId: string): Promise<SupplierPayableLedgerItem[]> {
    try {
      const res = await authFetch(`/api/v1/suppliers/${supplierId}/ledger`);
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return mockSupplierLedger[supplierId] || [];
  },

  async getPurchases(_supplierId?: string, _branchId?: string): Promise<PurchaseRecord[]> {
    try {
      const params = new URLSearchParams();
      if (_supplierId) params.append('supplier_id', _supplierId);
      if (_branchId) params.append('branch_id', _branchId);
      const res = await authFetch(`/api/v1/purchases?${params.toString()}`, {
        headers: authHeaders()
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    let res = [...mockPurchases];
    if (_supplierId) res = res.filter(p => p.supplier_id === _supplierId);
    if (_branchId) res = res.filter(p => p.branch_id === _branchId);
    return res;
  },

  async getPurchaseDetail(purchaseId: string): Promise<PurchaseRecord | null> {
    try {
      const res = await authFetch(`/api/v1/purchases/${purchaseId}`, {
        headers: authHeaders()
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return mockPurchases.find(p => p.id === purchaseId) || null;
  },

  async createPurchase(purchaseData: Partial<PurchaseRecord>): Promise<PurchaseRecord> {
    const rate = purchaseData.exchange_rate || 37.50;
    const totalUsd = Number(purchaseData.total_amount_usd) || 0;
    const totalBs = Number(purchaseData.total_amount_bs) || (totalUsd * rate);
    const payType = purchaseData.payment_type || 'cash';
    const paidUsd = payType === 'cash' ? totalUsd : (Number(purchaseData.paid_amount_usd) || 0);
    const pendingUsd = Math.max(0, totalUsd - paidUsd);
    const payStatus = pendingUsd <= 0.001 ? 'paid' : (paidUsd > 0 ? 'partial' : 'pending');

    try {
      const res = await authFetch('/api/v1/purchases', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(purchaseData)
      });
      if (res.ok) {
        const data = await res.json();
        const created: PurchaseRecord = data.purchase || data;
        mockPurchases = [created, ...mockPurchases];
        return created;
      }
    } catch {
      // offline fallback
    }

    const newPurchase: PurchaseRecord = {
      id: `pur-${Date.now()}`,
      supplier_id: purchaseData.supplier_id || 'sup-gen',
      supplier_name: purchaseData.supplier_name || 'Proveedor General',
      supplier_rif: purchaseData.supplier_rif || 'J-00000000-0',
      invoice_number: purchaseData.invoice_number || `FAC-${Math.floor(Math.random() * 90000)}`,
      branch_id: purchaseData.branch_id || 'branch-1',
      branch_name: purchaseData.branch_name || 'Sucursal Principal - Centro',
      date: new Date().toISOString().split('T')[0],
      total_amount_usd: totalUsd,
      total_amount_bs: totalBs,
      exchange_rate: rate,
      payment_type: payType,
      payment_status: payStatus,
      paid_amount_usd: paidUsd,
      pending_amount_usd: pendingUsd,
      credit_days: Number(purchaseData.credit_days) || 0,
      notes: purchaseData.notes || '',
      items_count: purchaseData.items?.length || 1,
      items: purchaseData.items || []
    };

    mockPurchases = [newPurchase, ...mockPurchases];

    // Actualizar existencias y costo promedio ponderado
    if (purchaseData.items) {
      for (const item of purchaseData.items) {
        const prod = mockInventory.find(p => p.id === item.product_id || p.product_id === item.product_id);
        if (prod) {
          const oldStock = prod.current_stock;
          const oldCost = prod.cost_price;
          const newQty = item.quantity;
          const newCost = item.cost_usd;
          const totalNewStock = oldStock + newQty;
          if (totalNewStock > 0) {
            prod.cost_price = Number((((oldStock * oldCost) + (newQty * newCost)) / totalNewStock).toFixed(4));
          }
          prod.current_stock = totalNewStock;
        }
      }
    }

    // Actualizar deuda del proveedor si quedó pendiente
    if (purchaseData.supplier_id && pendingUsd > 0) {
      const sup = mockSuppliers.find(s => s.id === purchaseData.supplier_id);
      if (sup) {
        sup.current_balance_usd = Number((sup.current_balance_usd + pendingUsd).toFixed(2));
      }
      if (!mockSupplierLedger[purchaseData.supplier_id]) {
        mockSupplierLedger[purchaseData.supplier_id] = [];
      }
      const newBal = (sup?.current_balance_usd || pendingUsd);
      mockSupplierLedger[purchaseData.supplier_id].unshift({
        id: `led-${Date.now()}`,
        supplier_id: purchaseData.supplier_id,
        purchase_id: newPurchase.id,
        invoice_number: newPurchase.invoice_number,
        tx_type: 'CHARGE',
        movement_type: 'CREDIT_CHARGE',
        amount_usd: pendingUsd,
        exchange_rate: rate,
        balance_after_usd: Number(newBal.toFixed(2)),
        notes: `Factura a crédito (${newPurchase.credit_days || 30} días)`,
        created_at: new Date().toISOString()
      });
    }

    return newPurchase;
  },

  async payPurchaseDebt(purchaseId: string, amount: number): Promise<PurchaseRecord> {
    try {
      const res = await authFetch(`/api/v1/purchases/${purchaseId}/pay`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ amount_usd: amount })
      });
      if (res.ok) {
        const detail = await this.getPurchaseDetail(purchaseId);
        if (detail) {
          mockPurchases = mockPurchases.map(p => p.id === purchaseId ? detail : p);
          return detail;
        }
      }
    } catch {
      // offline fallback
    }

    const purchase = mockPurchases.find(p => p.id === purchaseId);
    if (purchase) {
      purchase.paid_amount_usd = Number((purchase.paid_amount_usd + amount).toFixed(2));
      purchase.pending_amount_usd = Math.max(0, Number((purchase.pending_amount_usd - amount).toFixed(2)));
      purchase.payment_status = purchase.pending_amount_usd <= 0.001 ? 'paid' : 'partial';

      if (purchase.supplier_id) {
        const sup = mockSuppliers.find(s => s.id === purchase.supplier_id);
        if (sup) {
          sup.current_balance_usd = Math.max(0, Number((sup.current_balance_usd - amount).toFixed(2)));
        }
        if (!mockSupplierLedger[purchase.supplier_id]) {
          mockSupplierLedger[purchase.supplier_id] = [];
        }
        const newBal = sup ? sup.current_balance_usd : 0;
        mockSupplierLedger[purchase.supplier_id].unshift({
          id: `led-${Date.now()}`,
          supplier_id: purchase.supplier_id,
          purchase_id: purchase.id,
          invoice_number: purchase.invoice_number,
          tx_type: 'PAYMENT',
          movement_type: 'PAYMENT_ABONO',
          amount_usd: amount,
          exchange_rate: purchase.exchange_rate || 37.50,
          balance_after_usd: Number(newBal.toFixed(2)),
          notes: `Abono registrado a factura ${purchase.invoice_number}`,
          created_at: new Date().toISOString()
        });
      }
      return purchase;
    }
    return { id: purchaseId, total_amount_usd: 0 } as PurchaseRecord;
  },


  // 5. Users & Approvals
  async getUsers(): Promise<User[]> {
    try {
      const res = await authFetch('/api/v1/users', {
        headers: authHeaders()
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return [];
  },

  async updateUserApproval(userId: string, status: 'APPROVED' | 'REJECTED'): Promise<{ message: string; business_id?: string }> {
    try {
      const currentUserStr = localStorage.getItem('xion_user');
      const currentBizId = currentUserStr ? JSON.parse(currentUserStr).business_id : undefined;
      const res = await authFetch('/api/v1/users/approval', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ user_id: userId, status, business_id: currentBizId })
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return {
      message: status === 'APPROVED' 
        ? 'El usuario ha sido aprobado exitosamente.' 
        : 'La solicitud de usuario ha sido rechazada.'
    };
  },

  async updateUser(userId: string, data: Partial<User>): Promise<User> {
    try {
      const currentUserStr = localStorage.getItem('xion_user');
      const currentBizId = currentUserStr ? JSON.parse(currentUserStr).business_id : undefined;
      const payload = { business_id: currentBizId, ...data };
      const res = await authFetch(`/api/v1/users/${userId}`, {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        return await res.json();
      }
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || 'Error al actualizar usuario');
    } catch (err: any) {
      if (err.message && !err.message.includes('Failed to fetch')) {
        throw err;
      }
      // offline fallback
      return {
        id: userId,
        ...data
      } as User;
    }
  },

  async revokeUserAccess(userId: string): Promise<any> {
    const res = await authFetch(`/api/v1/users/${userId}`, {
      method: 'DELETE',
      headers: authHeaders({ 'Content-Type': 'application/json' })
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || 'Error al revocar acceso al usuario');
    }
    return await res.json();
  },

  // 6. Audit & Cash Sessions
  async getAuditLogs(): Promise<AuditLogItem[]> {
    try {
      const res = await authFetch('/api/v1/audit/logs');
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return [];
  },

  async getCashSessions(): Promise<CashSessionSyncItem[]> {
    try {
      const res = await authFetch('/api/v1/audit/cash-sessions');
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return [];
  },

  // 7. Reports
  async getReportData(reportType: string): Promise<any> {
    return {
      title: reportType,
      generated_at: new Date().toISOString(),
      rows_count: 0,
      total_summary: '$0.00'
    };
  },

  // 8. Notifications
  async getNotifications(): Promise<NotificationItem[]> {
    try {
      const res = await authFetch('/api/v1/notifications');
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return [];
  },

  // 9. Billing & Xion-Pay
  async getAccountStatus(): Promise<AccountStatus> {
    try {
      const res = await authFetch('/api/v1/billing/account-status', {
        headers: authHeaders()
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // Offline fallback
    }
    return {
      plan_name: 'Plan Comercio',
      billing_cycle: 'MONTHLY',
      expires_at: '2026-11-17T23:59:59Z',
      days_remaining: 30,
      traffic_light: {
        status: 'ACTIVE',
        color: 'GREEN',
        label: 'Prueba Gratuita (30 días)',
        description: 'Tu suscripción está completamente activa y operando con normalidad.'
      },
      resource_usage: {
        branches: { used: 2, limit: 3, percentage: 66.6 },
        cash_registers: { used: 4, limit: 6, percentage: 66.6 }
      }
    };
  },

  async toggleXionPayStatus(targetStatus?: string): Promise<{ status: string; new_status: string; is_operational: boolean; is_active: boolean; message: string }> {
    const url = targetStatus ? `/api/v1/xion-pay/toggle-status?target_status=${targetStatus}` : '/api/v1/xion-pay/toggle-status';
    const res = await authFetch(url, { method: 'POST' });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Error al cambiar estado en Xion-Pay');
    }
    return await res.json();
  },

  async reportPayment(_formData: FormData): Promise<{ message: string; report_id: string }> {
    return {
      message: 'Tu reporte de pago ha sido recibido con éxito y está en proceso de verificación.',
      report_id: 'rep-' + Math.random().toString(36).substring(2, 9)
    };
  },

  // 10. Payment Methods (Xion-POS Parity Module)
  async getPaymentMethods(activeOnly: boolean = false): Promise<PaymentMethod[]> {
    try {
      const url = activeOnly ? '/api/v1/payment-methods?active=true' : '/api/v1/payment-methods';
      const res = await authFetch(url, { headers: authHeaders() });
      if (res.ok) {
        const data = await res.json();
        const list: PaymentMethod[] = Array.isArray(data) ? data : (Array.isArray(data?.items) ? data.items : []);
        mockPaymentMethods = list;
        return activeOnly ? list.filter((m) => m.is_active) : list;
      }
    } catch {
      // Network error
    }
    return [];
  },

  async createPaymentMethod(data: CreatePaymentMethodDTO): Promise<PaymentMethod> {
    try {
      const res = await authFetch('/api/v1/payment-methods', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      });
      if (res.ok) {
        const created = await res.json();
        mockPaymentMethods.push(created);
        return created;
      }
    } catch {
      // Offline fallback
    }
    const newId = Math.max(...mockPaymentMethods.map(m => m.id), 0) + 1;
    const newMethod: PaymentMethod = {
      ...data,
      id: newId,
      is_system: false,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString()
    };
    mockPaymentMethods.push(newMethod);
    return newMethod;
  },

  async updatePaymentMethod(id: number, data: UpdatePaymentMethodDTO): Promise<PaymentMethod> {
    try {
      const res = await authFetch(`/api/v1/payment-methods/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      });
      if (res.ok) {
        const updated = await res.json();
        mockPaymentMethods = mockPaymentMethods.map(m => m.id === id ? updated : m);
        return updated;
      }
    } catch {
      // Offline fallback
    }
    mockPaymentMethods = mockPaymentMethods.map(m => {
      if (m.id === id) {
        return {
          ...m,
          ...data,
          updated_at: new Date().toISOString()
        };
      }
      return m;
    });
    return mockPaymentMethods.find(m => m.id === id)!;
  },

  async deletePaymentMethod(id: number): Promise<void> {
    try {
      const res = await authFetch(`/api/v1/payment-methods/${id}`, {
        method: 'DELETE'
      });
      if (res.ok) {
        mockPaymentMethods = mockPaymentMethods.filter(m => m.id !== id);
        return;
      }
    } catch {
      // Offline fallback
    }
    mockPaymentMethods = mockPaymentMethods.filter(m => m.id !== id);
  },

  async uploadPaymentMethodImage(file: File, oldImageId?: string | null): Promise<{ image_id: string; image_url?: string }> {
    try {
      const formData = new FormData();
      formData.append('file', file);
      const url = oldImageId 
        ? `/api/v1/payment-methods/image?old_image_id=${encodeURIComponent(oldImageId)}`
        : `/api/v1/payment-methods/image`;
      const res = await authFetch(url, {
        method: 'POST',
        body: formData
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // Offline fallback
    }
    return { image_id: 'custom_' + Math.random().toString(36).substring(2, 9) };
  },

  async uploadProductImage(file: File, oldImageUrl?: string | null): Promise<{ image_url: string; thumb_url?: string }> {
    const formData = new FormData();
    formData.append('file', file);
    const params = oldImageUrl && !oldImageUrl.startsWith('blob:')
      ? `?old_image_url=${encodeURIComponent(oldImageUrl)}`
      : '';
    const url = `/api/v1/inventory/products/image${params}`;
    const res = await authFetch(url, {
      method: 'POST',
      headers: authHeaders(),
      body: formData
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err?.detail || `Error al subir imagen (${res.status})`);
    }
    return await res.json();
  },

  async uploadPaymentReceipt(file: File, oldReceiptUrl?: string | null): Promise<{ receipt_url: string; thumb_url?: string }> {
    try {
      const formData = new FormData();
      formData.append('file', file);
      const url = oldReceiptUrl 
        ? `/api/v1/payment-reports/receipt?old_receipt_url=${encodeURIComponent(oldReceiptUrl)}`
        : `/api/v1/payment-reports/receipt`;
      const res = await authFetch(url, {
        method: 'POST',
        body: formData
      });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // Offline fallback
    }
    return { receipt_url: URL.createObjectURL(file) };
  },

  // 11. System Preferences (Xion-POS Parity)
  async getPreferences(): Promise<SystemPreferences> {
    try {
      const stored = localStorage.getItem('xion_manager_preferences');
      if (stored) {
        const parsed = JSON.parse(stored);
        return { ...DEFAULT_PREFERENCES, ...parsed };
      }
    } catch {
      // Offline fallback
    }
    return DEFAULT_PREFERENCES;
  },

  async updatePreferences(prefs: Partial<SystemPreferences>): Promise<SystemPreferences> {
    const current = await this.getPreferences();
    const updated = { ...current, ...prefs };
    try {
      localStorage.setItem('xion_manager_preferences', JSON.stringify(updated));
    } catch {
      // Storage fallback
    }
    applySystemPreferences(updated);
    return updated;
  },

  // 12. Venezuelan Payment Reports (Independent Module)
  async getPaymentReports(filters?: { status?: string; currency?: string; payment_method?: string; search?: string; subscription_only?: boolean }): Promise<PaymentReportItem[]> {
    try {
      const params = new URLSearchParams();
      if (filters?.status && filters.status !== 'all') params.append('status', filters.status);
      if (filters?.currency && filters.currency !== 'all') params.append('currency', filters.currency);
      if (filters?.payment_method && filters.payment_method !== 'all') params.append('payment_method', filters.payment_method);
      if (filters?.search) params.append('search', filters.search);
      if (filters?.subscription_only) params.append('subscription_only', 'true');

      const qs = params.toString() ? `?${params.toString()}` : '';
      const res = await authFetch(`/api/v1/payment-reports${qs}`);
      if (res.ok) {
        const data = await res.json();
        mockPaymentReports = data;
        return data;
      }
    } catch {
      // Offline fallback
    }

    let results = [...mockPaymentReports];
    if (filters?.status && filters.status !== 'all') {
      results = results.filter(r => r.status.toLowerCase() === filters.status!.toLowerCase());
    }
    if (filters?.currency && filters.currency !== 'all') {
      results = results.filter(r => r.currency.toUpperCase() === filters.currency!.toUpperCase());
    }
    if (filters?.payment_method && filters.payment_method !== 'all') {
      results = results.filter(r => r.payment_method.toLowerCase() === filters.payment_method!.toLowerCase());
    }
    if (filters?.search) {
      const q = filters.search.toLowerCase();
      results = results.filter(r => 
        (r.reference_number || '').toLowerCase().includes(q) ||
        (r.payer_name || '').toLowerCase().includes(q) ||
        (r.order_id || '').toLowerCase().includes(q) ||
        (r.concept || '').toLowerCase().includes(q) ||
        (r.origin_bank || '').toLowerCase().includes(q)
      );
    }
    return results;
  },

  async createPaymentReport(data: CreatePaymentReportDTO): Promise<PaymentReportItem> {
    try {
      const res = await authFetch('/api/v1/payment-reports', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      });
      if (res.ok) {
        const created = await res.json();
        mockPaymentReports.unshift(created);
        return created;
      }
      if (res.status === 400) {
        const err = await res.json();
        throw new Error(err.detail || 'Error al validar el reporte');
      }
    } catch (e: any) {
      if (e.message && !e.message.includes('fetch')) {
        throw e;
      }
      // Offline fallback: check uniqueness locally
      const cleanRef = (data.reference_number || '').trim().toLowerCase();
      const cleanBank = (data.origin_bank || '').trim().toLowerCase();
      if (cleanRef) {
        const dup = mockPaymentReports.find(r => 
          (r.reference_number || '').trim().toLowerCase() === cleanRef &&
          (r.origin_bank || '').trim().toLowerCase() === cleanBank &&
          r.payment_date === data.payment_date &&
          Math.abs(r.amount_paid - data.amount_paid) < 0.01 &&
          r.status !== 'rejected'
        );
        if (dup) {
          throw new Error(`Esta referencia bancaria (${data.reference_number}) ya fue registrada para ${data.origin_bank} en la fecha indicada.`);
        }
      }
    }

    const rate = data.exchange_rate || 37.50;
    const baseEquiv = data.currency === 'VES' ? Number((data.amount_paid / rate).toFixed(4)) : data.amount_paid;
    const newReport: PaymentReportItem = {
      id: `rep-${Date.now()}`,
      business_id: 'biz-101',
      order_id: data.order_id,
      concept: data.concept || 'Pago Reportado',
      payment_method: data.payment_method,
      origin_bank: data.origin_bank,
      dest_bank: data.dest_bank,
      payer_name: data.payer_name,
      payer_id_or_phone: data.payer_id_or_phone,
      payer_email: data.payer_email,
      reference_number: data.reference_number?.trim(),
      amount_paid: Number(data.amount_paid),
      currency: data.currency,
      exchange_rate: rate,
      amount_base_equivalent: baseEquiv,
      receipt_url: data.receipt_url,
      status: 'pending',
      notes: data.notes,
      payment_date: data.payment_date,
      created_at: new Date().toISOString()
    };
    mockPaymentReports.unshift(newReport);
    return newReport;
  },

  async verifyPaymentReport(reportId: string, notes?: string): Promise<PaymentReportItem> {
    try {
      const res = await authFetch(`/api/v1/payment-reports/${reportId}/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ verified_by: 'Administrador General', notes })
      });
      if (res.ok) {
        const updated = await res.json();
        mockPaymentReports = mockPaymentReports.map(r => r.id === reportId ? updated : r);
        return updated;
      }
    } catch {
      // Offline fallback
    }

    mockPaymentReports = mockPaymentReports.map(r => {
      if (r.id === reportId) {
        return {
          ...r,
          status: 'approved',
          rejection_reason: undefined,
          verified_by: 'Administrador General',
          verified_at: new Date().toISOString(),
          notes: notes ? `${r.notes || ''} [Verificación: ${notes}]`.trim() : r.notes
        };
      }
      return r;
    });
    return mockPaymentReports.find(r => r.id === reportId)!;
  },

  async rejectPaymentReport(reportId: string, rejectionReason: string, notes?: string): Promise<PaymentReportItem> {
    try {
      const res = await authFetch(`/api/v1/payment-reports/${reportId}/reject`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rejection_reason: rejectionReason, rejected_by: 'Administrador General', notes })
      });
      if (res.ok) {
        const updated = await res.json();
        mockPaymentReports = mockPaymentReports.map(r => r.id === reportId ? updated : r);
        return updated;
      }
    } catch {
      // Offline fallback
    }

    mockPaymentReports = mockPaymentReports.map(r => {
      if (r.id === reportId) {
        return {
          ...r,
          status: 'rejected',
          rejection_reason: rejectionReason,
          verified_by: 'Administrador General',
          verified_at: new Date().toISOString(),
          notes: notes ? `${r.notes || ''} [Rechazo: ${notes}]`.trim() : r.notes
        };
      }
      return r;
    });
    return mockPaymentReports.find(r => r.id === reportId)!;
  },

  async getVenezuelanBanks(): Promise<BankItem[]> {
    try {
      const res = await authFetch('/api/v1/payment-reports/banks');
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // Offline fallback
    }
    return [...mockBanks];
  },

  async getCompanyDestinationAccounts(): Promise<CompanyDestinationAccount[]> {
    try {
      const res = await authFetch('/api/v1/xion-pay/destination-accounts');
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // Offline fallback
    }
    return [...mockDestinationAccounts];
  },

  // 13. Xion-Pay Billing & External Integration Module
  async getXionPayConfig(): Promise<XionPayConfig> {
    try {
      const res = await authFetch('/api/v1/xion-pay/config');
      if (res.ok) {
        const data = await res.json();
        mockXionPayConfig = data;
        return data;
      }
    } catch {
      // Offline fallback
    }
    return { ...mockXionPayConfig };
  },

  async getXionPayPlans(): Promise<XionPayPlan[]> {
    try {
      const res = await authFetch('/api/v1/xion-pay/plans');
      if (res.ok) {
        const data = await res.json();
        mockXionPayPlans = data;
        return data;
      }
    } catch {
      // Offline fallback
    }
    return [...mockXionPayPlans];
  },

  async syncXionPay(payload: XionPaySyncPayload): Promise<XionPaySyncResponse> {
    try {
      const res = await authFetch('/api/v1/xion-pay/sync', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        const result = await res.json();
        if (payload.official_exchange_rate) {
          mockXionPayConfig.official_exchange_rate = payload.official_exchange_rate;
        }
        if (payload.plans) {
          mockXionPayPlans = payload.plans;
        }
        if (payload.destination_accounts) {
          mockDestinationAccounts = payload.destination_accounts;
        }
        return result;
      }
    } catch {
      // Offline fallback
    }

    if (payload.official_exchange_rate) {
      mockXionPayConfig.official_exchange_rate = payload.official_exchange_rate;
    }
    if (payload.plans) {
      mockXionPayPlans = payload.plans;
    }
    if (payload.destination_accounts) {
      mockDestinationAccounts = payload.destination_accounts;
    }

    return {
      status: 'SYNCED',
      message: 'Datos de Xion-Pay sincronizados correctamente en modo diferido/offline.',
      synced_at: new Date().toISOString(),
      official_exchange_rate: mockXionPayConfig.official_exchange_rate,
      plans_count: mockXionPayPlans.length,
      accounts_count: mockDestinationAccounts.length
    };
  },

  // 12. Clients & Accounts Receivable (CxC)
  async getClients(search?: string, status?: string): Promise<Client[]> {
    try {
      const params = new URLSearchParams();
      if (search) params.append('search', search);
      if (status) params.append('status', status);
      const url = `/api/v1/clients${params.toString() ? '?' + params.toString() : ''}`;
      const res = await authFetch(url, { headers: authHeaders() });
      if (res.ok) {
        const data = await res.json();
        mockClients = data;
        return data;
      }
    } catch {
      // offline fallback
    }
    let list = [...mockClients];
    if (status === 'active') list = list.filter(c => c.is_active);
    if (status === 'inactive') list = list.filter(c => !c.is_active);
    if (status === 'with_debt') list = list.filter(c => c.current_debt > 0);
    if (search) {
      const q = search.toLowerCase();
      list = list.filter(c => c.name.toLowerCase().includes(q) || c.identification_number.toLowerCase().includes(q) || (c.email && c.email.toLowerCase().includes(q)));
    }
    return list;
  },

  async getClient(id: string): Promise<Client | null> {
    try {
      const res = await authFetch(`/api/v1/clients/${id}`, { headers: authHeaders() });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return mockClients.find(c => c.id === id) || null;
  },

  async createClient(data: Partial<Client>): Promise<Client> {
    const payload = {
      name: data.name,
      email: data.email,
      phone: data.phone,
      address: data.address,
      identification_type: data.identification_type || 'CI',
      identification_number: data.identification_number,
      credit_limit: data.credit_limit ?? data.credit_limit_usd ?? 0,
      credit_limit_usd: data.credit_limit ?? data.credit_limit_usd ?? 0,
      is_active: data.is_active ?? true
    };
    try {
      const res = await authFetch('/api/v1/clients', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        const created = await res.json();
        mockClients = [created, ...mockClients];
        return created;
      } else {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Error al registrar cliente');
      }
    } catch (e: any) {
      if (e.message && e.message !== 'Failed to fetch') {
        throw e;
      }
    }
    const cleanId = (data.identification_number || '000000').toUpperCase();
    const newCli: Client = {
      id: `cli-${Date.now()}`,
      name: data.name || 'Cliente Local',
      email: data.email || `${cleanId.toLowerCase()}@cliente.local`,
      phone: data.phone || '',
      address: data.address || '',
      identification_type: data.identification_type || 'CI',
      identification_number: cleanId,
      credit_limit: Number(data.credit_limit || data.credit_limit_usd || 0),
      credit_limit_usd: Number(data.credit_limit || data.credit_limit_usd || 0),
      current_debt: 0,
      is_active: data.is_active ?? true,
      created_at: new Date().toISOString()
    };
    mockClients = [newCli, ...mockClients];
    return newCli;
  },

  async updateClient(id: string, data: Partial<Client>): Promise<Client> {
    try {
      const res = await authFetch(`/api/v1/clients/${id}`, {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(data)
      });
      if (res.ok) {
        const updated = await res.json();
        mockClients = mockClients.map(c => c.id === id ? updated : c);
        return updated;
      } else {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Error al actualizar cliente');
      }
    } catch (e: any) {
      if (e.message && e.message !== 'Failed to fetch') {
        throw e;
      }
    }
    mockClients = mockClients.map(c => c.id === id ? { ...c, ...data } : c);
    return mockClients.find(c => c.id === id) || ({ id, name: data.name || 'Cliente' } as Client);
  },

  async deleteClient(id: string): Promise<void> {
    try {
      await authFetch(`/api/v1/clients/${id}`, {
        method: 'DELETE',
        headers: authHeaders()
      });
    } catch {
      // offline fallback
    }
    mockClients = mockClients.filter(c => c.id !== id);
  },

  async getClientLedger(clientId: string): Promise<ClientReceivableLedgerItem[]> {
    try {
      const res = await authFetch(`/api/v1/clients/${clientId}/ledger`, { headers: authHeaders() });
      if (res.ok) {
        return await res.json();
      }
    } catch {
      // offline fallback
    }
    return mockClientLedger[clientId] || [];
  },

  async registerClientPayment(
    clientId: string,
    data: { amount_usd: number; exchange_rate?: number; payment_method?: string; reference?: string; notes?: string }
  ): Promise<{ status: string; message: string; transaction: ClientReceivableLedgerItem; current_debt_usd: number }> {
    try {
      const res = await authFetch(`/api/v1/clients/${clientId}/payments`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(data)
      });
      if (res.ok) {
        const result = await res.json();
        mockClients = mockClients.map(c => c.id === clientId ? { ...c, current_debt: result.current_debt_usd } : c);
        return result;
      } else {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Error al registrar abono');
      }
    } catch (e: any) {
      if (e.message && e.message !== 'Failed to fetch') {
        throw e;
      }
    }
    const amt = Number(data.amount_usd);
    const newTx: ClientReceivableLedgerItem = {
      id: `cxc-${Date.now()}`,
      client_id: clientId,
      tx_type: 'PAYMENT',
      amount_usd: amt,
      exchange_rate: data.exchange_rate || 36.5,
      reference: data.reference || 'Abono en Caja',
      notes: data.notes || '',
      created_at: new Date().toISOString()
    };
    mockClientLedger[clientId] = [newTx, ...(mockClientLedger[clientId] || [])];
    let newDebt = 0;
    mockClients = mockClients.map(c => {
      if (c.id === clientId) {
        newDebt = Math.max(0, c.current_debt - amt);
        return { ...c, current_debt: newDebt };
      }
      return c;
    });
    return {
      status: 'SUCCESS',
      message: `Abono de $${amt.toFixed(2)} registrado exitosamente.`,
      transaction: newTx,
      current_debt_usd: newDebt
    };
  },

  async recordClientPaymentReminder(clientId: string): Promise<{ last_reminder_sent_at: string }> {
    try {
      const res = await authFetch(`/api/v1/clients/${clientId}/payment-reminder`, {
        method: 'POST',
        headers: authHeaders(),
      });
      if (res.ok) {
        const data = await res.json();
        return { last_reminder_sent_at: data.last_reminder_sent_at || new Date().toISOString() };
      }
    } catch {
      // fallback local timestamp if offline
    }
    return { last_reminder_sent_at: new Date().toISOString() };
  },

  async getMaxClientCreditLimit(): Promise<number> {
    try {
      const res = await authFetch('/api/v1/clients/config/credit-limit', { headers: authHeaders() });
      if (res.ok) {
        const d = await res.json();
        return Number(d.max_client_credit_limit_usd || 1000.0);
      }
    } catch {
      // offline fallback
    }
    return 1000.0;
  },

  // ==========================================
  // Ecosistema Transaccional de Ventas (Sales API)
  // ==========================================

  async getSales(search?: string, status?: string, branchId?: string, page?: number, limit?: number): Promise<Sale[]> {
    const res = await this.getSalesPaginated({ search, status, branchId, page, limit });
    return res.items;
  },

  async getSalesPaginated(opts?: {
    search?: string;
    status?: string;
    branchId?: string;
    page?: number;
    limit?: number;
  }): Promise<{ items: Sale[]; total: number; page: number; limit: number }> {
    const page = opts?.page || 1;
    const limit = opts?.limit || 50;
    try {
      const params = new URLSearchParams();
      if (opts?.search) params.append('search', opts.search);
      if (opts?.status && opts.status !== 'ALL') params.append('status', opts.status.toLowerCase());
      if (opts?.branchId) params.append('branch_id', opts.branchId);
      params.append('page', String(page));
      params.append('limit', String(limit));
      const res = await authFetch(`/api/v1/sales?${params.toString()}`, { headers: authHeaders() });
      if (res.ok) {
        const items: Sale[] = await res.json();
        const total = Number(res.headers.get('X-Total-Count') || items.length);
        return { items, total, page, limit };
      }
    } catch (e) {
      console.warn('Fallback a ventas locales/memoria', e);
    }
    return { items: [], total: 0, page, limit };
  },

  async getMyMobileRegister(): Promise<{ authorized: boolean; registers: any[] }> {
    try {
      const res = await authFetch('/api/v1/pos/mobile-register', { headers: authHeaders() });
      if (res.ok) {
        const data = await res.json();
        return {
          authorized: Boolean(data?.authorized),
          registers: Array.isArray(data?.registers) ? data.registers : [],
        };
      }
    } catch {
      // Ignore
    }
    return { authorized: false, registers: [] };
  },

  async getActiveCashSession(branchId?: string): Promise<{ active: boolean; session: any | null }> {
    try {
      const q = branchId && branchId !== 'all' ? `?branch_id=${encodeURIComponent(branchId)}` : '';
      const res = await authFetch(`/api/v1/cash-sessions/active${q}`, { headers: authHeaders() });
      if (res.ok) return await res.json();
    } catch {}
    return { active: false, session: null };
  },

  async openCashSession(payload: {
    branch_id?: string;
    cash_register_id?: string;
    opening_balance_usd?: number;
    opening_balance_bs?: number;
  }): Promise<{ active: boolean; session: any }> {
    const res = await authFetch('/api/v1/cash-sessions/open', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err?.detail || 'No se pudo abrir la caja.');
    }
    return await res.json();
  },

  async getHeldSales(branchId?: string): Promise<any[]> {
    try {
      const q = branchId && branchId !== 'all' ? `?branch_id=${encodeURIComponent(branchId)}` : '';
      const res = await authFetch(`/api/v1/pos/held-sales${q}`, { headers: authHeaders() });
      if (res.ok) {
        const data = await res.json();
        return Array.isArray(data?.held_sales) ? data.held_sales : [];
      }
    } catch {}
    return [];
  },

  async createHeldSale(payload: Record<string, any>): Promise<any> {
    const res = await authFetch('/api/v1/pos/held-sales', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err?.detail || 'No se pudo guardar la venta en espera.');
    }
    return await res.json();
  },

  async claimHeldSale(heldSaleId: string, registerName = 'Caja Móvil'): Promise<{ status: number; data: any }> {
    const res = await authFetch(`/api/v1/pos/held-sales/${heldSaleId}/claim`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ register_id: 'pos-mobile', register_name: registerName }),
    });
    const data = await res.json().catch(() => ({}));
    return { status: res.status, data };
  },

  async deleteHeldSale(heldSaleId: string): Promise<void> {
    await authFetch(`/api/v1/pos/held-sales/${heldSaleId}`, {
      method: 'DELETE',
      headers: authHeaders(),
    });
  },

  async getCashSessionSummary(branchId?: string): Promise<{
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
      allow_usd?: boolean;
      commission_type: 'none' | 'percentage' | 'fixed';
      commission_value: number;
      require_supervisor: boolean;
    };
  }> {
    try {
      const q = branchId && branchId !== 'all' ? `?branch_id=${encodeURIComponent(branchId)}` : '';
      const res = await authFetch(`/api/v1/cash-sessions/summary${q}`, { headers: authHeaders() });
      if (res.ok) return await res.json();
    } catch {
      // ignore
    }
    return { active: false, session: null, by_method: {}, totals: { total_usd: 0, total_bs: 0 } };
  },

  async closeCashSession(payload: {
    branch_id?: string;
    session_id?: string;
    closing_balance_usd?: number;
    closing_balance_bs?: number;
    notes?: string;
  }): Promise<any> {
    const res = await authFetch('/api/v1/cash-sessions/close', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data?.detail || 'No se pudo cerrar la caja.');
    return data;
  },

  async createCashAdvance(payload: {
    branch_id?: string;
    cash_session_id?: string;
    cash_currency: 'USD' | 'VES';
    bill_breakdown: Record<string, number>;
    payment_method_id: string;
    payment_method_label: string;
    payment_currency: string;
    exchange_rate_snapshot?: number;
    reference_code: string;
    notes?: string;
    supervisor_code?: string;
    supervisor_name?: string;
  }): Promise<any> {
    const res = await authFetch('/api/v1/cash-advances', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data?.detail || 'No se pudo registrar el Avance de Efectivo.');
    return data;
  },

  async getCashAdvances(branchId?: string, cashSessionId?: string): Promise<{ summary: any; items: any[] }> {
    const params = new URLSearchParams();
    if (branchId && branchId !== 'all') params.set('branch_id', branchId);
    if (cashSessionId) params.set('cash_session_id', cashSessionId);
    const q = params.toString() ? `?${params.toString()}` : '';
    const res = await authFetch(`/api/v1/cash-advances${q}`, { headers: authHeaders() });
    if (!res.ok) return { summary: { count: 0, total_exchanged_usd: 0, total_commission_usd: 0 }, items: [] };
    return await res.json();
  },

  async getSupervisorAuthStatus(): Promise<{
    hasCode: boolean;
    prefix: string | null;
    created_at: string | null;
    times_used: number;
    is_active: boolean;
  }> {
    const res = await authFetch('/api/v1/supervisor-auth/status', { headers: authHeaders() });
    if (!res.ok) return { hasCode: false, prefix: null, created_at: null, times_used: 0, is_active: false };
    return await res.json();
  },

  async generateSupervisorAuthCode(): Promise<{
    raw_code: string;
    formatted_code: string;
    prefix: string;
    qr_payload: string;
    qr_payload_version: string;
  }> {
    const res = await authFetch('/api/v1/supervisor-auth/generate', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data?.detail || 'No se pudo generar la credencial.');
    return data;
  },

  async revokeSupervisorAuthCode(): Promise<{ revoked: boolean }> {
    const res = await authFetch('/api/v1/supervisor-auth/revoke', {
      method: 'DELETE',
      headers: authHeaders(),
    });
    if (!res.ok) throw new Error('No se pudo revocar la credencial.');
    return await res.json();
  },

  async verifySupervisorAuthCode(payload: {
    code: string;
    actionRequired?: string;
    entityId?: string;
    reason?: string;
  }): Promise<{ authorized: boolean; supervisor_id?: string; supervisor_name?: string; detail?: string }> {
    // Usa fetch directo (NO authFetch) y excluye /supervisor-auth/ del auto-logout por 401
    const token = typeof localStorage !== 'undefined' ? localStorage.getItem('xion_access_token') : null;
    const res = await fetch('/api/v1/supervisor-auth/verify', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return { authorized: false, detail: data?.detail || 'Credencial de supervisor inválida o revocada.' };
    }
    return { authorized: true, supervisor_id: data.supervisor_id, supervisor_name: data.supervisor_name };
  },

  async verifySupervisor(credential: string): Promise<{ authorized: boolean; supervisor_id?: string; supervisor_name?: string; detail?: string }> {
    // Primero validar contra credencial oficial Crockford / QR / PIN de supervisor
    const official = await this.verifySupervisorAuthCode({ code: credential, actionRequired: 'POS_OVERRIDE' });
    if (official.authorized) return official;

    // Fallback a verificación por contraseña de supervisor (sin auto-logout)
    const token = typeof localStorage !== 'undefined' ? localStorage.getItem('xion_access_token') : null;
    const res = await fetch('/api/v1/auth/verify-supervisor', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ pin: credential }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return { authorized: false, detail: official.detail || data?.detail || 'Clave de supervisor incorrecta.' };
    }
    return { authorized: true, supervisor_id: data.supervisor_id, supervisor_name: data.supervisor_name };
  },

  async getSaleDetail(saleId: string): Promise<Sale> {
    const res = await authFetch(`/api/v1/sales/${saleId}`, { headers: authHeaders() });
    if (!res.ok) {
      throw new Error('Error al cargar detalle de la venta');
    }
    return await res.json();
  },

  async getSaleTicket(saleId: string): Promise<any> {
    const res = await authFetch(`/api/v1/sales/${saleId}/ticket`, { headers: authHeaders() });
    if (!res.ok) {
      throw new Error('Error al generar ticket de venta');
    }
    return await res.json();
  },

  async createSale(payload: any): Promise<any> {
    const res = await authFetch('/api/v1/sales', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Error al procesar la venta');
    }
    return await res.json();
  },

  async refundSale(saleId: string, payload: { reason: string; supervisor_id?: string; restock_items?: boolean }): Promise<any> {
    const res = await authFetch(`/api/v1/sales/${saleId}/refund`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Error al procesar el reembolso');
    }
    return await res.json();
  },

  async getDeliveryNotes(): Promise<DeliveryNote[]> {
    try {
      const res = await authFetch('/api/v1/delivery-notes', { headers: authHeaders() });
      if (res.ok) {
        return await res.json();
      }
    } catch (e) {
      console.warn('Fallback notas de entrega', e);
    }
    return [];
  },

  async voidDeliveryNote(id: string): Promise<any> {
    const res = await authFetch(`/api/v1/delivery-notes/${id}/void`, {
      method: 'POST',
      headers: authHeaders()
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Error al anular nota de entrega');
    }
    return await res.json();
  },

  // --- CATÁLOGO WEB PÚBLICO (ADMINISTRACIÓN PRIVADA) ---
  async getCatalogConfig(branchId?: string): Promise<CatalogConfig> {
    const qs = branchId ? `?branch_id=${encodeURIComponent(branchId)}` : '';
    const res = await authFetch(`/api/v1/catalog/config${qs}`, {
      headers: authHeaders()
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'No se pudo cargar la configuración del catálogo.');
    }
    return await res.json();
  },

  async saveCatalogConfig(payload: {
    branch_id?: string | null;
    slug: string;
    is_active: boolean;
    display_name: string;
    description?: string;
    whatsapp_number?: string;
    price_display_mode: string;
    hide_out_of_stock: boolean;
    min_stock_threshold: number;
  }): Promise<CatalogConfig> {
    const res = await authFetch('/api/v1/catalog/config', {
      method: 'PUT',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      const msg = Array.isArray(err.detail)
        ? err.detail.map((d: any) => d.msg || d.message).join(' · ')
        : (err.detail || 'No se pudo guardar la configuración del catálogo.');
      throw new Error(msg);
    }
    return await res.json();
  },

  async bulkUpdateCatalogVisibility(
    productIds: string[],
    showInCatalog: boolean
  ): Promise<{ status: string; updated_count: number; show_in_catalog: boolean }> {
    const res = await authFetch('/api/v1/catalog/products/visibility', {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        product_ids: productIds,
        show_in_catalog: showInCatalog
      })
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'No se pudo actualizar la visibilidad en catálogo.');
    }
    return await res.json();
  },

  async updateCategoryCatalogVisibility(
    categoryId: string,
    showInCatalog: boolean
  ): Promise<{ id: string; name: string; show_in_catalog: boolean }> {
    const res = await authFetch(`/api/v1/catalog/categories/${encodeURIComponent(categoryId)}/visibility`, {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ show_in_catalog: showInCatalog })
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'No se pudo actualizar la visibilidad de la categoría.');
    }
    return await res.json();
  }
};

/**
 * Cliente HTTP 100% aislado para la vista pública del catálogo (/catalogo/:slug).
 * Jamás adjunta credenciales de sesión ni intenta refrescar tokens o redirigir al login.
 */
export async function fetchPublicCatalog(
  slug: string,
  params?: { q?: string; category?: string; page?: number; limit?: number; signal?: AbortSignal }
): Promise<PublicCatalogResponse> {
  const qs = new URLSearchParams();
  if (params?.q && params.q.trim()) qs.set('q', params.q.trim());
  if (params?.category && params.category !== 'ALL') qs.set('category', params.category);
  if (params?.page) qs.set('page', String(params.page));
  if (params?.limit) qs.set('limit', String(params.limit));
  const queryStr = qs.toString() ? `?${qs.toString()}` : '';

  const res = await fetch(`/api/v1/public/catalog/${encodeURIComponent(slug)}${queryStr}`, {
    method: 'GET',
    credentials: 'omit',
    headers: { Accept: 'application/json' },
    signal: params?.signal,
  });

  if (res.status === 404) {
    const err = new Error('NOT_FOUND');
    (err as any).status = 404;
    throw err;
  }
  if (res.status === 429) {
    const err = new Error('Demasiadas consultas en este momento. Espera unos segundos.');
    (err as any).status = 429;
    throw err;
  }
  if (!res.ok) {
    const err = new Error('No se pudo cargar el catálogo en este momento.');
    (err as any).status = res.status;
    throw err;
  }
  return await res.json();
}

export interface SaleItem {
  id?: string;
  product_id: string;
  product_name: string;
  quantity: number;
  unit_price_usd: number;
  tax_rate?: number;
  tax_amount_usd?: number;
  total_price_usd: number;
}

export interface SalePayment {
  id?: string;
  payment_method_id: string;
  payment_method_label: string;
  currency: string;
  exchange_rate?: number;
  amount_tendered: number;
  amount_usd: number;
  reference_code?: string | null;
}

export interface Sale {
  id: string;
  business_id?: string;
  branch_id?: string;
  cash_session_id?: string | null;
  device_id?: string | null;
  cash_register_id?: string | null;
  client_id?: string | null;
  client_name: string;
  invoice_number?: string;
  subtotal_usd: number;
  tax_amount_usd: number;
  igtf_amount_usd: number;
  total_amount_usd: number;
  total_amount_bs: number;
  exchange_rate: number;
  status: 'completed' | 'refunded' | 'cancelled';
  items_count?: number;
  payments?: SalePayment[];
  items?: SaleItem[];
  delivery_note?: {
    id: string;
    document_number: string;
    status: string;
  } | null;
  created_at: string;
}

export interface DeliveryNote {
  id: string;
  document_number: string;
  sale_id?: string | null;
  client_name: string;
  status: 'EMITIDA' | 'ANULADA';
  subtotal_usd: number;
  total_amount_usd: number;
  total_amount_bs: number;
  exchange_rate: number;
  created_at: string;
}

export const DEFAULT_PREFERENCES: SystemPreferences = {
  theme_mode: 'dark',
  font_size: 16,
  primary_color: '#FF7315',
  compact_mode: false,
  animations: true,
  high_contrast: false,
  interface_density: 'normal',
  sync_with_pos: true,
};

export function applySystemPreferences(prefs: SystemPreferences) {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;

  // 1. Theme mode
  if (prefs.theme_mode === 'dark') {
    root.classList.add('dark');
  } else if (prefs.theme_mode === 'light') {
    root.classList.remove('dark');
  } else {
    // auto
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
  }

  // Actualizar meta theme-color para barra de estado en móviles (iOS/Android)
  const metaTheme = document.querySelector('meta[name="theme-color"]');
  if (metaTheme) {
    const isDark = root.classList.contains('dark');
    metaTheme.setAttribute('content', isDark ? '#090d16' : '#f8fafc');
  }

  // 2. Dynamic Style Tag Management (exact parity with Xion-POS App.tsx)
  let styleTag = document.getElementById('xion-manager-dynamic-prefs');
  if (!styleTag) {
    styleTag = document.createElement('style');
    styleTag.id = 'xion-manager-dynamic-prefs';
    document.head.appendChild(styleTag);
  }

  const cssLines: string[] = [':root, .dark {'];

  if (prefs.primary_color) {
    const hex = prefs.primary_color.replace('#', '');
    const r = parseInt(hex.substring(0, 2), 16) || 0;
    const g = parseInt(hex.substring(2, 4), 16) || 0;
    const b = parseInt(hex.substring(4, 6), 16) || 0;
    const yiq = ((r * 299) + (g * 587) + (b * 114)) / 1000;
    const fgColor = (yiq >= 128) ? '#0F172A' : '#FFFFFF';

    root.style.setProperty('--brand-primary', prefs.primary_color);
    root.style.setProperty('--brand-primary-rgb', `${r}, ${g}, ${b}`);
    root.style.setProperty('--brand-primary-foreground', fgColor);

    cssLines.push(`  --brand-primary: ${prefs.primary_color} !important;`);
    cssLines.push(`  --brand-primary-rgb: ${r}, ${g}, ${b} !important;`);
    cssLines.push(`  --brand-primary-foreground: ${fgColor} !important;`);
  }

  if (prefs.interface_density === 'compact') {
    cssLines.push(`  --app-radius: 0.5rem !important;`);
  } else if (prefs.interface_density === 'comfortable') {
    cssLines.push(`  --app-radius: 1.25rem !important;`);
  } else {
    cssLines.push(`  --app-radius: 0.875rem !important;`);
  }

  if (prefs.compact_mode) {
    cssLines.push(`  --spacing-scale: 0.85 !important;`);
  }

  if (!prefs.animations) {
    cssLines.push(`  * { transition-duration: 0s !important; animation-duration: 0s !important; }`);
  }

  const fontSize = prefs.font_size || 16;
  root.style.setProperty('--app-font-size', `${fontSize}px`);
  root.style.setProperty('--app-font-scale', `${(fontSize / 16).toFixed(4)}`);

  cssLines.push(`  --app-font-size: ${fontSize}px !important;`);
  cssLines.push(`  --app-font-scale: ${(fontSize / 16).toFixed(4)} !important;`);
  cssLines.push('}');
  cssLines.push(`html { font-size: ${fontSize}px !important; }`);

  styleTag.innerHTML = cssLines.join('\n');
}

/**
 * Normaliza y resuelve URLs de imágenes en todo el frontend.
 * - Detecta automáticamente si la URL proviene de Supabase Storage o es externa (http/https)
 *   y la consume directamente sin prefijos locales.
 * - Soporta resolución de variantes WebP ('medium', 'thumb', 'original').
 * - Preserva compatibilidad con hashes locales antiguos (/static/payment_methods/...).
 */
export function resolveImageUrl(
  urlOrId?: string | null,
  variant: 'medium' | 'thumb' | 'original' = 'medium'
): string | null {
  if (!urlOrId) return null;
  const trimmed = urlOrId.trim();
  if (!trimmed) return null;

  // Reject blob URLs (local object URLs that should never be persisted)
  if (trimmed.startsWith('blob:')) return null;

  // 1. URLs remotas completas (Supabase Storage o CDN externo)
  if (trimmed.startsWith('http://') || trimmed.startsWith('https://')) {
    if (variant === 'thumb' && trimmed.includes('/medium_')) {
      return trimmed.replace('/medium_', '/thumb_');
    }
    if (variant === 'medium' && trimmed.includes('/thumb_')) {
      return trimmed.replace('/thumb_', '/medium_');
    }
    // No variant prefix found – return as-is (single file at root e.g. medium_xxx.webp without /medium_/)
    return trimmed;
  }

  // 2. Data URLs (previews en memoria) o rutas estáticas absolutas
  if (trimmed.startsWith('data:') || trimmed.startsWith('/')) {
    return trimmed;
  }

  // 3. Hash local legacy de métodos de pago (ej. "65cc43a8116c")
  return `/static/payment_methods/${variant}_${trimmed}.webp`;
}


