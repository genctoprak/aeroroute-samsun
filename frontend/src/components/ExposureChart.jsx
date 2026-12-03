import React, { useState } from 'react';
import { Activity, Mountain } from 'lucide-react';

export default function ExposureChart({ route }) {
  const [hoverIdx, setHoverIdx] = useState(null);

  if (!route || !route.profile_points || route.profile_points.length < 2) {
    return null;
  }

  const pts = route.profile_points;
  const width = 620;
  const height = 148;
  const padL = 36;
  const padR = 36;
  const padT = 16;
  const padB = 26;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxDist = Math.max(pts[pts.length - 1].dist_km, 0.1);
  const maxPm = Math.max(...pts.map((p) => p.pm25), 25) * 1.15;
  const maxElev = Math.max(...pts.map((p) => p.elevation), 20) * 1.15;

  const xOf = (d) => padL + (d / maxDist) * plotW;
  const yPm = (v) => padT + plotH - (v / maxPm) * plotH;
  const yElev = (v) => padT + plotH - (v / maxElev) * plotH;

  const pmLinePath = pts
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${xOf(p.dist_km).toFixed(1)} ${yPm(p.pm25).toFixed(1)}`)
    .join(' ');

  const pmAreaPath = `${pmLinePath} L ${xOf(pts[pts.length - 1].dist_km).toFixed(1)} ${(padT + plotH).toFixed(1)} L ${xOf(pts[0].dist_km).toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;

  const elevLinePath = pts
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${xOf(p.dist_km).toFixed(1)} ${yElev(p.elevation).toFixed(1)}`)
    .join(' ');

  const activePoint = hoverIdx !== null && pts[hoverIdx] ? pts[hoverIdx] : null;
  const gradId = `pmGrad-${route.id}`;

  return (
    <div className="bg-obsidian-950/90 border border-slate-800/90 rounded-xl p-3 flex flex-col justify-between h-full">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
        <div className="flex items-center gap-2 min-w-0">
          <Activity className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
          <span className="text-xs font-bold text-slate-200 truncate">
            Rota Boyunca Kirlilik &amp; Eğim Profili —{' '}
            <span style={{ color: route.color }}>{route.title}</span>
          </span>
        </div>

        <div className="flex items-center gap-3 text-[10px] text-slate-400 shrink-0">
          <span className="flex items-center gap-1">
            <span
              className="w-2.5 h-0.5 rounded-full inline-block"
              style={{ backgroundColor: route.color }}
            />
            PM2.5 (µg/m³)
          </span>
          <span className="flex items-center gap-1">
            <Mountain className="w-3 h-3 text-indigo-400" />
            Rakım (m)
          </span>
        </div>
      </div>

      {/* Hover Bilgi Satırı */}
      <div className="h-5 flex items-center justify-between text-[11px] px-1 mb-1">
        {activePoint ? (
          <>
            <span className="text-slate-300 font-medium truncate max-w-[55%]">
              {activePoint.dist_km} km • {activePoint.road_name}
            </span>
            <span className="text-slate-300 flex items-center gap-2.5 shrink-0">
              <span>
                PM2.5: <strong style={{ color: route.color }}>{activePoint.pm25}</strong> µg/m³
              </span>
              <span>
                AQI: <strong className="text-amber-300">{activePoint.aqi}</strong>
              </span>
              <span>
                Rakım: <strong className="text-indigo-300">{activePoint.elevation} m</strong>
              </span>
            </span>
          </>
        ) : (
          <span className="text-slate-500 text-[10px]">
            Segment detaylarını görmek için grafik üzerinde gezinin.
          </span>
        )}
      </div>

      <div className="w-full overflow-hidden">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-[132px] select-none"
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={route.color} stopOpacity="0.38" />
              <stop offset="100%" stopColor={route.color} stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {/* Yatay kılavuz çizgileri */}
          {[0, 0.5, 1].map((t, i) => {
            const y = padT + plotH * (1 - t);
            const pmTick = Math.round(maxPm * t);
            const elevTick = Math.round(maxElev * t);
            return (
              <g key={i}>
                <line
                  x1={padL}
                  x2={width - padR}
                  y1={y}
                  y2={y}
                  stroke="#1e293b"
                  strokeDasharray="3 4"
                  strokeWidth="1"
                />
                <text
                  x={padL - 6}
                  y={y + 3}
                  textAnchor="end"
                  fill="#64748b"
                  fontSize="9"
                >
                  {pmTick}
                </text>
                <text
                  x={width - padR + 6}
                  y={y + 3}
                  textAnchor="start"
                  fill="#818cf8"
                  fontSize="9"
                >
                  {elevTick}m
                </text>
              </g>
            );
          })}

          {/* PM2.5 alan ve çizgi */}
          <path d={pmAreaPath} fill={`url(#${gradId})`} />
          <path
            d={pmLinePath}
            fill="none"
            stroke={route.color}
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Rakım çizgisi */}
          <path
            d={elevLinePath}
            fill="none"
            stroke="#818cf8"
            strokeWidth="1.6"
            strokeDasharray="4 3"
            strokeLinecap="round"
            opacity="0.85"
          />

          {/* X ekseni km etiketleri */}
          {[0, 0.25, 0.5, 0.75, 1].map((t, idx) => {
            const dVal = (maxDist * t).toFixed(1);
            const x = padL + plotW * t;
            return (
              <text
                key={idx}
                x={x}
                y={height - 6}
                textAnchor="middle"
                fill="#64748b"
                fontSize="9"
              >
                {dVal} km
              </text>
            );
          })}

          {/* Aktif hover dikey çizgisi ve noktaları */}
          {activePoint && (
            <g>
              <line
                x1={xOf(activePoint.dist_km)}
                x2={xOf(activePoint.dist_km)}
                y1={padT}
                y2={padT + plotH}
                stroke="#475569"
                strokeWidth="1"
                strokeDasharray="2 2"
              />
              <circle
                cx={xOf(activePoint.dist_km)}
                cy={yPm(activePoint.pm25)}
                r="4.5"
                fill={route.color}
                stroke="#050912"
                strokeWidth="2"
              />
              <circle
                cx={xOf(activePoint.dist_km)}
                cy={yElev(activePoint.elevation)}
                r="3.5"
                fill="#818cf8"
                stroke="#050912"
                strokeWidth="1.5"
              />
            </g>
          )}

          {/* Etkileşimli hover alanları */}
          {pts.map((p, idx) => {
            const cx = xOf(p.dist_km);
            const prevX = idx === 0 ? padL : (cx + xOf(pts[idx - 1].dist_km)) / 2;
            const nextX =
              idx === pts.length - 1 ? width - padR : (cx + xOf(pts[idx + 1].dist_km)) / 2;
            return (
              <rect
                key={idx}
                x={prevX}
                y={padT}
                width={Math.max(4, nextX - prevX)}
                height={plotH}
                fill="transparent"
                onMouseEnter={() => setHoverIdx(idx)}
              />
            );
          })}
        </svg>
      </div>
    </div>
  );
}
