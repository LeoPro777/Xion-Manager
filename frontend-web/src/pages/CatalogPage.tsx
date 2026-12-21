import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Globe,
  Copy,
  Check,
  ExternalLink,
  Download,
  FileText,
  QrCode,
  Save,
  AlertTriangle,
  Store,
  MessageCircle,
  Eye,
  EyeOff,
  SlidersHorizontal,
  Printer,
  X,
  Package,
  RefreshCw,
} from 'lucide-react';
import { api, resolveImageUrl } from '../services/api';
import { Branch, CatalogConfig, PriceDisplayMode, ProductInventory } from '../types';
import { QrCodeSvg } from '../components/QrCodeSvg';

export const CatalogPage: React.FC = () => {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const [branches, setBranches] = useState<Branch[]>([]);
  const [products, setProducts] = useState<ProductInventory[]>([]);
  const [exchangeRate, setExchangeRate] = useState<number>(0);

  // Saved server snapshot (to detect slug change while active)
  const [savedConfig, setSavedConfig] = useState<CatalogConfig | null>(null);

  // Form state
  const [isActive, setIsActive] = useState(false);
  const [slug, setSlug] = useState('');
  const [branchId, setBranchId] = useState<string>('');
  const [displayName, setDisplayName] = useState('');
  const [description, setDescription] = useState('');
  const [whatsappNumber, setWhatsappNumber] = useState('');
  const [priceDisplayMode, setPriceDisplayMode] = useState<PriceDisplayMode>('BOTH');
  const [hideOutOfStock, setHideOutOfStock] = useState(false);
  const [minStockThreshold, setMinStockThreshold] = useState<number>(0);

  // Distribution helpers
  const [copied, setCopied] = useState(false);
  const [showSlugWarning, setShowSlugWarning] = useState(false);
  const qrContainerRef = useRef<HTMLDivElement>(null);

  // PDF Modal & Options (Client-side printing)
  const [showPdfModal, setShowPdfModal] = useState(false);
  const [pdfSelectedCategories, setPdfSelectedCategories] = useState<string[]>([]);
  const [pdfIncludePhotos, setPdfIncludePhotos] = useState(true);
  const [pdfCurrencyMode, setPdfCurrencyMode] = useState<PriceDisplayMode>('BOTH');
  const [pdfGeneratedAt, setPdfGeneratedAt] = useState<string>('');

  const loadData = async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const [cfg, brs, inv, rateCfg] = await Promise.all([
        api.getCatalogConfig(),
        api.getBranches().catch(() => [] as Branch[]),
        api.getInventory().catch(() => [] as ProductInventory[]),
        api.getExchangeRate().catch(() => ({ current_exchange_rate_bs: 0 })),
      ]);
      setSavedConfig(cfg);
      setBranches(brs);
      setProducts(inv);
      setExchangeRate(Number(rateCfg?.current_exchange_rate_bs || 0));

      setIsActive(Boolean(cfg.is_active));
      setSlug(cfg.slug || '');
      setBranchId(cfg.branch_id || '');
      setDisplayName(cfg.display_name || '');
      setDescription(cfg.description || '');
      setWhatsappNumber(cfg.whatsapp_number || '');
      setPriceDisplayMode((cfg.price_display_mode as PriceDisplayMode) || 'BOTH');
      setHideOutOfStock(Boolean(cfg.hide_out_of_stock));
      setMinStockThreshold(Number(cfg.min_stock_threshold || 0));
      setPdfCurrencyMode((cfg.price_display_mode as PriceDisplayMode) || 'BOTH');
    } catch (err: any) {
      setErrorMsg(err?.message || 'Error al cargar la configuración del catálogo.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const sanitizedSlug = useMemo(
    () =>
      slug
        .toLowerCase()
        .replace(/[^a-z0-9-]+/g, '-')
        .replace(/-{2,}/g, '-')
        .replace(/^-|-$/g, ''),
    [slug]
  );

  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  const previewPublicUrl = `${origin}/catalogo/${sanitizedSlug || 'mi-tienda'}`;
  const livePublicUrl = savedConfig?.slug ? `${origin}/catalogo/${savedConfig.slug}` : previewPublicUrl;

  const isSlugChangingWhileActive = Boolean(
    savedConfig?.id &&
      savedConfig.is_active &&
      sanitizedSlug &&
      sanitizedSlug !== savedConfig.slug
  );

  const persistConfig = async () => {
    setSaving(true);
    setErrorMsg('');
    setSuccessMsg('');
    setShowSlugWarning(false);
    try {
      const updated = await api.saveCatalogConfig({
        branch_id: branchId || null,
        slug: sanitizedSlug,
        is_active: isActive,
        display_name: displayName.trim(),
        description: description.trim(),
        whatsapp_number: whatsappNumber.replace(/\D+/g, ''),
        price_display_mode: priceDisplayMode,
        hide_out_of_stock: hideOutOfStock,
        min_stock_threshold: Math.max(0, Number(minStockThreshold) || 0),
      });
      setSavedConfig(updated);
      setSlug(updated.slug);
      setWhatsappNumber(updated.whatsapp_number || '');
      setSuccessMsg('Configuración del catálogo guardada correctamente.');
      setTimeout(() => setSuccessMsg(''), 3500);
    } catch (err: any) {
      setErrorMsg(err?.message || 'Error al guardar la configuración.');
    } finally {
      setSaving(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSlugChangingWhileActive) {
      setShowSlugWarning(true);
      return;
    }
    await persistConfig();
  };

  const handleCopyLink = async () => {
    try {
      await navigator.clipboard.writeText(livePublicUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      const input = document.createElement('input');
      input.value = livePublicUrl;
      document.body.appendChild(input);
      input.select();
      document.execCommand('copy');
      document.body.removeChild(input);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleDownloadQrPng = () => {
    const svg = qrContainerRef.current?.querySelector('svg');
    if (!svg) return;
    const serializer = new XMLSerializer();
    const svgStr = serializer.serializeToString(svg);
    const blob = new Blob([svgStr], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement('canvas');
      const pad = 40;
      canvas.width = 600 + pad * 2;
      canvas.height = 660 + pad * 2;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, pad, pad, 600, 600);
      ctx.fillStyle = '#0F172A';
      ctx.font = 'bold 24px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(displayName || 'Catálogo Digital', canvas.width / 2, 600 + pad + 36);
      URL.revokeObjectURL(url);

      const link = document.createElement('a');
      link.download = `QR_Catalogo_${savedConfig?.slug || sanitizedSlug || 'xion'}.png`;
      link.href = canvas.toDataURL('image/png');
      link.click();
    };
    img.src = url;
  };

  // Visible products for PDF export
  const catalogEligibleProducts = useMemo(() => {
    return products.filter((p) => {
      if (p.show_in_catalog === false) return false;
      if (branchId && p.branch_id && p.branch_id !== branchId) return false;
      const isService = (p.product_type || 'physical') === 'service';
      if (hideOutOfStock && !isService && Number(p.current_stock || 0) <= Number(minStockThreshold || 0)) {
        return false;
      }
      return true;
    });
  }, [products, branchId, hideOutOfStock, minStockThreshold]);

  const availableCategories = useMemo(() => {
    return Array.from(new Set(catalogEligibleProducts.map((p) => (p.category || 'General').trim() || 'General'))).sort();
  }, [catalogEligibleProducts]);

  const pdfGroupedProducts = useMemo(() => {
    const filtered =
      pdfSelectedCategories.length === 0
        ? catalogEligibleProducts
        : catalogEligibleProducts.filter((p) =>
            pdfSelectedCategories.includes((p.category || 'General').trim() || 'General')
          );
    const map: Record<string, ProductInventory[]> = {};
    for (const p of filtered) {
      const cat = (p.category || 'General').trim() || 'General';
      if (!map[cat]) map[cat] = [];
      map[cat].push(p);
    }
    return Object.entries(map).sort(([a], [b]) => a.localeCompare(b));
  }, [catalogEligibleProducts, pdfSelectedCategories]);

  const handleOpenPdfModal = () => {
    setPdfSelectedCategories([]);
    setPdfCurrencyMode(priceDisplayMode);
    setShowPdfModal(true);
  };

  const handleTriggerPrintPdf = () => {
    const nowLabel = new Date().toLocaleString('es-VE', {
      dateStyle: 'medium',
      timeStyle: 'short',
    });
    setPdfGeneratedAt(nowLabel);
    setTimeout(() => {
      window.print();
    }, 120);
  };

  const togglePdfCategory = (cat: string) => {
    setPdfSelectedCategories((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  };

  const visibleCount = products.filter((p) => p.show_in_catalog !== false).length;
  const hiddenCount = products.length - visibleCount;

  if (loading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-10 bg-slate-900 rounded-xl w-64 border border-slate-800" />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-7 h-[480px] bg-slate-900 rounded-xl border border-slate-800" />
          <div className="lg:col-span-5 h-[480px] bg-slate-900 rounded-xl border border-slate-800" />
        </div>
      </div>
    );
  }

  return (
    <>
      <div className="space-y-5 print:hidden">
        {/* Top Summary Strip */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h2 className="text-lg sm:text-xl font-bold text-slate-100 tracking-tight">
                Catálogo Web Público
              </h2>
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                  savedConfig?.is_active
                    ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                    : 'bg-slate-800 text-slate-400 border-slate-700'
                }`}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${savedConfig?.is_active ? 'bg-emerald-400' : 'bg-slate-500'}`} />
                {savedConfig?.is_active ? 'Publicado' : 'Inactivo'}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Vitrina digital para WhatsApp, Instagram y código QR · <strong className="text-slate-200">{visibleCount}</strong> productos visibles · <strong className="text-slate-400">{hiddenCount}</strong> ocultos
            </p>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={handleOpenPdfModal}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-200 text-xs font-medium transition-colors"
            >
              <FileText className="w-3.5 h-3.5 text-cyan-400" />
              <span>Exportar PDF</span>
            </button>
            {savedConfig?.id && savedConfig.is_active && (
              <button
                type="button"
                onClick={() => window.open(livePublicUrl, '_blank', 'noopener,noreferrer')}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold transition-colors"
              >
                <ExternalLink className="w-3.5 h-3.5" />
                <span>Abrir Catálogo</span>
              </button>
            )}
          </div>
        </div>

        {errorMsg && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {successMsg && (
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
            <Check className="w-4 h-4 shrink-0" />
            <span>{successMsg}</span>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* LEFT: Configuration Form */}
          <form
            onSubmit={handleSubmit}
            className="lg:col-span-7 bg-slate-900 border border-slate-800/80 rounded-xl p-5 space-y-5"
          >
            <div className="flex items-center justify-between pb-3.5 border-b border-slate-800/80">
              <div className="flex items-center gap-2">
                <SlidersHorizontal className="w-4 h-4 text-cyan-400" />
                <h3 className="text-sm font-semibold text-slate-100">Configuración del Catálogo</h3>
              </div>

              {/* Master Switch */}
              <label className="inline-flex items-center gap-2.5 cursor-pointer select-none">
                <span className="text-xs font-medium text-slate-300">
                  {isActive ? 'Catálogo Activo' : 'Catálogo Apagado'}
                </span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={isActive}
                  onClick={() => setIsActive(!isActive)}
                  className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                    isActive ? 'bg-emerald-500' : 'bg-slate-700'
                  }`}
                >
                  <span
                    className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
                      isActive ? 'translate-x-6' : 'translate-x-1'
                    }`}
                  />
                </button>
              </label>
            </div>

            {/* Slug + URL Preview */}
            <div className="space-y-1.5">
              <label className="block text-xs font-medium text-slate-300">
                Identificador de enlace público (Slug) *
              </label>
              <div className="flex items-center rounded-xl bg-slate-950 border border-slate-800 focus-within:border-cyan-500/60 overflow-hidden">
                <span className="px-3 py-2.5 text-xs text-slate-500 bg-slate-900/80 border-r border-slate-800 select-none font-mono">
                  /catalogo/
                </span>
                <input
                  type="text"
                  required
                  minLength={3}
                  maxLength={80}
                  value={slug}
                  onChange={(e) => setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ''))}
                  placeholder="mi-tienda-principal"
                  className="w-full bg-transparent px-3 py-2.5 text-xs font-mono text-cyan-400 focus:outline-none"
                />
              </div>
              <p className="text-[11px] text-slate-500 font-mono truncate">
                Vista previa: <span className="text-slate-300">{previewPublicUrl}</span>
              </p>
            </div>

            {/* Identity & Branch */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-slate-300">
                  Nombre Comercial *
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  maxLength={150}
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Ej: Comercial Xion C.A."
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500/60"
                />
              </div>

              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-slate-300 flex items-center gap-1.5">
                  <Store className="w-3.5 h-3.5 text-slate-500" />
                  <span>Sucursal / Alcance de Inventario</span>
                </label>
                <select
                  value={branchId}
                  onChange={(e) => setBranchId(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500/60"
                >
                  <option value="">Todas las sucursales (Consolidado)</option>
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="block text-xs font-medium text-slate-300">
                Mensaje de bienvenida u horario (Opcional)
              </label>
              <textarea
                rows={2}
                maxLength={500}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Ej: Pedidos por WhatsApp · Lun a Sáb 8:00 AM - 6:00 PM · Delivery disponible"
                className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-100 placeholder-slate-600 focus:outline-none focus:border-cyan-500/60"
              />
            </div>

            {/* WhatsApp + Price Display Mode */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-slate-300 flex items-center gap-1.5">
                  <MessageCircle className="w-3.5 h-3.5 text-emerald-400" />
                  <span>WhatsApp (Formato internacional)</span>
                </label>
                <input
                  type="text"
                  inputMode="numeric"
                  value={whatsappNumber}
                  onChange={(e) => setWhatsappNumber(e.target.value.replace(/\D+/g, '').slice(0, 15))}
                  placeholder="584141234567"
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs font-mono text-slate-100 placeholder-slate-600 focus:outline-none focus:border-cyan-500/60"
                />
                <p className="text-[11px] text-slate-500">
                  Solo dígitos sin "+" ni espacios. Si queda vacío, el catálogo funciona como vitrina sin botón de WhatsApp.
                </p>
              </div>

              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-slate-300">
                  Visualización de Precios
                </label>
                <select
                  value={priceDisplayMode}
                  onChange={(e) => setPriceDisplayMode(e.target.value as PriceDisplayMode)}
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500/60"
                >
                  <option value="BOTH">USD y Bolívares (Tasa BCV vigente)</option>
                  <option value="USD_ONLY">Solo Dólares (USD)</option>
                  <option value="VES_ONLY">Solo Bolívares (Bs)</option>
                  <option value="HIDDEN">Ocultar precios ("Consultar")</option>
                </select>
                {exchangeRate > 0 && (
                  <p className="text-[11px] text-slate-500 font-mono">
                    Tasa activa actual: {exchangeRate.toFixed(2)} Bs/$
                  </p>
                )}
              </div>
            </div>

            {/* Inventory Rules */}
            <div className="p-4 rounded-xl bg-slate-950/70 border border-slate-800/80 space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="text-xs font-semibold text-slate-200">Ocultar productos agotados</div>
                  <div className="text-[11px] text-slate-500">
                    Solo muestra artículos físicos cuya existencia supere el margen de seguridad.
                  </div>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={hideOutOfStock}
                  onClick={() => setHideOutOfStock(!hideOutOfStock)}
                  className={`relative inline-flex h-5 w-10 items-center rounded-full transition-colors shrink-0 ${
                    hideOutOfStock ? 'bg-cyan-500' : 'bg-slate-700'
                  }`}
                >
                  <span
                    className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white transition-transform ${
                      hideOutOfStock ? 'translate-x-5' : 'translate-x-1'
                    }`}
                  />
                </button>
              </div>

              <div className="flex items-center justify-between gap-3 pt-2 border-t border-slate-800/70">
                <div>
                  <div className="text-xs font-medium text-slate-300">Margen de seguridad de stock</div>
                  <div className="text-[11px] text-slate-500">
                    Dejar de mostrar como disponible cuando queden ≤ N unidades (por defecto 0).
                  </div>
                </div>
                <input
                  type="number"
                  min={0}
                  step={1}
                  value={minStockThreshold}
                  onChange={(e) => setMinStockThreshold(Math.max(0, parseInt(e.target.value, 10) || 0))}
                  className="w-24 bg-slate-900 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs font-mono text-slate-100 text-right focus:outline-none focus:border-cyan-500/60"
                />
              </div>
            </div>

            <div className="pt-2 flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white text-xs font-semibold transition-colors"
              >
                {saving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                <span>{saving ? 'Guardando...' : 'Guardar Configuración'}</span>
              </button>
            </div>
          </form>

          {/* RIGHT: Distribution Panel (Link, QR, PDF) */}
          <div className="lg:col-span-5 space-y-4">
            <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-5 space-y-4">
              <div className="flex items-center gap-2">
                <Globe className="w-4 h-4 text-cyan-400" />
                <h3 className="text-sm font-semibold text-slate-100">Distribución y Código QR</h3>
              </div>

              {/* URL Copy Box */}
              <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 space-y-2.5">
                <div className="text-[11px] text-slate-400">Enlace público para clientes</div>
                <div className="font-mono text-xs text-cyan-400 break-all">{livePublicUrl}</div>
                <div className="flex items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={handleCopyLink}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-200 text-xs font-medium transition-colors"
                  >
                    {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5 text-slate-400" />}
                    <span>{copied ? 'Copiado' : 'Copiar enlace'}</span>
                  </button>
                  <button
                    type="button"
                    disabled={!savedConfig?.id || !savedConfig.is_active}
                    onClick={() => window.open(livePublicUrl, '_blank', 'noopener,noreferrer')}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-40 border border-slate-800 text-slate-200 text-xs font-medium transition-colors"
                  >
                    <ExternalLink className="w-3.5 h-3.5 text-cyan-400" />
                    <span>Abrir pestaña</span>
                  </button>
                </div>
              </div>

              {/* QR Preview & Download */}
              <div className="p-4 rounded-xl bg-slate-950/80 border border-slate-800 flex flex-col items-center text-center space-y-3">
                <div ref={qrContainerRef} className="p-2 bg-white rounded-xl shadow-sm">
                  <QrCodeSvg value={livePublicUrl} size={172} logoText="X" />
                </div>
                <div className="space-y-0.5">
                  <div className="text-xs font-semibold text-slate-200 flex items-center justify-center gap-1.5">
                    <QrCode className="w-3.5 h-3.5 text-cyan-400" />
                    <span>QR listo para mostrador o redes</span>
                  </div>
                  <p className="text-[11px] text-slate-500">
                    Apunta directamente a <span className="font-mono text-slate-400">/catalogo/{savedConfig?.slug || sanitizedSlug}</span>
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleDownloadQrPng}
                  className="w-full inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-200 text-xs font-medium transition-colors"
                >
                  <Download className="w-3.5 h-3.5 text-cyan-400" />
                  <span>Descargar QR (PNG)</span>
                </button>
              </div>

              {/* PDF Quick Action Card */}
              <div className="p-4 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-slate-200">Catálogo Imprimible / PDF</div>
                  <div className="text-[11px] text-slate-500">
                    Generación 100% en tu navegador (Carta/A4) agrupado por categorías.
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleOpenPdfModal}
                  className="shrink-0 inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/30 text-cyan-300 text-xs font-semibold transition-colors"
                >
                  <Printer className="w-3.5 h-3.5" />
                  <span>Generar PDF</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* WARNING MODAL: Slug Change while Active */}
      {showSlugWarning && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4 print:hidden">
          <div className="bg-slate-900 border border-amber-500/30 rounded-2xl max-w-md w-full p-5 space-y-4">
            <div className="flex items-start gap-3">
              <div className="p-2 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-400 shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <h4 className="text-sm font-bold text-slate-100">¿Cambiar enlace del catálogo activo?</h4>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Al cambiar el slug de <span className="font-mono text-slate-200">/{savedConfig?.slug}</span> a{' '}
                  <span className="font-mono text-cyan-400">/{sanitizedSlug}</span>, el enlace y los códigos QR anteriores dejarán de funcionar inmediatamente.
                </p>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-800">
              <button
                type="button"
                onClick={() => setShowSlugWarning(false)}
                className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={persistConfig}
                className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-bold"
              >
                Sí, cambiar enlace
              </button>
            </div>
          </div>
        </div>
      )}

      {/* PDF QUICK CONFIG MODAL */}
      {showPdfModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4 print:hidden">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-lg w-full p-5 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <h4 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                <FileText className="w-4 h-4 text-cyan-400" />
                Configurar Exportación a PDF
              </h4>
              <button onClick={() => setShowPdfModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-4 text-xs">
              {/* Categories selection */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-200">Categorías a incluir</span>
                  <button
                    type="button"
                    onClick={() => setPdfSelectedCategories([])}
                    className="text-[11px] text-cyan-400 hover:underline"
                  >
                    {pdfSelectedCategories.length === 0 ? 'Todas seleccionadas' : 'Seleccionar todas'}
                  </button>
                </div>
                <div className="flex flex-wrap gap-1.5 max-h-32 overflow-y-auto p-2 rounded-xl bg-slate-950 border border-slate-800">
                  {availableCategories.map((cat) => {
                    const active = pdfSelectedCategories.length === 0 || pdfSelectedCategories.includes(cat);
                    return (
                      <button
                        key={cat}
                        type="button"
                        onClick={() => togglePdfCategory(cat)}
                        className={`px-2.5 py-1 rounded-lg border text-[11px] font-medium transition-colors ${
                          active
                            ? 'bg-cyan-500/15 border-cyan-500/40 text-cyan-300'
                            : 'bg-slate-900 border-slate-800 text-slate-500'
                        }`}
                      >
                        {cat}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Layout mode */}
              <div className="grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  onClick={() => setPdfIncludePhotos(true)}
                  className={`p-3 rounded-xl border text-left transition-colors ${
                    pdfIncludePhotos
                      ? 'bg-cyan-500/10 border-cyan-500/40 text-cyan-300'
                      : 'bg-slate-950 border-slate-800 text-slate-400'
                  }`}
                >
                  <div className="font-semibold flex items-center gap-1.5">
                    <Eye className="w-3.5 h-3.5" />
                    <span>Con fotos</span>
                  </div>
                  <div className="text-[10px] opacity-80 mt-0.5">Tarjetas visuales con miniatura</div>
                </button>

                <button
                  type="button"
                  onClick={() => setPdfIncludePhotos(false)}
                  className={`p-3 rounded-xl border text-left transition-colors ${
                    !pdfIncludePhotos
                      ? 'bg-cyan-500/10 border-cyan-500/40 text-cyan-300'
                      : 'bg-slate-950 border-slate-800 text-slate-400'
                  }`}
                >
                  <div className="font-semibold flex items-center gap-1.5">
                    <EyeOff className="w-3.5 h-3.5" />
                    <span>Lista compacta</span>
                  </div>
                  <div className="text-[10px] opacity-80 mt-0.5">Solo texto, ideal para listas largas</div>
                </button>
              </div>

              {/* Currency mode */}
              <div className="space-y-1.5">
                <label className="block font-semibold text-slate-200">Moneda en el documento</label>
                <select
                  value={pdfCurrencyMode}
                  onChange={(e) => setPdfCurrencyMode(e.target.value as PriceDisplayMode)}
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-slate-100"
                >
                  <option value="BOTH">USD y Bolívares</option>
                  <option value="USD_ONLY">Solo USD</option>
                  <option value="VES_ONLY">Solo Bolívares (Bs)</option>
                  <option value="HIDDEN">Sin precios ("Consultar")</option>
                </select>
              </div>

              <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-[11px] text-slate-400 flex items-center justify-between">
                <span>Artículos listos para imprimir:</span>
                <strong className="text-slate-100 font-mono">
                  {pdfGroupedProducts.reduce((acc, [, list]) => acc + list.length, 0)} productos
                </strong>
              </div>
            </div>

            <div className="pt-3 border-t border-slate-800 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowPdfModal(false)}
                className="px-4 py-2 rounded-xl bg-slate-800 text-slate-300 text-xs font-medium"
              >
                Cerrar
              </button>
              <button
                type="button"
                onClick={handleTriggerPrintPdf}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold"
              >
                <Printer className="w-3.5 h-3.5" />
                <span>Imprimir / Guardar PDF</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* DEDICATED PRINTABLE PDF VIEW (@media print only) */}
      <div className="xion-catalog-print-area hidden print:block bg-white text-slate-900 p-6">
        <div className="border-b-2 border-slate-900 pb-4 mb-6 flex items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-950">{displayName || 'Catálogo de Productos'}</h1>
            {description && <p className="text-xs text-slate-600 mt-1">{description}</p>}
            {whatsappNumber && (
              <p className="text-xs font-semibold text-slate-800 mt-1">
                WhatsApp: +{whatsappNumber}
              </p>
            )}
          </div>
          <div className="text-right text-xs text-slate-600">
            <div className="font-semibold text-slate-900">Fecha de emisión</div>
            <div>{pdfGeneratedAt || new Date().toLocaleString('es-VE')}</div>
            {exchangeRate > 0 && (pdfCurrencyMode === 'BOTH' || pdfCurrencyMode === 'VES_ONLY') && (
              <div className="mt-0.5 font-mono">Tasa ref.: {exchangeRate.toFixed(2)} Bs/$</div>
            )}
          </div>
        </div>

        <div className="space-y-6">
          {pdfGroupedProducts.map(([catName, catItems]) => (
            <section key={catName} className="space-y-3">
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-800 border-b border-slate-300 pb-1">
                {catName} ({catItems.length})
              </h2>

              {pdfIncludePhotos ? (
                <div className="grid grid-cols-3 gap-3">
                  {catItems.map((item) => {
                    const imgUrl = resolveImageUrl(item.image_url, 'thumb');
                    const usd = Number(item.sale_price || 0);
                    const bs = exchangeRate > 0 ? usd * exchangeRate : 0;
                    return (
                      <div
                        key={item.id}
                        className="border border-slate-200 rounded-lg p-2.5 flex gap-2.5 items-center"
                        style={{ breakInside: 'avoid', pageBreakInside: 'avoid' }}
                      >
                        <div className="w-14 h-14 rounded bg-slate-100 flex items-center justify-center overflow-hidden shrink-0">
                          {imgUrl ? (
                            <img src={imgUrl} alt={item.name} className="w-full h-full object-cover" />
                          ) : (
                            <Package className="w-5 h-5 text-slate-400" />
                          )}
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="text-xs font-bold text-slate-900 leading-tight">{item.name}</div>
                          {item.description && (
                            <div className="text-[10px] text-slate-500 truncate mt-0.5">{item.description}</div>
                          )}
                          <div className="mt-1 font-mono text-xs font-bold text-slate-950">
                            {pdfCurrencyMode === 'HIDDEN' && <span className="text-slate-600 font-sans">Consultar</span>}
                            {(pdfCurrencyMode === 'USD_ONLY' || pdfCurrencyMode === 'BOTH') && (
                              <span>${usd.toFixed(2)}</span>
                            )}
                            {pdfCurrencyMode === 'BOTH' && bs > 0 && (
                              <span className="text-[10px] font-normal text-slate-600 ml-1.5">
                                ({bs.toFixed(2)} Bs)
                              </span>
                            )}
                            {pdfCurrencyMode === 'VES_ONLY' && (
                              <span>{bs > 0 ? `${bs.toFixed(2)} Bs` : 'Consultar'}</span>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-slate-300 text-slate-600">
                      <th className="py-1.5 pr-3">Producto</th>
                      <th className="py-1.5 pr-3">Unidad</th>
                      <th className="py-1.5 text-right">Precio</th>
                    </tr>
                  </thead>
                  <tbody>
                    {catItems.map((item) => {
                      const usd = Number(item.sale_price || 0);
                      const bs = exchangeRate > 0 ? usd * exchangeRate : 0;
                      return (
                        <tr
                          key={item.id}
                          className="border-b border-slate-200"
                          style={{ breakInside: 'avoid', pageBreakInside: 'avoid' }}
                        >
                          <td className="py-1.5 pr-3 font-medium text-slate-900">{item.name}</td>
                          <td className="py-1.5 pr-3 text-slate-600">{item.unit_measure || 'UND'}</td>
                          <td className="py-1.5 text-right font-mono font-semibold text-slate-950">
                            {pdfCurrencyMode === 'HIDDEN' && 'Consultar'}
                            {pdfCurrencyMode === 'USD_ONLY' && `$${usd.toFixed(2)}`}
                            {pdfCurrencyMode === 'VES_ONLY' && (bs > 0 ? `${bs.toFixed(2)} Bs` : 'Consultar')}
                            {pdfCurrencyMode === 'BOTH' &&
                              `$${usd.toFixed(2)}${bs > 0 ? ` · ${bs.toFixed(2)} Bs` : ''}`}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              )}
            </section>
          ))}
        </div>

        <footer className="mt-8 pt-3 border-t border-slate-300 text-[10px] text-slate-500 flex items-center justify-between">
          <span>Precios sujetos a cambio sin previo aviso.</span>
          <span>{livePublicUrl}</span>
        </footer>
      </div>
    </>
  );
};

export default CatalogPage;
