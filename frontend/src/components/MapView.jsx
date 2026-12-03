import React, { useEffect, useMemo } from 'react';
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
import { Crosshair, X } from 'lucide-react';

const SAMSUN_CENTER = [41.314, 36.305];

function createEndpointIcon(letter, bgColor, glowColor) {
  return L.divIcon({
    className: 'custom-endpoint-icon',
    iconSize: [32, 32],
    iconAnchor: [16, 16],
    html: `
      <div style="
        width: 30px;
        height: 30px;
        border-radius: 9999px;
        background: ${bgColor};
        border: 2.5px solid #050912;
        box-shadow: 0 0 16px ${glowColor}, 0 4px 10px rgba(0,0,0,0.65);
        color: #050912;
        font-weight: 800;
        font-size: 13px;
        display: flex;
        align-items: center;
        justify-content: center;
      ">${letter}</div>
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

function MapBoundsFitter({ routes, startPoint, endPoint }) {
  const map = useMap();

  useEffect(() => {
    const pts = [];
    if (routes && routes.length > 0) {
      routes.forEach((r) => {
        r.coordinates.forEach((c) => pts.push(c));
      });
    } else {
      if (startPoint) pts.push([startPoint.lat, startPoint.lon]);
      if (endPoint) pts.push([endPoint.lat, endPoint.lon]);
    }
    if (pts.length >= 2) {
      const bounds = L.latLngBounds(pts);
      map.fitBounds(bounds, { padding: [46, 46], maxZoom: 14 });
    }
  }, [routes, startPoint?.lat, startPoint?.lon, endPoint?.lat, endPoint?.lon, map]);

  return null;
}

function MapClickHandler({ pickMode, onMapPick }) {
  useMapEvents({
    click(e) {
      if (pickMode) {
        onMapPick(pickMode, e.latlng.lat, e.latlng.lng);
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
  onCancelPickMode,
  onMapPick,
  showTraffic,
  showStations,
  showSegmentRisk,
}) {
  const startIcon = useMemo(() => createEndpointIcon('A', '#10b981', 'rgba(16,185,129,0.75)'), []);
  const endIcon = useMemo(() => createEndpointIcon('B', '#f43f5e', 'rgba(244,63,94,0.75)'), []);

  const selectedRoute = routes.find((r) => r.id === selectedRouteId) || routes[2] || routes[0];

  return (
    <div className={`relative flex-1 min-h-[380px] h-full w-full ${pickMode ? 'cursor-crosshair' : ''}`}>
      <MapContainer
        center={SAMSUN_CENTER}
        zoom={12}
        className="w-full h-full z-0"
        zoomControl={true}
      >
        <TileLayer
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> katkıda bulunanlar'
          maxZoom={19}
        />

        <MapBoundsFitter routes={routes} startPoint={startPoint} endPoint={endPoint} />
        <MapClickHandler pickMode={pickMode} onMapPick={onMapPick} />

        {/* Trafik Yoğunluğu Katmanı */}
        {showTraffic &&
          trafficSegments.map((seg, idx) => (
            <Polyline
              key={`traffic-${idx}`}
              positions={[seg.from, seg.to]}
              pathOptions={{
                color: seg.color,
                weight: seg.traffic_pct >= 72 ? 5 : 3,
                opacity: 0.38,
                lineCap: 'round',
              }}
            >
              <Tooltip sticky>
                <div className="space-y-0.5">
                  <div className="font-semibold text-slate-100">{seg.road_name}</div>
                  <div className="text-[11px] text-slate-300">
                    Trafik: <span style={{ color: seg.color }} className="font-semibold">{seg.traffic_pct}% ({seg.level})</span>
                  </div>
                  <div className="text-[11px] text-slate-400">Tahmini PM2.5: {seg.pm25_est} µg/m³</div>
                </div>
              </Tooltip>
            </Polyline>
          ))}

        {/* 3 Rota Alternatifi */}
        {routes.map((route) => {
          const isSelected = route.id === selectedRoute?.id;
          return (
            <React.Fragment key={route.id}>
              {/* Glow alt katmanı (seçili veya en temiz rota için) */}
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

              {/* Ana rota çizgisi */}
              <Polyline
                positions={route.coordinates}
                eventHandlers={{
                  click: () => onSelectRoute(route.id),
                }}
                pathOptions={{
                  color: route.color,
                  weight: isSelected ? 5 : 3.5,
                  opacity: isSelected ? (showSegmentRisk ? 0.35 : 0.96) : 0.62,
                  dashArray: route.dashed ? '9 8' : undefined,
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
                      {route.distance_km} km • {route.duration_min} dk • Ort. PM2.5: {route.avg_pm25} µg/m³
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

        {/* Seçili Rota Üzerinde Segment Bazlı Yerel Kirlilik Riski Renklendirmesi */}
        {showSegmentRisk &&
          selectedRoute &&
          selectedRoute.segments.map((seg, idx) => (
            <Polyline
              key={`risk-seg-${selectedRoute.id}-${idx}`}
              positions={[seg.from, seg.to]}
              pathOptions={{
                color: seg.risk_color,
                weight: 5.5,
                opacity: 0.95,
                lineCap: 'round',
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
                    Trafik: %{seg.traffic_pct} • Eğim: {seg.slope_pct > 0 ? `+${seg.slope_pct}%` : `${seg.slope_pct}%`}
                  </div>
                </div>
              </Tooltip>
            </Polyline>
          ))}

        {/* Resmi Samsun Hava Kalitesi İstasyonları */}
        {showStations &&
          stations.map((st) => (
            <Marker
              key={st.id}
              position={[st.lat, st.lon]}
              icon={createStationIcon(st)}
            >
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
                        {st.wind_speed} km/s ({st.wind_direction_label})
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-[11px] text-slate-400 pt-0.5">
                    <span>Sıcaklık: {st.temperature}°C • Nem: %{st.humidity}</span>
                    <span style={{ color: st.color }} className="font-semibold">
                      {st.category}
                    </span>
                  </div>
                </div>
              </Popup>
            </Marker>
          ))}

        {/* Başlangıç ve Varış İşaretçileri */}
        {startPoint && (
          <Marker position={[startPoint.lat, startPoint.lon]} icon={startIcon}>
            <Tooltip direction="top" offset={[0, -14]}>
              <span className="font-semibold text-emerald-300">Başlangıç:</span> {startPoint.name}
            </Tooltip>
          </Marker>
        )}
        {endPoint && (
          <Marker position={[endPoint.lat, endPoint.lon]} icon={endIcon}>
            <Tooltip direction="top" offset={[0, -14]}>
              <span className="font-semibold text-rose-300">Varış:</span> {endPoint.name}
            </Tooltip>
          </Marker>
        )}
      </MapContainer>

      {/* Haritadan Nokta Seçme Bilgilendirme Bandı */}
      {pickMode && (
        <div className="absolute top-3 left-1/2 -translate-x-1/2 z-[1000] flex items-center gap-2.5 bg-obsidian-900/95 border border-emerald-500/60 shadow-glowEmerald text-slate-100 px-4 py-2 rounded-full text-xs font-medium backdrop-blur-md">
          <Crosshair className="w-4 h-4 text-emerald-400 animate-pulse" />
          <span>
            <strong>{pickMode === 'start' ? 'Başlangıç (A)' : 'Varış (B)'}</strong> noktası için haritaya tıklayın
          </span>
          <button
            type="button"
            onClick={onCancelPickMode}
            className="ml-1 p-0.5 rounded-full hover:bg-slate-800 text-slate-400 hover:text-white"
            title="İptal"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Harita Sol Alt Lejant */}
      <div className="absolute bottom-3 left-3 z-[900] bg-obsidian-900/90 backdrop-blur-md border border-slate-800/90 rounded-xl px-3 py-2 text-[11px] space-y-1.5 shadow-xl pointer-events-auto">
        <div className="font-semibold text-slate-300 text-[10px] uppercase tracking-wider">
          Rota &amp; Kirlilik Göstergesi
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
            <span>Segment AQI:</span>
            <span className="flex items-center gap-1"><i className="w-2 h-2 rounded-full bg-emerald-500 inline-block" />İyi</span>
            <span className="flex items-center gap-1"><i className="w-2 h-2 rounded-full bg-yellow-500 inline-block" />Orta</span>
            <span className="flex items-center gap-1"><i className="w-2 h-2 rounded-full bg-orange-500 inline-block" />Riskli</span>
            <span className="flex items-center gap-1"><i className="w-2 h-2 rounded-full bg-red-500 inline-block" />Yüksek</span>
          </div>
        )}
      </div>
    </div>
  );
}
