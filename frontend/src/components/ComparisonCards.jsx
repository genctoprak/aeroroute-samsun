import React from 'react';
import { Clock, Leaf, Mountain, Route as RouteIcon, ShieldCheck, Wind } from 'lucide-react';

export default function ComparisonCards({ routes, selectedRouteId, onSelectRoute }) {
  if (!routes || routes.length === 0) return null;

  const maxLoad = Math.max(...routes.map((r) => r.inhaled_total_ug || 1), 1);

  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
      {routes.map((route) => {
        const isSelected = route.id === selectedRouteId;
        const isCleanest = route.id === 'cleanest';
        const isBalanced = route.id === 'balanced';
        const loadPct = Math.min(100, Math.round((route.inhaled_total_ug / maxLoad) * 100));

        return (
          <button
            key={route.id}
            type="button"
            onClick={() => onSelectRoute(route.id)}
            className={`text-left rounded-xl p-3.5 border transition-all duration-200 flex flex-col justify-between gap-2.5 ${
              isSelected
                ? isCleanest
                  ? 'bg-emerald-950/35 border-emerald-500/75 shadow-glowEmerald'
                  : isBalanced
                    ? 'bg-sky-950/35 border-sky-400/75 shadow-glowSky'
                    : 'bg-orange-950/30 border-orange-500/75'
                : 'bg-obsidian-950/85 border-slate-800/90 hover:border-slate-600'
            }`}
          >
            {/* Üst Başlık & Rozet */}
            <div className="space-y-1">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <span
                    className="w-3 h-3 rounded-full shrink-0"
                    style={{
                      backgroundColor: route.color,
                      boxShadow: `0 0 10px ${route.color}99`,
                    }}
                  />
                  <h3 className="text-xs font-bold text-slate-100 truncate">{route.title}</h3>
                </div>

                {route.exposure_reduction_pct > 0 ? (
                  <span className="inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 shrink-0">
                    <Leaf className="w-2.5 h-2.5" />%{route.exposure_reduction_pct} Daha Az
                  </span>
                ) : (
                  <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-orange-500/15 text-orange-300 border border-orange-500/35 shrink-0">
                    Referans
                  </span>
                )}
              </div>
              <p className="text-[11px] text-slate-400 truncate">{route.subtitle}</p>
            </div>

            {/* Temel Metrikler Grid */}
            <div className="grid grid-cols-3 gap-1.5">
              <div className="bg-obsidian-900/90 border border-slate-800/80 rounded-lg px-2 py-1.5">
                <div className="text-[10px] text-slate-400 flex items-center gap-1">
                  <RouteIcon className="w-2.5 h-2.5 text-slate-400" />
                  Mesafe
                </div>
                <div className="text-xs font-bold text-slate-100 mt-0.5">
                  {route.distance_km} km
                </div>
              </div>

              <div className="bg-obsidian-900/90 border border-slate-800/80 rounded-lg px-2 py-1.5">
                <div className="text-[10px] text-slate-400 flex items-center gap-1">
                  <Clock className="w-2.5 h-2.5 text-slate-400" />
                  Süre
                </div>
                <div className="text-xs font-bold text-slate-100 mt-0.5">
                  {route.duration_min} dk
                </div>
              </div>

              <div className="bg-obsidian-900/90 border border-slate-800/80 rounded-lg px-2 py-1.5">
                <div className="text-[10px] text-slate-400 flex items-center gap-1">
                  <Mountain className="w-2.5 h-2.5 text-slate-400" />
                  Tırmanış
                </div>
                <div className="text-xs font-bold text-slate-100 mt-0.5">
                  +{route.elevation_gain_m} m
                </div>
              </div>
            </div>

            {/* Kirlilik & Solunan Yük Bölümü */}
            <div className="space-y-1.5 pt-0.5">
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-slate-400 flex items-center gap-1">
                  <Wind className="w-3 h-3 text-sky-400" />
                  Ort. PM2.5:{' '}
                  <strong className="text-slate-100">{route.avg_pm25} µg/m³</strong>
                </span>
                <span
                  className="text-[10px] font-bold px-1.5 py-0.5 rounded"
                  style={{
                    backgroundColor: `${route.aqi_color}22`,
                    color: route.aqi_color,
                  }}
                >
                  AQI {route.avg_aqi}
                </span>
              </div>

              <div className="space-y-1">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-slate-400 flex items-center gap-1">
                    <ShieldCheck className="w-3 h-3 text-emerald-400" />
                    Solunan Kirletici Yükü
                  </span>
                  <span className="font-extrabold text-slate-100">
                    {route.inhaled_total_ug} µg
                  </span>
                </div>
                <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-500"
                    style={{
                      width: `${loadPct}%`,
                      backgroundColor: route.color,
                    }}
                  />
                </div>
              </div>
            </div>

            {/* Güzergâh Özeti */}
            <div className="text-[10px] text-slate-500 truncate border-t border-slate-800/70 pt-1.5">
              {route.corridors?.join(' → ')}
            </div>
          </button>
        );
      })}
    </div>
  );
}
