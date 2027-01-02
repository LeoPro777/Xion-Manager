// Xion-Manager Frontend Data Types

export type Role = 'OWNER' | 'ADMIN' | 'BRANCH_MANAGER' | 'SUPERVISOR' | 'CASHIER' | 'AUDITOR';

export interface RoleAccess {
  role: Role;
  default_module: string;
  allowed_modules: string[];
  allowed_actions: Record<string, string[]>;
}
export type ApprovalStatus = 'PENDING' | 'APPROVED' | 'REJECTED';
export type BillingCycle = 'MONTHLY' | 'SEMIANNUAL' | 'ANNUAL';
export type TrafficLightStatus = 'ACTIVE' | 'EXPIRING_SOON' | 'GRACE_PERIOD' | 'SUSPENDED';

export type CurrencyCode = 'USD' | 'VES' | 'COP';
export type BsRateMode = 'MANUAL' | 'BCV_USD' | 'BCV_EUR';

export interface BcvRateInfo {
  usd_rate: number;
  eur_rate: number;
  value_date?: string | null;
  source: string;
  is_fallback_cache: boolean;
  synced_at: string;
}

export interface SystemSettings {
  id: string;
  business_id: string;
  base_currency?: CurrencyCode;
  enabled_currencies?: CurrencyCode[];
  exchange_rates?: Record<string, number>;
  current_exchange_rate_bs: number;
  bs_rate_mode?: BsRateMode;
  tax_rate: number;
  enable_taxes: boolean;
  auto_sync_pos: boolean;
  enable_pos_module?: boolean;
  cash_advance_enabled?: boolean;
  cash_advance_allow_usd?: boolean;
  cash_advance_commission_type?: 'none' | 'percentage' | 'fixed';
  cash_advance_commission_value?: number;
  cash_advance_require_supervisor?: boolean;
  currency_symbol: string;
  cash_denominations?: Record<string, number[]>;
  updated_at: string;
}

export interface User {
  id: string;
  business_id?: string;
  branch_id?: string;
  branch_name?: string;
  email: string;
  full_name: string;
  phone?: string;
  role: Role;
  approval_status: ApprovalStatus;
  is_active: boolean;
  avatar_url?: string;
  last_login_at?: string;
  is_new_user?: boolean;
  onboarding_completed?: boolean;
  created_at?: string;
}

export interface UserPreference {
  id?: string;
  user_id?: string;
  business_id?: string;
  theme?: 'dark' | 'light' | 'system';
  language?: string;
  default_currency?: string;
  sound_enabled?: boolean;
  table_rows_per_page?: number;
  compact_mode?: boolean;
  notifications?: Record<string, any>;
  pos_quick_keys?: Record<string, any>;
  ui_preferences?: Record<string, any>;
  created_at?: string;
  updated_at?: string;
}

export interface UserSession {
  id: string;
  user_id: string;
  business_id: string;
  token_jti: string;
  terminal_id?: string;
  device_info?: string;
  ip_address?: string;
  is_active: boolean;
  expires_at: string;
  last_activity_at?: string;
  created_at: string;
  is_current?: boolean;
}

export interface Branch {
  id: string;
  business_id: string;
  name: string;
  address: string;
  latitude?: number;
  longitude?: number;
  phone?: string;
  manager_user_id?: string;
  manager_name?: string;
  active_cash_registers_count: number;
  is_active: boolean;
  created_at: string;
}

export interface CashRegister {
  id: string;
  branch_id: string;
  branch_name?: string;
  business_id?: string;
  name: string;
  register_type?: 'DESKTOP' | 'MOBILE';
  hardware_uuid?: string;
  status: 'OPEN' | 'CLOSED';
  is_active: boolean;
  current_operator?: string;
  today_sales_total?: number;
  allowed_user_ids: string[];
  payment_methods: string[];
  latitude?: number;
  longitude?: number;
  location_name?: string;
  created_at?: string;
  device_paired?: boolean;
  device_token_preview?: string;
  paired_at?: string;
  last_seen_at?: string;
}

export interface CashRegisterPairingRequest {
  id?: string;
  pairing_code: string;
  hardware_uuid?: string;
  device_name?: string;
  client_version?: string;
  branch_id?: string;
  branch_name?: string;
  name?: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'EXPIRED' | 'REVOKED';
  device_token?: string;
  created_at?: string;
  expires_at?: string;
}

