import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Compass,
  Droplets,
  HeartPulse,
  Map as MapIcon,
  RefreshCw,
  SlidersHorizontal,
  Thermometer,
  Wind,
} from 'lucide-react';
import Sidebar from './components/Sidebar';
import MapView from './components/MapView';
import ComparisonCards from './components/ComparisonCards';
import ExposureChart from './components/ExposureChart';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

const FALLBACK_LANDMARKS = [
  { id: 'atakum_sahil', name: 'Atakum Sahil (Çobanlı İskelesi)', district: 'Atakum', lat: 41.3395, lon: 36.265 },
  { id: 'kurupelit_marina', name: 'Kurupelit Marina', district: 'Atakum', lat: 41.3755, lon: 36.2245 },
  { id: 'omu_kampus', name: 'Ondokuz Mayıs Üniversitesi (OMÜ)', district: 'Atakum', lat: 41.366, lon: 36.2015 },
  { id: 'cumhuriyet_meydani', name: 'Cumhuriyet Meydanı', district: 'İlkadım', lat: 41.2915, lon: 36.3335 },
  { id: 'gazi_caddesi', name: 'İlkadım Gazi Caddesi', district: 'İlkadım', lat: 41.2895, lon: 36.33 },
  { id: 'batipark', name: 'Batıpark', district: 'İlkadım', lat: 41.3055, lon: 36.313 },
  { id: 'dogupark', name: 'Doğupark (Bandırma Vapuru)', district: 'Canik', lat: 41.2775, lon: 36.3565 },
  { id: 'tekkekoy', name: 'Tekkeköy Merkez', district: 'Tekkeköy', lat: 41.2125, lon: 36.459 },
];

