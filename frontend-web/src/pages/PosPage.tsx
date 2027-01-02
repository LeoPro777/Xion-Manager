import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Search,
  Camera,
  ShoppingCart,
  ArrowLeft,
  X,
  Plus,
  Minus,
  Trash2,
  User as UserIcon,
  UserPlus,
  Clock,
  CheckCircle2,
  AlertCircle,
  Lock,
  Share2,
  Printer,
  Package,
  Banknote,
  Smartphone,
  CreditCard,
  Building2,
  RefreshCw,
  PauseCircle,
  ShieldCheck,
} from 'lucide-react';
import { api, resolveImageUrl } from '../services/api';
import {
  Branch,
  Client,
  CurrencyCode,
  PaymentMethod,
  ProductInventory,
  SystemSettings,
} from '../types';
import { useCurrency, formatCurrencyValue, CURRENCIES } from '../utils/currency';

interface CartItem {
  product: ProductInventory;
  quantity: number;
}

interface PaymentEntry {
  method: PaymentMethod;
  amount: string;
  reference: string;
  note: string;
  billSerial: string;
}

type PosStep = 'catalog' | 'methods' | 'totals';

function computeGcd(nums: number[]): number {
  const gcd2 = (a: number, b: number): number => (b === 0 ? a : gcd2(b, a % b));
  const clean = nums.filter((n) => Number.isInteger(n) && n > 0);
  if (clean.length === 0) return 1;
  return clean.reduce((acc, n) => gcd2(acc, n));
}

function isCashMethod(pm: PaymentMethod): boolean {
  const c = (pm.code || '').toUpperCase();
  return (c.includes('EFECTIVO') || c.includes('CASH')) && !pm.is_digital;
}

