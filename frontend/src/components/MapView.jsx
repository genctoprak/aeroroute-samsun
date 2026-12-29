import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import {
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
  useMapEvents,
} from 'react-leaflet';
import { AlertTriangle, Crosshair, Hand, MapPin, Navigation, X } from 'lucide-react';

const SAMSUN_CENTER = [41.314, 36.305];

function createEndpointIcon(letter, bgColor, glowColor) {
  return L.divIcon({
    className: 'custom-endpoint-icon',
    iconSize: [38, 38],
    iconAnchor: [19, 19],
    html: `
      <div style="
        width: 36px;
        height: 36px;
        border-radius: 9999px;
        background: ${bgColor};
        border: 3px solid #050912;
        box-shadow: 0 0 18px ${glowColor}, 0 4px 12px rgba(0,0,0,0.75);
        color: #050912;
        font-weight: 900;
        font-size: 14px;
        display: flex;
        align-items: center;
        justify-content: center;
        cursor: grab;
        touch-action: none;
      ">${letter}</div>
    `,
  });
}

function createTempPinIcon() {
  return L.divIcon({
    className: 'custom-temp-pin',
    iconSize: [28, 28],
    iconAnchor: [14, 14],
    html: `
      <div style="
        width: 24px;
        height: 24px;
        border-radius: 9999px;
        background: #38bdf8;
        border: 3px solid #050912;
        box-shadow: 0 0 16px rgba(56,189,248,0.85);
      "></div>
    `,
  });
}

function createStationIcon(station) {
  return L.divIcon({
    className: 'custom-station-icon',
    iconSize: [44, 44],
    iconAnchor: [22, 22],
    html: `
      <div style="position:relative; width:44px; height:44px; display:flex; align-items:center; justify-content:center;">
        <div class="station-pulse" style="
          position:absolute;
          inset:4px;
          border-radius:9999px;
          border:2px solid ${station.color};
          background:${station.color}22;
        "></div>
        <div style="
          position:relative;
          width:30px;
          height:30px;
          border-radius:9999px;
          background:#0a101f;
          border:2.5px solid ${station.color};
          box-shadow:0 0 14px ${station.color}88;
          color:#f8fafc;
          font-weight:700;
          font-size:11px;
          display:flex;
          align-items:center;
          justify-content:center;
        ">${station.aqi}</div>
      </div>
    `,
  });
}

function MapResizer({ isVisible }) {
  const map = useMap();

  useEffect(() => {
    const container = map.getContainer();
    const triggerResize = () => {
      map.invalidateSize({ animate: false });
    };

    const raf = requestAnimationFrame(triggerResize);
    const t1 = setTimeout(triggerResize, 120);
    const t2 = setTimeout(triggerResize, 350);

    let observer = null;
    if (typeof ResizeObserver !== 'undefined' && container) {
      observer = new ResizeObserver(triggerResize);
      observer.observe(container);
    }

    return () => {
      cancelAnimationFrame(raf);
      clearTimeout(t1);
      clearTimeout(t2);
      if (observer) observer.disconnect();
    };
  }, [map, isVisible]);

  return null;
}

function MapBoundsFitter({ routes, startPoint, endPoint }) {
  const map = useMap();
  const prevKeyRef = useRef('');

  useEffect(() => {
    const key = `${startPoint?.lat?.toFixed(4)},${startPoint?.lon?.toFixed(4)}->${endPoint?.lat?.toFixed(4)},${endPoint?.lon?.toFixed(4)}`;
    if (key === prevKeyRef.current) return;

    const pts = [];
    if (routes && routes.length > 0) {
      routes.forEach((r) => {
        if (r.coordinates?.length) {
          // Fit bounds smoothly using sampled vertices for speed
          const step = Math.max(1, Math.floor(r.coordinates.length / 40));
          for (let i = 0; i < r.coordinates.length; i += step) {
            pts.push(r.coordinates[i]);
          }
          pts.push(r.coordinates[r.coordinates.length - 1]);
        }
      });
    } else {
      if (startPoint) pts.push([startPoint.lat, startPoint.lon]);
      if (endPoint) pts.push([endPoint.lat, endPoint.lon]);
    }
    if (pts.length >= 2) {
      prevKeyRef.current = key;
      const bounds = L.latLngBounds(pts);
      map.fitBounds(bounds, { padding: [54, 54], maxZoom: 15 });
    }
  }, [routes, startPoint?.lat, startPoint?.lon, endPoint?.lat, endPoint?.lon, map]);

  return null;
}