export type ProductType = 'physical' | 'service' | 'virtual';
export type TaxType = 'none' | 'vat' | 'islr';

export interface ComboItem {
  product_id: string;
  product_name?: string;
  quantity: number;
}

export interface ProductInventory {
  id: string;
  product_id: string;
  barcode: string;
  sku: string;
  name: string;
  description?: string;
  category?: string;
  cost_price: number;
  sale_price: number;
  wholesale_price?: number;
  package_quantity?: number;
  product_type?: ProductType;
  tax_type?: TaxType;
  unit_measure?: string;
  current_stock: number;
  min_stock_alert: number;
  image_url?: string;
  show_in_catalog?: boolean;
  combo_items?: ComboItem[];
  branch_id?: string;
  branch_name?: string;
}

export interface InventoryShrinkage {
  id: string;
  product_id: string;
  product_name: string;
  branch_id: string;
  quantity: number;
  reason: 'Dañado/Vencido' | 'Pérdida/Robo' | 'Consumo Interno' | 'Ajuste de Conteo';
  justification: string;
  date: string;
}

export interface StockTransfer {
  id: string;
  transfer_code: string;
  origin_branch_id: string;
  origin_branch_name: string;
  destination_branch_id: string;
  destination_branch_name: string;
  product_id: string;
  product_name: string;
  quantity: number;
  status: 'PENDING_TRANSIT' | 'IN_TRANSIT' | 'COMPLETED' | 'REJECTED';
  notes?: string;
  created_at: string;
}

export interface SupplierItem {
  id: string;
  name: string;
  rif: string;
  email: string;
  phone: string;
  address?: string;
  category: string;
  payment_terms_days: number;
  current_balance_usd: number;
  is_active: boolean;
  created_at?: string;
}

export interface CategoryItem {
  id: string;
  name: string;
  parent_id?: string | null;
  full_path: string;
  description?: string;
  color?: string;
  icon?: string;
  show_in_catalog?: boolean;
  is_active: boolean;
}

export interface StockAdjustmentDTO {
  product_id: string;
  branch_id?: string;
  quantity_change?: number;
  new_quantity?: number;
  new_stock?: number;
  reason?: string;
  justification?: string;
  notes?: string;
}

export interface InventoryTransaction {
  id: string;
  business_id: string;
  branch_id?: string;
  product_id: string;
  product_name?: string;
  product_sku?: string;
  tx_type: 'IN' | 'OUT';
  reason: 'SALE' | 'PURCHASE' | 'SHRINKAGE' | 'REFUND' | 'MANUAL_ADJUSTMENT' | 'COMBO_PACK';
  quantity: number;
  unit_cost_usd: number;
  total_cost_usd: number;
  reference_id?: string;
  terminal_id?: string;
  created_at: string;
}

export interface SupplierPayableLedgerItem {
  id: string;
  supplier_id: string;
  purchase_id?: string;
  invoice_number?: string;
  tx_type: 'CHARGE' | 'PAYMENT';
  movement_type?: 'CREDIT_CHARGE' | 'PAYMENT_ABONO' | 'DEBIT_NOTE' | 'CREDIT_NOTE';
  amount_usd: number;
  balance_after_usd?: number;
  exchange_rate?: number;
  reference?: string;
  notes?: string;
  created_at: string;
}


export interface PurchaseItemDetail {
  product_id: string;
  product_name: string;
  product_sku: string;
  quantity: number;
  lot_number?: string;
  lot_count?: number;
  previous_cost_usd?: number;
  cost_usd: number;
  cost_bs: number;
  total_usd: number;
}

export interface PurchaseRecord {
  id: string;
  supplier_id: string;
  supplier_name: string;
  supplier_rif: string;
  invoice_number: string;
  branch_id: string;
  branch_name: string;
  date: string;
  total_amount_usd: number;
  total_amount_bs: number;
  exchange_rate: number;
  payment_type: 'cash' | 'credit';
  payment_status: 'paid' | 'pending' | 'partial';
  paid_amount_usd: number;
  pending_amount_usd: number;
  credit_days: number;
  notes?: string;
  items_count: number;
  items: PurchaseItemDetail[];
}

