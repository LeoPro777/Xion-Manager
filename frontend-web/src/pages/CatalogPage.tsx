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
  RefreshCw,
} from 'lucide-react';
import { api, resolveImageUrl } from '../services/api';
import { Branch, CatalogConfig, CurrencyCode, PriceDisplayMode, ProductInventory } from '../types';
import { QrCodeSvg } from '../components/QrCodeSvg';
import { useCurrency, formatCurrencyValue, formatRateBadgeSummary, CURRENCIES } from '../utils/currency';

export const CatalogPage: React.FC = () => {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const [branches, setBranches] = useState<Branch[]>([]);
  const [products, setProducts] = useState<ProductInventory[]>([]);
  const [exchangeRate, setExchangeRate] = useState<number>(0);
  const currencyCtx = useCurrency();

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
  const [isPreparingPdf, setIsPreparingPdf] = useState(false);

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
      link.download = `QR_Catalogo_${savedConfig?.slug || sanitizedSlug || 'triak'}.png`;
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

  const escapeHtml = (str: string) =>
    String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');

  const handleTriggerPrintPdf = async () => {
    setIsPreparingPdf(true);
    try {
      const nowLabel = new Date().toLocaleString('es-VE', {
        dateStyle: 'medium',
        timeStyle: 'short',
      });

      const getPdfCodes = (): CurrencyCode[] => {
        if (pdfCurrencyMode === 'HIDDEN') return [];
        if (pdfCurrencyMode === 'BASE_ONLY') return [currencyCtx.baseCurrency];
        if (pdfCurrencyMode === 'USD_ONLY') return ['USD'];
        if (pdfCurrencyMode === 'VES_ONLY') return ['VES'];
        if (pdfCurrencyMode === 'COP_ONLY') return ['COP'];
        return [
          currencyCtx.baseCurrency,
          ...currencyCtx.enabledCurrencies.filter((c) => c !== currencyCtx.baseCurrency),
        ];
      };

      const formatPriceHtml = (item: ProductInventory) => {
        const baseVal = Number(item.sale_price || 0);
        const codes = getPdfCodes();
        if (codes.length === 0) {
          return `<span class="price-muted">Consultar</span>`;
        }
        const [first, ...rest] = codes;
        const mainStr = formatCurrencyValue(currencyCtx.convertTo(baseVal, first), first);
        const restHtml = rest
          .map((c) => `<span class="price-sub">${escapeHtml(formatCurrencyValue(currencyCtx.convertTo(baseVal, c), c))}</span>`)
          .join('');
        return `<span class="price-main">${escapeHtml(mainStr)}</span>${restHtml}`;
      };

      const sectionsHtml = pdfGroupedProducts
        .map(([catName, catItems]) => {
          if (pdfIncludePhotos) {
            const cardsHtml = catItems
              .map((item) => {
                const rawImg = resolveImageUrl(item.image_url, 'thumb');
                const imgHtml = rawImg
                  ? `<img src="${escapeHtml(rawImg)}" alt="${escapeHtml(item.name)}" crossorigin="anonymous" />`
                  : `<div class="placeholder">Sin foto</div>`;
                const descHtml = item.description
                  ? `<div class="card-desc">${escapeHtml(item.description)}</div>`
                  : '';
                return `
                  <div class="card">
                    <div class="thumb">${imgHtml}</div>
                    <div class="card-body">
                      <div class="card-title">${escapeHtml(item.name)}</div>
                      ${descHtml}
                      <div class="card-price">${formatPriceHtml(item)}</div>
                    </div>
                  </div>`;
              })
              .join('');
            return `
              <section class="category-section">
                <h2 class="category-title">${escapeHtml(catName)} <span>(${catItems.length})</span></h2>
                <div class="cards-grid">${cardsHtml}</div>
              </section>`;
          }

          const rowsHtml = catItems
            .map(
              (item) => `
              <tr>
                <td class="col-name">${escapeHtml(item.name)}</td>
                <td class="col-unit">${escapeHtml(item.unit_measure || 'UND')}</td>
                <td class="col-price">${formatPriceHtml(item)}</td>
              </tr>`
            )
            .join('');

          return `
            <section class="category-section">
              <h2 class="category-title">${escapeHtml(catName)} <span>(${catItems.length})</span></h2>
              <table class="compact-table">
                <thead>
                  <tr>
                    <th>Producto</th>
                    <th>Unidad</th>
                    <th style="text-align:right;">Precio</th>
                  </tr>
                </thead>
                <tbody>${rowsHtml}</tbody>
              </table>
            </section>`;
        })
        .join('');

      const html = `<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <title>${escapeHtml(displayName || 'Catálogo de Productos')}</title>
  <style>
    @page { size: letter portrait; margin: 12mm; }
    * { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    body {
      margin: 0;
      padding: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #0f172a;
      background: #ffffff;
    }
    .doc-header {
      border-bottom: 2px solid #0f172a;
      padding-bottom: 12px;
      margin-bottom: 18px;
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 16px;
    }
    .doc-title { margin: 0; font-size: 20px; font-weight: 800; color: #020617; }
    .doc-desc { margin: 4px 0 0; font-size: 11px; color: #475569; }
    .doc-wa { margin: 4px 0 0; font-size: 11px; font-weight: 700; color: #0f172a; }
    .doc-meta { text-align: right; font-size: 10px; color: #475569; white-space: nowrap; }
    .doc-meta strong { display: block; color: #0f172a; font-size: 11px; }
    .category-section { margin-bottom: 18px; }
    .category-title {
      font-size: 12px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: #1e293b;
      border-bottom: 1px solid #cbd5e1;
      padding-bottom: 4px;
      margin: 0 0 10px;
      break-after: avoid;
      page-break-after: avoid;
    }
    .category-title span { font-weight: 500; color: #64748b; }
    .cards-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
    }
    .card {
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      padding: 8px;
      display: flex;
      align-items: center;
      gap: 8px;
      background: #ffffff;
      break-inside: avoid;
      page-break-inside: avoid;
    }
    .thumb {
      width: 54px;
      height: 54px;
      border-radius: 6px;
      background: #f1f5f9;
      overflow: hidden;
      flex-shrink: 0;
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .placeholder { font-size: 9px; color: #94a3b8; text-align: center; padding: 4px; }
    .card-body { min-width: 0; flex: 1; }
    .card-title { font-size: 11px; font-weight: 700; color: #0f172a; line-height: 1.25; }
    .card-desc { font-size: 9px; color: #64748b; margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .card-price { margin-top: 4px; display: flex; flex-wrap: wrap; align-items: baseline; gap: 5px; }
    .price-main { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; font-weight: 800; color: #020617; }
    .price-sub { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 9px; color: #475569; }
    .price-muted { font-size: 10px; font-weight: 600; color: #475569; }
    .compact-table { width: 100%; border-collapse: collapse; font-size: 11px; }
    .compact-table th {
      text-align: left;
      padding: 5px 6px;
      border-bottom: 1px solid #cbd5e1;
      color: #475569;
      font-size: 10px;
      text-transform: uppercase;
    }
    .compact-table tr { break-inside: avoid; page-break-inside: avoid; }
    .compact-table td { padding: 5px 6px; border-bottom: 1px solid #e2e8f0; }
    .col-name { font-weight: 600; color: #0f172a; }
    .col-unit { color: #64748b; width: 70px; }
    .col-price { text-align: right; white-space: nowrap; }
    .doc-footer {
      margin-top: 24px;
      padding-top: 8px;
      border-top: 1px solid #cbd5e1;
      font-size: 9px;
      color: #64748b;
      display: flex;
      justify-content: space-between;
      gap: 12px;
    }
  </style>
</head>
<body>
  <header class="doc-header">
    <div>
      <h1 class="doc-title">${escapeHtml(displayName || 'Catálogo de Productos')}</h1>
      ${description ? `<p class="doc-desc">${escapeHtml(description)}</p>` : ''}
      ${whatsappNumber ? `<p class="doc-wa">WhatsApp: +${escapeHtml(whatsappNumber)}</p>` : ''}
    </div>
    <div class="doc-meta">
      <strong>Fecha de emisión</strong>
      <div>${escapeHtml(nowLabel)}</div>
      ${
        pdfCurrencyMode !== 'HIDDEN' && currencyCtx.enabledCurrencies.length > 0
          ? `<div>Tasas: ${escapeHtml(formatRateBadgeSummary(currencyCtx))}</div>`
          : ''
      }
    </div>
  </header>
  <main>${sectionsHtml || '<p style="font-size:12px;color:#64748b;">No hay productos disponibles para exportar.</p>'}</main>
  <footer class="doc-footer">
    <span>Precios sujetos a cambio sin previo aviso.</span>
    <span style="display:inline-flex;align-items:center;gap:6px;">
      <img src="${escapeHtml(origin)}/brand/TMWHITE.svg" alt="TRIAK Manager" style="height:18px;width:auto;object-fit:contain;" />
      <span>${escapeHtml(livePublicUrl)}</span>
    </span>
  </footer>
</body>
</html>`;

      // Render into a clean isolated iframe so DashboardLayout overflow/h-screen never clips pages,
      // and wait for ALL product images to finish loading before invoking print().
      const iframe = document.createElement('iframe');
      iframe.style.position = 'fixed';
      iframe.style.right = '0';
      iframe.style.bottom = '0';
      iframe.style.width = '0';
      iframe.style.height = '0';
      iframe.style.border = '0';
      iframe.setAttribute('aria-hidden', 'true');
      document.body.appendChild(iframe);

      const doc = iframe.contentWindow?.document;
      if (!doc || !iframe.contentWindow) {
        document.body.removeChild(iframe);
        setIsPreparingPdf(false);
        return;
      }

      doc.open();
      doc.write(html);
      doc.close();

      // Wait for all images inside the print iframe (with a 6s safety cap)
      const imgs = Array.from(doc.querySelectorAll('img'));
      if (imgs.length > 0) {
        await Promise.race([
          Promise.all(
            imgs.map(
              (img) =>
                img.complete
                  ? Promise.resolve()
                  : new Promise<void>((resolve) => {
                      img.addEventListener('load', () => resolve(), { once: true });
                      img.addEventListener('error', () => resolve(), { once: true });
                    })
            )
          ),
          new Promise<void>((resolve) => setTimeout(resolve, 6000)),
        ]);
      }

      iframe.contentWindow.focus();
      iframe.contentWindow.print();

      setTimeout(() => {
        if (document.body.contains(iframe)) {
          document.body.removeChild(iframe);
        }
      }, 1500);
    } finally {
      setIsPreparingPdf(false);
    }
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
              Tu catálogo listo para compartir · <strong className="text-slate-200">{visibleCount}</strong> productos visibles · <strong className="text-slate-400">{hiddenCount}</strong> ocultos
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
                Dirección web *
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
                  placeholder="Ej: Comercial TRIAK C.A."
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
                  <span>WhatsApp</span>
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
                  Ej: 584141234567 (opcional)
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
                  <option value="BOTH">Todas mis monedas activas</option>
                  <option value="BASE_ONLY">Solo moneda principal ({CURRENCIES[currencyCtx.baseCurrency].short})</option>
                  <option value="USD_ONLY">Solo Dólares ($)</option>
                  <option value="VES_ONLY">Solo Bolívares (Bs)</option>
                  <option value="COP_ONLY">Solo Pesos Colombianos (COP)</option>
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
                    No mostrar productos sin stock.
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
                  <div className="text-xs font-medium text-slate-300">Stock mínimo visible</div>
                  <div className="text-[11px] text-slate-500">
                    Ocultar cuando queden menos de estas unidades.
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
                <h3 className="text-sm font-semibold text-slate-100">Compartir catálogo</h3>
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
                  <QrCodeSvg value={livePublicUrl} size={172} logoText="T" />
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
                  <div className="text-xs font-semibold text-slate-200">Catálogo en PDF</div>
                  <div className="text-[11px] text-slate-500">
                    Descarga tu catálogo listo para enviar o imprimir.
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
                  Al cambiar la dirección de <span className="font-mono text-slate-200">/{savedConfig?.slug}</span> a{' '}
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
                  <option value="BOTH">Todas mis monedas activas</option>
                  <option value="BASE_ONLY">Solo moneda principal ({CURRENCIES[currencyCtx.baseCurrency].short})</option>
                  <option value="USD_ONLY">Solo Dólares ($)</option>
                  <option value="VES_ONLY">Solo Bolívares (Bs)</option>
                  <option value="COP_ONLY">Solo Pesos Colombianos (COP)</option>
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
                disabled={isPreparingPdf}
                onClick={handleTriggerPrintPdf}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white text-xs font-semibold"
              >
                {isPreparingPdf ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Printer className="w-3.5 h-3.5" />}
                <span>{isPreparingPdf ? 'Preparando PDF...' : 'Imprimir / Guardar PDF'}</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};

export default CatalogPage;
