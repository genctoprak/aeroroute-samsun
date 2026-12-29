import React from 'react';
import {
  Activity,
  ArrowUpDown,
  Bike,
  CloudFog,
  Crosshair,
  Footprints,
  HeartPulse,
  Layers,
  MapPin,
  Navigation,
  Radio,
  ShieldCheck,
  Sparkles,
  Wind,
  Zap,
} from 'lucide-react';

const PROFILE_META = [
  {
    id: 'standard',
    label: 'Standart Birey',
    desc: 'Süre ve temiz hava dengesi',
    icon: ShieldCheck,
    accent: 'text-sky-400',
    activeBorder: 'border-sky-500/70 bg-sky-500/10',
  },
  {
    id: 'sensitive',
    label: 'Hassas Grup (Astım / KOAH)',
    desc: 'AQI & trafik cezası 2.5× yüksek',
    badge: '2.5× Koruma',
    icon: HeartPulse,
    accent: 'text-emerald-400',
    activeBorder: 'border-emerald-500/70 bg-emerald-500/10',
  },
  {
    id: 'athlete',
    label: 'Aktif Spor / Koşu / Bisiklet',
    desc: 'Yüksek solunumda eğim & egzoz koruması',
    icon: Activity,
    accent: 'text-amber-400',
    activeBorder: 'border-amber-500/70 bg-amber-500/10',
  },
];

const SCENARIO_BUTTONS = [
  {
    id: 'rush_hour',
    label: 'Trafik Piki',
    sub: '+85% ana arter',
    icon: Zap,
  },
  {
    id: 'ne_wind',
    label: 'KD Poyraz',
    sub: '28 km/sa sahil',
    icon: Wind,
  },
  {
    id: 'inversion',
    label: 'Enversiyon',
    sub: 'Yüksek PM2.5',
    icon: CloudFog,
  },
];