export default function App() {
  const [landmarks, setLandmarks] = useState(FALLBACK_LANDMARKS);
  const [startPoint, setStartPoint] = useState({
    landmarkId: 'atakum_sahil',
    name: 'Atakum Sahil (Çobanlı İskelesi)',
    lat: 41.3395,
    lon: 36.265,
    isCustom: false,
  });
  const [endPoint, setEndPoint] = useState({
    landmarkId: 'cumhuriyet_meydani',
    name: 'Cumhuriyet Meydanı',
    lat: 41.2915,
    lon: 36.3335,
    isCustom: false,
  });

  const [mode, setMode] = useState('walk');
  const [profile, setProfile] = useState('sensitive');
  const [scenario, setScenario] = useState('live');

  const [stations, setStations] = useState([]);
  const [weatherSummary, setWeatherSummary] = useState(null);
  const [dataSource, setDataSource] = useState('');
  const [isLive, setIsLive] = useState(false);
  const [trafficSegments, setTrafficSegments] = useState([]);

  const [routes, setRoutes] = useState([]);
  const [routingEngineLabel, setRoutingEngineLabel] = useState('');
  const [selectedRouteId, setSelectedRouteId] = useState('cleanest');

  const [pickMode, setPickMode] = useState(null);
  const [showTraffic, setShowTraffic] = useState(false);
  const [showStations, setShowStations] = useState(true);
  const [showSegmentRisk, setShowSegmentRisk] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [locationWarning, setLocationWarning] = useState(null);
  const [mobileTab, setMobileTab] = useState('map');

  // Başlangıçta popüler Samsun noktalarını yükle
  useEffect(() => {
    fetch(`${API_BASE}/api/landmarks`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data?.landmarks?.length) {
          setLandmarks(data.landmarks);
        }
      })
      .catch(() => {});
  }, []);

  // İstasyon, hava durumu ve trafik katmanını senaryoya göre çek
  const fetchEnvironment = useCallback(async () => {
    try {
      const [weatherRes, trafficRes] = await Promise.all([
        fetch(`${API_BASE}/api/weather?scenario=${encodeURIComponent(scenario)}`),
        fetch(`${API_BASE}/api/traffic-layer?scenario=${encodeURIComponent(scenario)}`),
      ]);
      if (!weatherRes.ok || !trafficRes.ok) {
        throw new Error('Backend veri servisine erişilemedi.');
      }
      const wData = await weatherRes.json();
      const tData = await trafficRes.json();
      setStations(wData.stations || []);
      setWeatherSummary(wData.samsun_summary || null);
      setDataSource(wData.source || '');
      setIsLive(Boolean(wData.is_live));
      setTrafficSegments(tData.segments || []);
      setError(null);
    } catch (err) {
      setError(err.message || 'Çevresel veriler alınamadı.');
    }
  }, [scenario]);

  useEffect(() => {
    fetchEnvironment();
  }, [fetchEnvironment]);

  // 3 sağlıklı rota alternatifini hesapla
  const fetchRoutes = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/route`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          start_lat: startPoint.lat,
          start_lon: startPoint.lon,
          end_lat: endPoint.lat,
          end_lon: endPoint.lon,
          mode,
          profile,
          scenario,
        }),
      });
      if (!res.ok) throw new Error('Rota hesaplanamadı.');
      const data = await res.json();
      setRoutes(data.routes || []);
      setRoutingEngineLabel(data.meta?.routing_engine || '');
      setError(null);
    } catch (err) {
      setError(err.message || 'Rota servisi hatası.');
    } finally {
      setLoading(false);
    }
  }, [startPoint.lat, startPoint.lon, endPoint.lat, endPoint.lon, mode, profile, scenario]);

  useEffect(() => {
    fetchRoutes();
  }, [fetchRoutes]);

  const handleSelectStartLandmark = (id) => {
    const lm = landmarks.find((l) => l.id === id);
    if (!lm) return;
    setStartPoint({
      landmarkId: lm.id,
      name: lm.name,
      lat: lm.lat,
      lon: lm.lon,
      isCustom: false,
    });
  };

  const handleSelectEndLandmark = (id) => {
    const lm = landmarks.find((l) => l.id === id);
    if (!lm) return;
    setEndPoint({
      landmarkId: lm.id,
      name: lm.name,
      lat: lm.lat,
      lon: lm.lon,
      isCustom: false,
    });
  };

  const handleSwapPoints = () => {
    setStartPoint(endPoint);
    setEndPoint(startPoint);
  };

  useEffect(() => {
    if (!locationWarning) return undefined;
    const t = setTimeout(() => setLocationWarning(null), 6500);
    return () => clearTimeout(t);
  }, [locationWarning]);

  const resolveCoordinate = useCallback(async (lat, lon) => {
    if (lat < 41.198 || lat > 41.388 || lon < 36.178 || lon > 36.482) {
      return {
        valid: false,
        label: 'Samsun çalışma sahası dışı',
        reason:
          'Seçilen nokta Samsun çalışma sahası (Kurupelit–Tekkeköy) dışında. Lütfen Samsun içi bir cadde veya sokak seçin.',
      };
    }
    try {
      const res = await fetch(
        `${API_BASE}/api/reverse-geocode?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`
      );
      if (res.ok) {
        const data = await res.json();
        if (data?.valid === false) {
          return {
            valid: false,
            label: data.label || 'Samsun sokak ağı dışı',
            reason:
              data.reason ||
              'Seçilen nokta deniz üzerinde veya Samsun sokak ağı dışında. Lütfen kara üzerinde bir sokak seçin.',
          };
        }
        if (data?.label) {
          return { valid: true, label: data.label, reason: '' };
        }
      }
    } catch {
      // fallback below
    }
    return { valid: true, label: `${lat.toFixed(4)}, ${lon.toFixed(4)}`, reason: '' };
  }, []);

  const handleMapPick = async (which, lat, lon, nextPickMode = null, preResolved = null) => {
    const info =
      preResolved && typeof preResolved === 'object'
        ? preResolved
        : await resolveCoordinate(lat, lon);

    if (!info.valid) {
      setLocationWarning(info.reason);
      return false;
    }

    setLocationWarning(null);
    const customPoint = {
      landmarkId: 'custom',
      name: info.label || `${lat.toFixed(4)}, ${lon.toFixed(4)}`,
      lat,
      lon,
      isCustom: true,
    };
    if (which === 'start') {
      setStartPoint(customPoint);
    } else {
      setEndPoint(customPoint);
    }
    setPickMode(nextPickMode);
    return true;
  };

  const activeRoute = routes.find((r) => r.id === selectedRouteId) || routes[2] || routes[0];
  const cleanestRoute = routes.find((r) => r.id === 'cleanest') || routes[routes.length - 1];

  const handleSidebarPickToggle = (targetMode) => {
    setPickMode(targetMode);
    if (targetMode) {
      setMobileTab('map');
    }
  };

  return (
    <div className="h-[100dvh] w-screen overflow-hidden bg-obsidian-950 text-slate-100 flex flex-col">
      {/* Üst Başlık & Canlı Samsun Telemetri Çubuğu */}
      <header className="h-14 shrink-0 bg-obsidian-900/95 border-b border-slate-800/90 px-3 sm:px-4 flex items-center justify-between gap-2 sm:gap-4 z-20">
        <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-emerald-500/25 to-sky-500/20 border border-emerald-500/40 flex items-center justify-center shadow-glowEmerald shrink-0">
            <Wind className="w-5 h-5 text-emerald-400" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="text-sm sm:text-base font-extrabold tracking-tight text-white truncate">
                Temiz Rota <span className="text-emerald-400">55</span>
              </h1>
              <span className="hidden md:inline-block text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                Sağlıklı &amp; Düşük Maruziyetli Rota
              </span>
            </div>
            <p className="text-[11px] text-slate-400 hidden sm:block truncate">
              Gerçek Zamanlı AQI • Trafik • Topografik Eğim • Karadeniz Rüzgâr Modeli
            </p>
          </div>
        </div>

        {/* Canlı Samsun Meteoroloji & Veri Kaynağı */}
        <div className="flex items-center gap-2 sm:gap-3 shrink-0">
          {weatherSummary && (
            <>
              <div className="flex xl:hidden items-center gap-1.5 px-2.5 py-1 rounded-lg bg-obsidian-950 border border-slate-800 text-[11px]">
                <span className="text-slate-200 font-semibold">{weatherSummary.temperature}°C</span>
                <span className="text-slate-700">•</span>
                <span className="text-emerald-300 font-bold">AQI {weatherSummary.avg_aqi}</span>
              </div>
              <div className="hidden xl:flex items-center gap-3 px-3 py-1.5 rounded-xl bg-obsidian-950 border border-slate-800 text-xs">
                <span className="flex items-center gap-1 text-slate-300">
                  <Thermometer className="w-3.5 h-3.5 text-amber-400" />
                  <strong>{weatherSummary.temperature}°C</strong>
                </span>
                <span className="text-slate-700">|</span>
                <span className="flex items-center gap-1 text-slate-300">
                  <Compass className="w-3.5 h-3.5 text-sky-400" />
                  <strong>{weatherSummary.wind_speed} km/sa</strong> ({weatherSummary.wind_direction_label})
                </span>
                <span className="text-slate-700">|</span>
                <span className="flex items-center gap-1 text-slate-300">
                  <Droplets className="w-3.5 h-3.5 text-indigo-400" />
                  %{weatherSummary.humidity}
                </span>
                <span className="text-slate-700">|</span>
                <span className="text-emerald-300 font-semibold">
                  Ort. AQI {weatherSummary.avg_aqi}
                </span>
              </div>
            </>
          )}

          {dataSource && (
            <div
              className={`hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] ${
                scenario === 'live' && isLive
                  ? 'bg-slate-900 border-slate-700/80 text-slate-300'
                  : 'bg-amber-950/50 border-amber-500/40 text-amber-200'
              }`}
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  scenario === 'live' && isLive ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'
                }`}
              />
              <span className="truncate max-w-[210px]">
                {scenario === 'live' && !isLive ? 'Referans Veri' : dataSource}
              </span>
            </div>
          )}

          <button
            type="button"
            onClick={() => {
              fetchEnvironment();
              fetchRoutes();
            }}
            title="Verileri yenile"
            className="p-2 rounded-lg bg-slate-900 border border-slate-700/80 text-slate-300 hover:text-emerald-300 hover:border-emerald-500/50 transition"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin text-emerald-400' : ''}`} />
          </button>
        </div>
      </header>

      {/* Mobil Sekme Çubuğu — Üstte, header altında (Netlify alt rozetiyle çakışmaz, <1024px) */}
      <nav className="lg:hidden shrink-0 bg-obsidian-900/98 border-b border-slate-800/90 px-2.5 py-1.5 z-20">
        <div className="grid grid-cols-3 gap-1.5">
          <button
            type="button"
            onClick={() => setMobileTab('map')}
            className={`py-2 px-2 rounded-xl flex items-center justify-center gap-1.5 transition border ${
              mobileTab === 'map'
                ? 'bg-emerald-500/15 border-emerald-500/50 text-emerald-300 shadow-sm'
                : 'bg-obsidian-950/70 border-slate-800 text-slate-400 hover:text-slate-200'
            }`}
          >
            <MapIcon className="w-3.5 h-3.5 shrink-0" />
            <span className="text-[11px] font-bold truncate">Harita</span>
          </button>

          <button
            type="button"
            onClick={() => setMobileTab('controls')}
            className={`py-2 px-2 rounded-xl flex items-center justify-center gap-1.5 transition border ${
              mobileTab === 'controls'
                ? 'bg-emerald-500/15 border-emerald-500/50 text-emerald-300 shadow-sm'
                : 'bg-obsidian-950/70 border-slate-800 text-slate-400 hover:text-slate-200'
            }`}
          >
            <SlidersHorizontal className="w-3.5 h-3.5 shrink-0" />
            <span className="text-[11px] font-bold truncate">Rota &amp; Ayar</span>
          </button>

          <button
            type="button"
            onClick={() => setMobileTab('report')}
            className={`py-2 px-2 rounded-xl flex items-center justify-center gap-1 transition border ${
              mobileTab === 'report'
                ? 'bg-emerald-500/15 border-emerald-500/50 text-emerald-300 shadow-sm'
                : 'bg-obsidian-950/70 border-slate-800 text-slate-400 hover:text-slate-200'
            }`}
          >
            <HeartPulse className="w-3.5 h-3.5 shrink-0" />
            <span className="text-[11px] font-bold truncate">Karne</span>
            {cleanestRoute?.exposure_reduction_pct > 0 && (
              <span className="text-[9px] font-extrabold px-1 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-400/40 leading-none shrink-0">
                -%{Math.round(cleanestRoute.exposure_reduction_pct)}
              </span>
            )}
          </button>
        </div>
      </nav>

      {/* Hata Bildirimi */}
      {error && (
        <div className="bg-rose-950/80 border-b border-rose-500/50 px-4 py-2 text-xs text-rose-200 flex items-center justify-between shrink-0">
          <span className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-rose-400" />
            {error}
          </span>
          <button
            type="button"
            onClick={() => {
              fetchEnvironment();
              fetchRoutes();
            }}
            className="underline font-semibold hover:text-white"
          >
            Tekrar Dene
          </button>
        </div>
      )}

      {/* Ana Gövde: Masaüstünde Sol Panel + (Harita & Karne), Mobilde Sekmeli Tam Ekran */}
      <div className="flex-1 flex flex-col lg:flex-row min-h-0 overflow-hidden">
        <Sidebar
          className={mobileTab === 'controls' ? 'flex flex-1 min-h-0 lg:flex-none' : 'hidden lg:flex'}
          landmarks={landmarks}
          startPoint={startPoint}
          endPoint={endPoint}
          onSelectStartLandmark={handleSelectStartLandmark}
          onSelectEndLandmark={handleSelectEndLandmark}
          onSwapPoints={handleSwapPoints}
          pickMode={pickMode}
          onTogglePickMode={handleSidebarPickToggle}
          mode={mode}
          onChangeMode={setMode}
          profile={profile}
          onChangeProfile={setProfile}
          scenario={scenario}
          onChangeScenario={setScenario}
          isLive={isLive}
          showTraffic={showTraffic}
          onToggleTraffic={() => setShowTraffic((v) => !v)}
          showStations={showStations}
          onToggleStations={() => setShowStations((v) => !v)}
          showSegmentRisk={showSegmentRisk}
          onToggleSegmentRisk={() => setShowSegmentRisk((v) => !v)}
          onShowMap={() => setMobileTab('map')}
          loading={loading}
        />

        <main
          className={`${
            mobileTab === 'controls' ? 'hidden lg:flex' : 'flex'
          } flex-1 flex-col min-w-0 min-h-0 overflow-hidden`}
        >
          {/* Orta Alan: İnteraktif Koyu Harita */}
          <div
            className={`${
              mobileTab === 'map'
                ? 'flex flex-1 min-h-0 h-full'
                : 'hidden lg:flex lg:flex-1 lg:min-h-[340px]'
            } relative`}
          >
            <MapView
              stations={stations}
              trafficSegments={trafficSegments}
              routes={routes}
              selectedRouteId={selectedRouteId}
              onSelectRoute={setSelectedRouteId}
              startPoint={startPoint}
              endPoint={endPoint}
              pickMode={pickMode}
              onSetPickMode={setPickMode}
              onMapPick={handleMapPick}
              onResolvePoint={resolveCoordinate}
              locationWarning={locationWarning}
              onWarnLocation={setLocationWarning}
              onClearLocationWarning={() => setLocationWarning(null)}
              showTraffic={showTraffic}
              showStations={showStations}
              showSegmentRisk={showSegmentRisk}
              routingEngineLabel={routingEngineLabel}
              isVisible={mobileTab === 'map'}
              onOpenReport={() => setMobileTab('report')}
            />
          </div>

          {/* Alt Analiz Paneli: Karşılaştırmalı Sağlık Karnesi + Kilometre Profili */}
          <section
            className={`${
              mobileTab === 'report'
                ? 'flex-1 min-h-0 overflow-y-auto pb-20'
                : 'hidden lg:block lg:shrink-0 lg:max-h-[46vh] lg:overflow-y-auto'
            } bg-obsidian-900/95 border-t border-slate-800/90 p-3.5 space-y-3`}
          >
            <div className="grid grid-cols-1 2xl:grid-cols-12 gap-3 items-stretch">
              <div className="2xl:col-span-8">
                <ComparisonCards
                  routes={routes}
                  selectedRouteId={selectedRouteId}
                  onSelectRoute={setSelectedRouteId}
                />
              </div>
              <div className="2xl:col-span-4">
                <ExposureChart route={activeRoute} />
              </div>
            </div>
          </section>
        </main>
      </div>
    </div>
  );
}