export interface AccountStatus {
  plan_name: string;
  billing_cycle: BillingCycle;
  expires_at: string;
  days_remaining: number;
  traffic_light: {
    status: TrafficLightStatus;
    color: 'GREEN' | 'YELLOW' | 'ORANGE' | 'RED';
    label: string;
    description: string;
  };
  resource_usage: {
    branches: {
      used: number;
      limit: number;
      percentage: number;
    };
    cash_registers: {
      used: number;
      limit: number;
      percentage: number;
    };
  };
}

export interface DashboardBranchPerformance {
  id: string;
  name: string;
  address: string;
  latitude: number;
  longitude: number;
  is_active: boolean;
  active_cash_registers_count: number;
  today_sales_usd: number;
  today_sales_bs: number;
  today_transactions: number;
  month_sales_usd: number;
  status: string;
}

export interface DashboardTrendPoint {
  date: string;
  label: string;
  total_usd: number;
  total_bs: number;
  transactions: number;
}

export interface DashboardMetrics {
  total_sales: number;
  total_sales_bs?: number;
  gross_income: number;
  gross_income_bs?: number;
  month_transaction_count?: number;
  avg_margin: number;
  transaction_count: number;
  avg_ticket_usd?: number;
  sales_change_pct: number;
  transactions_change_pct: number;
  exchange_rate?: number;
  branch_performance?: DashboardBranchPerformance[];
  sales_trend?: DashboardTrendPoint[];
}

export interface PurchaseInvoice {
  id: string;
  supplier_name: string;
  supplier_rif: string;
  invoice_number: string;
  branch_id: string;
  branch_name: string;
  date: string;
  total_amount: number;
  items_count: number;
  status: 'PROCESSED' | 'PENDING';
}

export interface AuditLogItem {
  id: string;
  timestamp: string;
  user_name: string;
  role: string;
  module: string;
  action_type: string;
  description: string;
  branch_name?: string;
  cash_register_name?: string;
  ip_address: string;
  details?: Record<string, any>;
}

export interface CashSessionSyncItem {
  id: string;
  cash_register_name: string;
  branch_name: string;
  opened_by: string;
  closed_by?: string;
  opened_at: string;
  closed_at?: string;
  initial_cash: number;
  declared_cash?: number;
  calculated_cash?: number;
  difference?: number;
  status: 'OPEN' | 'CLOSED' | 'DISCREPANCY';
}

export interface NotificationItem {
  id: string;
  timestamp: string;
  severity: 'INFO' | 'WARNING' | 'URGENT';
  title: string;
  message: string;
  read: boolean;
  link_tab?: string;
}

export interface PaymentMethod {
  id: number;
  name: string;
  code: string;
  currency: string;
  is_digital: boolean;
  applies_igtf: boolean;
  requires_reference: boolean;
  allow_decimals: boolean;
  is_system: boolean;
  is_active: boolean;
  image_url?: string | null;
  created_at?: string;
  updated_at?: string;
}

export type CreatePaymentMethodDTO = Omit<PaymentMethod, 'id' | 'is_system' | 'created_at' | 'updated_at'>;
export type UpdatePaymentMethodDTO = Partial<Omit<PaymentMethod, 'id' | 'code' | 'is_system' | 'created_at' | 'updated_at'>>;

export interface SystemPreferences {
  theme_mode: 'light' | 'dark' | 'auto';
  font_size: number;
  primary_color: string;
  compact_mode: boolean;
  animations: boolean;
  high_contrast: boolean;
  interface_density: 'compact' | 'normal' | 'comfortable';
  sync_with_pos: boolean;
}

// ==========================================
// Venezuelan Payment Report Types
// ==========================================

export type PaymentReportMethod = 
  | 'pago_movil' 
  | 'transferencia_ves' 
  | 'deposito_divisas' 
  | 'efectivo_usd' 
  | 'efectivo_bs' 
  | 'zelle' 
  | 'binance_pay' 
  | 'zinli' 
  | 'paypal';

export type PaymentReportCurrency = 'VES' | 'USD' | 'USDT';

export type PaymentReportStatus = 'pending' | 'approved' | 'rejected';

