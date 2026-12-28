import React, { useEffect, useState } from 'react';
import {
  Store,
  Monitor,
  MapPin,
  X,
  List as ListIcon,
  Map as MapIcon,
  ChevronRight,
  ChevronDown,
  Calendar,
} from 'lucide-react';
import { api } from '../services/api';
import { DashboardMetrics, Branch, CashRegister, DashboardTrendPoint } from '../types';
import { LocationMapPicker, MapMarkerItem } from '../components/LocationMapPicker';
import { useCurrency } from '../utils/currency';

const getBranchInitials = (name: string) => {
  const words = (name || 'SU').replace(/[^a-zA-Z0-9\s]/g, '').trim().split(/\s+/);
  if (words.length >= 2) return (words[0][0] + words[1][0]).toUpperCase();
  return (words[0] || 'SU').slice(0, 2).toUpperCase();
};

export const DashboardPage: React.FC = () => {
  const { formatBase, formatSecondaries } = useCurrency();
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [cashRegisters, setCashRegisters] = useState<CashRegister[]>([]);
  const [selectedBranch, setSelectedBranch] = useState<string>('all');
  const [trendDays, setTrendDays] = useState<number>(7);
  const [branchView, setBranchView] = useState<'list' | 'map'>('list');
  const [showMapModal, setShowMapModal] = useState(false);
  const [hoveredPoint, setHoveredPoint] = useState<DashboardTrendPoint | null>(null);

  useEffect(() => {
    api.getDashboardMetrics(selectedBranch, trendDays).then(setMetrics);
  }, [selectedBranch, trendDays]);

  useEffect(() => {
    api.getBranches().then(setBranches);
    api.getCashRegisters().then(setCashRegisters);
  }, []);

  const branchPerf = metrics?.branch_performance && metrics.branch_performance.length > 0
    ? metrics.branch_performance
    : (selectedBranch === 'all' ? branches : branches.filter(b => b.id === selectedBranch)).map(b => ({
        id: b.id,
        name: b.name,
        address: b.address || 'Sin dirección',
        latitude: b.latitude || 10.6417,
        longitude: b.longitude || -71.6125,
        is_active: b.is_active,
        active_cash_registers_count: b.active_cash_registers_count || 0,
        today_sales_usd: 0,
        today_sales_bs: 0,
        today_transactions: 0,
        month_sales_usd: 0,
        status: b.is_active ? 'Operativa' : 'Inactiva',
      }));

  const displayedRegisters = selectedBranch === 'all'
    ? cashRegisters
    : cashRegisters.filter(r => r.branch_id === selectedBranch);

  const allMarkers: MapMarkerItem[] = [
    ...branchPerf.map(b => ({
      id: b.id,
      name: b.name,
      lat: b.latitude || 10.6417,
      lng: b.longitude || -71.6125,
      type: 'branch' as const,
      subtitle: b.address,
      status: b.status,
    })),
    ...displayedRegisters.map(r => ({
      id: r.id,
      name: r.name,
      lat: r.latitude || (branches.find(b => b.id === r.branch_id)?.latitude || 10.6417),
      lng: r.longitude || (branches.find(b => b.id === r.branch_id)?.longitude || -71.6125),
      type: 'register' as const,
      subtitle: r.location_name || r.branch_name || 'Terminal POS',
      status: r.status === 'OPEN' ? 'En Turno' : 'Cerrada',
    })),
  ];

  const todayShort = new Date().toLocaleDateString('es-ES', { day: 'numeric', month: 'short' });
  const trendData: DashboardTrendPoint[] = metrics?.sales_trend || [];
  const maxTrendUsd = Math.max(...trendData.map(d => d.total_usd), 1);
  const hasTrendValues = trendData.some(d => d.total_usd > 0);

  if (!metrics) {
    return (
      <div className="space-y-3.5 sm:space-y-4">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-3.5">
          <div className="col-span-2 lg:col-span-1 h-28 rounded-2xl bg-[#121214] border border-white/[0.08] animate-pulse" />
          <div className="h-28 rounded-2xl bg-[#121214] border border-white/[0.08] animate-pulse" />
          <div className="h-28 rounded-2xl bg-[#121214] border border-white/[0.08] animate-pulse" />
          <div className="hidden lg:block h-28 rounded-2xl bg-[#121214] border border-white/[0.08] animate-pulse" />
        </div>
        <div className="h-40 rounded-2xl bg-[#121214] border border-white/[0.08] animate-pulse" />
        <div className="h-56 rounded-2xl bg-[#121214] border border-white/[0.08] animate-pulse" />
      </div>
    );
  }

  const salesChangePct = Number(metrics.sales_change_pct || 0);
  const salesChangeSign = salesChangePct > 0 ? '+' : '';
  const salesTodaySecondaries = formatSecondaries(metrics.total_sales);
  const monthSecondaries = formatSecondaries(metrics.gross_income);

  // Smooth cubic Bezier path builder for the sales trend chart
  const buildSmoothPath = (pts: Array<{ x: number; y: number }>) => {
    if (pts.length === 0) return '';
    if (pts.length === 1) return `M ${pts[0].x} ${pts[0].y}`;
    let d = `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[Math.max(0, i - 1)];
      const p1 = pts[i];
      const p2 = pts[i + 1];
      const p3 = pts[Math.min(pts.length - 1, i + 2)];
      const cp1x = p1.x + (p2.x - p0.x) / 6;
      const cp1y = p1.y + (p2.y - p0.y) / 6;
      const cp2x = p2.x - (p3.x - p1.x) / 6;
      const cp2y = p2.y - (p3.y - p1.y) / 6;
      d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
    }
    return d;
  };

  return (
    <div className="space-y-3.5 sm:space-y-5">
      {/* Compact Inline Filter Controls (Desktop/Tablet) */}
      <div className="hidden sm:flex flex-wrap items-center justify-end gap-2">
        <div className="relative flex items-center bg-[#121214] border border-white/[0.08] rounded-lg px-3 py-1.5 text-xs text-slate-200 hover:border-white/20 transition-colors">
          <select
            value={selectedBranch}
            onChange={(e) => setSelectedBranch(e.target.value)}
            className="bg-transparent pr-5 text-xs font-medium text-slate-200 focus:outline-none appearance-none cursor-pointer"
          >
            <option value="all" className="bg-[#121214] text-slate-200">Todas las sucursales</option>
            {branches.map(b => (
              <option key={b.id} value={b.id} className="bg-[#121214] text-slate-200">{b.name}</option>
            ))}
          </select>
          <ChevronDown className="w-3.5 h-3.5 text-slate-500 absolute right-2.5 pointer-events-none" />
        </div>

        <div className="flex items-center gap-1.5 bg-[#121214] border border-white/[0.08] rounded-lg px-3 py-1.5 text-xs text-slate-300">
          <Calendar className="w-3.5 h-3.5 text-slate-400" />
          <span className="font-medium">Hoy, {todayShort}</span>
        </div>
      </div>

      {/* KPI Cards: Mobile = 1 hero full-width + 2 half-width | Desktop = 4 columns */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-3.5">
        {/* 1. Ventas de hoy */}
        <div className="col-span-2 lg:col-span-1 bg-[#121214] border border-white/[0.08] rounded-2xl p-4 sm:p-5 flex flex-col justify-between hover:border-white/15 transition-colors">
          <span className="text-xs font-medium text-slate-400">Ventas de hoy</span>
          <div className="mt-2">
            <div className="text-[28px] sm:text-2xl font-bold text-white tracking-tight font-mono leading-tight">
              {formatBase(metrics.total_sales)}
            </div>
            <p className="text-[11px] sm:text-xs text-slate-400 mt-1.5 truncate">
              {salesTodaySecondaries ? `≈ ${salesTodaySecondaries} · ` : ''}
              <span className={salesChangePct > 0 ? 'text-emerald-400' : salesChangePct < 0 ? 'text-rose-400' : 'text-slate-400'}>
                {salesChangeSign}{salesChangePct}% vs. ayer
              </span>
            </p>
          </div>
        </div>

        {/* 2. Acumulado del mes */}
        <div className="col-span-1 bg-[#121214] border border-white/[0.08] rounded-2xl p-4 sm:p-5 flex flex-col justify-between hover:border-white/15 transition-colors min-w-0">
          <span className="text-xs font-medium text-slate-400 truncate">Acumulado del mes</span>
          <div className="mt-2 min-w-0">
            <div className="text-[22px] sm:text-2xl font-bold text-white tracking-tight font-mono leading-tight truncate">
              {formatBase(metrics.gross_income)}
            </div>
            <p className="text-[11px] text-slate-400 mt-1.5 truncate">
              {monthSecondaries
                ? `≈ ${monthSecondaries}`
                : metrics.month_transaction_count && metrics.month_transaction_count > 0
                  ? `${metrics.month_transaction_count} ventas en el mes`
                  : 'Meta mensual: —'}
            </p>
          </div>
        </div>

        {/* 3. Transacciones POS */}
        <div className="col-span-1 bg-[#121214] border border-white/[0.08] rounded-2xl p-4 sm:p-5 flex flex-col justify-between hover:border-white/15 transition-colors min-w-0">
          <span className="text-xs font-medium text-slate-400 truncate">Transacciones POS</span>
          <div className="mt-2 min-w-0">
            <div className="text-[22px] sm:text-2xl font-bold text-white tracking-tight font-mono leading-tight">
              {metrics.transaction_count}
            </div>
            <p className="text-[11px] text-slate-400 mt-1.5 truncate">
              Ticket promedio: {formatBase(metrics.avg_ticket_usd || 0)}
            </p>
          </div>
        </div>

        {/* 4. Margen promedio (Desktop) */}
        <div className="hidden lg:flex bg-[#121214] border border-white/[0.08] rounded-2xl p-4 sm:p-5 flex-col justify-between hover:border-white/15 transition-colors">
          <span className="text-xs font-medium text-slate-400">Margen promedio</span>
          <div className="mt-2">
            <div className="text-2xl font-bold text-white tracking-tight font-mono leading-tight">
              {Number(metrics.avg_margin || 0).toLocaleString('es-VE', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%
            </div>
            <p className="text-[11px] text-slate-400 mt-1.5 truncate">
              Sobre costo de catálogo
            </p>
          </div>
        </div>
      </div>

      {/* Rendimiento por Sucursal */}
      <div className="bg-[#121214] border border-white/[0.08] rounded-2xl overflow-hidden">
        <div className="px-4 sm:px-5 py-3.5 border-b border-white/[0.06] flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Store className="w-4 h-4 text-[#FF7315]" />
            <h3 className="text-sm font-semibold text-white">Rendimiento por Sucursal</h3>
          </div>

          <div className="hidden sm:flex items-center gap-3">
            <div className="inline-flex items-center bg-[#0B0B0D] border border-white/[0.08] rounded-lg p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setBranchView('list')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md font-medium transition-colors ${
                  branchView === 'list' ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <ListIcon className="w-3.5 h-3.5" />
                <span>Lista</span>
              </button>
              <button
                type="button"
                onClick={() => setBranchView('map')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md font-medium transition-colors ${
                  branchView === 'map' ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <MapIcon className="w-3.5 h-3.5" />
                <span>Mapa</span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => setShowMapModal(true)}
              className="flex items-center gap-1 text-xs font-medium text-[#FF7315] hover:text-[#FF9248] transition-colors"
            >
              <MapPin className="w-3.5 h-3.5" />
              <span>Ver mapa</span>
            </button>
          </div>
        </div>

        {branchView === 'list' ? (
          <>
            {/* Mobile Branch Cards */}
            <div className="md:hidden divide-y divide-white/[0.06]">
              {branchPerf.length === 0 ? (
                <div className="py-8 px-4 text-center text-slate-500 text-xs">
                  No hay sucursales registradas.
                </div>
              ) : (
                branchPerf.map((b) => {
                  const branchSec = formatSecondaries(b.today_sales_usd);
                  return (
                    <div
                      key={b.id}
                      onClick={() => setSelectedBranch(selectedBranch === b.id ? 'all' : b.id)}
                      className="p-4 active:bg-white/[0.03] transition-colors cursor-pointer"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex items-center gap-3 min-w-0">
                          <div className="w-10 h-10 rounded-xl bg-[#1A1A1E] border border-white/15 text-slate-200 font-bold text-xs flex items-center justify-center shrink-0">
                            {getBranchInitials(b.name)}
                          </div>
                          <div className="min-w-0">
                            <div className="text-sm font-semibold text-white truncate">{b.name}</div>
                            <div className="text-xs text-slate-400 truncate mt-0.5">{b.address}</div>
                          </div>
                        </div>

                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border shrink-0 ${
                            b.is_active
                              ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/25'
                              : 'bg-slate-800 text-slate-400 border-slate-700'
                          }`}
                        >
                          <span className={`w-1.5 h-1.5 rounded-full ${b.is_active ? 'bg-emerald-400' : 'bg-slate-500'}`} />
                          {b.is_active ? 'Operando' : 'Inactiva'}
                        </span>
                      </div>

                      <div className="mt-3.5 flex items-end justify-between gap-2">
                        <div className="inline-flex items-center gap-1.5 text-xs text-slate-400">
                          <Monitor className="w-3.5 h-3.5 text-slate-500" />
                          <span>
                            {b.active_cash_registers_count}{' '}
                            {b.active_cash_registers_count === 1 ? 'caja activa' : 'cajas activas'}
                          </span>
                        </div>

                        <div className="text-right">
                          <div className="text-sm font-bold font-mono text-white leading-tight">
                            {formatBase(b.today_sales_usd)}
                          </div>
                          {branchSec && (
                            <div className="text-[11px] font-mono text-slate-400 mt-0.5">
                              ≈ {branchSec}
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            {/* Desktop Branch Table */}
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-white/[0.06] text-[10px] font-semibold tracking-wider text-slate-500 uppercase">
                    <th className="py-3 px-4 sm:px-5">Sucursal</th>
                    <th className="py-3 px-4">Dirección</th>
                    <th className="py-3 px-4">Cajas Activas</th>
                    <th className="py-3 px-4">Ventas del Día</th>
                    <th className="py-3 px-4">Estado</th>
                    <th className="py-3 px-4 w-8"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.06] text-xs">
                  {branchPerf.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-10 text-center text-slate-500 text-xs">
                        No hay sucursales registradas para este negocio.
                      </td>
                    </tr>
                  ) : (
                    branchPerf.map(b => (
                      <tr
                        key={b.id}
                        onClick={() => setSelectedBranch(selectedBranch === b.id ? 'all' : b.id)}
                        className="hover:bg-white/[0.03] transition-colors cursor-pointer group"
                      >
                        <td className="py-3.5 px-4 sm:px-5">
                          <div className="flex items-center gap-3">
                            <div className="w-8 h-8 rounded-lg bg-[#1A1A1E] border border-white/15 text-slate-200 font-bold text-[11px] flex items-center justify-center shrink-0">
                              {getBranchInitials(b.name)}
                            </div>
                            <div className="min-w-0">
                              <div className="font-semibold text-white truncate">{b.name}</div>
                              <div className="text-[11px] text-slate-500 truncate max-w-[200px]">{b.address}</div>
                            </div>
                          </div>
                        </td>

                        <td className="py-3.5 px-4 text-slate-400 max-w-[220px] truncate">
                          {b.address}
                        </td>

                        <td className="py-3.5 px-4">
                          <div className="inline-flex items-center gap-1.5 text-slate-300">
                            <Monitor className="w-3.5 h-3.5 text-slate-500" />
                            <span>
                              {b.active_cash_registers_count}{' '}
                              {b.active_cash_registers_count === 1 ? 'caja activa' : 'cajas activas'}
                            </span>
                          </div>
                        </td>

                        <td className="py-3.5 px-4">
                          <div className="font-mono font-semibold text-white">
                            {formatBase(b.today_sales_usd)}
                          </div>
                          {formatSecondaries(b.today_sales_usd) && (
                            <div className="font-mono text-[10px] text-slate-400">
                              ≈ {formatSecondaries(b.today_sales_usd)}
                            </div>
                          )}
                        </td>

                        <td className="py-3.5 px-4">
                          <span
                            className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                              b.is_active
                                ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                                : 'bg-slate-800 text-slate-400 border-slate-700'
                            }`}
                          >
                            <span className={`w-1.5 h-1.5 rounded-full ${b.is_active ? 'bg-emerald-400' : 'bg-slate-500'}`} />
                            {b.is_active ? 'Operando' : 'Inactiva'}
                          </span>
                        </td>

                        <td className="py-3.5 px-4 text-right text-slate-600 group-hover:text-slate-300 transition-colors">
                          <ChevronRight className="w-4 h-4 inline" />
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <div className="p-4 h-72 sm:h-80">
            <LocationMapPicker
              latitude={allMarkers[0]?.lat || 10.6417}
              longitude={allMarkers[0]?.lng || -71.6125}
              readOnly={true}
              markers={allMarkers}
            />
          </div>
        )}
      </div>

      {/* Tendencia de Ventas (Últimos 7 / 30 días) */}
      <div className="bg-[#121214] border border-white/[0.08] rounded-2xl p-4 sm:p-5">
        <div className="flex items-center justify-between gap-2 mb-4 sm:mb-5">
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-white truncate">
              Tendencia de Ventas (Últimos {trendDays} días)
            </h3>
            {hoveredPoint && (
              <p className="text-[11px] text-[#FF9248] font-mono mt-0.5 truncate">
                {hoveredPoint.label}: {formatBase(hoveredPoint.total_usd)}
                {formatSecondaries(hoveredPoint.total_usd) ? ` (${formatSecondaries(hoveredPoint.total_usd)})` : ''} · {hoveredPoint.transactions} ventas
              </p>
            )}
          </div>

          <div className="relative shrink-0 bg-[#1A1A1E] border border-white/10 rounded-lg px-2.5 py-1.5">
            <select
              value={trendDays}
              onChange={(e) => setTrendDays(Number(e.target.value))}
              className="bg-transparent pr-4 text-[11px] sm:text-xs font-medium text-slate-300 hover:text-white focus:outline-none appearance-none cursor-pointer"
            >
              <option value={7} className="bg-[#121214] text-slate-200">Últimos 7 días</option>
              <option value={14} className="bg-[#121214] text-slate-200">Últimos 14 días</option>
              <option value={30} className="bg-[#121214] text-slate-200">Últimos 30 días</option>
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>
        </div>

        {/* Smooth Orange SVG Area Chart */}
        <div className="w-full">
          {trendData.length === 0 ? (
            <div className="h-40 flex items-center justify-center text-xs text-slate-500">
              Sin datos de tendencia disponibles.
            </div>
          ) : (
            <div className="relative">
              <svg viewBox="0 0 700 175" className="w-full h-40 sm:h-44 overflow-visible">
                {/* Subtle dashed horizontal guide lines */}
                {[28, 65, 102].map((y) => (
                  <line
                    key={y}
                    x1="12"
                    y1={y}
                    x2="688"
                    y2={y}
                    stroke="rgba(255, 255, 255, 0.06)"
                    strokeWidth="1"
                    strokeDasharray="3 4"
                  />
                ))}

                {/* Base axis line */}
                <line
                  x1="12"
                  y1="140"
                  x2="688"
                  y2="140"
                  stroke="rgba(255, 255, 255, 0.1)"
                  strokeWidth="1"
                />

                {(() => {
                  const count = trendData.length;
                  const padX = 22;
                  const width = 700 - padX * 2;
                  const baseY = hasTrendValues ? 136 : 112;
                  const topY = 24;

                  const coords = trendData.map((pt, idx) => {
                    const x = count === 1 ? 350 : padX + (idx / (count - 1)) * width;
                    const y = hasTrendValues
                      ? baseY - (pt.total_usd / maxTrendUsd) * (baseY - topY)
                      : 112;
                    return { x, y, pt };
                  });

                  const linePath = buildSmoothPath(coords);
                  const areaPath = `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} 140 L ${coords[0].x.toFixed(1)} 140 Z`;

                  return (
                    <>
                      <defs>
                        <linearGradient id="salesTrendFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#FF7315" stopOpacity="0.32" />
                          <stop offset="100%" stopColor="#FF7315" stopOpacity="0.0" />
                        </linearGradient>
                      </defs>

                      <path d={areaPath} fill="url(#salesTrendFill)" />

                      <path
                        d={linePath}
                        fill="none"
                        stroke="#FF7315"
                        strokeWidth={hasTrendValues ? '2.5' : '1.8'}
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />

                      {coords.map(({ x, y, pt }, idx) => {
                        const showLabel =
                          count <= 7 ||
                          idx === 0 ||
                          idx === count - 1 ||
                          idx % Math.ceil(count / 6) === 0;
                        const isLast = idx === coords.length - 1;
                        const isHovered = hoveredPoint?.date === pt.date;
                        return (
                          <g
                            key={pt.date}
                            onMouseEnter={() => setHoveredPoint(pt)}
                            onMouseLeave={() => setHoveredPoint(null)}
                            onClick={() => setHoveredPoint(isHovered ? null : pt)}
                            className="cursor-pointer"
                          >
                            <circle cx={x} cy={y} r="14" fill="transparent" />
                            {(isLast || isHovered) && (
                              <circle
                                cx={x}
                                cy={y}
                                r={isHovered ? 9 : 7.5}
                                fill="rgba(255, 115, 21, 0.22)"
                              />
                            )}
                            <circle
                              cx={x}
                              cy={y}
                              r={isHovered ? 5 : isLast ? 4.5 : 3.5}
                              fill="#FF7315"
                              stroke="#121214"
                              strokeWidth="1.5"
                            />
                            {showLabel && (
                              <text
                                x={x}
                                y="162"
                                textAnchor="middle"
                                className="fill-slate-400 text-[11px] font-sans"
                              >
                                {pt.label}
                              </text>
                            )}
                          </g>
                        );
                      })}
                    </>
                  );
                })()}
              </svg>
            </div>
          )}
        </div>
      </div>

      {/* Modal de Mapa Completo */}
      {showMapModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-4xl overflow-hidden shadow-2xl">
            <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <MapPin className="w-4 h-4 text-cyan-400" />
                <h4 className="text-sm font-semibold text-slate-100">Mapa de Sucursales y Cajas POS</h4>
              </div>
              <button
                type="button"
                onClick={() => setShowMapModal(false)}
                className="p-1 text-slate-400 hover:text-slate-100 rounded-lg"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-4 h-[65vh]">
              <LocationMapPicker
                latitude={allMarkers[0]?.lat || 10.6417}
                longitude={allMarkers[0]?.lng || -71.6125}
                readOnly={true}
                markers={allMarkers}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
