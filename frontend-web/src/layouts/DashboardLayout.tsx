import React, { useState, useEffect, useRef } from 'react';
import {
  LayoutDashboard,
  Store,
  Package,
  ShoppingCart,
  Users,
  UserCheck,
  ShieldCheck,
  FileSpreadsheet,
  CreditCard,
  Settings,
  Bell,
  Building2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  LogOut,
  X,
  Zap,
  Coins,
  Palette,
  HelpCircle,
  User as UserIcon,
  BookOpen,
  PhoneCall,
  ExternalLink,
  Menu,
  Sun,
  Moon,
  Receipt,
  Sparkles,
  AlertTriangle,
  Lock,
  ShieldAlert,
  ShoppingBag,
  Globe
} from 'lucide-react';
import { api, applySystemPreferences } from '../services/api';
import { NotificationItem, Role, RoleAccess, User } from '../types';
import { TriakLogo } from '../components/TriakLogo';
import { useCurrency, formatRateBadgeSummary } from '../utils/currency';

interface LayoutProps {
  children: React.ReactNode;
  activeTab: string;
  setActiveTab: (tab: string) => void;
  currentUser: User;
  setCurrentUser: (user: User) => void;
  roleAccess?: RoleAccess | null;
  onLogout: () => void;
}

export const DashboardLayout: React.FC<LayoutProps> = ({
  children,
  activeTab,
  setActiveTab,
  currentUser,
  setCurrentUser,
  roleAccess,
  onLogout
}) => {
  const allowedModulesSet = React.useMemo<Set<string> | null>(() => {
    if (!roleAccess || !Array.isArray(roleAccess.allowed_modules)) return null;
    return new Set(roleAccess.allowed_modules);
  }, [roleAccess]);

  const canAccessModule = (moduleId: string): boolean => {
    if (!allowedModulesSet) return true;
    return allowedModulesSet.has(moduleId);
  };
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [exchangeRate, setExchangeRate] = useState<number>(0);
  const currencyCtx = useCurrency();
  const [isSuspended, setIsSuspended] = useState<boolean>(false);
  const [showNotifDrawer, setShowNotifDrawer] = useState(false);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const [showSettingsMenu, setShowSettingsMenu] = useState(false);
  const [showHelpModal, setShowHelpModal] = useState(false);
  const [showProfileModal, setShowProfileModal] = useState(false);
  const [showMobileMoreSheet, setShowMobileMoreSheet] = useState(false);
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [isDark, setIsDark] = useState<boolean>(() => {
    if (typeof document !== 'undefined') {
      return document.documentElement.classList.contains('dark');
    }
    return true;
  });

  const toggleTheme = async () => {
    const nextMode = isDark ? 'light' : 'dark';
    setIsDark(!isDark);
    const prefs = await api.getPreferences();
    const updated = { ...prefs, theme_mode: nextMode as 'light' | 'dark' };
    await api.updatePreferences(updated);
    applySystemPreferences(updated);
  };

  const userMenuRef = useRef<HTMLDivElement>(null);
  const settingsMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (settingsMenuRef.current && !settingsMenuRef.current.contains(event.target as Node)) {
        setShowSettingsMenu(false);
      }
      if (userMenuRef.current && !userMenuRef.current.contains(event.target as Node)) {
        setShowUserMenu(false);
      }
    };

    if (showUserMenu || showSettingsMenu) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [showUserMenu, showSettingsMenu]);

  useEffect(() => {
    api.getNotifications().then(setNotifications);
    api.getExchangeRate().then((cfg) => setExchangeRate(cfg.current_exchange_rate_bs));

    const checkLicenseStatus = () => {
      api.getAccountStatus().then((st) => {
        setIsSuspended(st?.traffic_light?.status === 'SUSPENDED');
      }).catch(() => {});
    };

    checkLicenseStatus();
    // Sondeo periódico cada 4 segundos para reflejar bloqueos en tiempo real
    const statusInterval = setInterval(checkLicenseStatus, 4000);

    const handleSettingsUpdated = (e: Event) => {
      const customEvent = e as CustomEvent;
      if (customEvent.detail?.current_exchange_rate_bs) {
        setExchangeRate(Number(customEvent.detail.current_exchange_rate_bs));
      }
    };

    const handleAccountStatusUpdated = (e: Event) => {
      const customEvent = e as CustomEvent;
      if (typeof customEvent.detail?.isSuspended === 'boolean') {
        setIsSuspended(customEvent.detail.isSuspended);
      } else {
        checkLicenseStatus();
      }
    };

    window.addEventListener('xion:settings-updated', handleSettingsUpdated);
    window.addEventListener('xion:account-status-updated', handleAccountStatusUpdated);

    return () => {
      clearInterval(statusInterval);
      window.removeEventListener('xion:settings-updated', handleSettingsUpdated);
      window.removeEventListener('xion:account-status-updated', handleAccountStatusUpdated);
    };
  }, [activeTab]);

  const navSections = [
    {
      title: 'OPERACIÓN',
      items: [
        { id: 'dashboard', label: 'Panel Principal', icon: LayoutDashboard },
        { id: 'seller-dashboard', label: 'Panel de Caja', icon: LayoutDashboard },
        { id: 'pos', label: 'Caja', icon: CreditCard },
        { id: 'sales', label: 'Ventas', icon: ShoppingBag },
        { id: 'branches', label: 'Sucursales', icon: Store },
        { id: 'inventory', label: 'Inventario', icon: Package },
        { id: 'catalog', label: 'Catálogo Web', icon: Globe },
      ],
    },
    {
      title: 'ADMINISTRACIÓN',
      items: [
        { id: 'purchases', label: 'Compras', icon: ShoppingCart },
        { id: 'payment-methods', label: 'Métodos de Pago', icon: Coins },
        { id: 'payment-reports', label: 'Reportes de Pago', icon: Receipt },
        { id: 'clients', label: 'Clientes', icon: UserCheck },
        { id: 'reports', label: 'Reportes', icon: FileSpreadsheet },
      ],
    },
    {
      title: 'SISTEMA',
      items: [
        { id: 'users', label: 'Equipo', icon: Users },
        { id: 'audit', label: 'Actividad', icon: ShieldCheck },
      ],
    },
  ];

  const todayFormatted = (() => {
    const raw = new Date().toLocaleDateString('es-ES', {
      weekday: 'long',
      day: 'numeric',
      month: 'short',
    });
    return raw.charAt(0).toUpperCase() + raw.slice(1);
  })();

  const tabTitles: Record<string, string> = {
    dashboard: 'Panel Principal',
    'seller-dashboard': 'Caja',
    pos: 'Caja',
    sales: 'Ventas',
    branches: 'Sucursales',
    inventory: 'Inventario',
    catalog: 'Catálogo Web',
    purchases: 'Compras',
    'payment-methods': 'Métodos de Pago',
    'payment-reports': 'Reportes de Pago',
    users: 'Equipo',
    clients: 'Clientes',
    audit: 'Actividad',
    reports: 'Reportes',
    billing: 'Mi Cuenta',
    settings: 'Configuraciones',
    preferences: 'Preferencias',
  };

  const getRoleLabel = (role?: string) => {
    switch (role) {
      case 'OWNER': return 'Dueño del Negocio';
      case 'ADMIN': return 'Administrador General';
      case 'BRANCH_MANAGER': return 'Gerente de Sucursal';
      case 'SUPERVISOR': return 'Supervisor de Turno';
      case 'AUDITOR': return 'Auditor Fiscal';
      case 'CASHIER': return 'Cajero Autorizado';
      default: return role || 'Usuario';
    }
  };

  const initials = (currentUser?.full_name || 'Usuario')
    .split(' ')
    .filter(Boolean)
    .map((n: string) => n[0])
    .join('')
    .toUpperCase()
    .slice(0, 2);

  const handleSwitchRole = async (role: Role) => {
    const newUser = await api.loginBypass(role);
    setCurrentUser(newUser);
    setShowUserMenu(false);
  };

  return (
    <div className="flex h-screen bg-slate-950 overflow-hidden text-slate-100">
      {/* Sidebar Navigation */}
      <aside className={`hidden md:flex ${isCollapsed ? 'w-20' : 'w-60'} bg-slate-900 border-r border-slate-800/80 flex-col justify-between z-20 transition-all duration-200`}>
        <div>
          {/* Logo Header */}
          <div className="px-4 h-16 border-b border-slate-800/70 flex items-center justify-between">
            <div className="flex items-center overflow-hidden py-1.5">
              {isCollapsed ? (
                <img src="/favicon.svg" alt="TRIAK" className="h-9 w-9 object-contain select-none" draggable={false} />
              ) : (
                <TriakLogo className="h-12 w-auto" />
              )}
            </div>
            <button
              onClick={() => setIsCollapsed(!isCollapsed)}
              className="p-1.5 rounded-lg text-slate-500 hover:text-slate-200 hover:bg-slate-800/60 transition-colors"
              title={isCollapsed ? "Expandir menú" : "Contraer menú"}
            >
              {isCollapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
            </button>
          </div>

          {/* Grouped Navigation Links (estrictamente filtrados por permisos validados en backend) */}
          <nav className="px-3 py-4 space-y-5 max-h-[calc(100vh-140px)] overflow-y-auto">
            {navSections
              .map((section) => ({
                ...section,
                items: section.items.filter((item) => canAccessModule(item.id)),
              }))
              .filter((section) => section.items.length > 0)
              .map((section) => (
              <div key={section.title} className="space-y-1">
                {!isCollapsed && (
                  <p className="px-3 pb-1 text-[10px] font-semibold tracking-[0.12em] text-slate-500 uppercase">
                    {section.title}
                  </p>
                )}
                {section.items.map((item) => {
                  const Icon = item.icon;
                  const isActive = activeTab === item.id;
                  const isItemLocked = isSuspended && item.id !== 'billing';
                  return (
                    <button
                      key={item.id}
                      onClick={() => setActiveTab(item.id)}
                      title={isCollapsed ? (isItemLocked ? `${item.label} (Bloqueado por suspensión)` : item.label) : undefined}
                      className={`w-full flex items-center ${isCollapsed ? 'justify-center px-0' : 'gap-2.5 px-3'} py-2 rounded-lg text-[13px] font-medium transition-colors relative ${isActive
                          ? 'bg-slate-800/70 text-slate-100 before:content-[""] before:absolute before:left-0 before:top-1.5 before:bottom-1.5 before:w-0.5 before:rounded-full before:bg-cyan-400'
                          : isItemLocked
                          ? 'text-slate-600 hover:text-slate-400 hover:bg-slate-800/30'
                          : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
                        }`}
                    >
                      <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-cyan-400' : isItemLocked ? 'text-slate-600' : 'text-slate-400'}`} />
                      {!isCollapsed && (
                        <div className="flex-1 flex items-center justify-between overflow-hidden">
                          <span className="truncate">{item.label}</span>
                          {isItemLocked && <Lock className="w-3 h-3 text-rose-500/70 shrink-0 ml-1.5" />}
                        </div>
                      )}
                      {isCollapsed && isItemLocked && (
                        <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-rose-500 ring-2 ring-slate-950" />
                      )}
                    </button>
                  );
                })}
              </div>
            ))}
          </nav>
        </div>

        {/* Footer Business Context */}
        <div className="p-3.5 border-t border-slate-800/70">
          <div className={`flex items-center ${isCollapsed ? 'flex-col gap-3' : 'justify-between'}`}>
            <div className="flex items-center gap-2.5 overflow-hidden">
              <div className="w-8 h-8 shrink-0 rounded-lg bg-slate-800/80 border border-slate-700/60 flex items-center justify-center text-slate-400">
                <Building2 className="w-4 h-4" />
              </div>
              {!isCollapsed && (
                <div className="truncate max-w-[130px]">
                  <p className="text-xs font-semibold text-slate-200 truncate">Comercial TRIAK C.A.</p>
                  <p className="text-[11px] text-slate-500 truncate">{currentUser.branch_name || 'Principal - Xion'}</p>
                </div>
              )}
            </div>
            <button
              onClick={onLogout}
              title="Cerrar sesión"
              className="text-slate-500 hover:text-rose-400 transition-colors p-1.5 rounded-lg hover:bg-slate-800/60"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Container */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden relative bg-slate-950">
        {/* Topbar - Minimalist & Clean */}
        <header className="h-14 sm:h-16 bg-[#0B0B0D]/95 backdrop-blur-md border-b border-white/[0.08] px-3 sm:px-6 flex items-center justify-between z-30 shrink-0">
          {/* Left Title & Subtitle */}
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="md:hidden w-8 h-8 shrink-0 rounded-lg bg-[#FF7315]/15 border border-[#FF7315]/25 flex items-center justify-center p-1.5">
              <img src="/favicon.svg" alt="TRIAK" className="w-full h-full object-contain select-none" draggable={false} />
            </div>
            <div className="truncate min-w-0">
              <h1 className="text-[15px] sm:text-lg font-semibold text-white tracking-tight truncate leading-tight">
                {tabTitles[activeTab] || 'Panel Principal'}
              </h1>
              <p className="text-[11px] text-slate-500 truncate hidden md:block">
                {activeTab === 'dashboard' ? `Resumen operativo · ${todayFormatted}` : (currentUser.branch_name || 'Comercial TRIAK C.A.')}
              </p>
            </div>
          </div>

          {/* Right Action Icons & Dropdowns */}
          <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">

            {/* 1. Resumen de Monedas / Tasas Activas (Clic abre Ajustes solo si tiene permiso) */}
            <button
              type="button"
              onClick={() => {
                if (canAccessModule('settings')) setActiveTab('settings');
              }}
              title={canAccessModule('settings') ? 'Configurar monedas y tasas' : 'Tasas activas'}
              className={`flex items-center gap-1.5 rounded-full bg-[#FF7315]/12 px-2.5 py-1 sm:px-3 sm:py-1.5 border border-[#FF7315]/30 whitespace-nowrap transition-colors ${
                canAccessModule('settings') ? 'hover:bg-[#FF7315]/20 cursor-pointer' : 'cursor-default'
              }`}
            >
              <Coins className="w-3.5 h-3.5 text-[#FF7315] shrink-0" />
              <span className="font-mono text-[11px] sm:text-xs font-semibold text-[#FF9248]">
                {formatRateBadgeSummary(currencyCtx)}
              </span>
            </button>

            {/* 3. Notificaciones Bell */}
            <button
              onClick={() => setShowNotifDrawer(true)}
              className="relative flex h-8 w-8 sm:h-10 sm:w-10 items-center justify-center rounded-lg sm:rounded-xl bg-[#161618] border border-white/10 text-slate-200 hover:text-[#FF7315] hover:border-white/20 active:scale-95 transition-all"
              title="Notificaciones"
            >
              <Bell className="h-4 w-4 sm:h-4.5 sm:w-4.5 text-slate-200" />
              <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 sm:h-2 sm:w-2 rounded-full bg-[#FF7315]" />
              <span className="sr-only">Notificaciones</span>
            </button>

            {/* 5. Perfil de Usuario con Menú Desplegable */}
            <div className="relative" ref={userMenuRef}>
              <button
                onClick={() => {
                  setShowUserMenu(!showUserMenu);
                  setShowSettingsMenu(false);
                }}
                className="flex items-center gap-2 rounded-lg sm:rounded-xl transition-all hover:bg-white/[0.04] p-0 sm:p-1.5 border border-transparent hover:border-white/10 focus:outline-none focus:ring-2 focus:ring-[#FF7315]/20"
                title="Perfil de usuario"
              >
                <div className="w-8 h-8 sm:w-9 sm:h-9 rounded-lg sm:rounded-xl bg-gradient-to-br from-[#FF7315] via-[#E85D2A] to-[#7C3AED] flex items-center justify-center font-bold text-xs text-white shadow-md select-none">
                  {initials}
                </div>
                <div className="hidden lg:block text-left pr-1">
                  <p className="text-xs font-bold text-slate-200 leading-tight">{currentUser.full_name}</p>
                  <p className="text-[10px] text-[#FF7315] font-medium leading-tight">{getRoleLabel(currentUser.role)}</p>
                </div>
                <ChevronDown className="w-3.5 h-3.5 text-slate-400 hidden sm:block" />
              </button>

              {/* User Dropdown Menu */}
              {showUserMenu && (
                <div className="absolute right-0 top-12 w-64 glass-panel border border-slate-800 rounded-2xl p-2.5 shadow-2xl z-50 animate-in fade-in zoom-in-95 duration-150 space-y-1">
                  <div className="px-3 py-2 border-b border-slate-800/80">
                    <p className="text-xs font-bold text-slate-100">{currentUser.full_name}</p>
                    <p className="text-[11px] text-cyan-400 font-medium">{getRoleLabel(currentUser.role)}</p>
                    <p className="text-[10px] text-slate-400 truncate mt-0.5">{currentUser.email}</p>
                  </div>

                  <div className="py-1">
                    <button
                      onClick={() => {
                        setShowProfileModal(true);
                        setShowUserMenu(false);
                      }}
                      className="w-full text-left px-3 py-2 rounded-xl text-xs font-medium text-slate-200 hover:bg-slate-900/80 flex items-center gap-2.5 transition-colors"
                    >
                      <UserIcon className="w-4 h-4 text-cyan-400" />
                      <span>Mi Perfil</span>
                    </button>

                    <button
                      onClick={() => {
                        localStorage.removeItem(`xion_onboarding_completed_${currentUser.id}`);
                        setCurrentUser({ ...currentUser, onboarding_completed: false, is_new_user: true });
                        setShowUserMenu(false);
                      }}
                      className="w-full text-left px-3 py-2 rounded-xl text-xs font-medium text-cyan-300 hover:bg-cyan-950/40 flex items-center gap-2.5 transition-colors"
                    >
                      <Sparkles className="w-4 h-4 text-cyan-400" />
                      <span>Seleccionar Rol / Onboarding</span>
                    </button>
                  </div>

                  {/* Fast RBAC Switch Section (Dev Mode Only) */}
                  {import.meta.env.DEV && (
                    <div className="pt-2 border-t border-slate-800/80">
                      <div className="px-3 py-1 text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
                        <Zap className="w-3 h-3 text-cyan-400" />
                        <span>Bypass / Cambiar Rol</span>
                      </div>
                      <div className="grid grid-cols-2 gap-1 mt-1">
                        {(['OWNER', 'ADMIN', 'BRANCH_MANAGER', 'SUPERVISOR', 'AUDITOR', 'CASHIER'] as Role[]).map((r) => (
                          <button
                            key={r}
                            onClick={() => handleSwitchRole(r)}
                            className={`text-left px-2 py-1.5 rounded-lg text-[10px] font-semibold transition-colors flex items-center justify-between ${currentUser.role === r ? 'bg-cyan-500/20 text-cyan-300' : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900'
                              }`}
                          >
                            <span className="truncate">{r}</span>
                            {currentUser.role === r && <span className="w-1.5 h-1.5 rounded-full bg-cyan-400" />}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* 6. Tuerca de Configuración General con Menú Desplegable (TRIAK POS Parity) */}
            <div className="relative" ref={settingsMenuRef}>
              <button
                onClick={() => {
                  setShowSettingsMenu(!showSettingsMenu);
                  setShowUserMenu(false);
                }}
                className="flex h-8 w-8 sm:h-10 sm:w-10 items-center justify-center rounded-lg sm:rounded-xl bg-[#161618] border border-white/10 text-slate-200 hover:text-[#FF7315] hover:border-white/20 transition-all focus:outline-none focus:ring-2 focus:ring-[#FF7315]/20"
                title="Configuración general"
              >
                <Settings className="h-4 w-4 sm:h-4.5 sm:w-4.5 text-slate-200" />
                <span className="sr-only">Configuración general</span>
              </button>

              {/* Settings Dropdown Menu */}
              {showSettingsMenu && (
                <div className="absolute right-0 top-12 w-60 glass-panel border border-slate-800 rounded-2xl p-2 shadow-2xl z-50 animate-in fade-in zoom-in-95 duration-150 space-y-1">
                  {/* Configuraciones */}
                  {canAccessModule('settings') && (
                    <button
                      onClick={() => {
                        setActiveTab('settings');
                        setShowSettingsMenu(false);
                      }}
                      className="w-full text-left px-3 py-2 rounded-xl text-xs font-medium text-slate-200 hover:bg-slate-900/80 flex items-center gap-2.5 transition-colors"
                    >
                      <Settings className="w-4 h-4 text-cyan-400" />
                      <span>Configuraciones</span>
                    </button>
                  )}

                  {/* Preferencias */}
                  {canAccessModule('preferences') && (
                    <button
                      onClick={() => {
                        setActiveTab('preferences');
                        setShowSettingsMenu(false);
                      }}
                      className="w-full text-left px-3 py-2 rounded-xl text-xs font-medium text-slate-200 hover:bg-slate-900/80 flex items-center gap-2.5 transition-colors"
                    >
                      <Palette className="w-4 h-4 text-cyan-400" />
                      <span>Preferencias</span>
                    </button>
                  )}

                  {/* Mi Cuenta */}
                  {canAccessModule('billing') && (
                    <button
                      onClick={() => {
                        setActiveTab('billing');
                        setShowSettingsMenu(false);
                      }}
                      className="w-full text-left px-3 py-2 rounded-xl text-xs font-medium text-slate-200 hover:bg-slate-900/80 flex items-center gap-2.5 transition-colors"
                    >
                      <CreditCard className="w-4 h-4 text-cyan-400" />
                      <span>Mi cuenta</span>
                    </button>
                  )}

                  {/* Ayuda */}
                  <button
                    onClick={() => {
                      setShowHelpModal(true);
                      setShowSettingsMenu(false);
                    }}
                    className="w-full text-left px-3 py-2 rounded-xl text-xs font-medium text-slate-200 hover:bg-slate-900/80 flex items-center gap-2.5 transition-colors"
                  >
                    <HelpCircle className="w-4 h-4 text-amber-400" />
                    <span>Ayuda</span>
                  </button>

                  <div className="my-1 border-t border-slate-800/80" />

                  {/* Cerrar Sesión */}
                  <button
                    onClick={() => {
                      setShowSettingsMenu(false);
                      onLogout();
                    }}
                    className="w-full text-left px-3 py-2 rounded-xl text-xs font-semibold text-rose-400 hover:bg-rose-500/10 flex items-center gap-2.5 transition-colors"
                  >
                    <LogOut className="w-4 h-4" />
                    <span>Cerrar Sesión</span>
                  </button>
                </div>
              )}
            </div>

          </div>
        </header>



        {/* Content Body */}
        <main className="flex-1 overflow-y-auto px-3 py-3.5 sm:p-6 pb-24 md:pb-6 bg-slate-950/80">
          {isSuspended && activeTab !== 'billing' ? (
            <div className="flex flex-col items-center justify-center min-h-[65vh] max-w-xl mx-auto text-center px-4 py-8 animate-in fade-in zoom-in-95 duration-200">
              <div className="w-16 h-16 sm:w-20 sm:h-20 rounded-3xl bg-rose-500/10 border-2 border-rose-500/30 flex items-center justify-center text-rose-400 mb-5 shadow-xl shadow-rose-950/40">
                <ShieldAlert className="w-8 h-8 sm:w-10 sm:h-10 animate-pulse" />
              </div>

              <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-rose-500/10 border border-rose-500/25 text-rose-300 text-xs font-semibold uppercase tracking-wider mb-3">
                <Lock className="w-3.5 h-3.5" />
                <span>Servicio Suspendido</span>
              </div>

              <h2 className="text-xl sm:text-2xl font-bold text-white mb-2">
                Acceso y Operaciones Bloqueados
              </h2>

              <p className="text-xs sm:text-sm text-slate-300 mb-4 max-w-md">
                Tu suscripción comercial en TRIAK Pay no se encuentra activa o está congelada.
              </p>

              <div className="w-full p-4 rounded-xl bg-rose-950/40 border border-rose-500/20 text-left text-xs text-rose-300/90 mb-6 max-w-md space-y-2">
                <p className="font-semibold text-rose-200 flex items-center gap-1.5">
                  <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
                  <span>Restricciones de seguridad y exportación:</span>
                </p>
                <ul className="list-disc list-inside space-y-1 text-[11px] sm:text-xs text-rose-300/80 pl-1">
                  <li>Bloqueo total de cajas POS y sincronización de ventas.</li>
                  <li>Prohibida la exportación y descarga de inventarios, reportes y clientes.</li>
                  <li>Módulos operativos y compras temporalmente inhabilitados.</li>
                </ul>
                <p className="text-[11px] text-rose-400 pt-1.5 border-t border-rose-500/20">
                  Para restaurar el acceso de inmediato, renueva tu suscripción desde el módulo Mi Cuenta.
                </p>
              </div>

              <div className="flex flex-col sm:flex-row items-center gap-3 w-full sm:w-auto">
                <button
                  type="button"
                  onClick={() => setActiveTab('billing')}
                  className="w-full sm:w-auto px-6 py-3 rounded-xl bg-gradient-to-r from-rose-600 to-rose-500 hover:from-rose-500 hover:to-rose-400 text-white font-bold text-sm shadow-lg shadow-rose-900/30 flex items-center justify-center gap-2 transition-all active:scale-95 min-h-[44px]"
                >
                  <CreditCard className="w-4 h-4" />
                  <span>Ir a Renovar en Mi Cuenta</span>
                </button>
              </div>
            </div>
          ) : (
            <>
              {isSuspended && activeTab === 'billing' && (
                <div className="mb-4 p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-rose-300 animate-in fade-in duration-200">
                  <div className="flex items-center gap-3">
                    <div className="w-9 h-9 rounded-lg bg-rose-500/20 flex items-center justify-center text-rose-400 shrink-0">
                      <AlertTriangle className="w-5 h-5" />
                    </div>
                    <div>
                      <p className="text-xs font-bold text-rose-200">Servicio suspendido en TRIAK Pay.</p>
                      <p className="text-[11px] text-rose-400/80">Estás en el módulo habilitado para consignar tu pago y reactivar tus licencias.</p>
                    </div>
                  </div>
                </div>
              )}
              {children}
            </>
          )}
        </main>

        {/* Notifications Slide-Out Drawer */}
        {showNotifDrawer && (
          <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-sm flex justify-end">
            <div className="w-full max-w-sm h-full glass-panel border-l border-slate-800 p-6 flex flex-col justify-between space-y-4 animate-in slide-in-from-right duration-200">
              <div className="space-y-4">
                <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                  <div className="flex items-center gap-2">
                    <Bell className="w-5 h-5 text-cyan-400" />
                    <h4 className="font-bold text-sm text-white">Centro de Notificaciones</h4>
                  </div>
                  <button onClick={() => setShowNotifDrawer(false)} className="text-slate-400 hover:text-white">
                    <X className="w-4 h-4" />
                  </button>
                </div>

                <div className="space-y-3 overflow-y-auto max-h-[75vh] pr-1">
                  {notifications.map((n) => {
                    const badgeStyles = {
                      URGENT: 'bg-rose-500/10 text-rose-400 border-rose-500/30',
                      WARNING: 'bg-amber-500/10 text-amber-400 border-amber-500/30',
                      INFO: 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30'
                    };
                    return (
                      <div
                        key={n.id}
                        onClick={() => {
                          if (n.link_tab) setActiveTab(n.link_tab);
                          setShowNotifDrawer(false);
                        }}
                        className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800 hover:border-slate-700 cursor-pointer transition-all space-y-1.5"
                      >
                        <div className="flex items-center justify-between">
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${badgeStyles[n.severity]}`}>
                            {n.severity}
                          </span>
                          <span className="text-[10px] text-slate-500">{n.timestamp}</span>
                        </div>
                        <h5 className="text-xs font-bold text-slate-100">{n.title}</h5>
                        <p className="text-[11px] text-slate-400 leading-tight">{n.message}</p>
                      </div>
                    );
                  })}
                </div>
              </div>

              <button
                onClick={() => setShowNotifDrawer(false)}
                className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-xs font-semibold text-slate-300 border border-slate-800"
              >
                Cerrar Panel
              </button>
            </div>
          </div>
        )}

        {/* Ayuda y Soporte Modal (from Settings Dropdown) */}
        {showHelpModal && (
          <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
            <div className="w-full max-w-lg glass-panel border border-slate-800 rounded-2xl p-6 shadow-2xl space-y-5 animate-in zoom-in-95 duration-200">
              <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-xl bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-amber-400">
                    <HelpCircle className="w-4.5 h-4.5" />
                  </div>
                  <div>
                    <h3 className="font-bold text-sm text-slate-100">Centro de Ayuda y Soporte</h3>
                    <p className="text-[11px] text-slate-400">Ecosistema TRIAK Manager & TRIAK POS</p>
                  </div>
                </div>
                <button onClick={() => setShowHelpModal(false)} className="text-slate-400 hover:text-white">
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="space-y-3 text-xs">
                <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800 space-y-1.5">
                  <span className="font-bold text-slate-200 flex items-center gap-2">
                    <BookOpen className="w-4 h-4 text-cyan-400" />
                    Documentación y Manuales
                  </span>
                  <p className="text-slate-400 text-[11px]">
                    Accede a las especificaciones de sincronización bidireccional, gestión de cajas offline y reportes fiscales.
                  </p>
                </div>

                <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800 space-y-1.5">
                  <span className="font-bold text-slate-200 flex items-center gap-2">
                    <PhoneCall className="w-4 h-4 text-emerald-400" />
                    Línea de Asistencia Técnica
                  </span>
                  <p className="text-slate-400 text-[11px]">
                    Soporte directo para incidencias con terminales de punto de venta e impresoras fiscales: soporte@xion.com
                  </p>
                </div>

                <div className="p-3 rounded-xl bg-cyan-500/5 border border-cyan-500/20 text-slate-300 text-[11px]">
                  <strong>Versión actual:</strong> TRIAK Manager v1.0.0-rc2 | TRIAK POS Sync Hub v1.0
                </div>
              </div>

              <button
                onClick={() => setShowHelpModal(false)}
                className="w-full py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white font-bold text-xs shadow-md transition-all"
              >
                Entendido
              </button>
            </div>
          </div>
        )}

        {/* Mi Perfil Modal (from User Dropdown) */}
        {showProfileModal && (
          <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
            <div className="w-full max-w-md glass-panel border border-slate-800 rounded-2xl p-6 shadow-2xl space-y-5 animate-in zoom-in-95 duration-200">
              <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center text-cyan-400">
                    <UserIcon className="w-4.5 h-4.5" />
                  </div>
                  <div>
                    <h3 className="font-bold text-sm text-slate-100">Mi Perfil</h3>
                    <p className="text-[11px] text-slate-400">Información del usuario autenticado</p>
                  </div>
                </div>
                <button onClick={() => setShowProfileModal(false)} className="text-slate-400 hover:text-white">
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="space-y-2.5 text-xs">
                <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 flex justify-between">
                  <span className="text-slate-400">Nombre Completo:</span>
                  <span className="font-bold text-slate-200">{currentUser.full_name}</span>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 flex justify-between">
                  <span className="text-slate-400">Correo Electrónico:</span>
                  <span className="font-bold text-slate-200">{currentUser.email}</span>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 flex justify-between">
                  <span className="text-slate-400">Rol Operativo:</span>
                  <span className="font-bold text-cyan-400">{getRoleLabel(currentUser.role)}</span>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 flex justify-between">
                  <span className="text-slate-400">Sucursal Asignada:</span>
                  <span className="font-bold text-slate-200">{currentUser.branch_name || 'Corporativo / Todas'}</span>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 flex justify-between">
                  <span className="text-slate-400">Estado de Aprobación:</span>
                  <span className="font-bold text-emerald-400">{currentUser.approval_status}</span>
                </div>
              </div>

              <button
                onClick={() => setShowProfileModal(false)}
                className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-slate-200 font-bold text-xs border border-slate-800 transition-all"
              >
                Cerrar
              </button>
            </div>
          </div>
        )}

        {/* Mobile Bottom Navigation Bar (md:hidden — solo módulos permitidos por el backend) */}
        <nav className="md:hidden fixed bottom-0 left-0 right-0 z-40 bg-[#0B0B0D]/95 backdrop-blur-xl border-t border-white/[0.08] px-2 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] shadow-2xl">
          {(() => {
            const primaryCandidates = [
              { id: 'dashboard', label: 'Panel', icon: LayoutDashboard },
              { id: 'seller-dashboard', label: 'Panel', icon: LayoutDashboard },
              { id: 'pos', label: 'Caja', icon: CreditCard },
              { id: 'branches', label: 'Sucursales', icon: Store },
              { id: 'inventory', label: 'Inventario', icon: Package },
              { id: 'purchases', label: 'Compras', icon: ShoppingCart },
              { id: 'sales', label: 'Ventas', icon: ShoppingBag },
              { id: 'clients', label: 'Clientes', icon: UserCheck },
            ].filter((item) => canAccessModule(item.id)).slice(0, 4);
            const primaryIds = new Set(primaryCandidates.map((p) => p.id));

            return (
              <div className="flex items-center justify-around">
                {primaryCandidates.map((item) => {
                  const Icon = item.icon;
                  const isActive = activeTab === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => {
                        setActiveTab(item.id);
                        setShowMobileMoreSheet(false);
                      }}
                      className={`flex-1 flex flex-col items-center justify-center py-0.5 px-1 rounded-xl transition-colors relative ${
                        isActive
                          ? 'text-[#FF7315] font-semibold'
                          : isSuspended ? 'text-slate-600' : 'text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      <div className="p-1 rounded-lg relative">
                        <Icon className="w-5 h-5" />
                        {isSuspended && <span className="absolute top-0 right-0 w-1.5 h-1.5 rounded-full bg-rose-500" />}
                      </div>
                      <span className="text-[11px] tracking-tight mt-0.5 truncate max-w-[60px]">{item.label}</span>
                    </button>
                  );
                })}

                {/* Más Módulos */}
                <button
                  onClick={() => setShowMobileMoreSheet(!showMobileMoreSheet)}
                  className={`flex-1 flex flex-col items-center justify-center py-0.5 px-1 rounded-xl transition-colors relative ${
                    showMobileMoreSheet || !primaryIds.has(activeTab)
                      ? 'text-[#FF7315] font-semibold'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <div className="p-1 rounded-lg relative">
                    <Menu className="w-5 h-5" />
                    {isSuspended ? (
                      <span className="absolute top-1 right-1 w-2 h-2 rounded-full bg-rose-500 ring-2 ring-[#0B0B0D] animate-pulse" />
                    ) : !primaryIds.has(activeTab) ? (
                      <span className="absolute top-1 right-1 w-2 h-2 rounded-full bg-[#FF7315] ring-2 ring-[#0B0B0D]" />
                    ) : null}
                  </div>
                  <span className="text-[11px] tracking-tight mt-0.5 truncate max-w-[60px]">Más</span>
                </button>
              </div>
            );
          })()}
        </nav>

        {/* Mobile More Sheet Modal (md:hidden) */}
        {showMobileMoreSheet && (
          <div className="md:hidden fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex flex-col justify-end animate-in fade-in duration-200">
            <div
              className="fixed inset-0"
              onClick={() => setShowMobileMoreSheet(false)}
            />
            <div className="relative z-10 w-full glass-panel bg-slate-900/95 border-t border-slate-800 rounded-t-3xl p-5 pb-8 space-y-4 max-h-[82vh] overflow-y-auto animate-in slide-in-from-bottom duration-250 shadow-2xl">
              {/* Handle Bar */}
              <div className="w-10 h-1 rounded-full bg-slate-700 mx-auto" />

              <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
                <div>
                  <h4 className="text-sm font-bold text-slate-100">Todos los Módulos</h4>
                  <p className="text-[11px] text-slate-400">Navegación y herramientas de gestión</p>
                </div>
                <button
                  onClick={() => setShowMobileMoreSheet(false)}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              {/* Grid of Secondary Modules (filtrados por permisos del backend) */}
              <div className="grid grid-cols-2 gap-2 text-xs">
                {[
                  { id: 'seller-dashboard', label: 'Panel de Caja', icon: LayoutDashboard },
                  { id: 'pos', label: 'Caja', icon: CreditCard },
                  { id: 'sales', label: 'Ventas', icon: ShoppingBag },
                  { id: 'branches', label: 'Sucursales', icon: Store },
                  { id: 'purchases', label: 'Compras', icon: ShoppingCart },
                  { id: 'catalog', label: 'Catálogo Web', icon: Globe },
                  { id: 'clients', label: 'Clientes', icon: UserCheck },
                  { id: 'payment-methods', label: 'Métodos de Pago', icon: Coins },
                  { id: 'payment-reports', label: 'Reportes de Pago', icon: Receipt },
                  { id: 'reports', label: 'Reportes', icon: FileSpreadsheet },
                  { id: 'users', label: 'Equipo', icon: Users },
                  { id: 'audit', label: 'Actividad', icon: ShieldCheck },
                  { id: 'billing', label: 'Mi Cuenta', icon: CreditCard, highlight: isSuspended },
                  { id: 'settings', label: 'Configuraciones', icon: Settings },
                  { id: 'preferences', label: 'Preferencias', icon: Palette },
                ].filter((item) => canAccessModule(item.id)).map((item) => {
                  const Icon = item.icon;
                  const isActive = activeTab === item.id;
                  const isItemLocked = isSuspended && item.id !== 'billing';
                  return (
                    <button
                      key={item.id}
                      onClick={() => {
                        setActiveTab(item.id);
                        setShowMobileMoreSheet(false);
                      }}
                      className={`flex items-center gap-2.5 p-3 rounded-xl border transition-all text-left relative ${isActive
                          ? 'bg-cyan-500/15 border-cyan-500/40 text-cyan-300 font-semibold shadow-sm'
                          : item.highlight
                          ? 'bg-rose-500/15 border-rose-500/40 text-rose-300 font-bold'
                          : isItemLocked
                          ? 'bg-slate-900/40 border-slate-800/60 text-slate-500'
                          : 'bg-slate-900/60 border-slate-800/80 text-slate-300 hover:bg-slate-800/80'
                        }`}
                    >
                      <div className={`p-1.5 rounded-lg shrink-0 ${
                        isActive
                          ? 'bg-cyan-500/20 text-cyan-300'
                          : item.highlight
                          ? 'bg-rose-500/20 text-rose-300'
                          : isItemLocked
                          ? 'bg-slate-800/50 text-slate-500'
                          : 'bg-slate-800 text-slate-400'
                      }`}>
                        <Icon className="w-4 h-4" />
                      </div>
                      <span className="text-xs font-medium leading-tight truncate flex-1">{item.label}</span>
                      {isItemLocked && <Lock className="w-3.5 h-3.5 text-rose-500/60 shrink-0" />}
                    </button>
                  );
                })}
              </div>

              {/* Tema + Ayuda y Soporte + Cerrar Sesión */}
              <div className="pt-2 border-t border-slate-800/80 flex items-center gap-2">
                <button
                  onClick={toggleTheme}
                  className="flex-1 py-2.5 px-3 rounded-xl bg-slate-800 hover:bg-slate-700/80 text-slate-200 text-xs font-medium flex items-center justify-center gap-2 transition-colors active:scale-95"
                >
                  {isDark ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-cyan-400" />}
                  <span>{isDark ? 'Modo Claro' : 'Modo Oscuro'}</span>
                </button>
                <button
                  onClick={() => {
                    setShowHelpModal(true);
                    setShowMobileMoreSheet(false);
                  }}
                  className="py-2.5 px-3 rounded-xl bg-slate-800 hover:bg-slate-700/80 text-slate-300 text-xs font-medium flex items-center justify-center gap-1.5 transition-colors active:scale-95"
                  title="Ayuda"
                >
                  <HelpCircle className="w-4 h-4 text-amber-400" />
                  <span className="hidden xs:inline">Ayuda</span>
                </button>
                <button
                  onClick={() => {
                    setShowMobileMoreSheet(false);
                    onLogout();
                  }}
                  className="py-2.5 px-3 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/20 text-xs font-medium flex items-center justify-center gap-1.5 transition-colors active:scale-95"
                  title="Cerrar sesión"
                >
                  <LogOut className="w-4 h-4" />
                  <span className="hidden xs:inline">Salir</span>
                </button>
              </div>
            </div>
          </div>
        )}

      </div>
    </div>
  );
};