export const PosPage: React.FC = () => {
  const {
    baseCurrency,
    enabledCurrencies,
    exchangeRates,
    formatBase,
    formatIn,
    formatSecondaries,
    convertTo,
  } = useCurrency();

  const [step, setStep] = useState<PosStep>('catalog');
  const [ticketNum, setTicketNum] = useState<number>(() => Math.floor(10000 + Math.random() * 89999));

  // Core data
  const [branches, setBranches] = useState<Branch[]>([]);
  const [selectedBranchId, setSelectedBranchId] = useState<string>('');
  const [products, setProducts] = useState<ProductInventory[]>([]);
  const [clients, setClients] = useState<Client[]>([]);
  const [paymentMethods, setPaymentMethods] = useState<PaymentMethod[]>([]);
  const [sysSettings, setSysSettings] = useState<SystemSettings | null>(null);
  const [cashDenoms, setCashDenoms] = useState<{ USD: number[]; VES: number[]; COP: number[] }>({
    USD: [1, 2, 5, 10, 20, 50, 100],
    VES: [5, 10, 20, 50, 100, 200, 500],
    COP: [2000, 5000, 10000, 20000, 50000, 100000],
  });
  const [maxCreditLimit, setMaxCreditLimit] = useState<number>(1000);
  const [loading, setLoading] = useState<boolean>(true);

  // Active cash session & authorized mobile register
  const [mobileRegister, setMobileRegister] = useState<any | null>(null);
  const [activeSession, setActiveSession] = useState<any | null>(null);
  const [showOpenSessionModal, setShowOpenSessionModal] = useState(false);
  const [openingUsd, setOpeningUsd] = useState('0');
  const [openingBs, setOpeningBs] = useState('0');
  const [openingSession, setOpeningSession] = useState(false);

  // Catalog filters & cart
  const [search, setSearch] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('ALL');
  const [cart, setCart] = useState<CartItem[]>([]);
  const [showCartSheet, setShowCartSheet] = useState(false);
  const [confirmClearModal, setConfirmClearModal] = useState(false);

  // Client selection & quick create
  const [selectedClient, setSelectedClient] = useState<Client | null>(null);
  const [showClientSheet, setShowClientSheet] = useState(false);
  const [clientSearch, setClientSearch] = useState('');
  const [showQuickCreateClient, setShowQuickCreateClient] = useState(false);
  const [qcName, setQcName] = useState('');
  const [qcIdType, setQcIdType] = useState('CI');
  const [qcIdNumber, setQcIdNumber] = useState('');
  const [qcPhone, setQcPhone] = useState('');
  const [qcCredit, setQcCredit] = useState('0');
  const [savingClient, setSavingClient] = useState(false);

  // Shared Held Sales (Ventas en Espera)
  const [heldSales, setHeldSales] = useState<any[]>([]);
  const [showHeldSheet, setShowHeldSheet] = useState(false);
  const [loadingHeld, setLoadingHeld] = useState(false);
  const [holdingSale, setHoldingSale] = useState(false);

  // Camera barcode scanner
  const [showScanner, setShowScanner] = useState(false);
  const [manualBarcode, setManualBarcode] = useState('');
  const [scannerError, setScannerError] = useState('');
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  // Step 2 & 3 Payment states
  const [selectedMethodIds, setSelectedMethodIds] = useState<number[]>([]);
  const [paymentEntries, setPaymentEntries] = useState<PaymentEntry[]>([]);
  const [creditAmountBase, setCreditAmountBase] = useState<number>(0);
  const [changeMethod, setChangeMethod] = useState<'CASH_USD' | 'CASH_VES' | 'CASH_COP' | 'PAGO_MOVIL'>('CASH_VES');
  const [processingSale, setProcessingSale] = useState(false);

  // Supervisor modal (> $500 USD)
  const [showSupervisorModal, setShowSupervisorModal] = useState(false);
  const [supervisorPin, setSupervisorPin] = useState('');
  const [supervisorError, setSupervisorError] = useState('');
  const [verifyingSup, setVerifyingSup] = useState(false);

  // Post-sale digital receipt
  const [receiptData, setReceiptData] = useState<any | null>(null);

  // Toast feedback
  const [toast, setToast] = useState<{ text: string; type: 'success' | 'warning' | 'error' } | null>(null);

  const showToast = (text: string, type: 'success' | 'warning' | 'error' = 'success') => {
    setToast({ text, type });
    setTimeout(() => setToast(null), 3500);
  };

  // Load initial POS data
  const loadInitialData = async (branchOverride?: string) => {
    setLoading(true);
    try {
      const [brs, prods, clis, pms, cfg, denoms, maxCred, mobRegRes] = await Promise.all([
        api.getBranches().catch(() => []),
        api.getInventory().catch(() => []),
        api.getClients().catch(() => []),
        api.getPaymentMethods(true).catch(() => []),
        api.getExchangeRate().catch(() => null),
        api.getCashDenominations().catch(() => ({
          USD: [1, 2, 5, 10, 20, 50, 100],
          VES: [5, 10, 20, 50, 100, 200, 500],
          COP: [2000, 5000, 10000, 20000, 50000, 100000],
        })),
        api.getMaxClientCreditLimit().catch(() => 1000),
        api.getMyMobileRegister().catch(() => ({ authorized: false, registers: [] })),
      ]);
      const assignedMob = mobRegRes.authorized && mobRegRes.registers.length > 0 ? mobRegRes.registers[0] : null;
      setMobileRegister(assignedMob);
      setBranches(brs);
      const activeBr = branchOverride || assignedMob?.branch_id || selectedBranchId || brs[0]?.id || '';
      setSelectedBranchId(activeBr);
      setProducts(prods);
      setClients(clis);
      setPaymentMethods(pms.filter((m) => m.is_active));
      setSysSettings(cfg);
      setCashDenoms(denoms);
      setMaxCreditLimit(maxCred);

      const [sessRes, heldList] = await Promise.all([
        api.getActiveCashSession(activeBr),
        api.getHeldSales(activeBr),
      ]);
      setActiveSession(sessRes.active ? sessRes.session : null);
      setHeldSales(heldList);
    } catch (err: any) {
      showToast(err?.message || 'No se pudieron cargar los datos de caja.', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadInitialData();
  }, []);

  const refreshHeldSales = async () => {
    setLoadingHeld(true);
    try {
      const list = await api.getHeldSales(selectedBranchId);
      setHeldSales(list);
    } finally {
      setLoadingHeld(false);
    }
  };

  // Active currencies list: [baseCurrency, ...enabledCurrencies]
  const activeCurrencies = useMemo<CurrencyCode[]>(
    () => [baseCurrency, ...enabledCurrencies.filter((c) => c !== baseCurrency)],
    [baseCurrency, enabledCurrencies]
  );

  // Payment methods filtered strictly to active system methods, active currencies, and Caja Mobile allowed methods
  const filteredPaymentMethods = useMemo(() => {
    const allowedCodes: string[] = Array.isArray(mobileRegister?.payment_methods)
      ? mobileRegister.payment_methods.map((c: string) => String(c).toLowerCase())
      : [];
    return paymentMethods.filter((pm) => {
      if (!pm.is_active) return false;
      const c = (pm.currency || 'VES').toUpperCase() as CurrencyCode;
      if (!activeCurrencies.includes(c)) return false;
      if (allowedCodes.length > 0 && !allowedCodes.includes(String(pm.code || '').toLowerCase())) {
        return false;
      }
      return true;
    });
  }, [paymentMethods, activeCurrencies, mobileRegister]);

  // Cash GCD rules per currency
  const cashGcd = useMemo(
    () => ({
      USD: computeGcd(cashDenoms.USD),
      VES: computeGcd(cashDenoms.VES),
      COP: computeGcd(cashDenoms.COP),
    }),
    [cashDenoms]
  );

  // Categories
  const categories = useMemo(() => {
    const set = new Set<string>();
    products.forEach((p) => set.add(p.category || 'General'));
    return ['ALL', ...Array.from(set).sort()];
  }, [products]);

  // Filtered products
  const filteredProducts = useMemo(() => {
    const q = search.trim().toLowerCase();
    return products.filter((p) => {
      if (selectedCategory !== 'ALL' && (p.category || 'General') !== selectedCategory) return false;
      if (!q) return true;
      return (
        p.name.toLowerCase().includes(q) ||
        (p.sku || '').toLowerCase().includes(q) ||
        (p.barcode || '').toLowerCase().includes(q)
      );
    });
  }, [products, search, selectedCategory]);

  // Effective unit price (automatic wholesale if quantity >= package_quantity and wholesale_price > 0)
  const getEffectiveUnitPrice = (p: ProductInventory, qty: number): { price: number; isWholesale: boolean } => {
    const minWholesale = Math.max(2, Number(p.package_quantity || 6));
    const wp = Number(p.wholesale_price || 0);
    if (wp > 0 && qty >= minWholesale) {
      return { price: wp, isWholesale: true };
    }
    return { price: Number(p.sale_price || 0), isWholesale: false };
  };

  // Cart totals
  const cartSummary = useMemo(() => {
    let subtotal = 0;
    let taxAmount = 0;
    let itemCount = 0;
    const taxEnabled = sysSettings?.enable_taxes ?? true;
    const taxPct = Number(sysSettings?.tax_rate ?? 16) / 100;

    for (const item of cart) {
      const { price } = getEffectiveUnitPrice(item.product, item.quantity);
      const lineSub = price * item.quantity;
      subtotal += lineSub;
      if (taxEnabled && (item.product.tax_type === 'vat' || item.product.tax_type === 'islr')) {
        taxAmount += lineSub * taxPct;
      }
      itemCount += item.quantity;
    }
    const total = subtotal + taxAmount;
    return {
      subtotal: Number(subtotal.toFixed(2)),
      taxAmount: Number(taxAmount.toFixed(2)),
      total: Number(total.toFixed(2)),
      itemCount,
    };
  }, [cart, sysSettings]);

  const addToCart = (product: ProductInventory) => {
    const isService = product.product_type === 'service';
    const currentQty = cart.find((c) => c.product.id === product.id)?.quantity || 0;
    if (!isService && currentQty + 1 > (product.current_stock || 0)) {
      showToast(`Sin stock disponible para ${product.name}`, 'warning');
      return;
    }
    if (typeof navigator !== 'undefined' && navigator.vibrate) {
      navigator.vibrate(20);
    }
    setCart((prev) => {
      const exists = prev.find((c) => c.product.id === product.id);
      if (exists) {
        return prev.map((c) => (c.product.id === product.id ? { ...c, quantity: c.quantity + 1 } : c));
      }
      return [...prev, { product, quantity: 1 }];
    });
  };

  const updateCartQty = (productId: string, delta: number) => {
    setCart((prev) => {
      return prev
        .map((item) => {
          if (item.product.id !== productId) return item;
          const nextQty = item.quantity + delta;
          if (nextQty <= 0) return null;
          if (item.product.product_type !== 'service' && nextQty > (item.product.current_stock || 0)) {
            showToast(`Stock máximo alcanzado (${item.product.current_stock})`, 'warning');
            return item;
          }
          return { ...item, quantity: nextQty };
        })
        .filter(Boolean) as CartItem[];
    });
  };

  // Camera Barcode Scanner Lifecycle
  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  };

  useEffect(() => {
    if (!showScanner) {
      stopCamera();
      return;
    }
    let active = true;
    setScannerError('');
    const startCamera = async () => {
      try {
        if (!navigator.mediaDevices?.getUserMedia) {
          setScannerError('Tu navegador no permite usar la cámara. Ingresa el código abajo.');
          return;
        }
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'environment' },
        });
        if (!active) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        const win = window as any;
        if ('BarcodeDetector' in win) {
          const detector = new win.BarcodeDetector({
            formats: ['ean_13', 'ean_8', 'upc_a', 'code_128', 'qr_code'],
          });
          const scanLoop = async () => {
            if (!active || !videoRef.current) return;
            try {
              const codes = await detector.detect(videoRef.current);
              if (codes && codes.length > 0 && codes[0].rawValue) {
                handleScannedCode(codes[0].rawValue);
                return;
              }
            } catch {}
            if (active) requestAnimationFrame(scanLoop);
          };
          requestAnimationFrame(scanLoop);
        } else {
          setScannerError('Cámara activa. Si no detecta automáticamente, escribe el código abajo.');
        }
      } catch {
        setScannerError('No se pudo abrir la cámara. Escribe el código de barras abajo.');
      }
    };
    startCamera();
    return () => {
      active = false;
      stopCamera();
    };
  }, [showScanner]);

  const handleScannedCode = (code: string) => {
    const clean = code.trim().toLowerCase();
    if (!clean) return;
    const found = products.find(
      (p) => (p.barcode || '').toLowerCase() === clean || (p.sku || '').toLowerCase() === clean
    );
    if (found) {
      addToCart(found);
      showToast(`Agregado: ${found.name}`, 'success');
      setShowScanner(false);
      setManualBarcode('');
    } else {
      showToast(`Código "${code}" no encontrado en inventario.`, 'warning');
    }
  };

  // Open Cash Session
  const handleOpenCashSession = async (e: React.FormEvent) => {
    e.preventDefault();
    setOpeningSession(true);
    try {
      const res = await api.openCashSession({
        branch_id: mobileRegister?.branch_id || selectedBranchId || undefined,
        cash_register_id: mobileRegister?.id,
        opening_balance_usd: parseFloat(openingUsd) || 0,
        opening_balance_bs: parseFloat(openingBs) || 0,
      });
      setActiveSession(res.session);
      setShowOpenSessionModal(false);
      showToast('Caja abierta. Ya puedes cobrar ventas.', 'success');
    } catch (err: any) {
      showToast(err?.message || 'No se pudo abrir la caja.', 'error');
    } finally {
      setOpeningSession(false);
    }
  };

  // Quick Create Client
  const handleQuickCreateClient = async (e: React.FormEvent) => {
    e.preventDefault();
    if (qcName.trim().length < 2 || qcIdNumber.trim().length < 5) {
      showToast('Completa nombre y cédula/RIF válidos.', 'warning');
      return;
    }
    const creditVal = Math.min(maxCreditLimit, Math.max(0, parseFloat(qcCredit) || 0));
    setSavingClient(true);
    try {
      const created = await api.createClient({
        name: qcName.trim(),
        identification_type: qcIdType,
        identification_number: qcIdNumber.trim().toUpperCase(),
        phone: qcPhone.trim() || undefined,
        credit_limit: creditVal,
        credit_limit_usd: creditVal,
        is_active: true,
      });
      setClients((prev) => [created, ...prev]);
      setSelectedClient(created);
      setShowQuickCreateClient(false);
      setShowClientSheet(false);
      setQcName('');
      setQcIdNumber('');
      setQcPhone('');
      setQcCredit('0');
      showToast(`Cliente ${created.name} registrado.`, 'success');
    } catch (err: any) {
      showToast(err?.message || 'No se pudo registrar el cliente.', 'error');
    } finally {
      setSavingClient(false);
    }
  };

  // Hold Sale (Enviar a Ventas en Espera)
  const handlePauseToHeld = async () => {
    if (cart.length === 0) {
      showToast('Agrega al menos un producto antes de poner en espera.', 'warning');
      return;
    }
    setHoldingSale(true);
    try {
      const heldId = `held-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      await api.createHeldSale({
        id: heldId,
        branch_id: selectedBranchId || undefined,
        origin_register_id: 'pos-mobile',
        origin_register_name: 'Caja Móvil',
        name: selectedClient ? `Venta de ${selectedClient.name}` : `Ticket #${ticketNum}`,
        client_id: selectedClient?.id || null,
        client_identifier: selectedClient ? `${selectedClient.identification_type}-${selectedClient.identification_number}` : '',
        client_name: selectedClient?.name || 'Cliente Final',
        selected_client: selectedClient || null,
        items: cart.map((c) => ({
          id: c.product.id,
          sku: c.product.sku,
          name: c.product.name,
          price_usd: getEffectiveUnitPrice(c.product, c.quantity).price,
          cart_quantity: c.quantity,
        })),
        total_usd: cartSummary.total,
        item_count: cartSummary.itemCount,
      });
      setCart([]);
      setSelectedClient(null);
      setShowCartSheet(false);
      setTicketNum(Math.floor(10000 + Math.random() * 89999));
      await refreshHeldSales();
      showToast('Venta enviada a Espera. Cualquier caja puede cobrarla.', 'success');
    } catch (err: any) {
      showToast(err?.message || 'No se pudo enviar a Espera.', 'error');
    } finally {
      setHoldingSale(false);
    }
  };

  // Claim Held Sale (Atomic OPEN -> CLAIMED, handles 409 Conflict)
  const handleClaimHeldSale = async (hs: any) => {
    const res = await api.claimHeldSale(hs.id, 'Caja Móvil');
    if (res.status === 409) {
      showToast(res.data?.detail || 'Esta venta ya fue tomada por otra caja.', 'warning');
      await refreshHeldSales();
      return;
    }
    if (res.status >= 400) {
      showToast(res.data?.detail || 'No se pudo retomar la venta.', 'error');
      return;
    }

    // Hydrate items with latest stock & prices from local catalog
    const hydratedCart: CartItem[] = [];
    for (const rawItem of hs.items || []) {
      const prod = products.find((p) => p.id === rawItem.id || (rawItem.sku && p.sku === rawItem.sku));
      if (prod) {
        const qty = Number(rawItem.cart_quantity || rawItem.quantity || 1);
        const safeQty =
          prod.product_type === 'service' ? qty : Math.min(qty, Math.max(1, prod.current_stock || 0));
        if (prod.product_type === 'service' || (prod.current_stock || 0) > 0) {
          hydratedCart.push({ product: prod, quantity: safeQty });
        }
      }
    }
    setCart(hydratedCart);
    if (hs.client_id) {
      const foundCli = clients.find((c) => c.id === hs.client_id) || null;
      setSelectedClient(foundCli);
    }
    setShowHeldSheet(false);
    await refreshHeldSales();
    showToast('Venta retomada con precios y stock actualizados.', 'success');
  };

  const handleDiscardHeldSale = async (heldId: string) => {
    await api.deleteHeldSale(heldId);
    await refreshHeldSales();
    showToast('Venta en espera descartada.', 'success');
  };

  // Step transitions
  const handleGoToMethods = () => {
    if (cart.length === 0) {
      showToast('Agrega productos al carrito.', 'warning');
      return;
    }
    if (!activeSession) {
      showToast('Debes abrir caja primero para cobrar (o envíala a Espera).', 'warning');
      return;
    }
    if (!selectedClient) {
      setShowClientSheet(true);
      showToast('Selecciona o registra un cliente antes de cobrar.', 'warning');
      return;
    }
    setStep('methods');
  };

  const toggleSelectMethod = (pmId: number) => {
    setSelectedMethodIds((prev) =>
      prev.includes(pmId) ? prev.filter((id) => id !== pmId) : [...prev, pmId]
    );
  };

  const handleAcceptMethods = () => {
    if (selectedMethodIds.length === 0) {
      showToast('Elige al menos un método de pago.', 'warning');
      return;
    }
    const chosen = filteredPaymentMethods.filter((m) => selectedMethodIds.includes(m.id));
    setPaymentEntries((prev) =>
      chosen.map((method) => {
        const existing = prev.find((e) => e.method.id === method.id);
        if (existing) return existing;
        // If single method chosen, pre-fill exact remaining amount
        let initAmt = '';
        if (chosen.length === 1) {
          const curr = (method.currency || 'VES').toUpperCase() as CurrencyCode;
          const targetAmt = convertTo(cartSummary.total, curr);
          if (isCashMethod(method)) {
            const g = cashGcd[curr] || 1;
            initAmt = String(Math.ceil(targetAmt / g) * g);
          } else {
            initAmt = curr === 'COP' ? String(Math.round(targetAmt)) : targetAmt.toFixed(2);
          }
        }
        return { method, amount: initAmt, reference: '', note: '', billSerial: '' };
      })
    );
    setCreditAmountBase(0);
    setStep('totals');
  };

  // Payment calculations (Step 3)
  const paymentCalc = useMemo(() => {
    let paidInBase = creditAmountBase;
    for (const entry of paymentEntries) {
      const val = parseFloat(entry.amount) || 0;
      if (val <= 0) continue;
      const curr = (entry.method.currency || 'VES').toUpperCase() as CurrencyCode;
      const rate = Number(exchangeRates[curr] || 1);
      paidInBase += rate > 0 ? val / rate : 0;
    }
    const remaining = Math.max(0, Number((cartSummary.total - paidInBase).toFixed(2)));
    const changeBase = Math.max(0, Number((paidInBase - cartSummary.total).toFixed(2)));
    return {
      paidInBase: Number(paidInBase.toFixed(2)),
      remaining,
      changeBase,
      isComplete: remaining <= 0.009 && cartSummary.total > 0,
    };
  }, [paymentEntries, creditAmountBase, exchangeRates, cartSummary.total]);

  const handleCompleteEntry = (index: number) => {
    const entry = paymentEntries[index];
    if (!entry) return;
    const curr = (entry.method.currency || 'VES').toUpperCase() as CurrencyCode;
    const currentVal = parseFloat(entry.amount) || 0;
    const currentInBase = currentVal / Number(exchangeRates[curr] || 1);
    const neededBase = Math.max(0, cartSummary.total - (paymentCalc.paidInBase - currentInBase));
    const targetAmt = convertTo(neededBase, curr);

    let formatted: string;
    if (isCashMethod(entry.method)) {
      const g = cashGcd[curr] || 1;
      formatted = String(Math.ceil(targetAmt / g) * g);
    } else {
      formatted = curr === 'COP' ? String(Math.round(targetAmt)) : targetAmt.toFixed(2);
    }
    setPaymentEntries((prev) => prev.map((e, i) => (i === index ? { ...e, amount: formatted } : e)));
  };

  const handleApplyFiar = () => {
    if (!selectedClient) {
      showToast('Debes tener un cliente registrado para fiar.', 'warning');
      return;
    }
    if (paymentCalc.remaining <= 0) {
      showToast('El monto ya está cubierto.', 'warning');
      return;
    }
    const limit = Number(selectedClient.credit_limit_usd || selectedClient.credit_limit || 0);
    const curDebt = Number(selectedClient.current_debt || 0);
    if (limit <= 0) {
      showToast(`${selectedClient.name} no tiene límite de crédito habilitado.`, 'warning');
      return;
    }
    if (curDebt + creditAmountBase + paymentCalc.remaining > limit + 0.01) {
      showToast(
        `Excede el límite de crédito ($${limit.toFixed(2)}). Deuda actual: $${curDebt.toFixed(2)}.`,
        'error'
      );
      return;
    }
    setCreditAmountBase((prev) => Number((prev + paymentCalc.remaining).toFixed(2)));
    showToast(`Agregado ${formatBase(paymentCalc.remaining)} a crédito.`, 'success');
  };

  const handleClearPayments = () => {
    setPaymentEntries((prev) => prev.map((e) => ({ ...e, amount: '', reference: '', note: '', billSerial: '' })));
    setCreditAmountBase(0);
  };

  // Validate & submit sale
  const validateBeforeSubmit = (): string | null => {
    if (!activeSession) return 'Debes abrir caja primero.';
    if (!selectedClient) return 'Selecciona un cliente antes de cobrar.';
    if (!paymentCalc.isComplete) return 'El pago aún no cubre el total de la venta.';

    for (const entry of paymentEntries) {
      const val = parseFloat(entry.amount) || 0;
      if (val <= 0) continue;
      const curr = (entry.method.currency || 'VES').toUpperCase() as CurrencyCode;
      if (isCashMethod(entry.method)) {
        const g = cashGcd[curr] || 1;
        if (Math.abs(val - Math.round(val)) > 0.001 || Math.round(val) % g !== 0) {
          return `El pago en ${entry.method.name} debe ser múltiplo entero de ${g} ${CURRENCIES[curr].short}.`;
        }
      }
      if ((entry.method.is_digital || entry.method.requires_reference) && !entry.reference.trim()) {
        return `Ingresa el número de referencia para ${entry.method.name}.`;
      }
    }
    return null;
  };

  const executeSaleSubmission = async (supervisorId?: string) => {
    setProcessingSale(true);
    try {
      const totalUsd = Number(convertTo(cartSummary.total, 'USD').toFixed(2));
      const totalBs = Number(convertTo(cartSummary.total, 'VES').toFixed(2));
      const totalCop = Math.round(convertTo(cartSummary.total, 'COP'));
      const vesRate = Number(exchangeRates.VES || sysSettings?.current_exchange_rate_bs || 36.5);

      const changeCurr: CurrencyCode =
        changeMethod === 'CASH_USD' ? 'USD' : changeMethod === 'CASH_COP' ? 'COP' : 'VES';
      const changeAmountInCurr =
        paymentCalc.changeBase > 0
          ? changeCurr === 'COP'
            ? Math.round(convertTo(paymentCalc.changeBase, 'COP'))
            : Number(convertTo(paymentCalc.changeBase, changeCurr).toFixed(2))
          : 0;

      const paymentsPayload: any[] = [];
      let changeAttached = false;

      for (const entry of paymentEntries) {
        const tendered = parseFloat(entry.amount) || 0;
        if (tendered <= 0) continue;
        const curr = (entry.method.currency || 'VES').toUpperCase() as CurrencyCode;
        const rateSnap = Number(exchangeRates[curr] || 1);
        const amountInBase = Number((tendered / rateSnap).toFixed(2));
        const attachChange = !changeAttached && changeAmountInCurr > 0;
        if (attachChange) changeAttached = true;

        paymentsPayload.push({
          payment_method_id: entry.method.code,
          payment_method_label: entry.method.name,
          currency: curr,
          exchange_rate: rateSnap,
          exchange_rate_snapshot: rateSnap,
          amount_tendered: tendered,
          amount_usd: amountInBase,
          reference_code: entry.reference.trim() || null,
          change_amount: attachChange ? changeAmountInCurr : 0,
          change_currency: attachChange ? changeCurr : null,
          change_method: attachChange ? changeMethod : null,
          bill_serials: entry.billSerial.trim() ? [entry.billSerial.trim()] : null,
        });
      }

      if (creditAmountBase > 0) {
        paymentsPayload.push({
          payment_method_id: 'CREDITO',
          payment_method_label: 'Crédito / Fiar',
          currency: baseCurrency,
          exchange_rate: 1,
          exchange_rate_snapshot: 1,
          amount_tendered: creditAmountBase,
          amount_usd: creditAmountBase,
          reference_code: null,
        });
      }

      const itemsPayload = cart.map((item) => {
        const { price } = getEffectiveUnitPrice(item.product, item.quantity);
        const lineSub = price * item.quantity;
        const taxEnabled = sysSettings?.enable_taxes ?? true;
        const taxRatePct =
          taxEnabled && (item.product.tax_type === 'vat' || item.product.tax_type === 'islr')
            ? Number(sysSettings?.tax_rate ?? 16)
            : 0;
        const lineTax = Number(((lineSub * taxRatePct) / 100).toFixed(2));
        return {
          product_id: item.product.id,
          product_name: item.product.name,
          quantity: item.quantity,
          unit_price_usd: price,
          tax_rate: taxRatePct,
          tax_amount_usd: lineTax,
          total_price_usd: Number((lineSub + lineTax).toFixed(2)),
        };
      });

      const saleResp = await api.createSale({
        branch_id: mobileRegister?.branch_id || selectedBranchId || undefined,
        device_id: mobileRegister?.id,
        cash_session_id: activeSession?.id,
        client_id: selectedClient?.id,
        client_name: selectedClient?.name || 'Cliente Final',
        base_currency: baseCurrency,
        exchange_rate: vesRate,
        exchange_rates: exchangeRates,
        subtotal_usd: cartSummary.subtotal,
        tax_amount_usd: cartSummary.taxAmount,
        igtf_amount_usd: 0,
        total_amount_usd: cartSummary.total,
        total_amount_bs: totalBs,
        total_amount_cop: totalCop,
        supervisor_id: supervisorId || null,
        items: itemsPayload,
        payments: paymentsPayload,
      });

      setReceiptData({
        invoice_number: saleResp.invoice_number || `T-${ticketNum}`,
        client_name: selectedClient?.name || 'Cliente Final',
        items: itemsPayload,
        payments: paymentsPayload,
        subtotal: cartSummary.subtotal,
        tax: cartSummary.taxAmount,
        total: cartSummary.total,
        totalUsd,
        totalBs,
        totalCop,
        changeAmount: changeAmountInCurr,
        changeCurr,
        createdAt: new Date().toLocaleString('es-VE'),
      });

      // Reset cart & refresh stock/clients
      setCart([]);
      setSelectedMethodIds([]);
      setPaymentEntries([]);
      setCreditAmountBase(0);
      setStep('catalog');
      setTicketNum(Math.floor(10000 + Math.random() * 89999));
      showToast('¡Venta procesada exitosamente!', 'success');
      loadInitialData(selectedBranchId);
    } catch (err: any) {
      showToast(err?.message || 'No se pudo procesar la venta.', 'error');
    } finally {
      setProcessingSale(false);
    }
  };

  const handleProcessSaleClick = () => {
    const err = validateBeforeSubmit();
    if (err) {
      showToast(err, 'warning');
      return;
    }
    if (convertTo(cartSummary.total, 'USD') > 500) {
      setSupervisorPin('');
      setSupervisorError('');
      setShowSupervisorModal(true);
      return;
    }
    executeSaleSubmission();
  };

  const handleSupervisorConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setVerifyingSup(true);
    setSupervisorError('');
    try {
      const res = await api.verifySupervisor(supervisorPin);
      if (!res.authorized) {
        setSupervisorError(res.detail || 'Clave de supervisor incorrecta.');
        return;
      }
      setShowSupervisorModal(false);
      await executeSaleSubmission(res.supervisor_id);
    } finally {
      setVerifyingSup(false);
    }
  };

  // Share Digital Receipt
  const handleShareReceipt = async () => {
    if (!receiptData) return;
    const secLine = formatSecondaries(receiptData.total);
    const lines = [
      `*Comprobante #${receiptData.invoice_number}*`,
      `Cliente: ${receiptData.client_name}`,
      `Fecha: ${receiptData.createdAt}`,
      '',
      ...receiptData.items.map(
        (it: any) => `• ${it.quantity}x ${it.product_name} — ${formatBase(it.total_price_usd)}`
      ),
      '',
      `*Total: ${formatBase(receiptData.total)}*${secLine ? ` (${secLine})` : ''}`,
    ];
    const text = lines.join('\n');
    if (navigator.share) {
      try {
        await navigator.share({ title: `Comprobante ${receiptData.invoice_number}`, text });
        return;
      } catch {}
    }
    window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noopener,noreferrer');
  };

  // Helper icon for payment method grid
  const renderMethodIcon = (pm: PaymentMethod) => {
    const code = (pm.code || '').toUpperCase();
    if (code.includes('PAGO_MOVIL')) return <Smartphone className="w-6 h-6 text-purple-400" />;
    if (code.includes('EFECTIVO') || code.includes('CASH')) return <Banknote className="w-6 h-6 text-emerald-400" />;
    if (code.includes('TRANSFER')) return <Building2 className="w-6 h-6 text-sky-400" />;
    if (code.includes('DEBIT') || code.includes('PUNTO') || code.includes('CREDIT'))
      return <CreditCard className="w-6 h-6 text-pink-400" />;
    return <Banknote className="w-6 h-6 text-[#FF7315]" />;
  };

  // Change cash warning check
  const changeFractionWarning = useMemo(() => {
    if (paymentCalc.changeBase <= 0) return null;
    if (changeMethod === 'CASH_USD') {
      const chgUsd = convertTo(paymentCalc.changeBase, 'USD');
      const minBill = Math.min(...(cashDenoms.USD.length ? cashDenoms.USD : [1]));
      if (chgUsd < minBill || Math.abs(chgUsd - Math.round(chgUsd)) > 0.01) {
        return 'El vuelto tiene fracción menor al billete mínimo en USD. Te recomendamos entregarlo en Bolívares o Pago Móvil.';
      }
      if (activeSession && chgUsd > Number(activeSession.expected_cash_usd || 0)) {
        return 'La caja podría no tener suficiente efectivo USD para este vuelto. Sugerencia: usar Pago Móvil.';
      }
    }
    if (changeMethod === 'CASH_COP') {
      const chgCop = convertTo(paymentCalc.changeBase, 'COP');
      const minBill = Math.min(...(cashDenoms.COP.length ? cashDenoms.COP : [2000]));
      if (chgCop < minBill) {
        return 'El vuelto es menor al billete mínimo en COP. Te recomendamos entregarlo en Bolívares o Pago Móvil.';
      }
    }
    return null;
  }, [paymentCalc.changeBase, changeMethod, cashDenoms, activeSession, convertTo]);

  return (
    <div className="w-full max-w-4xl mx-auto pb-8 relative">
      {/* Floating Toast */}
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

      {!loading && !mobileRegister ? (
        <div className="max-w-md mx-auto my-12 rounded-2xl bg-[#121214] border border-white/[0.08] p-6 text-center space-y-3">
          <div className="w-12 h-12 rounded-2xl bg-[#FF7315]/15 text-[#FF7315] flex items-center justify-center mx-auto">
            <Lock className="w-6 h-6" />
          </div>
          <h2 className="text-base font-bold text-white">Caja Mobile sin acceso</h2>
          <p className="text-xs text-slate-400">
            Tu usuario no tiene una Caja Mobile activa asignada. Pide al dueño autorizarte desde Sucursales.
          </p>
        </div>
      ) : null}

      {/* =================================================================
          PASO 1: CATÁLOGO Y CARRITO (DISPOSICIÓN MOBILE-FIRST)
      ================================================================= */}
      {mobileRegister && step === 'catalog' && (
        <div className="space-y-3">
          {/* Search Bar + Mobile Camera Barcode Scanner */}
          <div className="flex items-center gap-2">
            <div className="relative flex-1 bg-slate-900 border border-slate-800 rounded-xl flex items-center px-3 min-h-[44px] focus-within:border-[#FF7315]">
              <Search className="w-4 h-4 text-slate-500 mr-2 shrink-0" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Buscar producto o código..."
                className="w-full bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
              />
              {search && (
                <button
                  type="button"
                  onClick={() => setSearch('')}
                  className="p-1.5 text-slate-500 hover:text-slate-200"
                >
                  <X className="w-4 h-4" />
                </button>
              )}
            </div>

            <button
              type="button"
              onClick={() => setShowScanner(true)}
              aria-label="Escanear código con cámara"
              className="min-w-[44px] min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 hover:border-[#FF7315]/50 text-[#FF7315] flex items-center justify-center shrink-0 active:scale-95 transition"
            >
              <Camera className="w-5 h-5" />
            </button>
          </div>

          {/* Ticket & Client Header Banner (Matches Reference Image) */}
          <div className="rounded-2xl bg-gradient-to-r from-[#FF7315] to-[#E05A00] p-3.5 text-white shadow-lg space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => setShowClientSheet(true)}
                className="text-left min-w-0 flex-1"
              >
                <div className="text-sm font-bold leading-tight">Ticket #{ticketNum}</div>
                <div className="text-xs text-white/90 truncate mt-0.5 flex items-center gap-1">
                  <UserIcon className="w-3.5 h-3.5 shrink-0" />
                  <span className="truncate">
                    Cliente: {selectedClient ? selectedClient.name : 'Toca para seleccionar'}
                  </span>
                </div>
              </button>

              <div className="text-right shrink-0">
                <div className="text-base font-bold font-mono leading-tight">
                  {formatBase(cartSummary.total)}
                </div>
                {formatSecondaries(cartSummary.total) && (
                  <div className="text-[11px] font-mono text-white/90 truncate max-w-[140px]">
                    {formatSecondaries(cartSummary.total)}
                  </div>
                )}
              </div>
            </div>

            {/* Quick Session + Held Sales Pills */}
            <div className="flex items-center justify-between gap-2 pt-2 border-t border-white/20 text-[11px]">
              {activeSession ? (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-black/20 font-medium">
                  <span className="w-2 h-2 rounded-full bg-emerald-400" />
                  <span>Caja abierta</span>
                </span>
              ) : (
                <button
                  type="button"
                  onClick={() => setShowOpenSessionModal(true)}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-black/30 hover:bg-black/40 font-semibold"
                >
                  <Lock className="w-3 h-3" />
                  <span>Abrir caja</span>
                </button>
              )}

              <button
                type="button"
                onClick={() => {
                  setShowHeldSheet(true);
                  refreshHeldSales();
                }}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-black/20 hover:bg-black/30 font-semibold"
              >
                <Clock className="w-3.5 h-3.5" />
                <span>En Espera ({heldSales.length})</span>
              </button>
            </div>
          </div>

          {/* Horizontal Categories */}
          {categories.length > 2 && (
            <div className="flex items-center gap-1.5 overflow-x-auto pb-1 no-scrollbar">
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setSelectedCategory(cat)}
                  className={`px-3 py-1.5 rounded-full text-xs font-medium whitespace-nowrap border transition ${
                    selectedCategory === cat
                      ? 'bg-[#FF7315]/15 border-[#FF7315]/50 text-[#FF9248]'
                      : 'bg-slate-900 border-slate-800 text-slate-400'
                  }`}
                >
                  {cat === 'ALL' ? 'Todos' : cat}
                </button>
              ))}
            </div>
          )}

          {/* Responsive Product Grid (2 cols mobile, 3 tablet, 4 desktop) */}
          {loading ? (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
              {[1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
                <div key={i} className="h-44 rounded-2xl bg-slate-900 border border-slate-800 animate-pulse" />
              ))}
            </div>
          ) : filteredProducts.length === 0 ? (
            <div className="py-14 text-center rounded-2xl bg-slate-900 border border-slate-800 text-xs text-slate-400">
              No se encontraron productos.
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
              {filteredProducts.map((p) => {
                const inCartQty = cart.find((c) => c.product.id === p.id)?.quantity || 0;
                const isService = p.product_type === 'service';
                const outOfStock = !isService && (p.current_stock || 0) <= 0;
                const { price, isWholesale } = getEffectiveUnitPrice(p, Math.max(1, inCartQty));
                const sec = formatSecondaries(price);
                const imgUrl = p.image_url && !p.image_url.startsWith('blob:') ? resolveImageUrl(p.image_url, 'thumb') : null;

                return (
                  <button
                    key={p.id}
                    type="button"
                    disabled={outOfStock}
                    onClick={() => addToCart(p)}
                    className={`text-left rounded-2xl bg-[#121214] border p-2.5 flex flex-col justify-between transition active:scale-[0.98] relative ${
                      inCartQty > 0
                        ? 'border-[#FF7315] ring-1 ring-[#FF7315]/30'
                        : 'border-white/[0.08] hover:border-white/20'
                    } ${outOfStock ? 'opacity-45 cursor-not-allowed' : ''}`}
                  >
                    {/* Stock Badge Top-Right */}
                    <span
                      className={`absolute top-2 right-2 z-10 px-2 py-0.5 rounded-full text-[10px] font-bold font-mono ${
                        outOfStock
                          ? 'bg-rose-500/80 text-white'
                          : isService
                          ? 'bg-purple-500/80 text-white'
                          : 'bg-[#FF7315] text-white'
                      }`}
                    >
                      {isService ? '∞' : p.current_stock}
                    </span>

                    {inCartQty > 0 && (
                      <span className="absolute top-2 left-2 z-10 px-2 py-0.5 rounded-full bg-emerald-500 text-slate-950 text-[10px] font-black font-mono">
                        x{inCartQty}
                      </span>
                    )}

                    {/* Product Image */}
                    <div className="h-24 w-full rounded-xl bg-slate-950/80 flex items-center justify-center overflow-hidden mb-2">
                      {imgUrl ? (
                        <img src={imgUrl} alt={p.name} loading="lazy" className="w-full h-full object-cover" />
                      ) : (
                        <Package className="w-8 h-8 text-slate-700" />
                      )}
                    </div>

                    <div>
                      <div className="text-xs font-semibold text-white line-clamp-2 leading-snug min-h-[2rem]">
                        {p.name}
                      </div>
                      <div className="mt-1 flex items-baseline gap-1 flex-wrap">
                        <span className="text-sm font-bold font-mono text-white">{formatBase(price)}</span>
                        {isWholesale && (
                          <span className="text-[9px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-400 font-semibold">
                            Mayor
                          </span>
                        )}
                      </div>
                      {sec && (
                        <div className="text-[10px] font-mono text-slate-400 truncate mt-0.5">{sec}</div>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {/* Sticky Bottom Cart Action Bar (Centered across Mobile & Desktop) */}
          <div className="sticky bottom-3 md:bottom-4 z-30 mt-4 w-full max-w-2xl mx-auto">
            <div className="rounded-2xl bg-[#161618]/95 backdrop-blur-xl border border-white/15 p-2.5 shadow-2xl flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => setShowCartSheet(true)}
                className="flex items-center gap-2.5 min-h-[44px] px-2 text-left min-w-0 flex-1"
              >
                <div className="w-9 h-9 rounded-xl bg-[#FF7315]/15 text-[#FF7315] flex items-center justify-center shrink-0">
                  <ShoppingCart className="w-4 h-4" />
                </div>
                <div className="min-w-0">
                  <div className="text-xs font-bold text-white truncate">
                    Ver Carrito ({cartSummary.itemCount} {cartSummary.itemCount === 1 ? 'item' : 'items'})
                  </div>
                  <div className="text-[11px] font-mono text-slate-400 truncate">
                    Total: {formatBase(cartSummary.total)}
                    {formatSecondaries(cartSummary.total) ? ` / ${formatSecondaries(cartSummary.total)}` : ''}
                  </div>
                </div>
              </button>

              <button
                type="button"
                onClick={handleGoToMethods}
                disabled={cart.length === 0 || !activeSession}
                className="min-h-[44px] px-5 rounded-xl bg-[#FF7315] hover:bg-[#e5630c] disabled:bg-slate-800 disabled:text-slate-500 text-white font-bold text-xs tracking-wide uppercase transition shrink-0"
              >
                {!activeSession ? 'Abrir caja primero' : 'COBRAR'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* =================================================================
          PASO 2: SELECCIÓN DE MÉTODOS DE PAGO (GRID 3 COLUMNAS)
      ================================================================= */}
      {mobileRegister && step === 'methods' && (
        <div className="space-y-4 max-w-xl mx-auto">
          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => setStep('catalog')}
              className="min-w-[44px] min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 flex items-center justify-center text-slate-200"
            >
              <ArrowLeft className="w-5 h-5" />
            </button>
            <h2 className="text-base font-bold text-white">Seleccionar Métodos de Pago</h2>
            <button
              type="button"
              onClick={() => setStep('catalog')}
              className="min-w-[44px] min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 flex items-center justify-center text-slate-400"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Total a Pagar Hero */}
          <div className="rounded-2xl bg-gradient-to-r from-[#FF7315] to-[#E05A00] p-4 text-white shadow-lg">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-white/80">
              TOTAL A PAGAR:
            </div>
            <div className="flex flex-wrap items-baseline gap-2 mt-1">
              <span className="text-2xl font-black font-mono">{formatBase(cartSummary.total)}</span>
              {formatSecondaries(cartSummary.total) && (
                <span className="text-sm font-mono text-white/90">
                  · {formatSecondaries(cartSummary.total)}
                </span>
              )}
            </div>
          </div>

          {/* 3-Column Payment Methods Touch Grid */}
          {filteredPaymentMethods.length === 0 ? (
            <div className="rounded-2xl bg-[#121214] border border-white/[0.08] p-8 text-center text-xs text-slate-400">
              No hay métodos de pago activos configurados para esta caja. Actívalos en Métodos de Pago o en Sucursales.
            </div>
          ) : (
          <div className="grid grid-cols-3 gap-2.5">
            {filteredPaymentMethods.map((pm) => {
              const selected = selectedMethodIds.includes(pm.id);
              return (
                <button
                  key={pm.id}
                  type="button"
                  onClick={() => toggleSelectMethod(pm.id)}
                  className={`min-h-[104px] rounded-2xl p-3 border flex flex-col items-center justify-center gap-2 text-center transition active:scale-95 ${
                    selected
                      ? 'bg-[#FF7315]/15 border-[#FF7315] ring-1 ring-[#FF7315]/40'
                      : 'bg-[#121214] border-white/[0.08] hover:border-white/20'
                  }`}
                >
                  {renderMethodIcon(pm)}
                  <span className="text-xs font-semibold text-white leading-tight line-clamp-2">
                    {pm.name}
                  </span>
                  <span className="px-2 py-0.5 rounded-md bg-white/[0.06] text-[10px] font-mono text-slate-300">
                    {pm.currency}
                  </span>
                </button>
              );
            })}
          </div>
          )}

          {/* Footer Buttons */}
          <div className="grid grid-cols-2 gap-3 pt-2">
            <button
              type="button"
              onClick={() => setStep('catalog')}
              className="min-h-[48px] rounded-xl bg-slate-900 border border-slate-800 text-slate-200 font-bold text-xs uppercase"
            >
              CANCELAR
            </button>
            <button
              type="button"
              onClick={handleAcceptMethods}
              disabled={selectedMethodIds.length === 0}
              className="min-h-[48px] rounded-xl bg-[#FF7315] hover:bg-[#e5630c] disabled:opacity-40 text-white font-bold text-xs uppercase"
            >
              ACEPTAR
            </button>
          </div>
        </div>
      )}

      {/* =================================================================
          PASO 3: TOTALIZADOR DE PAGOS Y PROCESAR VENTA
      ================================================================= */}
      {mobileRegister && step === 'totals' && (
        <div className="space-y-4 max-w-xl mx-auto">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setStep('methods')}
              className="min-w-[44px] min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 flex items-center justify-center text-slate-200"
            >
              <ArrowLeft className="w-5 h-5" />
            </button>
            <h2 className="text-base font-bold text-white">Totalizador de Pagos</h2>
          </div>

          {/* Total a Pagar Hero */}
          <div className="rounded-2xl bg-gradient-to-r from-[#FF7315] to-[#E05A00] p-4 text-white shadow-lg">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-white/80">
              TOTAL A PAGAR:
            </div>
            <div className="flex flex-wrap items-baseline gap-2 mt-1">
              <span className="text-2xl font-black font-mono">{formatBase(cartSummary.total)}</span>
              {formatSecondaries(cartSummary.total) && (
                <span className="text-sm font-mono text-white/90">
                  · {formatSecondaries(cartSummary.total)}
                </span>
              )}
            </div>
          </div>

          {/* Payment Entry Cards */}
          <div className="space-y-3">
            {paymentEntries.map((entry, idx) => {
              const curr = (entry.method.currency || 'VES').toUpperCase() as CurrencyCode;
              const isCash = isCashMethod(entry.method);
              const needsRef = entry.method.is_digital || entry.method.requires_reference;
              const showSerial = isCash && curr === 'USD' && (parseFloat(entry.amount) || 0) >= 50;

              return (
                <div
                  key={entry.method.id}
                  className="rounded-2xl bg-[#121214] border border-white/[0.08] p-4 space-y-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {renderMethodIcon(entry.method)}
                      <span className="text-sm font-bold text-white">{entry.method.name}</span>
                      <span className="px-2 py-0.5 rounded bg-white/[0.06] text-[10px] font-mono text-slate-300">
                        {curr}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleCompleteEntry(idx)}
                      className="px-2.5 py-1 rounded-lg bg-[#FF7315]/15 border border-[#FF7315]/30 text-[#FF9248] text-[11px] font-semibold min-h-[32px]"
                    >
                      Completar
                    </button>
                  </div>

                  {/* Amount Input with native mobile keyboard */}
                  <div className="relative">
                    <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-xs font-bold text-slate-400">
                      {CURRENCIES[curr].symbol}
                    </span>
                    <input
                      type="number"
                      inputMode={isCash && (curr === 'USD' || curr === 'COP') ? 'numeric' : 'decimal'}
                      step={isCash && (curr === 'USD' || curr === 'COP') ? '1' : '0.01'}
                      min="0"
                      value={entry.amount}
                      onChange={(e) => {
                        let v = e.target.value;
                        if (isCash && (curr === 'USD' || curr === 'COP')) {
                          v = v.replace(/[^\d]/g, '');
                        }
                        setPaymentEntries((prev) =>
                          prev.map((item, i) => (i === idx ? { ...item, amount: v } : item))
                        );
                      }}
                      placeholder="0"
                      className="w-full min-h-[46px] pl-12 pr-4 rounded-xl bg-slate-950 border border-slate-700 text-right text-lg font-mono font-bold text-white focus:outline-none focus:border-[#FF7315]"
                    />
                  </div>

                  {/* Reference + Note for Digital Methods */}
                  {needsRef && (
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        type="text"
                        inputMode="numeric"
                        value={entry.reference}
                        onChange={(e) =>
                          setPaymentEntries((prev) =>
                            prev.map((item, i) => (i === idx ? { ...item, reference: e.target.value } : item))
                          )
                        }
                        placeholder="Referencia *"
                        className="min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-700 text-xs font-mono text-white focus:outline-none focus:border-[#FF7315]"
                      />
                      <input
                        type="text"
                        value={entry.note}
                        onChange={(e) =>
                          setPaymentEntries((prev) =>
                            prev.map((item, i) => (i === idx ? { ...item, note: e.target.value } : item))
                          )
                        }
                        placeholder="Nota"
                        className="min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-200 focus:outline-none focus:border-[#FF7315]"
                      />
                    </div>
                  )}

                  {/* Optional Bill Serial when CASH_USD >= 50 */}
                  {showSerial && (
                    <input
                      type="text"
                      value={entry.billSerial}
                      onChange={(e) =>
                        setPaymentEntries((prev) =>
                          prev.map((item, i) => (i === idx ? { ...item, billSerial: e.target.value } : item))
                        )
                      }
                      placeholder="Serial del billete (opcional)"
                      className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-xs font-mono text-slate-200 focus:outline-none focus:border-[#FF7315]"
                    />
                  )}
                </div>
              );
            })}

            {creditAmountBase > 0 && (
              <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-3 flex items-center justify-between text-xs text-amber-200">
                <span>Crédito / Fiar ({selectedClient?.name})</span>
                <span className="font-mono font-bold">{formatBase(creditAmountBase)}</span>
              </div>
            )}
          </div>

          {/* Live Summary & Cross-Currency Change */}
          <div className="rounded-2xl bg-[#121214] border border-white/[0.08] p-4 space-y-2.5 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Total Pagado:</span>
              <span className="font-mono font-bold text-white text-sm">
                {formatBase(paymentCalc.paidInBase)}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Falta por cobrar:</span>
              <span className="font-mono font-bold text-[#FF9248] text-sm">
                {formatBase(paymentCalc.remaining)}
              </span>
            </div>

            {paymentCalc.changeBase > 0 && (
              <div className="pt-2.5 border-t border-white/[0.08] space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-emerald-400 font-semibold">Vuelto a entregar:</span>
                  <div className="text-right font-mono">
                    <div className="text-sm font-bold text-emerald-400">
                      {formatBase(paymentCalc.changeBase)}
                    </div>
                    {formatSecondaries(paymentCalc.changeBase) && (
                      <div className="text-[11px] text-slate-400">
                        {formatSecondaries(paymentCalc.changeBase)}
                      </div>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
                  {(
                    [
                      { id: 'CASH_USD', label: 'Efectivo USD', show: activeCurrencies.includes('USD') },
                      { id: 'CASH_VES', label: 'Efectivo Bs', show: activeCurrencies.includes('VES') },
                      { id: 'CASH_COP', label: 'Efectivo COP', show: activeCurrencies.includes('COP') },
                      { id: 'PAGO_MOVIL', label: 'Pago Móvil', show: activeCurrencies.includes('VES') },
                    ] as const
                  )
                    .filter((o) => o.show)
                    .map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setChangeMethod(opt.id)}
                        className={`min-h-[38px] px-2 rounded-lg border text-[11px] font-semibold transition ${
                          changeMethod === opt.id
                            ? 'bg-emerald-500/20 border-emerald-400 text-emerald-300'
                            : 'bg-slate-950 border-slate-800 text-slate-400'
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                </div>

                {changeFractionWarning && (
                  <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-[11px] text-amber-300">
                    {changeFractionWarning}
                  </div>
                )}
              </div>
            )}

            {paymentCalc.isComplete && (
              <div className="mt-2 p-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-emerald-300 text-xs font-medium flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                <span>Pago completo. Listo para procesar.</span>
              </div>
            )}
          </div>

          {/* Limpiar / Fiar / Cancelar Row */}
          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              onClick={handleClearPayments}
              className="min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 text-slate-300 font-semibold text-xs"
            >
              Limpiar
            </button>
            <button
              type="button"
              onClick={handleApplyFiar}
              className="min-h-[44px] rounded-xl bg-amber-500/10 border border-amber-500/35 text-amber-300 font-semibold text-xs"
            >
              Fiar
            </button>
            <button
              type="button"
              onClick={() => setStep('catalog')}
              className="min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 text-slate-300 font-semibold text-xs"
            >
              Cancelar
            </button>
          </div>

          {/* Primary CTA: PROCESAR VENTA */}
          <button
            type="button"
            disabled={!paymentCalc.isComplete || processingSale}
            onClick={handleProcessSaleClick}
            className="w-full min-h-[50px] rounded-2xl bg-[#FF7315] hover:bg-[#e5630c] disabled:opacity-40 text-white font-bold text-sm tracking-wide uppercase shadow-lg shadow-[#FF7315]/20 transition"
          >
            {processingSale ? 'Procesando...' : 'PROCESAR VENTA'}
          </button>
        </div>
      )}

      {/* =================================================================
          BOTTOM SHEET: CARRITO ACTUAL
      ================================================================= */}
      {showCartSheet && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
          <div className="w-full max-w-lg bg-[#121214] border-t sm:border border-white/10 rounded-t-3xl sm:rounded-2xl p-5 max-h-[85vh] flex flex-col space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-white">Carrito ({cartSummary.itemCount})</h3>
              <button
                type="button"
                onClick={() => setShowCartSheet(false)}
                className="p-2 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto space-y-2.5">
              {cart.length === 0 ? (
                <p className="text-center py-8 text-xs text-slate-500">El carrito está vacío.</p>
              ) : (
                cart.map((item) => {
                  const { price, isWholesale } = getEffectiveUnitPrice(item.product, item.quantity);
                  return (
                    <div
                      key={item.product.id}
                      className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="text-xs font-semibold text-white truncate">{item.product.name}</div>
                        <div className="text-[11px] font-mono text-slate-400">
                          {formatBase(price)} {isWholesale ? '· Mayor' : ''}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          onClick={() => updateCartQty(item.product.id, -1)}
                          className="w-9 h-9 rounded-lg bg-slate-900 border border-slate-700 flex items-center justify-center text-white"
                        >
                          <Minus className="w-4 h-4" />
                        </button>
                        <span className="w-7 text-center font-mono text-sm font-bold text-white">
                          {item.quantity}
                        </span>
                        <button
                          type="button"
                          onClick={() => updateCartQty(item.product.id, 1)}
                          className="w-9 h-9 rounded-lg bg-slate-900 border border-slate-700 flex items-center justify-center text-white"
                        >
                          <Plus className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            {cart.length > 0 && (
              <div className="pt-3 border-t border-white/10 space-y-2.5">
                <div className="flex justify-between text-xs text-slate-400">
                  <span>Subtotal</span>
                  <span className="font-mono text-slate-200">{formatBase(cartSummary.subtotal)}</span>
                </div>
                {cartSummary.taxAmount > 0 && (
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>IVA</span>
                    <span className="font-mono text-slate-200">{formatBase(cartSummary.taxAmount)}</span>
                  </div>
                )}
                <div className="flex justify-between text-sm font-bold text-white">
                  <span>Total</span>
                  <span className="font-mono">{formatBase(cartSummary.total)}</span>
                </div>

                <div className="grid grid-cols-2 gap-2 pt-1">
                  <button
                    type="button"
                    disabled={holdingSale}
                    onClick={handlePauseToHeld}
                    className="min-h-[44px] rounded-xl bg-amber-500/15 border border-amber-500/35 text-amber-300 text-xs font-semibold flex items-center justify-center gap-1.5"
                  >
                    <PauseCircle className="w-4 h-4" />
                    <span>{holdingSale ? 'Enviando...' : 'Poner en Espera'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmClearModal(true)}
                    className="min-h-[44px] rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-400 text-xs font-semibold flex items-center justify-center gap-1.5"
                  >
                    <Trash2 className="w-4 h-4" />
                    <span>Vaciar carrito</span>
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* =================================================================
          MODAL DE CONFIRMACIÓN PROPIO (NUNCA window.confirm)
      ================================================================= */}
      {confirmClearModal && (
        <div className="fixed inset-0 z-[60] bg-black/80 flex items-center justify-center p-4">
          <div className="w-full max-w-sm rounded-2xl bg-[#121214] border border-white/10 p-5 space-y-4">
            <h4 className="text-sm font-bold text-white">¿Cancelar venta en curso?</h4>
            <p className="text-xs text-slate-400">Se vaciarán los productos del carrito actual.</p>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setConfirmClearModal(false)}
                className="min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 text-slate-200 text-xs font-semibold"
              >
                Volver
              </button>
              <button
                type="button"
                onClick={() => {
                  setCart([]);
                  setConfirmClearModal(false);
                  setShowCartSheet(false);
                }}
                className="min-h-[44px] rounded-xl bg-rose-600 text-white text-xs font-bold"
              >
                Sí, vaciar
              </button>
            </div>
          </div>
        </div>
      )}

      {/* =================================================================
          BOTTOM SHEET: CLIENTE + REGISTRO RÁPIDO
      ================================================================= */}
      {showClientSheet && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
          <div className="w-full max-w-lg bg-[#121214] border-t sm:border border-white/10 rounded-t-3xl sm:rounded-2xl p-5 max-h-[85vh] flex flex-col space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-white">
                {showQuickCreateClient ? 'Registro Rápido de Cliente' : 'Seleccionar Cliente'}
              </h3>
              <button
                type="button"
                onClick={() => {
                  setShowClientSheet(false);
                  setShowQuickCreateClient(false);
                }}
                className="p-2 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {!showQuickCreateClient ? (
              <>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={clientSearch}
                    onChange={(e) => setClientSearch(e.target.value)}
                    placeholder="Cédula, RIF o nombre..."
                    className="flex-1 min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white focus:outline-none focus:border-[#FF7315]"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      setQcIdNumber(clientSearch.trim());
                      setShowQuickCreateClient(true);
                    }}
                    className="min-h-[44px] px-3 rounded-xl bg-[#FF7315] text-white text-xs font-bold flex items-center gap-1 shrink-0"
                  >
                    <UserPlus className="w-4 h-4" />
                    <span>Nuevo</span>
                  </button>
                </div>

                <div className="flex-1 overflow-y-auto space-y-2">
                  {clients
                    .filter((c) => {
                      const q = clientSearch.trim().toLowerCase();
                      if (!q) return true;
                      return (
                        c.name.toLowerCase().includes(q) ||
                        c.identification_number.toLowerCase().includes(q)
                      );
                    })
                    .slice(0, 25)
                    .map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => {
                          setSelectedClient(c);
                          setShowClientSheet(false);
                        }}
                        className="w-full text-left p-3 rounded-xl bg-slate-950 border border-slate-800 hover:border-[#FF7315]/50 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <div className="text-xs font-semibold text-white truncate">{c.name}</div>
                          <div className="text-[11px] font-mono text-slate-400">
                            {c.identification_type}-{c.identification_number}
                          </div>
                        </div>
                        <div className="text-right text-[10px] font-mono shrink-0">
                          <div className="text-slate-400">Límite: ${Number(c.credit_limit || 0).toFixed(2)}</div>
                          {Number(c.current_debt || 0) > 0 && (
                            <div className="text-rose-400 font-bold">
                              Deuda: ${Number(c.current_debt).toFixed(2)}
                            </div>
                          )}
                        </div>
                      </button>
                    ))}
                </div>
              </>
            ) : (
              <form onSubmit={handleQuickCreateClient} className="space-y-3 text-xs">
                <div className="grid grid-cols-3 gap-2">
                  <select
                    value={qcIdType}
                    onChange={(e) => setQcIdType(e.target.value)}
                    className="min-h-[44px] px-2 rounded-xl bg-slate-950 border border-slate-800 text-white"
                  >
                    <option value="CI">CI</option>
                    <option value="RIF">RIF</option>
                    <option value="Pasaporte">Pasaporte</option>
                  </select>
                  <input
                    type="text"
                    required
                    value={qcIdNumber}
                    onChange={(e) => setQcIdNumber(e.target.value)}
                    placeholder="Número *"
                    className="col-span-2 min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-white font-mono"
                  />
                </div>
                <input
                  type="text"
                  required
                  value={qcName}
                  onChange={(e) => setQcName(e.target.value)}
                  placeholder="Nombre completo *"
                  className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-white"
                />
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="tel"
                    value={qcPhone}
                    onChange={(e) => setQcPhone(e.target.value)}
                    placeholder="Teléfono (0414...)"
                    className="min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-white"
                  />
                  <input
                    type="number"
                    min="0"
                    max={maxCreditLimit}
                    step="1"
                    value={qcCredit}
                    onChange={(e) => setQcCredit(e.target.value)}
                    placeholder={`Crédito máx $${maxCreditLimit}`}
                    className="min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-white font-mono"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setShowQuickCreateClient(false)}
                    className="min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 text-slate-300 font-semibold"
                  >
                    Volver
                  </button>
                  <button
                    type="submit"
                    disabled={savingClient}
                    className="min-h-[44px] rounded-xl bg-[#FF7315] text-white font-bold"
                  >
                    {savingClient ? 'Guardando...' : 'Guardar Cliente'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* =================================================================
          BOTTOM SHEET: VENTAS EN ESPERA COMPARTIDAS
      ================================================================= */}
      {showHeldSheet && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
          <div className="w-full max-w-lg bg-[#121214] border-t sm:border border-white/10 rounded-t-3xl sm:rounded-2xl p-5 max-h-[85vh] flex flex-col space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <h3 className="text-base font-bold text-white">Ventas en Espera</h3>
                <button
                  type="button"
                  onClick={refreshHeldSales}
                  className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-300"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${loadingHeld ? 'animate-spin' : ''}`} />
                </button>
              </div>
              <button
                type="button"
                onClick={() => setShowHeldSheet(false)}
                className="p-2 text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto space-y-2.5">
              {heldSales.length === 0 ? (
                <p className="text-center py-8 text-xs text-slate-500">No hay ventas en espera.</p>
              ) : (
                heldSales.map((hs) => (
                  <div
                    key={hs.id}
                    className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-bold text-white">{hs.name}</div>
                        <div className="text-[11px] text-slate-400">
                          {hs.origin_register_name || 'Caja'} · {hs.item_count} items
                        </div>
                      </div>
                      <span className="font-mono text-sm font-bold text-[#FF9248]">
                        {formatBase(Number(hs.total_usd || 0))}
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => handleClaimHeldSale(hs)}
                        className="min-h-[40px] rounded-xl bg-[#FF7315] text-white text-xs font-bold"
                      >
                        Retomar
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDiscardHeldSale(hs.id)}
                        className="min-h-[40px] rounded-xl bg-slate-900 border border-slate-800 text-rose-400 text-xs font-semibold"
                      >
                        Descartar
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      {/* =================================================================
          MODAL: ESCÁNER DE CÁMARA MÓVIL
      ================================================================= */}
      {showScanner && (
        <div className="fixed inset-0 z-50 bg-black/85 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-[#121214] border border-white/10 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-white">Escanear código de barras</h4>
              <button type="button" onClick={() => setShowScanner(false)} className="p-1 text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="relative rounded-xl overflow-hidden bg-black aspect-video flex items-center justify-center">
              <video ref={videoRef} playsInline muted className="w-full h-full object-cover" />
              <div className="absolute inset-x-8 top-1/2 -translate-y-1/2 h-0.5 bg-[#FF7315] shadow-[0_0_8px_#FF7315]" />
            </div>
            {scannerError && <p className="text-[11px] text-amber-300">{scannerError}</p>}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleScannedCode(manualBarcode);
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={manualBarcode}
                onChange={(e) => setManualBarcode(e.target.value)}
                placeholder="Escribir código manualmente..."
                className="flex-1 min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-xs font-mono text-white"
              />
              <button
                type="submit"
                className="min-h-[44px] px-4 rounded-xl bg-[#FF7315] text-white text-xs font-bold"
              >
                Agregar
              </button>
            </form>
          </div>
        </div>
      )}

      {/* =================================================================
          MODAL: ABRIR CAJA
      ================================================================= */}
      {showOpenSessionModal && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
          <form
            onSubmit={handleOpenCashSession}
            className="w-full max-w-sm rounded-2xl bg-[#121214] border border-white/10 p-5 space-y-4 text-xs"
          >
            <h4 className="text-sm font-bold text-white">Abrir turno de caja</h4>
            {branches.length > 1 && (
              <div>
                <label className="block text-slate-400 mb-1">Sucursal</label>
                <select
                  value={selectedBranchId}
                  onChange={(e) => setSelectedBranchId(e.target.value)}
                  className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-white"
                >
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-slate-400 mb-1">Base USD ($)</label>
                <input
                  type="number"
                  inputMode="numeric"
                  min="0"
                  value={openingUsd}
                  onChange={(e) => setOpeningUsd(e.target.value)}
                  className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-white font-mono"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Base Bs</label>
                <input
                  type="number"
                  inputMode="decimal"
                  min="0"
                  value={openingBs}
                  onChange={(e) => setOpeningBs(e.target.value)}
                  className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-800 text-white font-mono"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setShowOpenSessionModal(false)}
                className="min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 text-slate-300 font-semibold"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={openingSession}
                className="min-h-[44px] rounded-xl bg-[#FF7315] text-white font-bold"
              >
                {openingSession ? 'Abriendo...' : 'Abrir caja'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* =================================================================
          MODAL: AUTORIZACIÓN DE SUPERVISOR (> $500 USD)
      ================================================================= */}
      {showSupervisorModal && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
          <form
            onSubmit={handleSupervisorConfirm}
            className="w-full max-w-sm rounded-2xl bg-[#121214] border border-white/10 p-5 space-y-4 text-xs"
          >
            <div className="flex items-center gap-2 text-amber-400">
              <ShieldCheck className="w-5 h-5" />
              <h4 className="text-sm font-bold text-white">Autorización de Supervisor</h4>
            </div>
            <p className="text-slate-400">
              Esta venta supera $500 USD. Ingresa la clave o código de un supervisor para continuar.
            </p>
            <input
              type="password"
              required
              value={supervisorPin}
              onChange={(e) => setSupervisorPin(e.target.value)}
              placeholder="Clave de supervisor"
              className="w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-700 text-white"
            />
            {supervisorError && <p className="text-rose-400 font-medium">{supervisorError}</p>}
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setShowSupervisorModal(false)}
                className="min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 text-slate-300 font-semibold"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={verifyingSup}
                className="min-h-[44px] rounded-xl bg-[#FF7315] text-white font-bold"
              >
                {verifyingSup ? 'Verificando...' : 'Autorizar'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* =================================================================
          MODAL: COMPROBANTE DIGITAL MÓVIL (POST-VENTA)
      ================================================================= */}
      {receiptData && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
          <div className="w-full max-w-sm rounded-2xl bg-[#121214] border border-white/10 p-5 space-y-4 text-xs">
            <div className="text-center space-y-1">
              <CheckCircle2 className="w-10 h-10 text-emerald-400 mx-auto" />
              <h4 className="text-base font-bold text-white">Venta Procesada</h4>
              <p className="font-mono text-slate-400">#{receiptData.invoice_number}</p>
              <p className="text-slate-500">{receiptData.createdAt}</p>
            </div>

            <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 space-y-1.5">
              <div className="text-slate-400">
                Cliente: <strong className="text-white">{receiptData.client_name}</strong>
              </div>
              <div className="border-t border-slate-800 pt-1.5 space-y-1 max-h-36 overflow-y-auto">
                {receiptData.items.map((it: any, i: number) => (
                  <div key={i} className="flex justify-between gap-2">
                    <span className="truncate text-slate-300">
                      {it.quantity}x {it.product_name}
                    </span>
                    <span className="font-mono text-white shrink-0">{formatBase(it.total_price_usd)}</span>
                  </div>
                ))}
              </div>
              <div className="border-t border-slate-800 pt-2 flex justify-between font-bold text-sm text-white">
                <span>Total</span>
                <span className="font-mono">{formatBase(receiptData.total)}</span>
              </div>
              {formatSecondaries(receiptData.total) && (
                <div className="text-right font-mono text-[11px] text-slate-400">
                  {formatSecondaries(receiptData.total)}
                </div>
              )}
              {receiptData.changeAmount > 0 && (
                <div className="flex justify-between text-emerald-400 pt-1">
                  <span>Vuelto</span>
                  <span className="font-mono font-bold">
                    {formatCurrencyValue(receiptData.changeAmount, receiptData.changeCurr)}
                  </span>
                </div>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={handleShareReceipt}
                className="min-h-[44px] rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold flex items-center justify-center gap-1.5"
              >
                <Share2 className="w-4 h-4" />
                <span>Compartir</span>
              </button>
              <button
                type="button"
                onClick={() => window.print()}
                className="min-h-[44px] rounded-xl bg-slate-900 border border-slate-800 text-slate-200 font-semibold flex items-center justify-center gap-1.5"
              >
                <Printer className="w-4 h-4" />
                <span>Imprimir</span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => setReceiptData(null)}
              className="w-full min-h-[44px] rounded-xl bg-[#FF7315] text-white font-bold"
            >
              Nueva Venta
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default PosPage;
