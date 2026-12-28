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
      <div className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          {[1, 2, 3, 4].map(i => (
            <div key={i} className="h-28 rounded-xl bg-slate-900 border border-slate-800/80 animate-pulse" />
          ))}
        </div>
        <div className="h-44 rounded-xl bg-slate-900 border border-slate-800/80 animate-pulse" />
        <div className="h-56 rounded-xl bg-slate-900 border border-slate-800/80 animate-pulse" />
      </div>
    );
  }

  const salesChangePct = Number(metrics.sales_change_pct || 0);
  const salesChangeSign = salesChangePct > 0 ? '+' : '';
  const salesTodaySecondaries = formatSecondaries(metrics.total_sales);
  const monthSecondaries = formatSecondaries(metrics.gross_income);

  return (
    <div className="space-y-5">
      {/* Compact Inline Filter Controls (Branch + Date) */}
      <div className="flex flex-wrap items-center justify-end gap-2">
        <div className="relative flex items-center bg-slate-900 border border-slate-800/90 rounded-lg px-3 py-1.5 text-xs text-slate-200 hover:border-slate-700 transition-colors">
          <select
            value={selectedBranch}
            onChange={(e) => setSelectedBranch(e.target.value)}
            className="bg-transparent pr-5 text-xs font-medium text-slate-200 focus:outline-none appearance-none cursor-pointer"
          >
            <option value="all" className="bg-slate-900 text-slate-200">Todas las sucursales</option>
            {branches.map(b => (
              <option key={b.id} value={b.id} className="bg-slate-900 text-slate-200">{b.name}</option>
            ))}
          </select>
          <ChevronDown className="w-3.5 h-3.5 text-slate-500 absolute right-2.5 pointer-events-none" />
        </div>

        <div className="flex items-center gap-1.5 bg-slate-900 border border-slate-800/90 rounded-lg px-3 py-1.5 text-xs text-slate-300">
          <Calendar className="w-3.5 h-3.5 text-slate-400" />
          <span className="font-medium">Hoy, {todayShort}</span>
        </div>
      </div>

      {/* 4 Minimalist KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        {/* 1. Ventas de hoy */}
        <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-4 sm:p-5 flex flex-col justify-between hover:border-slate-700/80 transition-colors">
          <span className="text-xs font-medium text-slate-400">Ventas de hoy</span>
          <div className="mt-2.5">
            <div className="text-2xl font-bold text-slate-100 tracking-tight font-mono">
              {formatBase(metrics.total_sales)}
            </div>
            <p className="text-[11px] text-slate-500 mt-1.5 truncate">
              {salesTodaySecondaries ? `≈ ${salesTodaySecondaries} · ` : ''}
              <span className={salesChangePct > 0 ? 'text-emerald-400' : salesChangePct < 0 ? 'text-rose-400' : 'text-slate-400'}>
                {salesChangeSign}{salesChangePct}% vs. ayer
              </span>
            </p>
          </div>
        </div>

        {/* 2. Acumulado del mes */}
        <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-4 sm:p-5 flex flex-col justify-between hover:border-slate-700/80 transition-colors">
          <span className="text-xs font-medium text-slate-400">Acumulado del mes</span>
          <div className="mt-2.5">
            <div className="text-2xl font-bold text-slate-100 tracking-tight font-mono">
              {formatBase(metrics.gross_income)}
            </div>
            <p className="text-[11px] text-slate-500 mt-1.5 truncate">
              {monthSecondaries
                ? `≈ ${monthSecondaries}`
                : metrics.month_transaction_count && metrics.month_transaction_count > 0
                  ? `${metrics.month_transaction_count} ventas en el mes`
                  : 'Meta mensual: —'}
            </p>
          </div>
        </div>

        {/* 3. Transacciones POS */}
        <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-4 sm:p-5 flex flex-col justify-between hover:border-slate-700/80 transition-colors">
          <span className="text-xs font-medium text-slate-400">Transacciones POS</span>
          <div className="mt-2.5">
            <div className="text-2xl font-bold text-slate-100 tracking-tight font-mono">
              {metrics.transaction_count}
            </div>
            <p className="text-[11px] text-slate-500 mt-1.5 truncate">
              Ticket promedio: {formatBase(metrics.avg_ticket_usd || 0)}
            </p>
          </div>
        </div>

        {/* 4. Margen promedio */}
        <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-4 sm:p-5 flex flex-col justify-between hover:border-slate-700/80 transition-colors">
          <span className="text-xs font-medium text-slate-400">Margen promedio</span>
          <div className="mt-2.5">
            <div className="text-2xl font-bold text-slate-100 tracking-tight font-mono">
              {Number(metrics.avg_margin || 0).toLocaleString('es-VE', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%
            </div>
            <p className="text-[11px] text-slate-500 mt-1.5 truncate">
              Sobre costo de catálogo
            </p>
          </div>
        </div>
      </div>

      {/* Rendimiento por Sucursal */}
      <div className="bg-slate-900 border border-slate-800/80 rounded-xl overflow-hidden">
        <div className="px-4 sm:px-5 py-3.5 border-b border-slate-800/70 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Store className="w-4 h-4 text-cyan-400" />
            <h3 className="text-sm font-semibold text-slate-100">Rendimiento por Sucursal</h3>
          </div>

          <div className="flex items-center gap-3">
            <div className="inline-flex items-center bg-slate-950 border border-slate-800 rounded-lg p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setBranchView('list')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md font-medium transition-colors ${
                  branchView === 'list' ? 'bg-slate-800 text-slate-100' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <ListIcon className="w-3.5 h-3.5" />
                <span>Lista</span>
              </button>
              <button
                type="button"
                onClick={() => setBranchView('map')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md font-medium transition-colors ${
                  branchView === 'map' ? 'bg-slate-800 text-slate-100' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <MapIcon className="w-3.5 h-3.5" />
                <span>Mapa</span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => setShowMapModal(true)}
              className="hidden sm:flex items-center gap-1 text-xs font-medium text-cyan-400 hover:text-cyan-300 transition-colors"
            >
              <MapPin className="w-3.5 h-3.5" />
              <span>Ver mapa</span>
            </button>
          </div>
        </div>

        {branchView === 'list' ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-800/70 text-[10px] font-semibold tracking-wider text-slate-500 uppercase">
                  <th className="py-3 px-4 sm:px-5">Sucursal</th>
                  <th className="py-3 px-4 hidden md:table-cell">Dirección</th>
                  <th className="py-3 px-4">Cajas Activas</th>
                  <th className="py-3 px-4">Ventas del Día</th>
                  <th className="py-3 px-4">Estado</th>
                  <th className="py-3 px-4 w-8"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-xs">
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
                      className="hover:bg-slate-800/30 transition-colors cursor-pointer group"
                    >
                      <td className="py-3.5 px-4 sm:px-5">
                        <div className="flex items-center gap-3">
                          <div className="w-8 h-8 rounded-lg bg-cyan-500/10 border border-cyan-500/20 text-cyan-400 font-bold text-[11px] flex items-center justify-center shrink-0">
                            {getBranchInitials(b.name)}
                          </div>
                          <div className="min-w-0">
                            <div className="font-semibold text-slate-100 truncate">{b.name}</div>
                            <div className="text-[11px] text-slate-500 truncate max-w-[200px]">{b.address}</div>
                          </div>
                        </div>
                      </td>

                      <td className="py-3.5 px-4 text-slate-400 hidden md:table-cell max-w-[220px] truncate">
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
                        <div className="font-mono font-semibold text-slate-100">
                          {formatBase(b.today_sales_usd)}
                        </div>
                        {formatSecondaries(b.today_sales_usd) && (
                          <div className="font-mono text-[10px] text-slate-500">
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
                          {b.status}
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
      <div className="bg-slate-900 border border-slate-800/80 rounded-xl p-4 sm:p-5">
        <div className="flex items-center justify-between gap-3 mb-5">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">
              Tendencia de Ventas (Últimos {trendDays} días)
            </h3>
            {hoveredPoint && (
              <p className="text-[11px] text-cyan-400 font-mono mt-0.5">
                {hoveredPoint.label}: {formatBase(hoveredPoint.total_usd)}
                {formatSecondaries(hoveredPoint.total_usd) ? ` (${formatSecondaries(hoveredPoint.total_usd)})` : ''} · {hoveredPoint.transactions} ventas
              </p>
            )}
          </div>

          <div className="relative">
            <select
              value={trendDays}
              onChange={(e) => setTrendDays(Number(e.target.value))}
              className="bg-transparent pr-5 text-xs font-medium text-slate-400 hover:text-slate-200 focus:outline-none appearance-none cursor-pointer"
            >
              <option value={7} className="bg-slate-900 text-slate-200">Últimos 7 días</option>
              <option value={14} className="bg-slate-900 text-slate-200">Últimos 14 días</option>
              <option value={30} className="bg-slate-900 text-slate-200">Últimos 30 días</option>
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-slate-500 absolute right-0 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>
        </div>

        {/* Minimalist SVG Line Chart */}
        <div className="w-full">
          {trendData.length === 0 ? (
            <div className="h-40 flex items-center justify-center text-xs text-slate-500">
              Sin datos de tendencia disponibles.
            </div>
          ) : (
            <div className="relative">
              <svg viewBox="0 0 700 170" className="w-full h-44 overflow-visible">
                {/* Horizontal subtle guide lines */}
                {[25, 75, 125].map((y) => (
                  <line
                    key={y}
                    x1="12"
                    y1={y}
                    x2="688"
                    y2={y}
                    stroke="rgba(148, 163, 184, 0.08)"
                    strokeWidth="1"
                  />
                ))}

                {/* Base axis line */}
                <line
                  x1="12"
                  y1="140"
                  x2="688"
                  y2="140"
                  stroke="rgba(148, 163, 184, 0.16)"
                  strokeWidth="1"
                />

                {(() => {
                  const count = trendData.length;
                  const padX = 16;
                  const width = 700 - padX * 2;
                  const baseY = hasTrendValues ? 136 : 95;
                  const topY = 20;

                  const coords = trendData.map((pt, idx) => {
                    const x = count === 1 ? 350 : padX + (idx / (count - 1)) * width;
                    const y = hasTrendValues
                      ? baseY - (pt.total_usd / maxTrendUsd) * (baseY - topY)
                      : 95;
                    return { x, y, pt };
                  });

                  const linePath = coords.map((c, i) => `${i === 0 ? 'M' : 'L'} ${c.x} ${c.y}`).join(' ');
                  const areaPath = `${linePath} L ${coords[coords.length - 1].x} 140 L ${coords[0].x} 140 Z`;

                  return (
                    <>
                      {hasTrendValues && (
                        <defs>
                          <linearGradient id="salesTrendFill" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.22" />
                            <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.0" />
                          </linearGradient>
                        </defs>
                      )}

                      {hasTrendValues && <path d={areaPath} fill="url(#salesTrendFill)" />}

                      <path
                        d={linePath}
                        fill="none"
                        stroke={hasTrendValues ? '#38bdf8' : 'rgba(148, 163, 184, 0.45)'}
                        strokeWidth={hasTrendValues ? '2' : '1.5'}
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />

                      {coords.map(({ x, y, pt }, idx) => {
                        const showLabel =
                          count <= 7 ||
                          idx === 0 ||
                          idx === count - 1 ||
                          idx % Math.ceil(count / 6) === 0;
                        const isHovered = hoveredPoint?.date === pt.date;
                        return (
                          <g
                            key={pt.date}
                            onMouseEnter={() => setHoveredPoint(pt)}
                            onMouseLeave={() => setHoveredPoint(null)}
                            className="cursor-pointer"
                          >
                            <circle cx={x} cy={y} r="12" fill="transparent" />
                            {(hasTrendValues || isHovered) && (
                              <circle
                                cx={x}
                                cy={y}
                                r={isHovered ? 4.5 : 3}
                                fill={isHovered ? '#38bdf8' : '#0F141F'}
                                stroke="#38bdf8"
                                strokeWidth="2"
                              />
                            )}
                            {showLabel && (
                              <text
                                x={x}
                                y="160"
                                textAnchor="middle"
                                className="fill-slate-500 text-[10px] font-sans"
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