export default function Sidebar({
  className = '',
  landmarks,
  startPoint,
  endPoint,
  onSelectStartLandmark,
  onSelectEndLandmark,
  onSwapPoints,
  pickMode,
  onTogglePickMode,
  mode,
  onChangeMode,
  profile,
  onChangeProfile,
  scenario,
  onChangeScenario,
  isLive = false,
  showTraffic,
  onToggleTraffic,
  showStations,
  onToggleStations,
  showSegmentRisk,
  onToggleSegmentRisk,
  onShowMap,
  loading,
}) {
  const isScenarioMode = scenario !== 'live';

  return (
    <aside
      className={`w-full lg:w-[345px] xl:w-[365px] lg:shrink-0 bg-obsidian-900/95 lg:border-r border-slate-800/90 flex-col overflow-y-auto ${className}`}
    >
      <div className="p-4 pb-20 lg:pb-4 space-y-5">
        {/* Rota Noktaları */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
              <Navigation className="w-3.5 h-3.5 text-emerald-400" />
              Rota Noktaları (Samsun)
            </h2>
            <button
              type="button"
              onClick={onSwapPoints}
              title="Başlangıç ve varışı değiştir"
              className="text-xs text-slate-400 hover:text-emerald-300 flex items-center gap-1 px-2 py-1 rounded-md hover:bg-slate-800/80 transition"
            >
              <ArrowUpDown className="w-3.5 h-3.5" />
              Değiştir
            </button>
          </div>

          {/* Başlangıç */}
          <div className="space-y-1.5">
            <label className="text-[11px] font-medium text-slate-400 flex items-center justify-between">
              <span className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#10b981]" />
                Başlangıç Noktası
              </span>
              {startPoint.isCustom && (
                <span className="text-[10px] text-emerald-400 font-mono">
                  {startPoint.lat.toFixed(4)}, {startPoint.lon.toFixed(4)}
                </span>
              )}
            </label>
            <div className="flex gap-1.5">
              <select
                value={startPoint.landmarkId || 'custom'}
                onChange={(e) => onSelectStartLandmark(e.target.value)}
                className="flex-1 bg-obsidian-950 border border-slate-700/80 text-slate-100 text-xs rounded-lg px-2.5 py-2 focus:outline-none focus:border-emerald-500/80 transition"
              >
                {startPoint.isCustom && (
                  <option value="custom">📍 Harita Seçimi ({startPoint.name})</option>
                )}
                {landmarks.map((lm) => (
                  <option key={lm.id} value={lm.id}>
                    {lm.name} ({lm.district})
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => onTogglePickMode(pickMode === 'start' ? null : 'start')}
                title="Haritaya tıklayarak / dokunarak başlangıç seç"
                className={`px-2.5 py-2 rounded-lg border text-[11px] font-semibold flex items-center gap-1 shrink-0 transition ${
                  pickMode === 'start'
                    ? 'bg-emerald-500/20 border-emerald-400 text-emerald-200 shadow-glowEmerald'
                    : 'bg-obsidian-950 border-slate-700/80 text-slate-300 hover:text-white hover:border-emerald-500/60'
                }`}
              >
                <Crosshair className="w-3.5 h-3.5" />
                Harita
              </button>
            </div>
          </div>

          {/* Varış */}
          <div className="space-y-1.5">
            <label className="text-[11px] font-medium text-slate-400 flex items-center justify-between">
              <span className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-rose-400 shadow-[0_0_8px_#f43f5e]" />
                Varış Noktası
              </span>
              {endPoint.isCustom && (
                <span className="text-[10px] text-rose-400 font-mono">
                  {endPoint.lat.toFixed(4)}, {endPoint.lon.toFixed(4)}
                </span>
              )}
            </label>
            <div className="flex gap-1.5">
              <select
                value={endPoint.landmarkId || 'custom'}
                onChange={(e) => onSelectEndLandmark(e.target.value)}
                className="flex-1 bg-obsidian-950 border border-slate-700/80 text-slate-100 text-xs rounded-lg px-2.5 py-2 focus:outline-none focus:border-emerald-500/80 transition"
              >
                {endPoint.isCustom && (
                  <option value="custom">📍 Harita Seçimi ({endPoint.name})</option>
                )}
                {landmarks.map((lm) => (
                  <option key={lm.id} value={lm.id}>
                    {lm.name} ({lm.district})
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => onTogglePickMode(pickMode === 'end' ? null : 'end')}
                title="Haritaya tıklayarak / dokunarak varış seç"
                className={`px-2.5 py-2 rounded-lg border text-[11px] font-semibold flex items-center gap-1 shrink-0 transition ${
                  pickMode === 'end'
                    ? 'bg-rose-500/20 border-rose-400 text-rose-200'
                    : 'bg-obsidian-950 border-slate-700/80 text-slate-300 hover:text-white hover:border-rose-500/60'
                }`}
              >
                <Crosshair className="w-3.5 h-3.5" />
                Harita
              </button>
            </div>
          </div>
          <p className="text-[11px] text-emerald-300/85 bg-emerald-500/10 border border-emerald-500/25 rounded-lg px-2.5 py-1.5 flex items-start gap-1.5 leading-snug">
            <MapPin className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
            Haritada herhangi bir sokağa doğrudan tıklayıp/dokunarak veya A–B pinlerini sürükleyerek konum belirleyebilirsiniz.
          </p>
        </section>

        <div className="h-px bg-slate-800/80" />

        {/* Ulaşım Modu */}
        <section className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Ulaşım Modu
          </h2>
          <div className="grid grid-cols-2 gap-2 p-1 bg-obsidian-950 rounded-xl border border-slate-800">
            <button
              type="button"
              onClick={() => onChangeMode('walk')}
              className={`flex items-center justify-center gap-2 py-2 px-3 rounded-lg text-xs font-semibold transition ${
                mode === 'walk'
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/50 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 border border-transparent'
              }`}
            >
              <Footprints className="w-4 h-4" />
              Yaya
            </button>
            <button
              type="button"
              onClick={() => onChangeMode('bike')}
              className={`flex items-center justify-center gap-2 py-2 px-3 rounded-lg text-xs font-semibold transition ${
                mode === 'bike'
                  ? 'bg-sky-500/20 text-sky-300 border border-sky-500/50 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 border border-transparent'
              }`}
            >
              <Bike className="w-4 h-4" />
              Bisiklet
            </button>
          </div>
        </section>

        {/* Sağlık Profili */}
        <section className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <HeartPulse className="w-3.5 h-3.5 text-rose-400" />
            Sağlık Hassasiyet Profili
          </h2>
          <div className="space-y-1.5">
            {PROFILE_META.map((item) => {
              const Icon = item.icon;
              const active = profile === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onChangeProfile(item.id)}
                  className={`w-full text-left p-2.5 rounded-xl border transition flex items-start gap-2.5 ${
                    active
                      ? item.activeBorder
                      : 'border-slate-800/90 bg-obsidian-950/70 hover:border-slate-700'
                  }`}
                >
                  <div className={`mt-0.5 ${item.accent}`}>
                    <Icon className="w-4 h-4" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-xs font-semibold text-slate-100 truncate">
                        {item.label}
                      </span>
                      {item.badge && (
                        <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 shrink-0">
                          {item.badge}
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-slate-400 mt-0.5 leading-snug">{item.desc}</p>
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        <div className="h-px bg-slate-800/80" />

        {/* Canlı / Senaryo Testi */}
        <section className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5 text-amber-400" />
              Veri &amp; Senaryo Testi
            </h2>
            <span
              className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${
                isScenarioMode
                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                  : isLive
                    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                    : 'bg-amber-500/15 text-amber-300 border-amber-500/40'
              }`}
            >
              {isScenarioMode ? 'Simülasyon' : isLive ? 'Canlı' : 'Referans Veri'}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-1.5 p-1 bg-obsidian-950 rounded-xl border border-slate-800">
            <button
              type="button"
              onClick={() => onChangeScenario('live')}
              className={`flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                !isScenarioMode
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/50'
                  : 'text-slate-400 hover:text-slate-200 border border-transparent'
              }`}
            >
              <Radio className="w-3.5 h-3.5" />
              Canlı Veri
            </button>
            <button
              type="button"
              onClick={() => onChangeScenario(isScenarioMode ? scenario : 'rush_hour')}
              className={`flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                isScenarioMode
                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/50'
                  : 'text-slate-400 hover:text-slate-200 border border-transparent'
              }`}
            >
              <Zap className="w-3.5 h-3.5" />
              Senaryo Testi
            </button>
          </div>

          {!isScenarioMode && !isLive && (
            <p className="text-[11px] text-amber-300/90 bg-amber-500/10 border border-amber-500/30 rounded-lg px-2.5 py-1.5 leading-snug">
              Open-Meteo canlı akışına şu an ulaşılamıyor; sistem <strong>Referans Veri</strong> (Samsun hibrit modeli) ile çalışıyor.
            </p>
          )}

          {isScenarioMode && (
            <div className="grid grid-cols-3 gap-1.5">
              {SCENARIO_BUTTONS.map((sc) => {
                const Icon = sc.icon;
                const active = scenario === sc.id;
                return (
                  <button
                    key={sc.id}
                    type="button"
                    onClick={() => onChangeScenario(sc.id)}
                    className={`p-2 rounded-lg border text-center transition flex flex-col items-center gap-1 ${
                      active
                        ? 'bg-amber-500/15 border-amber-400/70 text-amber-200'
                        : 'bg-obsidian-950 border-slate-800 text-slate-400 hover:border-slate-600'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    <span className="text-[11px] font-semibold leading-tight">{sc.label}</span>
                    <span className="text-[9px] text-slate-400 leading-tight">{sc.sub}</span>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        <div className="h-px bg-slate-800/80" />

        {/* Harita Katmanları */}
        <section className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <Layers className="w-3.5 h-3.5 text-sky-400" />
            Harita Katmanları
          </h2>

          <div className="space-y-1.5">
            <LayerToggle
              label="Trafik Yoğunluğu Katmanı"
              desc="Samsun arter emisyon yoğunluğu"
              checked={showTraffic}
              onChange={onToggleTraffic}
              dotColor="bg-rose-500"
            />
            <LayerToggle
              label="Hava Kalitesi İstasyonları"
              desc="Atakum, İlkadım, Canik, Tekkeköy, Bafra"
              checked={showStations}
              onChange={onToggleStations}
              dotColor="bg-emerald-400"
            />
            <LayerToggle
              label="Segment Kirlilik Renklendirmesi"
              desc="Seçili rotada yol bazlı yerel AQI riski"
              checked={showSegmentRisk}
              onChange={onToggleSegmentRisk}
              dotColor="bg-amber-400"
            />
          </div>
        </section>

        {onShowMap && (
          <button
            type="button"
            onClick={onShowMap}
            className="lg:hidden w-full py-3 rounded-xl bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-400/60 text-emerald-200 text-xs font-extrabold flex items-center justify-center gap-2 shadow-glowEmerald transition"
          >
            <Navigation className="w-4 h-4 text-emerald-300" />
            Rotaları Haritada Gör
          </button>
        )}

        {loading && (
          <div className="flex items-center gap-2 text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-lg px-3 py-2">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
            Sağlıklı rota modeli hesaplanıyor...
          </div>
        )}
      </div>
    </aside>
  );
}

function LayerToggle({ label, desc, checked, onChange, dotColor }) {
  return (
    <button
      type="button"
      onClick={onChange}
      className="w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg bg-obsidian-950/75 border border-slate-800/90 hover:border-slate-700 transition text-left"
    >
      <div className="flex items-center gap-2 min-w-0">
        <span className={`w-2 h-2 rounded-full shrink-0 ${dotColor}`} />
        <div className="min-w-0">
          <div className="text-xs font-medium text-slate-200 truncate">{label}</div>
          <div className="text-[10px] text-slate-500 truncate">{desc}</div>
        </div>
      </div>
      <div
        className={`w-8 h-4.5 rounded-full p-0.5 transition shrink-0 ${
          checked ? 'bg-emerald-500' : 'bg-slate-700'
        }`}
      >
        <div
          className={`w-3.5 h-3.5 rounded-full bg-white transition-transform ${
            checked ? 'translate-x-3.5' : 'translate-x-0'
          }`}
        />
      </div>
    </button>
  );
}