function MapClickHandler({ pickMode, onDirectPick, onOpenActionPopup }) {
  useMapEvents({
    click(e) {
      const { lat, lng } = e.latlng;
      if (pickMode) {
        onDirectPick(pickMode, lat, lng);
      } else {
        onOpenActionPopup(lat, lng);
      }
    },
  });
  return null;
}

export default function MapView({
  stations,
  trafficSegments,
  routes,
  selectedRouteId,
  onSelectRoute,
  startPoint,
  endPoint,
  pickMode,
  onSetPickMode,
  onMapPick,
  onResolvePoint,
  locationWarning,
  onWarnLocation,
  onClearLocationWarning,
  showTraffic,
  showStations,
  showSegmentRisk,
  routingEngineLabel,
  isVisible = true,
  onOpenReport,
}) {
  const startIcon = useMemo(() => createEndpointIcon('A', '#10b981', 'rgba(16,185,129,0.8)'), []);
  const endIcon = useMemo(() => createEndpointIcon('B', '#f43f5e', 'rgba(244,63,94,0.8)'), []);
  const tempPinIcon = useMemo(() => createTempPinIcon(), []);

  // Haritaya doğrudan tıklayınca/dokununca açılan hızlı "A Yap / B Yap" seçim noktası
  const [clickedSpot, setClickedSpot] = useState(null);
  const clickedMarkerRef = useRef(null);

  useEffect(() => {
    if (clickedSpot && clickedMarkerRef.current) {
      clickedMarkerRef.current.openPopup();
    }
  }, [clickedSpot]);

  const handleOpenActionPopup = async (lat, lon) => {
    setClickedSpot({
      lat,
      lon,
      label: 'Konum kontrol ediliyor...',
      valid: null,
      reason: '',
    });
    const res = await onResolvePoint(lat, lon);
    if (!res.valid) {
      setClickedSpot(null);
      if (onWarnLocation) onWarnLocation(res.reason);
      return;
    }
    setClickedSpot((prev) =>
      prev && Math.abs(prev.lat - lat) < 1e-6 && Math.abs(prev.lon - lon) < 1e-6
        ? { ...prev, label: res.label, valid: true, reason: '' }
        : prev
    );
  };

  const handleDirectPick = async (which, lat, lon) => {
    setClickedSpot(null);
    await onMapPick(which, lat, lon, which === 'start' ? 'end' : null);
  };

  const handleChooseFromPopup = async (which) => {
    if (!clickedSpot || clickedSpot.valid === false) return;
    const { lat, lon, label, valid } = clickedSpot;
    setClickedSpot(null);
    await onMapPick(which, lat, lon, null, valid ? { valid: true, label } : null);
  };

  const selectedRoute = routes.find((r) => r.id === selectedRouteId) || routes[2] || routes[0];
  const cleanestRoute = routes.find((r) => r.id === 'cleanest') || routes[routes.length - 1];

  return (
    <div className={`relative flex-1 min-h-[260px] h-full w-full ${pickMode ? 'cursor-crosshair' : ''}`}>
      <MapContainer
        center={SAMSUN_CENTER}
        zoom={12}
        className="w-full h-full z-0"
        zoomControl={true}
        tap={true}
      >
        <TileLayer
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> katkıda bulunanlar'
          maxZoom={19}
        />

        <MapResizer isVisible={isVisible} />
        <MapBoundsFitter routes={routes} startPoint={startPoint} endPoint={endPoint} />
        <MapClickHandler
          pickMode={pickMode}
          onDirectPick={handleDirectPick}
          onOpenActionPopup={handleOpenActionPopup}
        />

        {/* Trafik Yoğunluğu Katmanı (Gerçek Cadde Geometrisi) */}
        {showTraffic &&
          trafficSegments.map((seg, idx) => (
            <Polyline
              key={`traffic-${idx}`}
              positions={seg.coords || [seg.from, seg.to]}
              pathOptions={{
                color: seg.color,
                weight: seg.traffic_pct >= 72 ? 5.5 : 3.5,
                opacity: 0.42,
                lineCap: 'round',
                lineJoin: 'round',
              }}
            >
              <Tooltip sticky>
                <div className="space-y-0.5">
                  <div className="font-semibold text-slate-100">{seg.road_name}</div>
                  <div className="text-[11px] text-slate-300">
                    Trafik:{' '}
                    <span style={{ color: seg.color }} className="font-semibold">
                      %{seg.traffic_pct} ({seg.level})
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Tahmini PM2.5: {seg.pm25_est} µg/m³
                  </div>
                </div>
              </Tooltip>
            </Polyline>
          ))}

        {/* 3 Gerçek Cadde-Sokak Rota Alternatifi */}
        {routes.map((route) => {
          const isSelected = route.id === selectedRoute?.id;
          return (
            <React.Fragment key={route.id}>
              {(isSelected || route.id === 'cleanest') && (
                <Polyline
                  positions={route.coordinates}
                  pathOptions={{
                    color: route.color,
                    weight: isSelected ? 11 : 7,
                    opacity: isSelected ? 0.24 : 0.14,
                    lineCap: 'round',
                    lineJoin: 'round',
                  }}
                />
              )}

              <Polyline
                positions={route.coordinates}
                eventHandlers={{
                  click: (e) => {
                    L.DomEvent.stopPropagation(e);
                    onSelectRoute(route.id);
                  },
                }}
                pathOptions={{
                  color: route.color,
                  weight: isSelected ? 5 : 3.5,
                  opacity: isSelected ? (showSegmentRisk ? 0.25 : 0.96) : 0.62,
                  dashArray: route.dashed ? '10 8' : undefined,
                  lineCap: 'round',
                  lineJoin: 'round',
                }}
              >
                <Tooltip sticky>
                  <div className="space-y-0.5">
                    <div className="font-semibold flex items-center gap-1.5">
                      <span
                        className="inline-block w-2.5 h-2.5 rounded-full"
                        style={{ backgroundColor: route.color }}
                      />
                      {route.title}
                    </div>
                    <div className="text-[11px] text-slate-300">
                      {route.distance_km} km • {route.duration_min} dk • Ort. PM2.5: {route.avg_pm25}{' '}
                      µg/m³
                    </div>
                    <div className="text-[11px] text-emerald-400 font-semibold">
                      Solunan Yük: {route.inhaled_total_ug} µg
                      {route.exposure_reduction_pct > 0
                        ? ` (%${route.exposure_reduction_pct} daha az)`
                        : ''}
                    </div>
                  </div>
                </Tooltip>
              </Polyline>
            </React.Fragment>
          );
        })}

        {/* Seçili Rota Üzerinde Gerçek Sokak Adımı Bazlı Kirlilik Riski Renklendirmesi */}
        {showSegmentRisk &&
          selectedRoute &&
          selectedRoute.segments.map((seg, idx) => (
            <Polyline
              key={`risk-seg-${selectedRoute.id}-${idx}`}
              positions={seg.coords || [seg.from, seg.to]}
              pathOptions={{
                color: seg.risk_color,
                weight: 5.5,
                opacity: 0.96,
                lineCap: 'round',
                lineJoin: 'round',
              }}
            >
              <Tooltip sticky>
                <div className="space-y-0.5">
                  <div className="font-semibold text-slate-100">{seg.road_name}</div>
                  <div className="text-[11px] text-slate-300">
                    Yerel AQI:{' '}
                    <span className="font-bold" style={{ color: seg.risk_color }}>
                      {seg.aqi}
                    </span>{' '}
                    • PM2.5: {seg.pm25} µg/m³ • NO₂: {seg.no2} µg/m³
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Trafik: %{seg.traffic_pct} • Eğim:{' '}
                    {seg.slope_pct > 0 ? `+${seg.slope_pct}%` : `${seg.slope_pct}%`}
                  </div>
                </div>
              </Tooltip>
            </Polyline>
          ))}

        {/* Resmi Samsun Hava Kalitesi İstasyonları */}
        {showStations &&
          stations.map((st) => (
            <Marker key={st.id} position={[st.lat, st.lon]} icon={createStationIcon(st)}>
              <Popup minWidth={230}>
                <div className="space-y-2.5 text-slate-100">
                  <div className="flex items-start justify-between gap-2 border-b border-slate-700/80 pb-2">
                    <div>
                      <div className="font-bold text-sm leading-tight">{st.name}</div>
                      <div className="text-[11px] text-slate-400">{st.station_type}</div>
                    </div>
                    <span
                      className="text-xs font-extrabold px-2 py-0.5 rounded-md shrink-0"
                      style={{
                        backgroundColor: `${st.color}25`,
                        color: st.color,
                        border: `1px solid ${st.color}66`,
                      }}
                    >
                      AQI {st.aqi}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-1.5 text-xs">
                    <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-1.5">
                      <div className="text-[10px] text-slate-400">PM2.5</div>
                      <div className="font-bold text-slate-100">{st.pm25} µg/m³</div>
                    </div>
                    <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-1.5">
                      <div className="text-[10px] text-slate-400">PM10</div>
                      <div className="font-bold text-slate-100">{st.pm10} µg/m³</div>
                    </div>
                    <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-1.5">
                      <div className="text-[10px] text-slate-400">NO₂</div>
                      <div className="font-bold text-slate-100">{st.no2} µg/m³</div>
                    </div>
                    <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-1.5">
                      <div className="text-[10px] text-slate-400">Rüzgâr</div>
                      <div className="font-bold text-sky-300">
                        {st.wind_speed} km/sa ({st.wind_direction_label})
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-[11px] text-slate-400 pt-0.5">
                    <span>
                      Sıcaklık: {st.temperature}°C • Nem: %{st.humidity}
                    </span>
                    <span style={{ color: st.color }} className="font-semibold">
                      {st.category}
                    </span>
                  </div>
                </div>
              </Popup>
            </Marker>
          ))}

        {/* Haritaya Doğrudan Tıklanan/Dokunulan Nokta İçin Hızlı A / B Seçim Penceresi */}
        {clickedSpot && (
          <Marker
            ref={clickedMarkerRef}
            position={[clickedSpot.lat, clickedSpot.lon]}
            icon={tempPinIcon}
          >
            <Popup
              minWidth={230}
              eventHandlers={{
                remove: () => setClickedSpot(null),
              }}
            >
              <div className="space-y-2.5 text-slate-100">
                <div className="space-y-0.5">
                  <div className="text-xs font-bold text-sky-300 flex items-center gap-1.5">
                    <MapPin className="w-3.5 h-3.5 shrink-0" />
                    Seçilen Harita Konumu
                  </div>
                  <div className="text-xs font-semibold text-white leading-snug">
                    {clickedSpot.label}
                  </div>
                  <div className="text-[10px] text-slate-400 font-mono">
                    {clickedSpot.lat.toFixed(5)}, {clickedSpot.lon.toFixed(5)}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-1.5">
                  <button
                    type="button"
                    onClick={() => handleChooseFromPopup('start')}
                    className="w-full py-2 px-3 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/35 border border-emerald-400/70 text-emerald-200 text-xs font-bold flex items-center justify-center gap-1.5 transition"
                  >
                    <span className="w-2.5 h-2.5 rounded-full bg-emerald-400" />
                    Başlangıç (A) Yap
                  </button>
                  <button
                    type="button"
                    onClick={() => handleChooseFromPopup('end')}
                    className="w-full py-2 px-3 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/70 text-rose-200 text-xs font-bold flex items-center justify-center gap-1.5 transition"
                  >
                    <span className="w-2.5 h-2.5 rounded-full bg-rose-400" />
                    Varış (B) Yap
                  </button>
                </div>
              </div>
            </Popup>
          </Marker>
        )}

        {/* Sürükle-Bırak (Draggable) Başlangıç (A) ve Varış (B) İşaretçileri */}
        {startPoint && (
          <Marker
            position={[startPoint.lat, startPoint.lon]}
            icon={startIcon}
            draggable={true}
            eventHandlers={{
              dragend: async (e) => {
                const marker = e.target;
                const pos = marker.getLatLng();
                const ok = await onMapPick('start', pos.lat, pos.lng, null);
                if (!ok) {
                  marker.setLatLng([startPoint.lat, startPoint.lon]);
                }
              },
            }}
          >
            <Tooltip direction="top" offset={[0, -18]}>
              <div className="text-xs">
                <span className="font-bold text-emerald-300">Başlangıç (A):</span> {startPoint.name}
                <div className="text-[10px] text-slate-400">Taşımak için sürükleyin</div>
              </div>
            </Tooltip>
          </Marker>
        )}
        {endPoint && (
          <Marker
            position={[endPoint.lat, endPoint.lon]}
            icon={endIcon}
            draggable={true}
            eventHandlers={{
              dragend: async (e) => {
                const marker = e.target;
                const pos = marker.getLatLng();
                const ok = await onMapPick('end', pos.lat, pos.lng, null);
                if (!ok) {
                  marker.setLatLng([endPoint.lat, endPoint.lon]);
                }
              },
            }}
          >
            <Tooltip direction="top" offset={[0, -18]}>
              <div className="text-xs">
                <span className="font-bold text-rose-300">Varış (B):</span> {endPoint.name}
                <div className="text-[10px] text-slate-400">Taşımak için sürükleyin</div>
              </div>
            </Tooltip>
          </Marker>
        )}
      </MapContainer>

      {/* Üst Yüzen Etkileşimli Haritadan Seçim Araç Çubuğu (Fare & Dokunmatik) */}
      <div className="absolute top-2.5 left-12 right-2.5 lg:left-1/2 lg:right-auto lg:-translate-x-1/2 z-[1000] flex flex-col items-center gap-1.5 lg:max-w-[94%] pointer-events-none">
        <div className="pointer-events-auto flex flex-wrap items-center justify-center gap-1.5 bg-obsidian-900/95 border border-slate-700/90 shadow-2xl px-2 sm:px-2.5 py-1.5 rounded-2xl backdrop-blur-md">
          <button
            type="button"
            onClick={() => {
              setClickedSpot(null);
              onSetPickMode(pickMode === 'start' ? null : 'start');
            }}
            className={`px-2.5 sm:px-3 py-1.5 rounded-xl text-[11px] sm:text-xs font-bold flex items-center gap-1.5 transition border ${
              pickMode === 'start'
                ? 'bg-emerald-500/25 border-emerald-400 text-emerald-200 shadow-glowEmerald'
                : 'bg-obsidian-950/90 border-slate-700/80 text-slate-200 hover:border-emerald-500/60'
            }`}
          >
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-400" />
            Başlangıç (A)
          </button>

          <button
            type="button"
            onClick={() => {
              setClickedSpot(null);
              onSetPickMode(pickMode === 'end' ? null : 'end');
            }}
            className={`px-2.5 sm:px-3 py-1.5 rounded-xl text-[11px] sm:text-xs font-bold flex items-center gap-1.5 transition border ${
              pickMode === 'end'
                ? 'bg-rose-500/25 border-rose-400 text-rose-200'
                : 'bg-obsidian-950/90 border-slate-700/80 text-slate-200 hover:border-rose-500/60'
            }`}
          >
            <span className="w-2.5 h-2.5 rounded-full bg-rose-400" />
            Varış (B)
          </button>

          {pickMode ? (
            <button
              type="button"
              onClick={() => onSetPickMode(null)}
              className="p-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition"
              title="Seçim modunu kapat"
            >
              <X className="w-4 h-4" />
            </button>
          ) : (
            <span className="hidden md:flex items-center gap-1 text-[11px] text-slate-400 px-2">
              <Hand className="w-3.5 h-3.5 text-sky-400" />
              Haritaya tıkla / dokun veya A–B pinlerini sürükle
            </span>
          )}
        </div>

        {pickMode && (
          <div className="pointer-events-auto flex items-center gap-2 bg-emerald-950/90 border border-emerald-500/60 text-emerald-100 px-3 py-1 rounded-full text-[11px] font-medium shadow-lg backdrop-blur-md text-center">
            <Crosshair className="w-3.5 h-3.5 text-emerald-400 animate-pulse shrink-0" />
            {pickMode === 'start'
              ? 'Başlangıç (A) için haritada bir cadde/sokak seçin (ardından otomatik B seçilir)'
              : 'Varış (B) için haritada bir cadde/sokak seçin'}
          </div>
        )}

        {locationWarning && (
          <div className="pointer-events-auto flex items-center gap-2 bg-rose-950/95 border border-rose-500/70 text-rose-100 px-3.5 py-2 rounded-xl text-xs font-medium shadow-2xl backdrop-blur-md max-w-md">
            <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
            <span className="leading-snug">{locationWarning}</span>
            {onClearLocationWarning && (
              <button
                type="button"
                onClick={onClearLocationWarning}
                className="p-0.5 rounded hover:bg-rose-900/80 text-rose-200 shrink-0"
                title="Kapat"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        )}
      </div>

      {/* Harita Sol Alt Lejant + Mobil Özet Kartı (Netlify alt-sağ rozetinden uzak konumlandırılır) */}
      <div className="absolute bottom-[68px] left-2.5 lg:bottom-3 lg:left-3 z-[900] flex flex-col items-start gap-1.5 pointer-events-none">
        {cleanestRoute && onOpenReport && (
          <button
            type="button"
            onClick={onOpenReport}
            className="lg:hidden pointer-events-auto bg-obsidian-900/95 border border-emerald-500/50 rounded-xl px-3 py-1.5 shadow-xl backdrop-blur-md text-left active:scale-95 transition"
          >
            <div className="text-[9px] font-bold text-emerald-400 uppercase tracking-wider">
              En Temiz Rota • Karneyi Gör
            </div>
            <div className="text-xs font-extrabold text-white flex items-center gap-1.5 mt-0.5">
              <span>{cleanestRoute.distance_km} km</span>
              <span className="text-slate-600">•</span>
              <span>{cleanestRoute.duration_min} dk</span>
              {cleanestRoute.exposure_reduction_pct > 0 && (
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-400/40">
                  -%{cleanestRoute.exposure_reduction_pct}
                </span>
              )}
            </div>
          </button>
        )}

        <div className="pointer-events-auto bg-obsidian-900/92 backdrop-blur-md border border-slate-800/90 rounded-xl px-3 py-2 text-[11px] space-y-1.5 shadow-xl">
          <div className="flex items-center justify-between gap-3">
            <span className="font-semibold text-slate-300 text-[10px] uppercase tracking-wider">
              Rota &amp; Kirlilik Göstergesi
            </span>
            {routingEngineLabel && (
              <span className="text-[9px] font-semibold px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 flex items-center gap-1">
                <Navigation className="w-2.5 h-2.5" />
                Cadde–Sokak
              </span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="flex items-center gap-1.5 text-slate-300">
              <span className="w-4 h-0.5 border-t-2 border-dashed border-orange-500" />
              En Hızlı
            </span>
            <span className="flex items-center gap-1.5 text-slate-300">
              <span className="w-4 h-1 rounded-full bg-sky-400" />
              Dengeli
            </span>
            <span className="flex items-center gap-1.5 text-slate-300">
              <span className="w-4 h-1 rounded-full bg-emerald-400 shadow-[0_0_8px_#10b981]" />
              En Temiz
            </span>
          </div>
          {showSegmentRisk && (
            <div className="flex items-center gap-2 pt-1 border-t border-slate-800/80 text-[10px] text-slate-400">
              <span>Sokak AQI:</span>
              <span className="flex items-center gap-1">
                <i className="w-2 h-2 rounded-full bg-emerald-500 inline-block" />
                İyi
              </span>
              <span className="flex items-center gap-1">
                <i className="w-2 h-2 rounded-full bg-yellow-500 inline-block" />
                Orta
              </span>
              <span className="flex items-center gap-1">
                <i className="w-2 h-2 rounded-full bg-orange-500 inline-block" />
                Riskli
              </span>
              <span className="flex items-center gap-1">
                <i className="w-2 h-2 rounded-full bg-red-500 inline-block" />
                Yüksek
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
