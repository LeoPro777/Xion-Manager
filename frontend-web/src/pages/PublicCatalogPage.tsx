import React, { useEffect, useState } from 'react';
import {
  Search,
  MessageCircle,
  Package,
  Store,
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  X,
} from 'lucide-react';
import { fetchPublicCatalog } from '../services/api';
import { CurrencyCode, PublicCatalogProduct, PublicCatalogResponse } from '../types';
import { formatCurrencyValue } from '../utils/currency';

interface PublicCatalogPageProps {
  slug: string;
}

export const PublicCatalogPage: React.FC<PublicCatalogPageProps> = ({ slug }) => {
  const [data, setData] = useState<PublicCatalogResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const [searchInput, setSearchInput] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<string>('ALL');
  const [page, setPage] = useState<number>(1);
  const [brokenImages, setBrokenImages] = useState<Record<string, boolean>>({});

  // Debounce search input (350ms) to avoid saturating backend
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(searchInput.trim());
      setPage(1);
    }, 350);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setErrorMsg('');

    fetchPublicCatalog(slug, {
      q: debouncedQuery || undefined,
      category: selectedCategory !== 'ALL' ? selectedCategory : undefined,
      page,
      limit: 24,
      signal: controller.signal,
    })
      .then((res) => {
        setData(res);
        setNotFound(false);
        if (res.catalog?.display_name) {
          document.title = `${res.catalog.display_name} · Catálogo`;
        }
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        if (err?.status === 404 || err?.message === 'NOT_FOUND') {
          setNotFound(true);
          setData(null);
        } else {
          setErrorMsg(err?.message || 'No se pudo cargar el catálogo.');
        }
      })
      .finally(() => {
        setLoading(false);
      });

    return () => controller.abort();
  }, [slug, debouncedQuery, selectedCategory, page]);

  const getVisiblePriceEntries = (product: PublicCatalogProduct): Array<{ code: CurrencyCode; formatted: string }> => {
    const mode = data?.catalog?.price_display_mode || 'ALL';
    if (mode === 'HIDDEN') return [];

    const baseCode: CurrencyCode = (product.base_currency || data?.catalog?.base_currency || 'USD') as CurrencyCode;
    const rawMap: Partial<Record<CurrencyCode, number>> = { ...(product.prices || {}) };
    if (rawMap.USD === undefined && product.price_usd !== null && product.price_usd !== undefined) rawMap.USD = product.price_usd;
    if (rawMap.VES === undefined && product.price_bs !== null && product.price_bs !== undefined) rawMap.VES = product.price_bs;
    if (rawMap.COP === undefined && product.price_cop !== null && product.price_cop !== undefined) rawMap.COP = product.price_cop;

    const orderedCodes: CurrencyCode[] = [
      baseCode,
      ...(['USD', 'VES', 'COP'] as CurrencyCode[]).filter((c) => c !== baseCode),
    ];

    return orderedCodes
      .filter((c) => rawMap[c] !== undefined && rawMap[c] !== null)
      .map((c) => ({ code: c, formatted: formatCurrencyValue(Number(rawMap[c]), c) }));
  };

  const buildWhatsappHref = (product: PublicCatalogProduct): string | null => {
    const wa = data?.catalog?.whatsapp_number;
    if (!wa) return null;
    const entries = getVisiblePriceEntries(product);
    const priceText = entries.length > 0 ? ` (${entries.map((e) => e.formatted).join(' / ')})` : '';
    const text = `Hola, me interesa consultar disponibilidad de: ${product.name}${priceText}.`;
    return `https://wa.me/${wa}?text=${encodeURIComponent(text)}`;
  };

  if (notFound) {
    return (
      <div className="min-h-screen bg-[#0D0D0D] text-slate-100 flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center space-y-3">
          <div className="w-12 h-12 rounded-2xl bg-slate-800 border border-slate-700 flex items-center justify-center mx-auto text-slate-400">
            <Store className="w-6 h-6" />
          </div>
          <h1 className="text-lg font-bold text-slate-100">Catálogo temporalmente no disponible</h1>
          <p className="text-xs text-slate-400 leading-relaxed">
            Este enlace no está activo en este momento o fue modificado por el comercio.
          </p>
        </div>
      </div>
    );
  }

  const catalog = data?.catalog;
  const items = data?.items || [];
  const categories = data?.categories || [];
  const pagination = data?.pagination;

  return (
    <div className="min-h-screen bg-[#0D0D0D] text-slate-100 flex flex-col">
      {/* Sticky Mobile-First Header */}
      <header className="sticky top-0 z-30 bg-[#0D0D0D]/95 backdrop-blur-md border-b border-slate-800/80">
        <div className="max-w-6xl mx-auto px-4 py-4 space-y-3">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <h1 className="text-lg sm:text-2xl font-bold text-slate-100 tracking-tight truncate">
                {catalog?.display_name || 'Catálogo Digital'}
              </h1>
              {catalog?.description && (
                <p className="text-xs text-slate-400 mt-0.5 line-clamp-2">{catalog.description}</p>
              )}
            </div>
            {catalog?.whatsapp_number && (
              <a
                href={`https://wa.me/${catalog.whatsapp_number}`}
                target="_blank"
                rel="noopener noreferrer"
                className="shrink-0 inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold transition-colors"
              >
                <MessageCircle className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">WhatsApp</span>
              </a>
            )}
          </div>

          {/* Search input */}
          <div className="relative bg-slate-900 border border-slate-800 focus-within:border-cyan-500/60 rounded-xl flex items-center px-3.5 py-2.5 transition-colors">
            <Search className="w-4 h-4 text-slate-500 mr-2.5 shrink-0" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Buscar producto..."
              className="w-full bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
            />
            {searchInput && (
              <button
                type="button"
                onClick={() => setSearchInput('')}
                className="text-slate-500 hover:text-slate-300"
                aria-label="Limpiar búsqueda"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>

          {/* Horizontal scrollable category bar */}
          {categories.length > 0 && (
            <div className="flex items-center gap-2 overflow-x-auto pb-1 no-scrollbar">
              <button
                type="button"
                onClick={() => {
                  setSelectedCategory('ALL');
                  setPage(1);
                }}
                className={`px-3 py-1.5 rounded-full text-xs font-medium whitespace-nowrap border transition-colors ${
                  selectedCategory === 'ALL'
                    ? 'bg-cyan-500/15 border-cyan-500/40 text-cyan-300'
                    : 'bg-slate-900 border-slate-800 text-slate-400 hover:text-slate-200'
                }`}
              >
                Todos
              </button>
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  onClick={() => {
                    setSelectedCategory(cat);
                    setPage(1);
                  }}
                  className={`px-3 py-1.5 rounded-full text-xs font-medium whitespace-nowrap border transition-colors ${
                    selectedCategory === cat
                      ? 'bg-cyan-500/15 border-cyan-500/40 text-cyan-300'
                      : 'bg-slate-900 border-slate-800 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {cat}
                </button>
              ))}
            </div>
          )}
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-6xl w-full mx-auto px-4 py-5 space-y-5">
        {errorMsg && (
          <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {loading ? (
          /* Skeleton Grid */
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4">
            {Array.from({ length: 8 }).map((_, idx) => (
              <div
                key={idx}
                className="bg-slate-900 border border-slate-800/80 rounded-xl overflow-hidden animate-pulse"
              >
                <div className="aspect-square bg-slate-800/60" />
                <div className="p-3 space-y-2">
                  <div className="h-3.5 bg-slate-800 rounded w-3/4" />
                  <div className="h-3 bg-slate-800 rounded w-1/2" />
                  <div className="h-8 bg-slate-800 rounded-lg mt-2" />
                </div>
              </div>
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="bg-slate-900 border border-slate-800/80 rounded-2xl p-12 text-center space-y-2">
            <Package className="w-10 h-10 text-slate-600 mx-auto" />
            <div className="text-sm font-semibold text-slate-200">No se encontraron productos</div>
            <p className="text-xs text-slate-500">
              Intenta con otro término de búsqueda o selecciona otra categoría.
            </p>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4">
              {items.map((product) => {
                const imgSrc = product.image_thumb_url || product.image_medium_url;
                const hasValidImage = Boolean(imgSrc) && !brokenImages[product.id];
                const waHref = buildWhatsappHref(product);
                const mode = catalog?.price_display_mode || 'BOTH';

                return (
                  <article
                    key={product.id}
                    className="bg-slate-900 border border-slate-800/80 rounded-xl overflow-hidden flex flex-col justify-between"
                  >
                    <div>
                      {/* Image container (consistent aspect ratio) */}
                      <div className="relative aspect-square bg-slate-950/70 flex items-center justify-center overflow-hidden">
                        {hasValidImage ? (
                          <img
                            src={imgSrc!}
                            alt={product.name}
                            loading="lazy"
                            decoding="async"
                            onError={() => setBrokenImages((prev) => ({ ...prev, [product.id]: true }))}
                            className="w-full h-full object-cover"
                          />
                        ) : (
                          <div className="flex flex-col items-center justify-center text-slate-600">
                            <Package className="w-9 h-9" />
                          </div>
                        )}

                        {!product.in_stock && (
                          <span className="absolute top-2 right-2 px-2 py-0.5 rounded-full bg-rose-950/90 border border-rose-500/40 text-rose-300 text-[10px] font-semibold">
                            Agotado
                          </span>
                        )}
                      </div>

                      {/* Info */}
                      <div className="p-3 space-y-1.5">
                        <div className="text-[10px] font-medium text-slate-500 uppercase tracking-wide truncate">
                          {product.category}
                        </div>
                        <h2 className="text-xs sm:text-sm font-semibold text-slate-100 leading-snug line-clamp-2 min-h-[2.25rem]">
                          {product.name}
                        </h2>

                        {/* Price Display */}
                        <div className="pt-1">
                          {(() => {
                            const entries = getVisiblePriceEntries(product);
                            if (mode === 'HIDDEN' || entries.length === 0) {
                              return <span className="text-xs font-medium text-cyan-400">Consultar precio</span>;
                            }
                            const [primary, ...secondaries] = entries;
                            return (
                              <div className="space-y-0.5">
                                <div className="text-sm sm:text-base font-bold font-mono text-slate-100">
                                  {primary.formatted}
                                </div>
                                {secondaries.map((sec) => (
                                  <div key={sec.code} className="text-[11px] font-mono text-slate-400">
                                    {sec.formatted}
                                  </div>
                                ))}
                              </div>
                            );
                          })()}
                        </div>
                      </div>
                    </div>

                    {/* WhatsApp Action (hidden cleanly when whatsapp_number is empty) */}
                    {waHref && (
                      <div className="p-3 pt-0">
                        <a
                          href={waHref}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-600/15 hover:bg-emerald-600/25 border border-emerald-500/30 text-emerald-300 text-xs font-semibold transition-colors"
                        >
                          <MessageCircle className="w-3.5 h-3.5 shrink-0" />
                          <span className="truncate">Consultar por WhatsApp</span>
                        </a>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>

            {/* Pagination */}
            {pagination && pagination.total_pages > 1 && (
              <div className="flex items-center justify-center gap-3 pt-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-300 disabled:opacity-40"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  <span>Anterior</span>
                </button>
                <span className="text-xs text-slate-400 font-mono">
                  {pagination.page} / {pagination.total_pages}
                </span>
                <button
                  type="button"
                  disabled={page >= pagination.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-300 disabled:opacity-40"
                >
                  <span>Siguiente</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </>
        )}
      </main>

      <footer className="border-t border-slate-800/70 py-4 text-center text-[11px] text-slate-500">
        Precios sujetos a cambio sin previo aviso · Catálogo impulsado por TRIAK Manager
      </footer>
    </div>
  );
};

export default PublicCatalogPage;
