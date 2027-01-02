import React, { useState, useEffect } from 'react';
import { DashboardLayout } from './layouts/DashboardLayout';
import { LoginPage } from './pages/LoginPage';
import { DashboardPage } from './pages/DashboardPage';
import { BranchesPage } from './pages/BranchesPage';
import { InventoryPage } from './pages/InventoryPage';
import { PurchasesPage } from './pages/PurchasesPage';
import { UsersPage } from './pages/UsersPage';
import { AuditLogsPage } from './pages/AuditLogsPage';
import { ReportsPage } from './pages/ReportsPage';
import { BillingPage } from './pages/BillingPage';
import { SettingsPage } from './pages/SettingsPage';
import { PaymentMethodsPage } from './pages/PaymentMethodsPage';
import { PaymentReportsPage } from './pages/PaymentReportsPage';
import { PreferencesPage } from './pages/PreferencesPage';
import { ClientsPage } from './pages/ClientsPage';
import { SalesPage } from './pages/SalesPage';
import { PosPage } from './pages/PosPage';
import { SellerDashboardPage } from './pages/SellerDashboardPage';
import { CatalogPage } from './pages/CatalogPage';
import { PublicCatalogPage } from './pages/PublicCatalogPage';
import { OnboardingWizardModal } from './components/OnboardingWizardModal';
import { AppLoadingScreen } from './components/AppLoadingScreen';
import { PendingPairingScreen } from './components/PendingPairingScreen';
import { RoleAccess, User } from './types';
import { api, applySystemPreferences } from './services/api';

