import React, { useState, useEffect } from 'react';
import { 
  Store, 
  LayoutGrid, 
  List, 
  Plus, 
  MapPin, 
  Monitor, 
  Users, 
  CheckCircle2, 
  Clock, 
  ShieldCheck, 
  Edit, 
  Trash2, 
  Power, 
  CreditCard, 
  Search, 
  X, 
  Smartphone, 
  Banknote, 
  ExternalLink,
  Sliders,
  DollarSign,
  Tv,
  ShieldAlert,
  KeyRound,
  RefreshCw,
  Info,
  ChevronDown,
  Map as MapIcon,
  Settings,
  Package,
  AlertTriangle,
  Phone,
  UserCheck
} from 'lucide-react';
import { api } from '../services/api';
import { Branch, CashRegister, User, CashSessionSyncItem, PaymentMethod, CashRegisterPairingRequest, ProductInventory } from '../types';
import { LocationMapPicker, MapMarkerItem } from '../components/LocationMapPicker';
import { LocationPickerModal } from '../components/LocationPickerModal';
import { useCurrency } from '../utils/currency';

export const BranchesPage: React.FC = () => {
  const { baseMeta, formatBase, formatSecondaries } = useCurrency();
  const [branches, setBranches] = useState<Branch[]>([]);
  const [cashRegisters, setCashRegisters] = useState<CashRegister[]>([]);
  const [availablePaymentMethods, setAvailablePaymentMethods] = useState<PaymentMethod[]>([]);

  const [users, setUsers] = useState<User[]>([]);
  const [cashSessions, setCashSessions] = useState<CashSessionSyncItem[]>([]);
  
  // Navigation and Filter States
  const [rightPanelView, setRightPanelView] = useState<'map' | 'list'>('list');
  const [searchQuery, setSearchQuery] = useState('');
  const [branchFilter, setBranchFilter] = useState('all');
  const [selectedBranchId, setSelectedBranchId] = useState<string>('');
  const [selectedOverviewMarkerId, setSelectedOverviewMarkerId] = useState<string | undefined>();
  const [branchSalesMap, setBranchSalesMap] = useState<Record<string, { usd: number; bs: number }>>({});
  const [exchangeRate, setExchangeRate] = useState<number>(0);
  const [detailBranchId, setDetailBranchId] = useState<string | null>(null);
  const [detailTab, setDetailTab] = useState<'registers' | 'inventory' | 'staff' | 'config'>('registers');
  const [inventoryProducts, setInventoryProducts] = useState<ProductInventory[]>([]);
  const [invSearch, setInvSearch] = useState('');
  const [invLowStockOnly, setInvLowStockOnly] = useState(false);

  // Modals
  const [showBranchModal, setShowBranchModal] = useState(false);
  const [editingBranch, setEditingBranch] = useState<Branch | null>(null);
  const [formBranchName, setFormBranchName] = useState('');
  const [formBranchAddress, setFormBranchAddress] = useState('');
  const [formBranchPhone, setFormBranchPhone] = useState('');
  const [formBranchManagerId, setFormBranchManagerId] = useState('');
  const [formBranchLat, setFormBranchLat] = useState('10.6417');
  const [formBranchLng, setFormBranchLng] = useState('-71.6125');
  const [showBranchLocationModal, setShowBranchLocationModal] = useState(false);

  const [showRegisterModal, setShowRegisterModal] = useState(false);
  const [editingRegister, setEditingRegister] = useState<CashRegister | null>(null);
  const [formRegName, setFormRegName] = useState('');
  const [formRegType, setFormRegType] = useState<'MOBILE' | 'DESKTOP'>('MOBILE');
  const [formRegBranchId, setFormRegBranchId] = useState('');
  const [formRegHardwareUuid, setFormRegHardwareUuid] = useState('');
  const [formRegMethods, setFormRegMethods] = useState<string[]>(['CASH_USD', 'CASH_BS', 'PAGO_MOVIL', 'DEBIT_CARD']);
  const [formRegUsers, setFormRegUsers] = useState<string[]>([]);
  const [formRegLat, setFormRegLat] = useState('10.6417');
  const [formRegLng, setFormRegLng] = useState('-71.6125');
  const [formRegLocationName, setFormRegLocationName] = useState('');

  // Cash Register Pairing (6 Dígitos) States
  const [showPairingModal, setShowPairingModal] = useState(false);
  const [pairingCodeInput, setPairingCodeInput] = useState('');
  const [pairingBranchId, setPairingBranchId] = useState('');
  const [pairingTerminalName, setPairingTerminalName] = useState('');
  const [isPairing, setIsPairing] = useState(false);

  const [auditModalRegister, setAuditModalRegister] = useState<CashRegister | null>(null);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    const [brs, regs, usrs, sess, pms, dashMetrics, inv] = await Promise.all([
      api.getBranches(),
      api.getCashRegisters(),
      api.getUsers(),
      api.getCashSessions(),
      api.getPaymentMethods(),
      api.getDashboardMetrics('all', 7).catch(() => null),
      api.getInventory().catch(() => [] as ProductInventory[])
    ]);
    setBranches(brs);
    setCashRegisters(regs);
    setUsers(usrs);
    setCashSessions(sess);
    setAvailablePaymentMethods(pms);
    setInventoryProducts(inv);
    if (brs.length > 0) {
      setFormRegBranchId(brs[0].id);
      setSelectedBranchId(prev => prev || brs[0].id);
    }
    if (dashMetrics) {
      if (dashMetrics.exchange_rate) setExchangeRate(dashMetrics.exchange_rate);
      const map: Record<string, { usd: number; bs: number }> = {};
      for (const bp of dashMetrics.branch_performance || []) {
        map[bp.id] = { usd: bp.today_sales_usd || 0, bs: bp.today_sales_bs || 0 };
      }
      setBranchSalesMap(map);
    }
  };


  // Branch Modal Handlers
  const handleOpenBranchModal = (branch?: Branch) => {
    if (branch) {
      setEditingBranch(branch);
      setFormBranchName(branch.name);
      setFormBranchAddress(branch.address);
      setFormBranchPhone(branch.phone || '');
      setFormBranchManagerId(branch.manager_user_id || '');
      setFormBranchLat((branch.latitude || 10.6417).toString());
      setFormBranchLng((branch.longitude || -71.6125).toString());
    } else {
      setEditingBranch(null);
      setFormBranchName('');
      setFormBranchAddress('');
      setFormBranchPhone('+58 414-');
      setFormBranchManagerId(users.length > 0 ? users[0].id : '');
      setFormBranchLat('');
      setFormBranchLng('');
      if (typeof navigator !== 'undefined' && navigator.geolocation) {
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            setFormBranchLat(pos.coords.latitude.toFixed(6));
            setFormBranchLng(pos.coords.longitude.toFixed(6));
          },
          () => {},
          { enableHighAccuracy: true, timeout: 8000 }
        );
      }
    }
    setShowBranchModal(true);
  };

  const handleSaveBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    const manager = users.find(u => u.id === formBranchManagerId);
    const branchPayload: Partial<Branch> = {
      name: formBranchName,
      address: formBranchAddress,
      phone: formBranchPhone,
      manager_user_id: formBranchManagerId,
      manager_name: manager?.full_name || 'Gerente General',
      latitude: parseFloat(formBranchLat) || 10.6417,
      longitude: parseFloat(formBranchLng) || -71.6125
    };

    if (editingBranch) {
      const updated = await api.updateBranch(editingBranch.id, branchPayload);
      setBranches(branches.map(b => b.id === updated.id ? updated : b));
    } else {
      const created = await api.createBranch(branchPayload);
      setBranches([...branches, created]);
    }
    setShowBranchModal(false);
  };

  const handleDeleteBranch = async (id: string) => {
    if (window.confirm('¿Estás seguro de que deseas eliminar esta sucursal? Todas sus cajas registradoras también serán dadas de baja.')) {
      await api.deleteBranch(id);
      setBranches(branches.filter(b => b.id !== id));
      setCashRegisters(cashRegisters.filter(r => r.branch_id !== id));
    }
  };

  // Cash Register Modal Handlers
  const handleOpenRegisterModal = (register?: CashRegister, defaultBranchId?: string) => {
    if (register) {
      setEditingRegister(register);
      setFormRegName(register.name);
      setFormRegType(register.register_type === 'MOBILE' ? 'MOBILE' : 'DESKTOP');
      setFormRegBranchId(register.branch_id);
      setFormRegHardwareUuid(register.hardware_uuid || '');
      setFormRegMethods(register.payment_methods || []);
      setFormRegUsers(register.allowed_user_ids || []);
      setFormRegLat((register.latitude || 10.6417).toString());
      setFormRegLng((register.longitude || -71.6125).toString());
      setFormRegLocationName(register.location_name || '');
    } else {
      setEditingRegister(null);
      const bId = defaultBranchId || (branches.length > 0 ? branches[0].id : 'branch-1');
      const bObj = branches.find(b => b.id === bId);
      setFormRegType('MOBILE');
      setFormRegName(`Caja Mobile 0${cashRegisters.length + 1}`);
      setFormRegBranchId(bId);
      setFormRegHardwareUuid(`MOBILE-POS-${Math.floor(1000 + Math.random() * 9000)}`);
      setFormRegMethods(availablePaymentMethods.filter(m => m.is_active).map(m => m.code));
      setFormRegUsers(users.slice(0, 2).map(u => u.id));
      setFormRegLat((bObj?.latitude || 10.6417).toString());
      setFormRegLng((bObj?.longitude || -71.6125).toString());
      setFormRegLocationName(bObj ? `${bObj.name} - Mostrador Principal` : 'Punto de Venta');
    }
    setShowRegisterModal(true);
  };

  const handleSaveRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    const parentBranch = branches.find(b => b.id === formRegBranchId);
    const resolvedLat = parentBranch?.latitude ?? (parseFloat(formRegLat) || undefined);
    const resolvedLng = parentBranch?.longitude ?? (parseFloat(formRegLng) || undefined);

    const payload: Partial<CashRegister> = {
      name: formRegName,
      register_type: formRegType,
      branch_id: formRegBranchId,
      hardware_uuid: formRegHardwareUuid,
      payment_methods: formRegMethods,
      allowed_user_ids: formRegUsers,
      latitude: resolvedLat,
      longitude: resolvedLng,
      location_name: formRegLocationName || (parentBranch ? `${parentBranch.name} - Mostrador Principal` : 'Punto de Venta')
    };

    if (editingRegister) {
      const updated = await api.updateCashRegister(editingRegister.id, payload);
      setCashRegisters(cashRegisters.map(r => r.id === updated.id ? updated : r));
    } else {
      const created = await api.createCashRegister(payload);
      setCashRegisters([...cashRegisters, created]);
    }
    
    // Refresh branch registers count
    const freshBrs = await api.getBranches();
    setBranches(freshBrs);
    setShowRegisterModal(false);
    window.dispatchEvent(new Event('xion:settings-updated'));
  };

  const handleDeleteRegister = async (id: string) => {
    if (window.confirm('¿Deseas eliminar esta terminal de caja registradora?')) {
      await api.deleteCashRegister(id);
      setCashRegisters(cashRegisters.filter(r => r.id !== id));
      const freshBrs = await api.getBranches();
      setBranches(freshBrs);
    }
  };

  const handleToggleRegisterStatus = async (id: string) => {
    const updated = await api.toggleCashRegisterStatus(id, 'Operador de Turno');
    setCashRegisters(cashRegisters.map(r => r.id === updated.id ? updated : r));
    window.dispatchEvent(new Event('xion:settings-updated'));
  };

  // Cash Register Pairing (6 Dígitos) Handlers
  const handleOpenPairingModal = () => {
    setPairingBranchId(branches[0]?.id || '');
    setPairingCodeInput('');
    setPairingTerminalName('');
    setShowPairingModal(true);
  };

  const handleApprovePairing = async (code: string, branchId?: string, name?: string) => {
    const cleanCode = code.replace(/\D/g, '').slice(0, 6);
    if (!cleanCode || cleanCode.length !== 6) {
      alert('Debes ingresar un código numérico exacto de 6 dígitos.');
      return;
    }
    setIsPairing(true);
    try {
      const targetBranch = branchId || pairingBranchId || branches[0]?.id || 'branch-1';
      const targetName = (name || pairingTerminalName || `Caja ${cleanCode}`).trim();
      const res = await api.approveCashRegisterRequest(cleanCode, targetBranch, targetName);

      setCashRegisters(prev => {
        const idx = prev.findIndex(r => r.id === res.cash_register.id);
        if (idx !== -1) {
          const updated = [...prev];
          updated[idx] = res.cash_register;
          return updated;
        }
        return [...prev, res.cash_register];
      });

      const freshBrs = await api.getBranches();
      setBranches(freshBrs);
      setShowPairingModal(false);
      setPairingCodeInput('');
      setPairingTerminalName('');
      alert(`¡Caja POS "${res.cash_register.name}" autorizada y vinculada con éxito!\n\nLa caja ya está conectada y lista para vender.`);
    } catch (err: any) {
      alert(err.message || 'Error al autorizar terminal POS. Verifica el código de 6 dígitos.');
    } finally {
      setIsPairing(false);
    }
  };

  const handleConfirmPairing = async (e: React.FormEvent) => {
    e.preventDefault();
    await handleApprovePairing(pairingCodeInput, pairingBranchId, pairingTerminalName);
  };

  const handleRevokeDevice = async (register: CashRegister) => {
    if (window.confirm(`¿Estás seguro de que deseas REVOCAR el acceso al equipo físico "${register.name}"?\n\nEsta caja quedará desconectada hasta volver a autorizarla.`)) {
      const revoked = await api.revokeTerminalDevice(register.id);
      setCashRegisters(cashRegisters.map(r => r.id === revoked.id ? revoked : r));
      alert(`Acceso revocado. La terminal física "${register.name}" ha sido desvinculada.`);
    }
  };

  // Toggle Payment Method in Register Form
  const toggleMethod = (methodCode: string) => {
    if (formRegMethods.includes(methodCode)) {
      setFormRegMethods(formRegMethods.filter(m => m !== methodCode));
    } else {
      setFormRegMethods([...formRegMethods, methodCode]);
    }
  };

  // Toggle Allowed User in Register Form
  const toggleUser = (userId: string) => {
    if (formRegUsers.includes(userId)) {
      setFormRegUsers(formRegUsers.filter(u => u !== userId));
    } else {
      setFormRegUsers([...formRegUsers, userId]);
    }
  };

  // Set Coordinate Preset
  const setCoordPreset = (lat: string, lng: string) => {
    setFormBranchLat(lat);
    setFormBranchLng(lng);
  };

  // KPIs
  const totalActiveBranches = branches.filter(b => b.is_active).length;
  const totalActiveRegisters = cashRegisters.filter(r => r.is_active).length;
  const openRegistersCount = cashRegisters.filter(r => r.status === 'OPEN').length;
  const todaySalesTotal = cashRegisters.reduce((sum, r) => sum + (r.today_sales_total || 0), 0);

  // All Markers for Google Maps View
  const allMarkers: MapMarkerItem[] = [
    ...branches.map(b => ({
      id: b.id,
      name: b.name,
      lat: b.latitude || 10.6417,
      lng: b.longitude || -71.6125,
      type: 'branch' as const,
      subtitle: b.address,
      status: b.is_active ? 'Activa' : 'Inactiva'
    })),
    ...cashRegisters.map(r => {
      const parentB = branches.find(b => b.id === r.branch_id);
      return {
        id: r.id,
        name: r.name,
        lat: r.latitude || (parentB?.latitude ? parentB.latitude + 0.0003 : 10.6417),
        lng: r.longitude || (parentB?.longitude ? parentB.longitude + 0.0003 : -71.6125),
        type: 'register' as const,
        subtitle: r.location_name || r.branch_name || 'Terminal POS',
        status: r.status === 'OPEN' ? 'En Turno' : 'Cerrada'
      };
    })
  ];

  const getInitials = (name: string) => {
    const words = (name || 'SU').replace(/[^a-zA-Z0-9\s]/g, '').trim().split(/\s+/);
    if (words.length >= 2) return (words[0][0] + words[1][0]).toUpperCase();
    return (words[0] || 'SU').slice(0, 2).toUpperCase();
  };

  const formatRelativeSync = (regs: CashRegister[]) => {
    const timestamps = regs
      .map(r => r.last_seen_at ? new Date(r.last_seen_at).getTime() : 0)
      .filter(t => t > 0 && !Number.isNaN(t));
    if (timestamps.length === 0) return 'Sin sincronizar';
    const diffMin = Math.max(0, Math.floor((Date.now() - Math.max(...timestamps)) / 60000));
    if (diffMin < 1) return 'Sincronizado ahora';
    if (diffMin < 60) return `Sincronizado hace ${diffMin} min`;
    const diffHrs = Math.floor(diffMin / 60);
    return `Sincronizado hace ${diffHrs} h`;
  };

  // Filters
  const filteredBranches = branches.filter(b => {
    const q = searchQuery.toLowerCase();
    const matchesSearch = !q || b.name.toLowerCase().includes(q) || (b.address || '').toLowerCase().includes(q);
    const matchesBranch = branchFilter === 'all' || b.id === branchFilter;
    return matchesSearch && matchesBranch;
  });

  const activeSelectedBranch =
    filteredBranches.find(b => b.id === selectedBranchId) || filteredBranches[0] || null;

  const selectedBranchRegisters = activeSelectedBranch
    ? cashRegisters.filter(r => r.branch_id === activeSelectedBranch.id)
    : cashRegisters;

  const mapCenterLat = activeSelectedBranch?.latitude || branches[0]?.latitude || 10.6417;
  const mapCenterLng = activeSelectedBranch?.longitude || branches[0]?.longitude || -71.6125;

  // Derived state for Branch Detail View
  const detailBranch = detailBranchId ? branches.find(b => b.id === detailBranchId) || null : null;
  const detailBranchIdx = detailBranch ? branches.findIndex(b => b.id === detailBranch.id) : -1;
  const detailRegisters = detailBranch ? cashRegisters.filter(r => r.branch_id === detailBranch.id) : [];
  const detailActiveRegisters = detailRegisters.filter(r => r.is_active);
  const detailSales = detailBranch
    ? (branchSalesMap[detailBranch.id] || {
        usd: detailRegisters.reduce((s, r) => s + (r.today_sales_total || 0), 0),
        bs: detailRegisters.reduce((s, r) => s + (r.today_sales_total || 0), 0) * (exchangeRate || 0),
      })
    : { usd: 0, bs: 0 };

  const detailInventory = detailBranch
    ? (() => {
        const byBranch = inventoryProducts.filter(p => p.branch_id === detailBranch.id);
        return byBranch.length > 0 ? byBranch : inventoryProducts;
      })()
    : [];
  const detailLowStockCount = detailInventory.filter(
    p => (p.current_stock ?? 0) <= (p.min_stock_alert ?? 5)
  ).length;

  const detailUsers = detailBranch
    ? (() => {
        const regUserIds = new Set(detailRegisters.flatMap(r => r.allowed_user_ids || []));
        const assigned = users.filter(
          u =>
            u.branch_id === detailBranch.id ||
            u.id === detailBranch.manager_user_id ||
            regUserIds.has(u.id)
        );
        return assigned.length > 0 ? assigned : users;
      })()
    : [];
  const detailManagersCount = detailUsers.filter(u =>
    ['OWNER', 'ADMIN', 'BRANCH_MANAGER', 'SUPERVISOR'].includes(u.role)
  ).length;
  const detailCashiersCount = detailUsers.filter(u => u.role === 'CASHIER').length;

  const formatPaymentLabels = (codes: string[] = []): string[] => {
    const raw = codes.length > 0 ? codes : ['CASH_USD', 'CASH_BS', 'PAGO_MOVIL', 'DEBIT_CARD'];
    const labels: string[] = [];
    const hasCashUsd = raw.some(c => c.toUpperCase() === 'CASH_USD' || c.toLowerCase() === 'efectivo_usd');
    const hasCashBs = raw.some(c => c.toUpperCase() === 'CASH_BS' || c.toLowerCase() === 'efectivo_bs' || c.toUpperCase() === 'CASH_VES');
    const hasCashCop = raw.some(c => c.toUpperCase() === 'CASH_COP' || c.toLowerCase() === 'efectivo_cop');
    const cashParts: string[] = [];
    if (hasCashUsd) cashParts.push('USD');
    if (hasCashBs) cashParts.push('Bs');
    if (hasCashCop) cashParts.push('COP');
    if (cashParts.length > 0) {
      labels.push(`Efectivo ${cashParts.join('/')}`);
    }
    const fallbackMap: Record<string, string> = {
      PAGO_MOVIL: 'Pago Móvil',
      ZELLE: 'Zelle',
      DEBIT_CARD: 'Punto',
      CREDIT_CARD: 'Crédito',
      TRANSFER_BS: 'Transferencia',
      BIOPAGO: 'Biopago',
      BINANCE: 'Binance',
    };
    for (const code of raw) {
      const upper = code.toUpperCase();
      if (upper === 'CASH_USD' || upper === 'CASH_BS' || upper === 'CASH_VES' || upper === 'CASH_COP' || upper === 'EFECTIVO_USD' || upper === 'EFECTIVO_BS' || upper === 'EFECTIVO_COP') {
        continue;
      }
      const pm = availablePaymentMethods.find(p => p.code.toUpperCase() === upper);
      const label = pm ? pm.name : (fallbackMap[upper] || code);
      if (!labels.includes(label)) labels.push(label);
    }
    return labels;
  };

  const formatShiftTime = (iso?: string) => {
    if (!iso) return null;
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleTimeString('es-VE', { hour: '2-digit', minute: '2-digit', hour12: true }).toUpperCase();
  };

  const filteredDetailInventory = detailInventory.filter(p => {
    const q = invSearch.trim().toLowerCase();
    const matchesQ =
      !q ||
      p.name.toLowerCase().includes(q) ||
      (p.sku || '').toLowerCase().includes(q) ||
      (p.barcode || '').toLowerCase().includes(q);
    const matchesLow = !invLowStockOnly || (p.current_stock ?? 0) <= (p.min_stock_alert ?? 5);
    return matchesQ && matchesLow;
  });

  return (
    <div className="space-y-5">
      {detailBranch ? (
        /* ========================================================
           VISTA DETALLE DE SUCURSAL SELECCIONADA
        ======================================================== */
        <div className="space-y-5">
          {/* Breadcrumb */}
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <button
              type="button"
              onClick={() => setDetailBranchId(null)}
              className="hover:text-cyan-400 transition-colors font-medium"
            >
              Sucursales y Cajas
            </button>
            <span className="text-slate-600">/</span>
            <span className="text-slate-200 font-medium truncate">{detailBranch.name}</span>
          </div>

          {/* Branch Header */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-2.5 flex-wrap">
                <h2 className="text-xl sm:text-2xl font-bold text-slate-100 tracking-tight truncate">
                  {detailBranch.name}
                </h2>
                <span className="px-2.5 py-0.5 rounded-md bg-slate-800/90 border border-slate-700/70 text-[11px] font-medium text-slate-300">
                  {detailBranchIdx === 0 ? 'Sede Principal' : 'Sucursal'}
                </span>
                <span
                  className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                    detailBranch.is_active
                      ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                      : 'bg-slate-800 text-slate-400 border-slate-700'
                  }`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full ${detailBranch.is_active ? 'bg-emerald-400' : 'bg-slate-500'}`} />
                  {detailBranch.is_active ? 'Operativa' : 'Inactiva'}
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-1 truncate">
                {detailBranch.address || 'Sin dirección registrada'} · {formatRelativeSync(detailRegisters)}
              </p>
            </div>

            <div className="flex items-center gap-2 shrink-0 flex-wrap">
              <button
                type="button"
                onClick={() => handleOpenBranchModal(detailBranch)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-200 text-xs font-medium transition-colors"
              >
                <Edit className="w-3.5 h-3.5 text-slate-400" />
                <span>Editar Sede</span>
              </button>
              <button
                type="button"
                onClick={() => handleOpenRegisterModal(undefined, detailBranch.id)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold transition-colors"
              >
                <Plus className="w-3.5 h-3.5 stroke-[2.5]" />
                <span>Nueva Caja</span>
              </button>
            </div>
          </div>

          {/* 4 Minimalist KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-4 sm:p-5 space-y-1.5">
              <div className="text-xs text-slate-400">Ventas de hoy</div>
              <div className="text-2xl font-bold font-mono text-slate-100 tracking-tight">
                {formatBase(detailSales.usd)}
              </div>
              {formatSecondaries(detailSales.usd) && (
                <div className="text-xs font-mono text-slate-500">
                  ≈ {formatSecondaries(detailSales.usd)}
                </div>
              )}
            </div>

            <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-4 sm:p-5 space-y-1.5">
              <div className="text-xs text-slate-400">Cajas activas</div>
              <div className="text-2xl font-bold font-mono text-slate-100 tracking-tight">
                {detailActiveRegisters.length} / {detailRegisters.length}
              </div>
              <div className="inline-flex items-center gap-1.5 text-xs text-slate-400">
                <span className={`w-1.5 h-1.5 rounded-full ${detailActiveRegisters.length > 0 ? 'bg-emerald-400' : 'bg-slate-500'}`} />
                <span>{detailActiveRegisters.length > 0 ? 'En línea' : 'Sin cajas activas'}</span>
              </div>
            </div>

            <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-4 sm:p-5 space-y-1.5">
              <div className="text-xs text-slate-400">Inventario asignado</div>
              <div className="text-2xl font-bold font-mono text-slate-100 tracking-tight">
                {detailInventory.length.toLocaleString('es-VE')} ítems
              </div>
              <div className={`text-xs ${detailLowStockCount > 0 ? 'text-amber-400' : 'text-emerald-400'}`}>
                {detailLowStockCount > 0 ? `${detailLowStockCount} stock bajo` : 'Stock óptimo'}
              </div>
            </div>

            <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-4 sm:p-5 space-y-1.5">
              <div className="text-xs text-slate-400">Personal asignado</div>
              <div className="text-2xl font-bold font-mono text-slate-100 tracking-tight">
                {detailUsers.length} {detailUsers.length === 1 ? 'usuario' : 'usuarios'}
              </div>
              <div className="text-xs text-slate-500">
                {detailManagersCount} {detailManagersCount === 1 ? 'gerente' : 'gerentes'} · {detailCashiersCount} {detailCashiersCount === 1 ? 'cajero' : 'cajeros'}
              </div>
            </div>
          </div>

          {/* 4 Underline Tabs */}
          <div className="border-b border-slate-800 flex items-center gap-6 overflow-x-auto">
            {[
              { id: 'registers' as const, label: `Cajas (${detailRegisters.length})` },
              { id: 'inventory' as const, label: 'Inventario' },
              { id: 'staff' as const, label: 'Personal y Accesos' },
              { id: 'config' as const, label: 'Configuración' },
            ].map(tab => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setDetailTab(tab.id)}
                className={`pb-2.5 text-xs sm:text-sm whitespace-nowrap transition-colors border-b-2 -mb-px ${
                  detailTab === tab.id
                    ? 'font-semibold text-cyan-400 border-cyan-400'
                    : 'font-medium text-slate-400 hover:text-slate-200 border-transparent'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {/* TAB 1: CAJAS */}
          {detailTab === 'registers' && (
            detailRegisters.length === 0 ? (
              <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-12 text-center space-y-3">
                <Monitor className="w-10 h-10 text-slate-700 mx-auto" />
                <p className="text-xs text-slate-400">
                  Esta sede aún no tiene cajas registradoras configuradas.
                </p>
                <div className="flex items-center justify-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => handleOpenRegisterModal(undefined, detailBranch.id)}
                    className="px-3.5 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold transition-colors"
                  >
                    + Nueva Caja
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPairingBranchId(detailBranch.id);
                      setPairingCodeInput('');
                      setPairingTerminalName('');
                      setShowPairingModal(true);
                    }}
                    className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-xs font-medium transition-colors"
                  >
                    Conectar caja
                  </button>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {detailRegisters.map((reg, idx) => {
                  const latestSession = cashSessions.find(
                    s => s.cash_register_name === reg.name && (s.status === 'OPEN' || !s.closed_at)
                  ) || cashSessions.find(s => s.cash_register_name === reg.name);

                  const cashUsd = reg.today_sales_total ?? latestSession?.calculated_cash ?? latestSession?.initial_cash ?? 0;
                  const cashBs = cashUsd * (exchangeRate || 0);
                  const operatorName = reg.current_operator || latestSession?.opened_by || 'Sin asignar';
                  const shiftStart = formatShiftTime(latestSession?.opened_at);
                  const titlePrefix = reg.name.toUpperCase().startsWith('POS-')
                    ? reg.name
                    : `POS-0${idx + 1} · ${reg.name}`;
                  const methodLabels = formatPaymentLabels(reg.payment_methods);

                  return (
                    <div
                      key={reg.id}
                      className="bg-slate-900 border border-slate-800/80 hover:border-slate-700/80 rounded-xl overflow-hidden flex flex-col justify-between transition-colors"
                    >
                      <div className="p-5 space-y-4">
                        {/* Card Top Row */}
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <h3 className="text-sm font-semibold text-slate-100 truncate">
                              {titlePrefix}
                            </h3>
                            <p className="text-xs text-slate-500 mt-0.5 truncate">
                              Cajero: {operatorName} · {reg.status === 'OPEN' ? (shiftStart ? `Turno iniciado ${shiftStart}` : 'Turno activo') : 'Sin turno activo'}
                            </p>
                          </div>

                          <span
                            className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border shrink-0 ${
                              reg.status === 'OPEN'
                                ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                                : 'bg-slate-800 text-slate-400 border-slate-700'
                            }`}
                          >
                            <span className={`w-1.5 h-1.5 rounded-full ${reg.status === 'OPEN' ? 'bg-emerald-400' : 'bg-slate-500'}`} />
                            {reg.status === 'OPEN' ? 'Turno abierto' : 'Cerrada'}
                          </span>
                        </div>

                        {/* Cash in Register */}
                        <div className="pt-1">
                          <div className="text-xs text-slate-400">Efectivo en caja</div>
                          <div className="text-2xl font-bold font-mono text-slate-100 mt-1 tracking-tight">
                            {formatBase(cashUsd)} {baseMeta.short}
                          </div>
                          {formatSecondaries(cashUsd) && (
                            <div className="text-xs font-mono text-slate-500 mt-0.5">
                              ≈ {formatSecondaries(cashUsd)}
                            </div>
                          )}
                        </div>

                        {/* Payment Method Pills */}
                        <div className="flex flex-wrap items-center gap-1.5 pt-1">
                          {methodLabels.map(label => (
                            <span
                              key={label}
                              className="px-2.5 py-1 rounded-md bg-slate-950/70 border border-slate-800 text-[11px] text-slate-300 font-medium"
                            >
                              {label}
                            </span>
                          ))}
                        </div>
                      </div>

                      {/* Card Footer Actions */}
                      <div className="px-5 py-3 border-t border-slate-800/80 bg-slate-950/30 flex items-center justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setAuditModalRegister(reg)}
                          className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-200 text-xs font-medium transition-colors"
                        >
                          Ver arqueo
                        </button>
                        <button
                          type="button"
                          onClick={() => handleOpenRegisterModal(reg)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-200 text-xs font-medium transition-colors"
                        >
                          <Settings className="w-3.5 h-3.5 text-slate-400" />
                          <span>Configurar</span>
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )
          )}

          {/* TAB 2: INVENTARIO */}
          {detailTab === 'inventory' && (
            <div className="bg-slate-900 border border-slate-800/80 rounded-xl overflow-hidden">
              <div className="p-4 border-b border-slate-800/80 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
                <div className="relative flex-1 max-w-md bg-slate-950 border border-slate-800 rounded-xl flex items-center px-3 py-1.5">
                  <Search className="w-3.5 h-3.5 text-slate-500 mr-2 shrink-0" />
                  <input
                    type="text"
                    placeholder="Buscar producto, SKU o código de barras..."
                    value={invSearch}
                    onChange={e => setInvSearch(e.target.value)}
                    className="w-full bg-transparent text-xs text-slate-100 placeholder-slate-500 focus:outline-none"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => setInvLowStockOnly(!invLowStockOnly)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-medium transition-colors ${
                    invLowStockOnly
                      ? 'bg-amber-500/15 border-amber-500/40 text-amber-300'
                      : 'bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <AlertTriangle className="w-3.5 h-3.5" />
                  <span>Solo stock bajo ({detailLowStockCount})</span>
                </button>
              </div>

              {filteredDetailInventory.length === 0 ? (
                <div className="p-10 text-center text-xs text-slate-500">
                  No se encontraron productos para esta sede.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-slate-800/70 text-[10px] uppercase tracking-wider text-slate-500">
                        <th className="py-2.5 px-4 font-medium">Producto</th>
                        <th className="py-2.5 px-4 font-medium">SKU</th>
                        <th className="py-2.5 px-4 font-medium text-right">Costo</th>
                        <th className="py-2.5 px-4 font-medium text-right">Precio</th>
                        <th className="py-2.5 px-4 font-medium text-right">Existencia</th>
                        <th className="py-2.5 px-4 font-medium text-right">Estado</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60 text-xs">
                      {filteredDetailInventory.slice(0, 50).map(item => {
                        const isLow = (item.current_stock ?? 0) <= (item.min_stock_alert ?? 5);
                        return (
                          <tr key={item.id} className="hover:bg-slate-800/30 transition-colors">
                            <td className="py-3 px-4 font-medium text-slate-100">{item.name}</td>
                            <td className="py-3 px-4 font-mono text-slate-400">{item.sku || '—'}</td>
                            <td className="py-3 px-4 font-mono text-slate-400 text-right">
                              {formatBase(item.cost_price || 0)}
                            </td>
                            <td className="py-3 px-4 font-mono text-slate-100 text-right">
                              <div>{formatBase(item.sale_price || 0)}</div>
                              {formatSecondaries(item.sale_price || 0) && (
                                <div className="text-[10px] text-slate-500">{formatSecondaries(item.sale_price || 0)}</div>
                              )}
                            </td>
                            <td className="py-3 px-4 font-mono text-right font-semibold text-slate-100">
                              {item.current_stock ?? 0} {item.unit_measure || 'UND'}
                            </td>
                            <td className="py-3 px-4 text-right">
                              <span
                                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium border ${
                                  isLow
                                    ? 'bg-amber-500/10 text-amber-400 border-amber-500/20'
                                    : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                                }`}
                              >
                                <span className={`w-1.5 h-1.5 rounded-full ${isLow ? 'bg-amber-400' : 'bg-emerald-400'}`} />
                                {isLow ? 'Stock bajo' : 'Óptimo'}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* TAB 3: PERSONAL Y ACCESOS */}
          {detailTab === 'staff' && (
            <div className="bg-slate-900 border border-slate-800/80 rounded-xl overflow-hidden">
              {detailUsers.length === 0 ? (
                <div className="p-10 text-center text-xs text-slate-500">
                  No hay usuarios asignados a esta sede.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-slate-800/70 text-[10px] uppercase tracking-wider text-slate-500">
                        <th className="py-2.5 px-4 font-medium">Usuario</th>
                        <th className="py-2.5 px-4 font-medium">Rol</th>
                        <th className="py-2.5 px-4 font-medium">Cajas Autorizadas</th>
                        <th className="py-2.5 px-4 font-medium text-right">Estado</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60 text-xs">
                      {detailUsers.map(u => {
                        const userRegs = detailRegisters.filter(r => (r.allowed_user_ids || []).includes(u.id));
                        return (
                          <tr key={u.id} className="hover:bg-slate-800/30 transition-colors">
                            <td className="py-3 px-4">
                              <div className="flex items-center gap-2.5">
                                <div className="w-8 h-8 rounded-lg bg-cyan-500/10 border border-cyan-500/20 text-cyan-400 font-bold text-[11px] flex items-center justify-center shrink-0">
                                  {getInitials(u.full_name)}
                                </div>
                                <div>
                                  <div className="font-medium text-slate-100">{u.full_name}</div>
                                  <div className="text-[11px] text-slate-500">{u.email}</div>
                                </div>
                              </div>
                            </td>
                            <td className="py-3 px-4">
                              <span className="px-2 py-0.5 rounded-md bg-slate-800 border border-slate-700 text-[11px] text-slate-300 font-medium">
                                {u.role}
                              </span>
                            </td>
                            <td className="py-3 px-4 text-slate-400">
                              {userRegs.length > 0 ? userRegs.map(r => r.name).join(', ') : 'Acceso general'}
                            </td>
                            <td className="py-3 px-4 text-right">
                              <span
                                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium border ${
                                  u.is_active
                                    ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                                    : 'bg-slate-800 text-slate-400 border-slate-700'
                                }`}
                              >
                                <span className={`w-1.5 h-1.5 rounded-full ${u.is_active ? 'bg-emerald-400' : 'bg-slate-500'}`} />
                                {u.is_active ? 'Activo' : 'Inactivo'}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* TAB 4: CONFIGURACIÓN */}
          {detailTab === 'config' && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              <div className="lg:col-span-5 bg-slate-900 border border-slate-800/80 rounded-xl p-5 space-y-4">
                <h3 className="text-sm font-semibold text-slate-100">Información de la Sede</h3>
                <div className="space-y-3 text-xs">
                  <div className="flex items-start justify-between gap-2 pb-2.5 border-b border-slate-800/70">
                    <span className="text-slate-500">Nombre</span>
                    <span className="text-slate-100 font-medium text-right">{detailBranch.name}</span>
                  </div>
                  <div className="flex items-start justify-between gap-2 pb-2.5 border-b border-slate-800/70">
                    <span className="text-slate-500">Dirección</span>
                    <span className="text-slate-200 text-right max-w-[240px]">{detailBranch.address || 'Sin registrar'}</span>
                  </div>
                  <div className="flex items-start justify-between gap-2 pb-2.5 border-b border-slate-800/70">
                    <span className="text-slate-500">Teléfono</span>
                    <span className="text-slate-200 font-mono">{detailBranch.phone || '—'}</span>
                  </div>
                  <div className="flex items-start justify-between gap-2 pb-2.5 border-b border-slate-800/70">
                    <span className="text-slate-500">Gerente / Encargado</span>
                    <span className="text-slate-200">{detailBranch.manager_name || 'Sin asignar'}</span>
                  </div>
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-slate-500">Ubicación</span>
                    <span className="text-slate-400 font-mono">
                      {(detailBranch.latitude || 0).toFixed(4)}, {(detailBranch.longitude || 0).toFixed(4)}
                    </span>
                  </div>
                </div>

                <div className="pt-2 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleOpenBranchModal(detailBranch)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold transition-colors"
                  >
                    <Edit className="w-3.5 h-3.5" />
                    <span>Editar Datos</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPairingBranchId(detailBranch.id);
                      setPairingCodeInput('');
                      setPairingTerminalName('');
                      setShowPairingModal(true);
                    }}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-950 hover:bg-slate-800 border border-slate-800 text-cyan-400 text-xs font-medium transition-colors"
                  >
                    <Tv className="w-3.5 h-3.5" />
                    <span>Conectar caja</span>
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await handleDeleteBranch(detailBranch.id);
                      setDetailBranchId(null);
                    }}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/30 text-rose-400 text-xs font-medium transition-colors"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Eliminar Sede</span>
                  </button>
                </div>
              </div>

              <div className="lg:col-span-7 bg-slate-900 border border-slate-800/80 rounded-xl overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-800/70 flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-200">Ubicación Geográfica</span>
                  <span className="text-[11px] text-slate-500 font-mono">{detailBranch.name}</span>
                </div>
                <div className="p-2">
                  <LocationMapPicker
                    latitude={detailBranch.latitude || 10.6417}
                    longitude={detailBranch.longitude || -71.6125}
                    height="320px"
                    readOnly={true}
                    markers={[{
                      id: detailBranch.id,
                      name: detailBranch.name,
                      lat: detailBranch.latitude || 10.6417,
                      lng: detailBranch.longitude || -71.6125,
                      type: 'branch',
                      subtitle: detailBranch.address,
                      status: detailBranch.is_active ? 'Operativa' : 'Inactiva'
                    }]}
                    selectedMarkerId={detailBranch.id}
                  />
                </div>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* ========================================================
           VISTA GENERAL SPLIT-VIEW (TODAS LAS SUCURSALES)
        ======================================================== */
        <div className="space-y-4">
      {/* Top Search, Branch Filter & Action Row */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center gap-2.5">
        <div className="relative flex-1 bg-slate-900 border border-slate-800/90 rounded-xl flex items-center px-3.5 py-2 focus-within:border-cyan-500/50 transition-colors">
          <Search className="w-4 h-4 text-slate-500 mr-2.5 shrink-0" />
          <input
            type="text"
            placeholder="Buscar sucursal..."
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            className="w-full bg-transparent text-xs sm:text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
          />
          {searchQuery && (
            <button type="button" onClick={() => setSearchQuery('')} className="text-slate-500 hover:text-slate-300">
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5 sm:gap-2 flex-nowrap w-full md:w-auto">
          <div className="relative flex-1 min-w-0 md:flex-initial bg-slate-900 border border-slate-800/90 rounded-xl px-2.5 sm:px-3 py-2 text-[11px] sm:text-xs text-slate-300 flex items-center">
            <span className="hidden sm:inline text-slate-500 mr-1 shrink-0">Sede:</span>
            <select
              value={branchFilter}
              onChange={e => {
                setBranchFilter(e.target.value);
                if (e.target.value !== 'all') setSelectedBranchId(e.target.value);
              }}
              aria-label="Filtrar por sede"
              className="w-full bg-transparent pr-4 sm:pr-5 text-slate-100 font-medium focus:outline-none appearance-none cursor-pointer md:max-w-[140px] truncate"
            >
              <option value="all" className="bg-slate-900">Todas</option>
              {branches.map(b => (
                <option key={b.id} value={b.id} className="bg-slate-900">{b.name}</option>
              ))}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-slate-500 absolute right-2 sm:right-2.5 pointer-events-none" />
          </div>

          <button
            type="button"
            onClick={handleOpenPairingModal}
            className="flex items-center justify-center gap-1 sm:gap-1.5 px-2.5 sm:px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white font-semibold text-[11px] sm:text-xs whitespace-nowrap transition-colors shrink-0"
          >
            <Tv className="w-3.5 h-3.5 shrink-0" />
            <span>Conectar caja</span>
          </button>

          <button
            type="button"
            onClick={() => handleOpenBranchModal()}
            className="flex items-center justify-center gap-1 sm:gap-1.5 px-2 sm:px-3 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 font-medium text-[11px] sm:text-xs whitespace-nowrap transition-colors shrink-0"
          >
            <Plus className="w-3.5 h-3.5 shrink-0" />
            <span>Nueva Sucursal</span>
          </button>
        </div>
      </div>

      {/* Main Split-View: Left Branch Cards (5 cols) + Right Map / Registers Panel (7 cols) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* LEFT COLUMN: Branch Cards List */}
        <div className="lg:col-span-5 space-y-3">
          {filteredBranches.length === 0 ? (
            <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-10 text-center text-xs text-slate-500">
              No se encontraron sucursales con los filtros actuales.
            </div>
          ) : (
            filteredBranches.map((branch, idx) => {
              const isSelected = activeSelectedBranch?.id === branch.id;
              const bRegs = cashRegisters.filter(r => r.branch_id === branch.id);
              const activeRegs = bRegs.filter(r => r.is_active);
              const posLabels = activeRegs.slice(0, 2).map((r, i) => r.name.length <= 10 ? r.name : `POS-0${i + 1}`).join(', ');
              const salesInfo = branchSalesMap[branch.id] || {
                usd: bRegs.reduce((s, r) => s + (r.today_sales_total || 0), 0),
                bs: bRegs.reduce((s, r) => s + (r.today_sales_total || 0), 0) * (exchangeRate || 0),
              };
              const syncText = formatRelativeSync(bRegs);

              return (
                <div
                  key={branch.id}
                  onClick={() => {
                    setSelectedBranchId(branch.id);
                    setSelectedOverviewMarkerId(branch.id);
                  }}
                  onDoubleClick={() => {
                    setDetailBranchId(branch.id);
                    setDetailTab('registers');
                  }}
                  className={`rounded-xl p-4 border transition-all cursor-pointer space-y-3.5 ${
                    isSelected
                      ? 'bg-[#0F1724] border-cyan-500/50 ring-1 ring-cyan-500/15'
                      : 'bg-slate-900 border-slate-800/80 hover:border-slate-700'
                  }`}
                >
                  {/* Card Header */}
                  <div className="flex items-start gap-3">
                    <div className="w-10 h-10 rounded-lg bg-cyan-500/10 border border-cyan-500/20 text-cyan-400 font-bold text-xs flex items-center justify-center shrink-0">
                      {getInitials(branch.name)}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <h4 className="text-sm font-semibold text-slate-100 truncate">{branch.name}</h4>
                        <span className="px-2 py-0.5 rounded-md bg-slate-800/90 border border-slate-700/70 text-[10px] font-medium text-slate-400">
                          {idx === 0 ? 'Sede Principal' : 'Sucursal'}
                        </span>
                      </div>
                      <p className="text-xs text-slate-500 truncate mt-0.5">{branch.address || 'Sin dirección registrada'}</p>
                    </div>
                  </div>

                  {/* Registers & Sync Meta */}
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-400">
                    <span className="inline-flex items-center gap-1.5">
                      <Monitor className="w-3.5 h-3.5 text-slate-500" />
                      <span>
                        {activeRegs.length} {activeRegs.length === 1 ? 'Caja activa' : 'Cajas activas'}
                        {posLabels ? ` (${posLabels})` : ''}
                      </span>
                    </span>
                    <span className="text-slate-700">·</span>
                    <span className="inline-flex items-center gap-1 text-slate-500">
                      <RefreshCw className="w-3 h-3" />
                      <span>{syncText}</span>
                    </span>
                  </div>

                  {/* Sales & Operational Pill */}
                  <div className="flex items-end justify-between gap-2 pt-1">
                    <div>
                      <div className="text-[10px] text-slate-500">Ventas hoy</div>
                      <div className="flex flex-wrap items-baseline gap-1.5 mt-0.5">
                        <span className="text-sm font-bold font-mono text-slate-100">
                          {formatBase(salesInfo.usd)}
                        </span>
                        {formatSecondaries(salesInfo.usd) && (
                          <span className="text-[11px] font-mono text-slate-500">
                            (≈ {formatSecondaries(salesInfo.usd)})
                          </span>
                        )}
                      </div>
                    </div>

                    <span
                      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                        branch.is_active
                          ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                          : 'bg-slate-800 text-slate-400 border-slate-700'
                      }`}
                    >
                      <span className={`w-1.5 h-1.5 rounded-full ${branch.is_active ? 'bg-emerald-400' : 'bg-slate-500'}`} />
                      {branch.is_active ? 'Operativa' : 'Inactiva'}
                    </span>
                  </div>

                  {/* Footer Actions on Selected Card */}
                  {isSelected && (
                    <div className="pt-3 border-t border-slate-800/80 flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedBranchId(branch.id);
                          setDetailBranchId(branch.id);
                          setDetailTab('registers');
                        }}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-950/70 hover:bg-slate-800 border border-slate-800 text-slate-200 text-xs font-medium transition-colors"
                      >
                        <Monitor className="w-3.5 h-3.5 text-cyan-400" />
                        <span>Ver cajas</span>
                      </button>

                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedBranchId(branch.id);
                            setDetailBranchId(branch.id);
                            setDetailTab('config');
                          }}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-950/70 hover:bg-slate-800 border border-slate-800 text-slate-200 text-xs font-medium transition-colors"
                        >
                          <Info className="w-3.5 h-3.5 text-slate-400" />
                          <span>Detalles</span>
                        </button>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDeleteBranch(branch.id);
                          }}
                          title="Eliminar sucursal"
                          className="p-1.5 rounded-lg bg-slate-950/70 hover:bg-rose-500/10 border border-slate-800 hover:border-rose-500/30 text-slate-500 hover:text-rose-400 transition-colors"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>

        {/* RIGHT COLUMN: Map or Cash Registers Panel */}
        <div className="lg:col-span-7 bg-slate-900 border border-slate-800/80 rounded-xl overflow-hidden flex flex-col">
          {/* Panel Header */}
          <div className="px-4 sm:px-5 py-3.5 border-b border-slate-800/70 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <h3 className="text-sm font-semibold text-slate-100 truncate">
                <span className="md:hidden">
                  {`Cajas · ${activeSelectedBranch?.name || 'Todas las Sedes'}`}
                </span>
                <span className="hidden md:inline">
                  {rightPanelView === 'map'
                    ? 'Ubicación de Sedes'
                    : `Cajas · ${activeSelectedBranch?.name || 'Todas las Sedes'}`}
                </span>
              </h3>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => handleOpenRegisterModal(undefined, activeSelectedBranch?.id)}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/30 text-cyan-400 text-xs font-semibold transition-colors ${
                  rightPanelView === 'map' ? 'md:hidden' : ''
                }`}
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Nueva Caja</span>
              </button>

              <div className="hidden md:inline-flex items-center bg-slate-950 border border-slate-800 rounded-lg p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setRightPanelView('list')}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md font-medium transition-colors ${
                    rightPanelView === 'list' ? 'bg-slate-800 text-slate-100' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <List className="w-3.5 h-3.5" />
                  <span>Lista</span>
                </button>
                <button
                  type="button"
                  onClick={() => setRightPanelView('map')}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md font-medium transition-colors ${
                    rightPanelView === 'map' ? 'bg-slate-800 text-slate-100' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <MapIcon className="w-3.5 h-3.5" />
                  <span>Mapa</span>
                </button>
              </div>
            </div>
          </div>

          {/* Panel Body */}
          {rightPanelView === 'map' && (
            <div className="hidden md:block relative">
              <div className="p-2">
                <LocationMapPicker
                  latitude={mapCenterLat}
                  longitude={mapCenterLng}
                  height="540px"
                  readOnly={true}
                  markers={allMarkers}
                  selectedMarkerId={selectedOverviewMarkerId || activeSelectedBranch?.id}
                  onMarkerSelect={(marker) => {
                    setSelectedOverviewMarkerId(marker.id);
                    const isBranch = branches.some(b => b.id === marker.id);
                    if (isBranch) setSelectedBranchId(marker.id);
                  }}
                />
              </div>

              {/* Floating Bottom Status Pill */}
              <div className="absolute bottom-5 left-5 z-[400] inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-950/90 backdrop-blur-md border border-slate-800 text-xs text-slate-200 shadow-lg">
                <span className="w-2 h-2 rounded-full bg-cyan-400" />
                <span>
                  {totalActiveBranches} {totalActiveBranches === 1 ? 'Sede Operativa' : 'Sedes Operativas'} · {totalActiveRegisters} {totalActiveRegisters === 1 ? 'Caja en línea' : 'Cajas en línea'}
                </span>
              </div>
            </div>
          )}

          <div className={`p-4 space-y-3 min-h-[320px] md:min-h-[460px] ${rightPanelView === 'map' ? 'md:hidden' : ''}`}>
              {selectedBranchRegisters.length === 0 ? (
                <div className="py-16 text-center space-y-3">
                  <Monitor className="w-10 h-10 text-slate-700 mx-auto" />
                  <p className="text-xs text-slate-500">
                    No hay cajas registradoras asociadas a esta sucursal.
                  </p>
                  <div className="flex items-center justify-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleOpenRegisterModal(undefined, activeSelectedBranch?.id)}
                      className="px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold"
                    >
                      + Registrar Caja
                    </button>
                    <button
                      type="button"
                      onClick={handleOpenPairingModal}
                      className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium border border-slate-700"
                    >
                      Conectar caja
                    </button>
                  </div>
                </div>
              ) : (
                selectedBranchRegisters.map(reg => (
                  <div
                    key={reg.id}
                    className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 hover:border-slate-700 transition-colors flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        {reg.register_type === 'MOBILE' ? (
                          <Smartphone className="w-4 h-4 text-[#FF7315] shrink-0" />
                        ) : (
                          <Monitor className="w-4 h-4 text-cyan-400 shrink-0" />
                        )}
                        <span className="text-sm font-semibold text-slate-100 truncate">{reg.name}</span>
                        {reg.register_type === 'MOBILE' && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#FF7315]/15 text-[#FF9248] border border-[#FF7315]/30">
                            Caja Mobile
                          </span>
                        )}
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium border ${
                            reg.status === 'OPEN'
                              ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                              : 'bg-slate-800 text-slate-400 border-slate-700'
                          }`}
                        >
                          <span className={`w-1.5 h-1.5 rounded-full ${reg.status === 'OPEN' ? 'bg-emerald-400' : 'bg-slate-500'}`} />
                          {reg.status === 'OPEN' ? 'En Turno' : 'Cerrada'}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-500 font-mono truncate">
                        Ventas hoy: {formatBase(reg.today_sales_total || 0)}
                        {formatSecondaries(reg.today_sales_total || 0) ? ` (≈ ${formatSecondaries(reg.today_sales_total || 0)})` : ''}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0 flex-wrap">
                      <button
                        type="button"
                        onClick={() => handleToggleRegisterStatus(reg.id)}
                        className="px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 text-xs font-medium transition-colors"
                      >
                        {reg.status === 'OPEN' ? 'Cerrar' : 'Abrir'}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleOpenRegisterModal(reg)}
                        title="Editar caja"
                        className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-400 hover:text-cyan-400 transition-colors"
                      >
                        <Edit className="w-3.5 h-3.5" />
                      </button>
                      {reg.hardware_uuid && (
                        <button
                          type="button"
                          onClick={() => handleRevokeDevice(reg)}
                          title="Revocar dispositivo"
                          className="p-1.5 rounded-lg bg-slate-900 hover:bg-amber-500/10 border border-slate-800 text-slate-400 hover:text-amber-400 transition-colors"
                        >
                          <ShieldAlert className="w-3.5 h-3.5" />
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleDeleteRegister(reg.id)}
                        title="Eliminar caja"
                        className="p-1.5 rounded-lg bg-slate-900 hover:bg-rose-500/10 border border-slate-800 text-slate-400 hover:text-rose-400 transition-colors"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
        </div>
      </div>
        </div>
      )}

      {/* ========================================================
          MODAL 1: NUEVA / EDITAR SUCURSAL
      ======================================================== */}
      {showBranchModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel w-full max-w-2xl max-h-[92vh] overflow-y-auto p-6 rounded-2xl border border-slate-800 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-base font-bold text-slate-100 flex items-center gap-2">
                <Store className="w-5 h-5 text-cyan-400" />
                {editingBranch ? 'Editar Sucursal' : 'Registrar Nueva Sucursal'}
              </h4>
              <button onClick={() => setShowBranchModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveBranch} className="space-y-3.5 text-xs">
              <div>
                <label className="block text-slate-400 font-semibold mb-1">Nombre Descriptivo de la Sucursal *</label>
                <input
                  type="text"
                  required
                  placeholder="Ej: Sucursal Este - CC Sambil"
                  value={formBranchName}
                  onChange={e => setFormBranchName(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-bold"
                />
              </div>

              <div>
                <label className="block text-slate-400 font-semibold mb-1">Dirección Fiscal / Ubicación *</label>
                <textarea
                  required
                  rows={2}
                  placeholder="Av. Principal, Edificio X, Nivel PB..."
                  value={formBranchAddress}
                  onChange={e => setFormBranchAddress(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">Teléfono de Contacto</label>
                  <input
                    type="text"
                    value={formBranchPhone}
                    onChange={e => setFormBranchPhone(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">Gerente / Encargado</label>
                  <select
                    value={formBranchManagerId}
                    onChange={e => setFormBranchManagerId(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-200"
                  >
                    {users.map(u => (
                      <option key={u.id} value={u.id}>{u.full_name} ({u.role})</option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Ubicación en Mapa */}
              <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center text-cyan-400">
                      <MapPin className="w-4 h-4 text-[#FF7315]" />
                    </div>
                    <div>
                      <span className="font-bold text-slate-100 text-xs block">
                        Ubicación en el mapa
                      </span>
                      <span className="text-[11px] text-slate-400">
                        {formBranchLat && formBranchLng && parseFloat(formBranchLat) !== 0
                          ? 'Ubicación lista'
                          : 'Se usará tu ubicación actual'}
                      </span>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={() => setShowBranchLocationModal(true)}
                    className="px-3.5 py-1.5 rounded-xl font-bold text-xs bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-400 border border-cyan-500/30 transition-all flex items-center gap-1.5"
                  >
                    <MapPin className="w-3.5 h-3.5" />
                    <span>{formBranchLat && formBranchLng ? 'Cambiar' : 'Ubicar'}</span>
                  </button>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-800 flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setShowBranchModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-900 text-slate-400 hover:bg-slate-800 font-semibold"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold shadow-md shadow-cyan-500/20"
                >
                  {editingBranch ? 'Guardar Cambios' : 'Registrar Sucursal'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================
          MODAL 2: NUEVA / EDITAR CAJA REGISTRADORA
      ======================================================== */}
      {showRegisterModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel w-full max-w-2xl max-h-[92vh] overflow-y-auto p-6 rounded-2xl border border-slate-800 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-base font-bold text-slate-100 flex items-center gap-2">
                <Monitor className="w-5 h-5 text-cyan-400" />
                {editingRegister ? 'Editar Terminal de Caja' : 'Registrar Terminal de Caja POS'}
              </h4>
              <button onClick={() => setShowRegisterModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveRegister} className="space-y-3.5 text-xs">
              {/* Tipo de Caja: Mobile o Física */}
              <div>
                <label className="block text-slate-400 font-semibold mb-1.5">Tipo de Caja *</label>
                <div className="grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    onClick={() => {
                      setFormRegType('MOBILE');
                      if (!editingRegister) {
                        setFormRegName(`Caja Mobile 0${cashRegisters.length + 1}`);
                        setFormRegHardwareUuid(`MOBILE-POS-${Math.floor(1000 + Math.random() * 9000)}`);
                      }
                    }}
                    className={`p-3 rounded-xl border text-left transition flex items-start gap-2.5 ${
                      formRegType === 'MOBILE'
                        ? 'bg-[#FF7315]/15 border-[#FF7315] text-white'
                        : 'bg-slate-900 border-slate-800 text-slate-400 hover:border-slate-700'
                    }`}
                  >
                    <Smartphone className={`w-4 h-4 mt-0.5 shrink-0 ${formRegType === 'MOBILE' ? 'text-[#FF7315]' : 'text-slate-500'}`} />
                    <div>
                      <div className="text-xs font-bold">Caja Mobile</div>
                      <div className="text-[10px] text-slate-400 mt-0.5">Cobra desde teléfono o web</div>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setFormRegType('DESKTOP');
                      if (!editingRegister) {
                        setFormRegName(`Caja 0${cashRegisters.length + 1} - Física`);
                        setFormRegHardwareUuid(`HW-POS-${Math.floor(1000 + Math.random() * 9000)}-${Date.now().toString().slice(-4)}`);
                      }
                    }}
                    className={`p-3 rounded-xl border text-left transition flex items-start gap-2.5 ${
                      formRegType === 'DESKTOP'
                        ? 'bg-cyan-500/15 border-cyan-500 text-white'
                        : 'bg-slate-900 border-slate-800 text-slate-400 hover:border-slate-700'
                    }`}
                  >
                    <Monitor className={`w-4 h-4 mt-0.5 shrink-0 ${formRegType === 'DESKTOP' ? 'text-cyan-400' : 'text-slate-500'}`} />
                    <div>
                      <div className="text-xs font-bold">Caja Física</div>
                      <div className="text-[10px] text-slate-400 mt-0.5">Equipo de escritorio TRIAK</div>
                    </div>
                  </button>
                </div>
              </div>

              <div>
                <label className="block text-slate-400 font-semibold mb-1">Nombre / Identificador de la Caja *</label>
                <input
                  type="text"
                  required
                  placeholder="Ej: Caja 01 - Principal"
                  value={formRegName}
                  onChange={e => setFormRegName(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-bold"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">Sucursal Asignada *</label>
                  <select
                    value={formRegBranchId}
                    onChange={e => {
                      const newBranchId = e.target.value;
                      setFormRegBranchId(newBranchId);
                      const targetBranch = branches.find(b => b.id === newBranchId);
                      if (targetBranch) {
                        if (targetBranch.latitude) setFormRegLat(targetBranch.latitude.toString());
                        if (targetBranch.longitude) setFormRegLng(targetBranch.longitude.toString());
                        if (!formRegLocationName || branches.some(b => formRegLocationName.includes(b.name))) {
                          setFormRegLocationName(`${targetBranch.name} - Mostrador Principal`);
                        }
                      }
                    }}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-200"
                  >
                    {branches.map(b => (
                      <option key={b.id} value={b.id}>{b.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">ID del equipo</label>
                  <input
                    type="text"
                    value={formRegHardwareUuid}
                    onChange={e => setFormRegHardwareUuid(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-mono text-xs"
                  />
                </div>
              </div>

              {/* Inherited Location from Selected Branch (No separate map selector needed) */}
              <div className="space-y-3">
                <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center text-cyan-400 shrink-0">
                      <MapPin className="w-4 h-4 text-cyan-400" />
                    </div>
                    <div>
                      <span className="font-bold text-slate-200 text-xs block">
                        Ubicación Física de la Caja
                      </span>
                      <span className="text-[11px] text-slate-400">
                        Heredada automáticamente de la sucursal asignada ({branches.find(b => b.id === formRegBranchId)?.name || 'Sucursal Asignada'}).
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-[11px] font-semibold shrink-0">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    <span>Vinculada</span>
                  </div>
                </div>

                <div>
                  <label className="block text-slate-400 text-[11px] font-semibold mb-1">
                    Referencia Interna / Mostrador de la Caja
                  </label>
                  <input
                    type="text"
                    placeholder="Ej: Mostrador Principal - Pasillo 1"
                    value={formRegLocationName}
                    onChange={e => setFormRegLocationName(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl p-2.5 text-slate-100 text-xs font-semibold"
                  />
                </div>
              </div>

              {/* Payment Methods Toggle */}
              <div>
                <label className="block text-slate-400 font-semibold mb-1.5">Métodos de Cobro Habilitados</label>
                <div className="grid grid-cols-2 gap-2 max-h-48 overflow-y-auto pr-1">
                  {availablePaymentMethods.filter(pm => pm.is_active).length > 0 ? (
                    availablePaymentMethods.filter(pm => pm.is_active).map(pm => {
                      const isChecked = formRegMethods.some(m => m.toLowerCase() === pm.code.toLowerCase());
                      return (
                        <div
                          key={pm.id}
                          onClick={() => {
                            if (isChecked) {
                              setFormRegMethods(formRegMethods.filter(m => m.toLowerCase() !== pm.code.toLowerCase()));
                            } else {
                              setFormRegMethods([...formRegMethods, pm.code]);
                            }
                          }}
                          className={`p-2.5 rounded-xl border flex items-center justify-between cursor-pointer transition-all ${
                            isChecked 
                              ? 'bg-cyan-500/10 border-cyan-500/40 text-cyan-300 font-bold' 
                              : 'bg-slate-900 border-slate-800 text-slate-400 hover:border-slate-700'
                          }`}
                        >
                          <div className="flex items-center gap-2 truncate">
                            <CreditCard className="w-3.5 h-3.5 shrink-0" />
                            <span className="truncate text-xs">{pm.name}</span>
                          </div>
                          <span className="text-[10px] font-mono text-slate-500 shrink-0">({pm.currency})</span>
                        </div>
                      );
                    })
                  ) : (
                    [
                      { id: 'CASH_USD', label: 'Efectivo Dólares ($)', icon: Banknote },
                      { id: 'CASH_BS', label: 'Efectivo Bolívares (Bs)', icon: Banknote },
                      { id: 'PAGO_MOVIL', label: 'Pago Móvil C2P/P2P', icon: Smartphone },
                      { id: 'DEBIT_CARD', label: 'Punto de Venta / Tarjeta', icon: CreditCard },
                      { id: 'ZELLE', label: 'Zelle / Transferencia', icon: DollarSign },
                    ].map(m => {
                      const isChecked = formRegMethods.includes(m.id);
                      return (
                        <div
                          key={m.id}
                          onClick={() => toggleMethod(m.id)}
                          className={`p-2.5 rounded-xl border flex items-center gap-2 cursor-pointer transition-all ${
                            isChecked 
                              ? 'bg-cyan-500/10 border-cyan-500/40 text-cyan-300 font-bold' 
                              : 'bg-slate-900 border-slate-800 text-slate-400'
                          }`}
                        >
                          <m.icon className="w-3.5 h-3.5 shrink-0" />
                          <span>{m.label}</span>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>


              {/* Allowed Cashiers Multiselect */}
              <div>
                <label className="block text-slate-400 font-semibold mb-1.5">Cajeros / Operadores Autorizados</label>
                <div className="max-h-32 overflow-y-auto space-y-1 bg-slate-900 p-2 rounded-xl border border-slate-800">
                  {users.map(u => {
                    const isUserChecked = formRegUsers.includes(u.id);
                    return (
                      <div
                        key={u.id}
                        onClick={() => toggleUser(u.id)}
                        className={`p-2 rounded-lg text-xs flex items-center justify-between cursor-pointer ${
                          isUserChecked ? 'bg-cyan-500/20 text-cyan-300 font-bold' : 'text-slate-300 hover:bg-slate-800'
                        }`}
                      >
                        <span>{u.full_name} ({u.role})</span>
                        <span className="text-[10px]">{isUserChecked ? '✓ Autorizado' : '+ Asignar'}</span>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="pt-3 border-t border-slate-800 flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setShowRegisterModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-900 text-slate-400 font-semibold"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold shadow-md shadow-cyan-500/20"
                >
                  {editingRegister ? 'Guardar Cambios' : 'Vincular Caja'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================
          MODAL 3: BITÁCORA AUDITABLE Y TURNOS DE CAJA
      ======================================================== */}
      {auditModalRegister && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel w-full max-w-xl p-6 rounded-2xl border border-slate-800 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-base font-bold text-slate-100 flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-cyan-400" />
                Bitácora de Turnos: {auditModalRegister.name}
              </h4>
              <button onClick={() => setAuditModalRegister(null)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 flex items-center justify-between text-xs">
              <div>
                <span className="text-slate-400">Sucursal:</span>
                <div className="font-bold text-slate-100">{auditModalRegister.branch_name}</div>
              </div>
              <div>
                <span className="text-slate-400">Equipo:</span>
                <div className="font-mono text-cyan-400">{auditModalRegister.hardware_uuid}</div>
              </div>
              <div>
                <span className="text-slate-400">Estado:</span>
                <div className={`font-bold ${auditModalRegister.status === 'OPEN' ? 'text-emerald-400' : 'text-slate-400'}`}>
                  {auditModalRegister.status === 'OPEN' ? 'Abierta' : 'Cerrada'}
                </div>
              </div>
            </div>

            <div className="space-y-2">
              <div className="text-xs font-bold text-slate-200">Historial de Turnos y Arqueos Sincronizados:</div>
              <div className="max-h-60 overflow-y-auto space-y-2 text-xs">
                {(() => {
                  const regSessions = cashSessions.filter(
                    s => s.cash_register_name === auditModalRegister.name
                  );
                  if (regSessions.length === 0) {
                    return (
                      <div className="p-6 text-center rounded-xl bg-slate-900/60 border border-slate-800 text-slate-500">
                        Aún no hay turnos ni arqueos sincronizados para esta caja.
                      </div>
                    );
                  }
                  return regSessions.map(s => (
                    <div key={s.id} className="p-3 rounded-xl bg-slate-900/80 border border-slate-800 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="font-bold text-slate-200 flex items-center gap-1.5">
                          <span className="truncate">{s.cash_register_name}</span>
                          <span className="text-[10px] text-slate-400 font-normal">por {s.opened_by}</span>
                        </div>
                        <div className="text-[10px] text-slate-400 mt-0.5">
                          Apertura: {s.opened_at} {s.closed_at ? `• Cierre: ${s.closed_at}` : '• Turno en curso'}
                        </div>
                      </div>

                      <div className="text-right font-mono shrink-0">
                        <div className="font-bold text-slate-100">{formatBase(s.declared_cash ?? s.calculated_cash ?? s.initial_cash ?? 0)}</div>
                        <div className={`text-[10px] font-bold ${(s.difference ?? 0) === 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {(s.difference ?? 0) === 0 ? '✓ Sin descuadre' : `Dif: ${formatBase(s.difference ?? 0)}`}
                        </div>
                      </div>
                    </div>
                  ));
                })()}
              </div>
            </div>

            <div className="pt-3 border-t border-slate-800 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    await handleToggleRegisterStatus(auditModalRegister.id);
                    setAuditModalRegister(prev => prev ? { ...prev, status: prev.status === 'OPEN' ? 'CLOSED' : 'OPEN' } : null);
                  }}
                  className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-200 text-xs font-medium transition-colors"
                >
                  {auditModalRegister.status === 'OPEN' ? 'Cerrar Turno' : 'Abrir Turno'}
                </button>
                {auditModalRegister.hardware_uuid && (
                  <button
                    type="button"
                    onClick={async () => {
                      await handleRevokeDevice(auditModalRegister);
                      setAuditModalRegister(null);
                    }}
                    className="px-3 py-1.5 rounded-lg bg-amber-500/10 hover:bg-amber-500/20 border border-amber-500/30 text-amber-400 text-xs font-medium transition-colors"
                  >
                    Revocar Dispositivo
                  </button>
                )}
              </div>
              <button
                type="button"
                onClick={() => setAuditModalRegister(null)}
                className="px-4 py-2 rounded-xl bg-slate-900 text-slate-300 font-semibold text-xs hover:bg-slate-800 border border-slate-800"
              >
                Cerrar Bitácora
              </button>
            </div>
          </div>
        </div>
      )}
      {/* Modal de Selección de Ubicación para Sucursal */}
      <LocationPickerModal
        isOpen={showBranchLocationModal}
        onClose={() => setShowBranchLocationModal(false)}
        initialLat={parseFloat(formBranchLat) || undefined}
        initialLng={parseFloat(formBranchLng) || undefined}
        initialAddress={formBranchAddress}
        title={`Ubicación de ${formBranchName || 'la Sucursal'}`}
        onConfirm={({ lat, lng, address }) => {
          setFormBranchLat(lat.toFixed(6));
          setFormBranchLng(lng.toFixed(6));
          if (address && !formBranchAddress) {
            setFormBranchAddress(address);
          }
        }}
      />


      {/* ========================================================
          MODAL: VINCULAR CAJA POS (6 DÍGITOS)
      ======================================================== */}
      {showPairingModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/85 backdrop-blur-md flex items-center justify-center p-4">
          <div className="glass-panel w-full max-w-lg p-6 rounded-2xl border border-slate-800 space-y-4 shadow-2xl animate-in fade-in zoom-in-95">
            <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-xl bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center text-cyan-400">
                  <Tv className="w-4 h-4 text-cyan-400" />
                </div>
                <div>
                  <h4 className="text-sm font-bold text-slate-100">Conectar caja</h4>
                  <p className="text-[11px] text-slate-400">Ingresa el código de 6 dígitos que muestra la caja</p>
                </div>
              </div>
              <button onClick={() => setShowPairingModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* FORMULARIO DE CÓDIGO DIRECTO */}
            <form onSubmit={handleConfirmPairing} className="space-y-3.5 text-xs">
              <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 text-center space-y-2">
                <label className="block text-slate-300 font-bold text-xs uppercase tracking-wider">
                  Código Mostrado en la Pantalla de la Terminal POS
                </label>
                <p className="text-[11px] text-slate-400">
                  Escribe los 6 dígitos numéricos que muestra la terminal física:
                </p>
                <input
                  type="text"
                  maxLength={6}
                  placeholder="123456"
                  inputMode="numeric"
                  pattern="[0-9]*"
                  autoFocus
                  value={pairingCodeInput}
                  onChange={(e) => setPairingCodeInput(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  className="w-full max-w-[200px] mx-auto text-center font-mono text-3xl font-black tracking-widest bg-slate-900 border-2 border-cyan-500/60 rounded-xl py-2 px-3 text-cyan-400 focus:outline-none focus:border-cyan-400 block"
                />
              </div>

              <div className="space-y-2.5">
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">Sucursal de Destino *</label>
                  <select
                    value={pairingBranchId || branches[0]?.id}
                    onChange={e => setPairingBranchId(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-semibold"
                  >
                    {branches.map(b => (
                      <option key={b.id} value={b.id}>{b.name} ({b.address.slice(0, 30)}...)</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-slate-400 font-semibold mb-1">Nombre Descriptivo de la Caja *</label>
                  <input
                    type="text"
                    required
                    placeholder="Ej: Caja Principal - Pasillo 1"
                    value={pairingTerminalName}
                    onChange={e => setPairingTerminalName(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-semibold"
                  />
                </div>
              </div>

              {/* Security Benefit Callout */}
              <div className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-950/80 border border-slate-800 text-[11px] text-slate-300">
                <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>
                  <strong>Máxima Seguridad:</strong> Una vez conectada, los cajeros solo usarán su PIN para abrir turno y podrás desconectarla cuando quieras.
                </span>
              </div>

              {/* Action Buttons */}
              <div className="pt-2 border-t border-slate-800 flex justify-end gap-2.5">
                <button
                  type="button"
                  onClick={() => setShowPairingModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-900 text-slate-400 hover:bg-slate-800 font-semibold text-xs"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={isPairing || pairingCodeInput.length !== 6}
                  className="px-5 py-2 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-600 hover:from-emerald-400 hover:to-teal-500 text-white font-bold text-xs shadow-lg shadow-emerald-500/20 active:scale-95 disabled:opacity-50"
                >
                  {isPairing ? 'Autorizando Equipo...' : 'Autorizar y Vincular Equipo'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default BranchesPage;