export interface PaymentReportItem {
  id: string;
  business_id?: string;
  order_id?: string;
  subscription_id?: string;
  concept: string;
  payment_method: PaymentReportMethod;
  origin_bank?: string;
  dest_bank?: string;
  payer_name?: string;
  payer_id_or_phone?: string;
  payer_email?: string;
  reference_number?: string;
  amount_paid: number;
  currency: PaymentReportCurrency;
  exchange_rate: number;
  amount_base_equivalent: number;
  receipt_url?: string;
  status: PaymentReportStatus;
  rejection_reason?: string;
  notes?: string;
  verified_by?: string;
  verified_by_user_id?: string;
  verified_at?: string;
  payment_date: string;
  created_at: string;
}

export interface CreatePaymentReportDTO {
  order_id?: string;
  concept?: string;
  payment_method: PaymentReportMethod;
  origin_bank?: string;
  dest_bank?: string;
  payer_name?: string;
  payer_id_or_phone?: string;
  payer_email?: string;
  reference_number?: string;
  amount_paid: number;
  currency: PaymentReportCurrency;
  exchange_rate?: number;
  payment_date: string;
  receipt_url?: string;
  notes?: string;
}

export interface BankItem {
  code: string;
  name: string;
}

export interface CompanyDestinationAccount {
  id: string;
  method: string;
  bank_code?: string;
  bank_name?: string;
  account_holder: string;
  account_number?: string;
  tax_id?: string;
  phone?: string;
  email?: string;
  binance_id?: string;
  label?: string;
}

export interface XionPayConfig {
  official_exchange_rate: number;
  currency: string;
  base_currency: string;
  api_status: 'ONLINE' | 'OFFLINE' | 'SYNCING';
  last_synced_at: string;
  notes?: string;
}

export interface XionPayPlan {
  id: string;
  code: string;
  name: string;
  description?: string;
  max_branches: number;
  max_cash_registers: number;
  price_monthly: number;
  price_semiannual: number;
  price_annual: number;
  is_active: boolean;
}

export interface XionPaySyncPayload {
  official_exchange_rate?: number;
  plans?: XionPayPlan[];
  destination_accounts?: CompanyDestinationAccount[];
}

export interface XionPaySyncResponse {
  status: string;
  message: string;
  synced_at: string;
  official_exchange_rate: number;
  plans_count: number;
  accounts_count: number;
}

export interface Client {
  id: string;
  business_id?: string;
  name: string;
  email?: string;
  phone?: string;
  address?: string;
  identification_type: 'CI' | 'RIF' | 'Pasaporte' | string;
  identification_number: string;
  credit_limit: number;
  credit_limit_usd: number;
  current_debt: number;
  last_reminder_sent_at?: string | null;
  is_active: boolean;
  version?: number;
  is_synced?: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface ClientReceivableLedgerItem {
  id: string;
  client_id: string;
  sale_id?: string;
  tx_type: 'CHARGE' | 'PAYMENT' | 'DISCOUNT' | string;
  amount_usd: number;
  exchange_rate: number;
  reference?: string;
  notes?: string;
  created_at: string;
}

export type PriceDisplayMode =
  | 'USD_ONLY'
  | 'VES_ONLY'
  | 'COP_ONLY'
  | 'BASE_ONLY'
  | 'BOTH'
  | 'ALL'
  | 'HIDDEN';

export interface CatalogConfig {
  id: string | null;
  business_id: string;
  branch_id: string | null;
  slug: string;
  is_active: boolean;
  display_name: string;
  description: string;
  whatsapp_number: string;
  price_display_mode: PriceDisplayMode;
  hide_out_of_stock: boolean;
  min_stock_threshold: number;
  public_path: string;
  public_url: string;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface PublicCatalogProduct {
  id: string;
  name: string;
  description: string;
  category: string;
  unit_measure: string;
  in_stock: boolean;
  base_currency?: CurrencyCode;
  base_price?: number | null;
  prices?: Record<string, number>;
  price_usd: number | null;
  price_bs: number | null;
  price_cop?: number | null;
  image_thumb_url: string | null;
  image_medium_url: string | null;
}

export interface PublicCatalogResponse {
  catalog: {
    slug: string;
    display_name: string;
    description: string;
    whatsapp_number: string | null;
    price_display_mode: PriceDisplayMode;
    base_currency?: CurrencyCode;
    enabled_currencies?: CurrencyCode[];
    exchange_rates?: Record<string, number> | null;
    exchange_rate: number | null;
    generated_at: string;
  };
  categories: string[];
  pagination: {
    page: number;
    limit: number;
    total: number;
    total_pages: number;
  };
  items: PublicCatalogProduct[];
}