export const App: React.FC = () => {
  // Ruta pública completamente aislada (/catalogo/:slug) fuera de DashboardLayout y sin verificación de sesión
  const publicCatalogSlug = (() => {
    if (typeof window === 'undefined') return null;
    const match = window.location.pathname.match(/^\/catalogo\/([^/]+)\/?$/i);
    return match ? decodeURIComponent(match[1]) : null;
  })();

  if (publicCatalogSlug) {
    return <PublicCatalogPage slug={publicCatalogSlug} />;
  }

  const [isPreloading, setIsPreloading] = useState<boolean>(false);
  const [preloadPercent, setPreloadPercent] = useState<number>(0);
  const [preloadStatus, setPreloadStatus] = useState<string>('Inicializando plataforma...');
  const [roleAccess, setRoleAccess] = useState<RoleAccess | null>(null);
  const [isVerifyingAccess, setIsVerifyingAccess] = useState<boolean>(() => {
    try {
      const token = localStorage.getItem('xion_access_token');
      return Boolean(token && !api.isTokenExpired(token));
    } catch {
      return false;
    }
  });
  // 1. Restaurar sesión de forma síncrona desde localStorage para evitar parpadeos y redirección al Login
  const [currentUser, setCurrentUser] = useState<User | null>(() => {
    try {
      const token = localStorage.getItem('xion_access_token');
      const savedUser = localStorage.getItem('xion_user');
      if (token && savedUser) {
        if (api.isTokenExpired(token)) {
          api.logout();
          return null;
        }
        return JSON.parse(savedUser);
      }
    } catch (e) {
      console.error('Error al restaurar sesión de usuario:', e);
    }
    return null;
  });

  // 2. Restaurar última pestaña activa
  const [activeTab, setActiveTab] = useState<string>(() => {
    return localStorage.getItem('xion_active_tab') || 'dashboard';
  });

  const handleTabChange = (tab: string) => {
    if (roleAccess && !roleAccess.allowed_modules.includes(tab)) {
      const fallback = roleAccess.default_module || roleAccess.allowed_modules[0] || 'dashboard';
      setActiveTab(fallback);
      localStorage.setItem('xion_active_tab', fallback);
      return;
    }
    setActiveTab(tab);
    localStorage.setItem('xion_active_tab', tab);
  };

  const applyServerAccess = (access?: RoleAccess | null) => {
    if (!access || !Array.isArray(access.allowed_modules)) return;
    setRoleAccess(access);
    setActiveTab((prev) => {
      const next = access.allowed_modules.includes(prev)
        ? prev
        : access.default_module || access.allowed_modules[0] || 'dashboard';
      localStorage.setItem('xion_active_tab', next);
      return next;
    });
  };

  const verifyUserAndPermissionsFromBackend = async (): Promise<boolean> => {
    setIsVerifyingAccess(true);
    try {
      const profile = await api.getUserProfile();
      if (profile?.user) {
        handleUpdateUser(profile.user);
      }
      if (profile?.access) {
        applyServerAccess(profile.access);
      }
      return true;
    } catch (err: any) {
      if (err?.status === 401 || err?.message?.includes('401')) {
        handleLogout();
      }
      return false;
    } finally {
      setIsVerifyingAccess(false);
    }
  };

  const handleUpdateUser = (user: User | null) => {
    setCurrentUser(user);
    if (user) {
      localStorage.setItem('xion_user', JSON.stringify(user));
    } else {
      localStorage.removeItem('xion_user');
    }
  };

  const handleLogout = () => {
    api.logout();
    setCurrentUser(null);
    setRoleAccess(null);
    setIsVerifyingAccess(false);
  };

  useEffect(() => {
    const token = localStorage.getItem('xion_access_token');
    if (token) {
      if (api.isTokenExpired(token)) {
        handleLogout();
        return;
      }
      // Validación estricta en backend ANTES de renderizar módulos: rol + módulos/acciones permitidas
      verifyUserAndPermissionsFromBackend();
    } else {
      setIsVerifyingAccess(false);
    }

    api.getPreferences().then(applySystemPreferences);

    const onSettingsUpdated = () => {
      if (localStorage.getItem('xion_access_token')) {
        verifyUserAndPermissionsFromBackend();
      }
    };
    window.addEventListener('xion:settings-updated', onSettingsUpdated);
    return () => window.removeEventListener('xion:settings-updated', onSettingsUpdated);
  }, []);

  // Sincronizar persistencia local para usuarios existentes que no requieren onboarding
  useEffect(() => {
    if (currentUser?.id && (currentUser.business_id || currentUser.onboarding_completed === true || currentUser.is_new_user === false)) {
      localStorage.setItem(`xion_onboarding_completed_${currentUser.id}`, 'true');
    }
  }, [currentUser]);

  const handleLoginSuccess = async (user: User | null) => {
    handleUpdateUser(user);
    if (user) {
      if (user.approval_status === 'PENDING' && !user.business_id) {
        return;
      }
      setIsPreloading(true);
      setPreloadPercent(25);
      setPreloadStatus('Verificando permisos de tu cuenta...');
      await verifyUserAndPermissionsFromBackend();
      await api.preloadCoreModules((pct, msg) => {
        setPreloadPercent(Math.max(30, pct));
        setPreloadStatus(msg);
      });
      setIsPreloading(false);
    }
  };

  if (isPreloading || (currentUser && isVerifyingAccess && !roleAccess)) {
    return (
      <AppLoadingScreen 
        progressPercent={isPreloading ? preloadPercent : 45}
        statusLabel={isPreloading ? preloadStatus : 'Verificando permisos de tu cuenta...'}
      />
    );
  }

  if (!currentUser) {
    return <LoginPage onLoginSuccess={handleLoginSuccess} />;
  }

  if (currentUser.approval_status === 'PENDING' && !currentUser.business_id) {
    return (
      <PendingPairingScreen
        currentUser={currentUser}
        onApproved={async (approvedUser) => {
          handleUpdateUser(approvedUser);
          setIsPreloading(true);
          await api.preloadCoreModules((pct, msg) => {
            setPreloadPercent(pct);
            setPreloadStatus(msg);
          });
          setIsPreloading(false);
        }}
        onLogout={handleLogout}
      />
    );
  }

  // Validación estricta: El formulario de onboarding inicial ÚNICAMENTE se muestra si el usuario es nuevo
  // (es decir, no existía previamente en la base de datos con empresa o registro previo completado).
  const isExistingUserInDb = Boolean(currentUser.business_id) || currentUser.is_new_user === false || currentUser.onboarding_completed === true;
  const isLocallyCompleted = localStorage.getItem(`xion_onboarding_completed_${currentUser.id}`) === 'true';

  const needsOnboarding = !isExistingUserInDb && !isLocallyCompleted && (currentUser.is_new_user === true || currentUser.onboarding_completed === false);

  // No renderizar la aplicación principal hasta completar el formulario inicial
  if (needsOnboarding) {
    return (
      <OnboardingWizardModal
        currentUser={currentUser}
        onCompleted={async (updatedUser) => {
          // Primero verificar y cargar usuario + roles/módulos reales desde PostgreSQL antes de renderizar la app
          await verifyUserAndPermissionsFromBackend();
          if (updatedUser.approval_status === 'PENDING' && !updatedUser.business_id) {
            handleUpdateUser(updatedUser);
          }
        }}
      />
    );
  }

  const effectiveTab =
    roleAccess && !roleAccess.allowed_modules.includes(activeTab)
      ? roleAccess.default_module || roleAccess.allowed_modules[0] || 'dashboard'
      : activeTab;

  const renderContent = () => {
    switch (effectiveTab) {
      case 'dashboard':
        return <DashboardPage />;
      case 'seller-dashboard':
        return <SellerDashboardPage onNavigate={setActiveTab} />;
      case 'pos':
        return <PosPage />;
      case 'sales':
        return <SalesPage />;
      case 'branches':
        return <BranchesPage />;
      case 'inventory':
        return <InventoryPage />;
      case 'catalog':
        return <CatalogPage />;
      case 'purchases':
        return <PurchasesPage />;
      case 'payment-methods':
        return <PaymentMethodsPage />;
      case 'payment-reports':
        return <PaymentReportsPage />;
      case 'users':
        return <UsersPage />;
      case 'clients':
        return <ClientsPage />;
      case 'audit':
        return <AuditLogsPage />;
      case 'reports':
        return <ReportsPage />;
      case 'billing':
        return <BillingPage onNavigateToPaymentReports={() => setActiveTab('payment-reports')} />;
      case 'settings':
        return <SettingsPage />;
      case 'preferences':
        return <PreferencesPage />;
      default:
        return <DashboardPage />;
    }
  };


  return (
    <DashboardLayout
      activeTab={effectiveTab}
      setActiveTab={handleTabChange}
      currentUser={currentUser}
      setCurrentUser={handleUpdateUser}
      roleAccess={roleAccess}
      onLogout={handleLogout}
    >
      {renderContent()}
    </DashboardLayout>
  );
};

export default App;
