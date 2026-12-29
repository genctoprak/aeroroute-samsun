"""
Temiz Rota 55 — Yerel Gerçek OpenStreetMap Cadde–Sokak Rota Motoru.

Samsun (Kurupelit/OMÜ – Atakum – İlkadım – Canik – Tekkeköy) bölgesinin
gerçek OpenStreetMap cadde, sokak, kaldırım ve sahil bisiklet yolu ağını
(backend/data/samsun_osm_graph.json.gz — ~18.700 kavşak, ~26.000 gerçek
sokak segmenti ve tam eğri geometrisi) belleğe yükler.

Herhangi iki tıklanan/dokunulan/sürüklenen koordinat arasında:
  1) Harici hız sınırına (rate-limit) takılmadan yerel bellekten milisaniyeler
     içinde gerçek cadde–sokak A* / Dijkstra rotası hesaplar.
  2) Tüm sokak segmentleri için Samsun'un 5 istasyonundan vektörel NumPy IDW
     enterpolasyonu + mikro trafik + gerçek SRTM eğimi (V_solunum) + Karadeniz
     rüzgâr dağıtımı (C_e) hesaplar.
  3) En Hızlı, Dengeli (Önerilen) ve En Temiz 3 gerçek sokak rotası üretir.
"""

from __future__ import annotations

import gzip
import heapq
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from data_provider import aqi_category, compute_eu_aqi
from graph_engine import (
    HEALTH_PROFILES,
    ROAD_TYPE_CONFIG,
    SamsunGraphEngine,
    haversine_m,
)

OSM_GRAPH_PATH = Path(__file__).resolve().parent / "data" / "samsun_osm_graph.json.gz"

ROAD_TYPE_CODES = {
    "coastal_green": 0,
    "residential": 1,
    "collector": 2,
    "arterial": 3,
    "industrial": 4,
}
CODE_TO_ROAD_TYPE = {v: k for k, v in ROAD_TYPE_CODES.items()}

# Yol tipine göre vektörel hız ve mikro emisyon tabloları (indeks = ROAD_TYPE_CODES)
_WALK_KMH = np.array([4.9, 4.6, 4.8, 5.3, 5.2], dtype=np.float64)
_BIKE_KMH = np.array([17.5, 14.5, 16.0, 19.5, 19.0], dtype=np.float64)
_OPENNESS = np.array([0.95, 0.62, 0.55, 0.40, 0.35], dtype=np.float64)
_MICRO_PM = np.array([-2.5, 0.5, 3.5, 10.5, 16.0], dtype=np.float64)
_MICRO_NO2 = np.array([-6.0, 1.0, 9.0, 24.0, 30.0], dtype=np.float64)


class RealStreetRouter:
    """
    Samsun'un yerel OpenStreetMap gerçek sokak grafı üzerinde çalışan
    vektörel IDW + çok kriterli A* / Dijkstra sağlıklı rota motoru.
    """

    def __init__(self, graph_engine: SamsunGraphEngine) -> None:
        self.graph_engine = graph_engine
        self.loaded = False

        self.num_nodes = 0
        self.lats = np.empty(0, dtype=np.float64)
        self.lons = np.empty(0, dtype=np.float64)
        self.elevs = np.empty(0, dtype=np.float64)

        # Yönlü kenar dizileri (her yönsüz sokak segmenti 2 yönlü kenar olarak tutulur)
        self.num_dir_edges = 0
        self.edge_u = np.empty(0, dtype=np.int32)
        self.edge_v = np.empty(0, dtype=np.int32)
        self.edge_dist = np.empty(0, dtype=np.float64)
        self.edge_elev_diff = np.empty(0, dtype=np.float64)
        self.edge_slope_pct = np.empty(0, dtype=np.float64)
        self.edge_type_code = np.empty(0, dtype=np.int8)
        self.edge_base_tr = np.empty(0, dtype=np.float64)
        self.edge_mid_lat = np.empty(0, dtype=np.float64)
        self.edge_mid_lon = np.empty(0, dtype=np.float64)

        # Kenar adları ve ara eğri noktaları (undirected_idx = dir_idx // 2)
        self.undir_names: List[str] = []
        self.undir_mids: List[List[List[float]]] = []
        self.undir_u: List[int] = []
        self.undir_v: List[int] = []
        self.undir_type: List[str] = []
        self.undir_tr: List[float] = []

        # Komşuluk listesi: adj[u] = [(v, dir_edge_idx), ...]
        self.adj: List[List[Tuple[int, int]]] = []
        # Her düğümün en yakın adlandırılmış sokak adı (anında ters coğrafi kodlama için)
        self.node_street_name: List[str] = []

        self._load_osm_graph()

    def _load_osm_graph(self) -> None:
        if not OSM_GRAPH_PATH.exists():
            return

        with gzip.open(OSM_GRAPH_PATH, "rt", encoding="utf-8") as fh:
            raw = json.load(fh)

        nodes = raw["nodes"]
        edges = raw["edges"]

        self.num_nodes = len(nodes)
        self.lats = np.array([n[0] for n in nodes], dtype=np.float64)
        self.lons = np.array([n[1] for n in nodes], dtype=np.float64)
        self.elevs = np.array([n[2] for n in nodes], dtype=np.float64)

        n_undir = len(edges)
        n_dir = n_undir * 2
        self.num_dir_edges = n_dir

        self.edge_u = np.empty(n_dir, dtype=np.int32)
        self.edge_v = np.empty(n_dir, dtype=np.int32)
        self.edge_dist = np.empty(n_dir, dtype=np.float64)
        self.edge_elev_diff = np.empty(n_dir, dtype=np.float64)
        self.edge_slope_pct = np.empty(n_dir, dtype=np.float64)
        self.edge_type_code = np.empty(n_dir, dtype=np.int8)
        self.edge_base_tr = np.empty(n_dir, dtype=np.float64)
        self.edge_mid_lat = np.empty(n_dir, dtype=np.float64)
        self.edge_mid_lon = np.empty(n_dir, dtype=np.float64)

        self.adj = [[] for _ in range(self.num_nodes)]
        self.node_street_name = [""] * self.num_nodes

        self.undir_names = []
        self.undir_mids = []
        self.undir_u = []
        self.undir_v = []
        self.undir_type = []
        self.undir_tr = []

        for idx, e in enumerate(edges):
            u = int(e["u"])
            v = int(e["v"])
            name = e.get("n", "")
            rtype = e.get("t", "residential")
            tcode = ROAD_TYPE_CODES.get(rtype, 1)
            tr = float(e.get("tr", 0.22))
            dist = max(1.5, float(e.get("d", 10.0)))
            mids = e.get("m", [])

            self.undir_names.append(name)
            self.undir_mids.append(mids)
            self.undir_u.append(u)
            self.undir_v.append(v)
            self.undir_type.append(rtype)
            self.undir_tr.append(tr)

            if name:
                if not self.node_street_name[u]:
                    self.node_street_name[u] = name
                if not self.node_street_name[v]:
                    self.node_street_name[v] = name

            mlat = mids[len(mids) // 2][0] if mids else (self.lats[u] + self.lats[v]) * 0.5
            mlon = mids[len(mids) // 2][1] if mids else (self.lons[u] + self.lons[v]) * 0.5

            ed_uv = float(self.elevs[v] - self.elevs[u])
            sl_uv = max(-18.0, min(18.0, (ed_uv / max(dist, 8.0)) * 100.0))
            sl_vu = -sl_uv

            # İleri yön: 2*idx
            d0 = 2 * idx
            self.edge_u[d0] = u
            self.edge_v[d0] = v
            self.edge_dist[d0] = dist
            self.edge_elev_diff[d0] = ed_uv
            self.edge_slope_pct[d0] = sl_uv
            self.edge_type_code[d0] = tcode
            self.edge_base_tr[d0] = tr
            self.edge_mid_lat[d0] = mlat
            self.edge_mid_lon[d0] = mlon
            self.adj[u].append((v, d0))

            # Geri yön: 2*idx + 1
            d1 = d0 + 1
            self.edge_u[d1] = v
            self.edge_v[d1] = u
            self.edge_dist[d1] = dist
            self.edge_elev_diff[d1] = -ed_uv
            self.edge_slope_pct[d1] = sl_vu
            self.edge_type_code[d1] = tcode
            self.edge_base_tr[d1] = tr
            self.edge_mid_lat[d1] = mlat
            self.edge_mid_lon[d1] = mlon
            self.adj[v].append((u, d1))

        self.loaded = True

    def _snap_node(self, lat: float, lon: float) -> Tuple[int, float]:
        """Verilen GPS koordinatına en yakın gerçek sokak kavşağını (<0.5 ms) bulur."""
        cos_lat = math.cos(math.radians(lat))
        dy = (self.lats - lat) * 111320.0
        dx = (self.lons - lon) * (111320.0 * cos_lat)
        d2 = dy * dy + dx * dx
        idx = int(np.argmin(d2))
        return idx, float(math.sqrt(d2[idx]))

    def _compute_edge_metrics_vectorized(
        self,
        stations: List[Dict[str, Any]],
        traffic_multiplier: float,
        mode: str,
        profile_cfg: Dict[str, Any],
    ) -> Dict[str, np.ndarray]:
        """
        Tüm ~52.000 yönlü gerçek Samsun sokak segmenti için IDW hava kalitesi,
        rüzgâr dağıtımı, solunum hacmi, solunan yük (µg) ve C_e maliyetlerini
        NumPy ile ~5 ms içinde vektörel olarak hesaplar.
        """
        st_lats = np.array([s["lat"] for s in stations], dtype=np.float64)
        st_lons = np.array([s["lon"] for s in stations], dtype=np.float64)
        st_pm25 = np.array([s["pm25"] for s in stations], dtype=np.float64)
        st_pm10 = np.array([s["pm10"] for s in stations], dtype=np.float64)
        st_no2 = np.array([s["no2"] for s in stations], dtype=np.float64)
        st_ws = np.array([s["wind_speed"] for s in stations], dtype=np.float64)
        st_wd_rad = np.radians([s["wind_direction"] for s in stations])
        st_sin = np.sin(st_wd_rad)
        st_cos = np.cos(st_wd_rad)

        # Yönsüz segmentlerin orta noktaları (çift indeksler: 0, 2, 4, ...)
        mlat = self.edge_mid_lat[0::2, None]  # (M, 1)
        mlon = self.edge_mid_lon[0::2, None]  # (M, 1)

        dy = (mlat - st_lats[None, :]) * 111320.0
        dx = (mlon - st_lons[None, :]) * (111320.0 * 0.751)  # cos(41.3°) ≈ 0.751
        dist_m = np.maximum(80.0, np.sqrt(dx * dx + dy * dy))
        w = 1.0 / (dist_m * dist_m)
        w /= np.sum(w, axis=1, keepdims=True)

        bg_pm25 = np.repeat(w @ st_pm25, 2)
        bg_pm10 = np.repeat(w @ st_pm10, 2)
        bg_no2 = np.repeat(w @ st_no2, 2)
        ws = np.repeat(w @ st_ws, 2)
        wd_deg = np.repeat((np.degrees(np.arctan2(w @ st_sin, w @ st_cos)) + 360.0) % 360.0, 2)

        tcode = self.edge_type_code
        traffic_eff = np.minimum(1.0, self.edge_base_tr * traffic_multiplier)
        openness = _OPENNESS[tcode]
        m_pm = _MICRO_PM[tcode]
        m_no2 = _MICRO_NO2[tcode]

        # 1) Geçiş süresi T_e (saniye)
        uphill_pct = np.maximum(0.0, self.edge_slope_pct)
        base_kmh = _BIKE_KMH[tcode] if mode == "bike" else _WALK_KMH[tcode]
        slowdown = 1.0 + (0.09 if mode == "bike" else 0.065) * uphill_pct
        eff_mps = np.maximum(0.6, (base_kmh / slowdown) / 3.6)
        travel_time_s = self.edge_dist / eff_mps

        # 2) Mikro-ölçek yol kirliliği + Karadeniz rüzgâr dağıtımı
        local_pm25 = np.maximum(4.0, bg_pm25 + m_pm * (0.65 + 0.55 * traffic_eff))
        local_pm10 = np.maximum(8.0, bg_pm10 + m_pm * 1.45 * (0.65 + 0.55 * traffic_eff))
        local_no2 = np.maximum(5.0, bg_no2 + m_no2 * (0.55 + 0.70 * traffic_eff))

        onshore = np.maximum(0.0, np.cos(np.radians(wd_deg - 38.0)))
        wind_disp = np.minimum(1.0, (ws / 30.0) * openness * (0.75 + 0.45 * onshore))
        relief = 1.0 - 0.24 * wind_disp
        local_pm25 = np.maximum(3.5, local_pm25 * relief)
        local_no2 = np.maximum(4.5, local_no2 * relief)

        # Birleşik AQI
        sub_pm25 = np.where(local_pm25 <= 25.0, (local_pm25 / 25.0) * 50.0, 50.0 + ((local_pm25 - 25.0) / 25.0) * 50.0)
        sub_pm10 = np.where(local_pm10 <= 50.0, (local_pm10 / 50.0) * 50.0, 50.0 + ((local_pm10 - 50.0) / 50.0) * 50.0)
        sub_no2 = np.where(local_no2 <= 40.0, (local_no2 / 40.0) * 50.0, 50.0 + ((local_no2 - 40.0) / 80.0) * 50.0)
        local_aqi = np.clip(np.maximum(np.maximum(sub_pm25, sub_pm10), sub_no2), 12.0, 250.0)
        aqi_norm = np.minimum(1.8, local_aqi / 100.0)

        # 3) Dakika ventilasyonu V_solunum (L/dk) ve solunan kirletici yükü (µg)
        base_vent = (42.0 if mode == "bike" else 22.0) * profile_cfg["ventilation_mult"]
        vent_lpm = base_vent * (1.0 + (0.11 if mode == "bike" else 0.085) * uphill_pct)
        v_norm = vent_lpm / 22.0
        inhaled_air_m3 = (vent_lpm / 1000.0) * (travel_time_s / 60.0)
        inhaled_pm25_ug = local_pm25 * inhaled_air_m3
        inhaled_total_ug = (local_pm25 + 0.35 * local_no2) * inhaled_air_m3

        # 4) Bilimsel maliyet fonksiyonu C_e
        slope_norm = uphill_pct / 8.0
        # En Hızlı: saf geçiş süresi T_e (en kısa süreli gerçek sokak rotası garantisi)
        fast_cost = travel_time_s.copy()

        bal_mult = np.maximum(
            0.30,
            1.0
            + profile_cfg["w_aqi"] * aqi_norm
            + profile_cfg["w_traffic"] * traffic_eff
            + profile_cfg["w_slope"] * slope_norm * v_norm
            - profile_cfg["w_wind"] * wind_disp,
        )
        balanced_cost = travel_time_s * bal_mult

        clean_mult = np.maximum(
            0.22,
            0.40
            + (profile_cfg["w_aqi"] * 3.0) * aqi_norm
            + (profile_cfg["w_traffic"] * 3.6) * traffic_eff
            + (profile_cfg["w_slope"] * 1.2) * slope_norm * v_norm
            - (profile_cfg["w_wind"] * 1.2) * wind_disp,
        )
        clean_cost = travel_time_s * clean_mult

        return {
            "travel_time_s": travel_time_s,
            "local_pm25": local_pm25,
            "local_no2": local_no2,
            "local_aqi": local_aqi,
            "traffic_eff": traffic_eff,
            "inhaled_pm25_ug": inhaled_pm25_ug,
            "inhaled_total_ug": inhaled_total_ug,
            "fast_cost": fast_cost,
            "balanced_cost": balanced_cost,
            "clean_cost": clean_cost,
        }

    def _astar_path(
        self,
        start_idx: int,
        goal_idx: int,
        weights: np.ndarray,
        heuristic_scale: float,
    ) -> List[int]:
        """
        Gerçek Samsun sokak grafında hızlı A* en kısa yol araması.
        Dönen liste yönlü kenar indeksleridir ([dir_edge_idx, ...]).
        """
        if start_idx == goal_idx:
            return []

        goal_lat = float(self.lats[goal_idx])
        goal_lon = float(self.lons[goal_idx])
        cos_g = math.cos(math.radians(goal_lat))
        lats = self.lats
        lons = self.lons
        adj = self.adj

        g_score = {start_idx: 0.0}
        came_node: Dict[int, int] = {}
        came_edge: Dict[int, int] = {}

        def h(n: int) -> float:
            dy = (lats[n] - goal_lat) * 111320.0
            dx = (lons[n] - goal_lon) * (111320.0 * cos_g)
            return math.hypot(dx, dy) * heuristic_scale

        heap: List[Tuple[float, float, int]] = [(h(start_idx), 0.0, start_idx)]
        visited = set()

        while heap:
            _, cur_g, u = heapq.heappop(heap)
            if u in visited:
                continue
            if u == goal_idx:
                break
            visited.add(u)

            for v, e_idx in adj[u]:
                if v in visited:
                    continue
                ng = cur_g + float(weights[e_idx])
                if ng < g_score.get(v, 1e18):
                    g_score[v] = ng
                    came_node[v] = u
                    came_edge[v] = e_idx
                    heapq.heappush(heap, (ng + h(v), ng, v))

        if goal_idx not in came_edge:
            return []

        edge_path: List[int] = []
        cur = goal_idx
        while cur != start_idx:
            edge_path.append(came_edge[cur])
            cur = came_node[cur]
        edge_path.reverse()
        return edge_path

    def _build_route_payload(
        self,
        route_id: str,
        title: str,
        subtitle: str,
        color: str,
        dashed: bool,
        edge_path: List[int],
        metrics: Dict[str, np.ndarray],
        start_lat: float,
        start_lon: float,
        end_lat: float,
        end_lon: float,
    ) -> Dict[str, Any]:
        """Yönlü sokak kenar dizisinden tam kırılımlı cadde–sokak harita geometrisi ve sağlık karnesi üretir."""
        if not edge_path:
            coords = [[round(start_lat, 5), round(start_lon, 5)], [round(end_lat, 5), round(end_lon, 5)]]
            return {
                "id": route_id,
                "title": title,
                "subtitle": subtitle,
                "color": color,
                "dashed": dashed,
                "distance_km": 0.0,
                "duration_min": 0.0,
                "avg_pm25": 10.0,
                "avg_no2": 15.0,
                "avg_aqi": 25,
                "aqi_category": "İyi",
                "aqi_color": "#10b981",
                "avg_traffic_pct": 10,
                "elevation_gain_m": 0,
                "inhaled_pm25_ug": 0.0,
                "inhaled_total_ug": 0.0,
                "exposure_reduction_pct": 0.0,
                "corridors": ["Aynı Konum"],
                "coordinates": coords,
                "segments": [],
                "profile_points": [],
            }

        full_coords: List[List[float]] = []
        raw_segs: List[Dict[str, Any]] = []
        profile_points: List[Dict[str, Any]] = []
        corridors: List[str] = []

        total_dist = 0.0
        total_time = 0.0
        w_pm25 = 0.0
        w_no2 = 0.0
        w_aqi = 0.0
        w_tr = 0.0
        total_inh_pm25 = 0.0
        total_inh_total = 0.0
        total_gain = 0.0

        first_u = int(self.edge_u[edge_path[0]])
        first_snap_m = haversine_m(start_lat, start_lon, float(self.lats[first_u]), float(self.lons[first_u]))
        if first_snap_m > 18.0:
            full_coords.append([round(start_lat, 5), round(start_lon, 5)])

        for pos, d_idx in enumerate(edge_path):
            u = int(self.edge_u[d_idx])
            v = int(self.edge_v[d_idx])
            undir_i = d_idx // 2
            is_rev = (d_idx % 2) == 1

            mids = self.undir_mids[undir_i]
            if is_rev and mids:
                mids = list(reversed(mids))

            pt_u = [round(float(self.lats[u]), 5), round(float(self.lons[u]), 5)]
            pt_v = [round(float(self.lats[v]), 5), round(float(self.lons[v]), 5)]
            seg_coords = [pt_u, *mids, pt_v]

            if not full_coords:
                full_coords.extend(seg_coords)
            else:
                if full_coords[-1] == seg_coords[0]:
                    full_coords.extend(seg_coords[1:])
                else:
                    full_coords.extend(seg_coords)

            dist = float(self.edge_dist[d_idx])
            t_s = float(metrics["travel_time_s"][d_idx])
            pm25 = float(metrics["local_pm25"][d_idx])
            no2 = float(metrics["local_no2"][d_idx])
            aqi = float(metrics["local_aqi"][d_idx])
            tr = float(metrics["traffic_eff"][d_idx])
            sl = float(self.edge_slope_pct[d_idx])
            ed = float(self.edge_elev_diff[d_idx])

            total_dist += dist
            total_time += t_s
            w_pm25 += pm25 * t_s
            w_no2 += no2 * t_s
            w_aqi += aqi * t_s
            w_tr += tr * dist
            total_inh_pm25 += float(metrics["inhaled_pm25_ug"][d_idx])
            total_inh_total += float(metrics["inhaled_total_ug"][d_idx])
            if ed > 0.3:
                total_gain += ed

            raw_name = self.undir_names[undir_i]
            rtype = CODE_TO_ROAD_TYPE[int(self.edge_type_code[d_idx])]
            disp_name = raw_name or (
                "Sahil / Park Yaya Yolu" if rtype == "coastal_green" else "Ara Sokak / Bağlantı"
            )
            if raw_name and raw_name not in corridors:
                corridors.append(raw_name)

            seg_aqi_i = int(round(aqi))
            seg_cat = aqi_category(seg_aqi_i)

            # Aynı cadde adı ve aynı risk rengindeki ardışık blokları tek akıcı polyline'da birleştir
            if (
                raw_segs
                and raw_segs[-1]["road_name"] == disp_name
                and raw_segs[-1]["risk_color"] == seg_cat["color"]
            ):
                prev = raw_segs[-1]
                prev["coords"].extend(seg_coords[1:])
                prev["to"] = pt_v
                prev["distance_m"] = round(prev["distance_m"] + dist, 0)
            else:
                raw_segs.append(
                    {
                        "from": pt_u,
                        "to": pt_v,
                        "coords": list(seg_coords),
                        "road_name": disp_name,
                        "road_type": rtype,
                        "distance_m": round(dist, 0),
                        "pm25": round(pm25, 1),
                        "no2": round(no2, 1),
                        "aqi": seg_aqi_i,
                        "risk_color": seg_cat["color"],
                        "traffic_pct": int(round(tr * 100)),
                        "slope_pct": round(sl, 1),
                    }
                )

            if pos == 0:
                profile_points.append(
                    {
                        "dist_km": 0.0,
                        "pm25": round(pm25, 1),
                        "aqi": seg_aqi_i,
                        "elevation": round(float(self.elevs[u]), 1),
                        "traffic": int(round(tr * 100)),
                        "road_name": disp_name,
                    }
                )
            profile_points.append(
                {
                    "dist_km": round(total_dist / 1000.0, 2),
                    "pm25": round(pm25, 1),
                    "aqi": seg_aqi_i,
                    "elevation": round(float(self.elevs[v]), 1),
                    "traffic": int(round(tr * 100)),
                    "road_name": disp_name,
                }
            )

        last_v = int(self.edge_v[edge_path[-1]])
        last_snap_m = haversine_m(end_lat, end_lon, float(self.lats[last_v]), float(self.lons[last_v]))
        if last_snap_m > 18.0:
            full_coords.append([round(end_lat, 5), round(end_lon, 5)])

        if len(profile_points) > 28:
            step_n = (len(profile_points) - 1) / 27.0
            profile_points = [profile_points[int(round(i * step_n))] for i in range(28)]

        avg_pm25 = w_pm25 / max(total_time, 1.0)
        avg_no2 = w_no2 / max(total_time, 1.0)
        avg_aqi = int(round(w_aqi / max(total_time, 1.0)))
        avg_tr_pct = int(round((w_tr / max(total_dist, 1.0)) * 100.0))
        cat = aqi_category(avg_aqi)

        return {
            "id": route_id,
            "title": title,
            "subtitle": subtitle,
            "color": color,
            "dashed": dashed,
            "distance_km": round(total_dist / 1000.0, 2),
            "duration_min": round(total_time / 60.0, 1),
            "avg_pm25": round(avg_pm25, 1),
            "avg_no2": round(avg_no2, 1),
            "avg_aqi": avg_aqi,
            "aqi_category": cat["label"],
            "aqi_color": cat["color"],
            "avg_traffic_pct": avg_tr_pct,
            "elevation_gain_m": int(round(total_gain)),
            "inhaled_pm25_ug": round(total_inh_pm25, 2),
            "inhaled_total_ug": round(total_inh_total, 1),
            "exposure_reduction_pct": 0.0,
            "corridors": corridors[:6] if corridors else ["Samsun Sokak Ağı"],
            "coordinates": full_coords,
            "segments": raw_segs,
            "profile_points": profile_points,
        }

    async def compute_street_routes(
        self,
        start_lat: float,
        start_lon: float,
        end_lat: float,
        end_lon: float,
        mode: str,
        profile: str,
        env_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Samsun'un yerel gerçek OpenStreetMap sokak grafı üzerinde 3 farklı
        cadde–sokak rotası (En Hızlı, Dengeli, En Temiz) hesaplar.
        """
        if not self.loaded:
            fb = self.graph_engine.compute_routes(
                start_lat, start_lon, end_lat, end_lon, mode, profile, env_data
            )
            fb["meta"]["routing_engine"] = "Samsun Makro Graf (OSM grafı bulunamadı)"
            return fb

        profile_cfg = HEALTH_PROFILES.get(profile, HEALTH_PROFILES["standard"])
        mode = "bike" if mode == "bike" else "walk"
        stations = env_data["stations"]
        traffic_mult = float(env_data.get("traffic_multiplier", 1.0))

        start_idx, _ = self._snap_node(start_lat, start_lon)
        end_idx, _ = self._snap_node(end_lat, end_lon)

        metrics = self._compute_edge_metrics_vectorized(stations, traffic_mult, mode, profile_cfg)

        # Admissible A* heuristic alt sınırı (saniye / metre)
        max_mps = (20.5 if mode == "bike" else 5.6) / 3.6
        h_fast = 0.99 / max_mps
        h_bal = 0.45 / max_mps
        h_clean = 0.30 / max_mps

        # 1) En Hızlı Rota (ana arter / en kısa süre)
        fast_edges = self._astar_path(start_idx, end_idx, metrics["fast_cost"], h_fast)
        # 2) En Temiz / Sağlıklı Rota (en düşük kirlilik, trafik ve eğim maruziyeti)
        clean_edges = self._astar_path(start_idx, end_idx, metrics["clean_cost"], h_clean)
        # 3) Dengeli Rota (Önerilen) — süre ve temiz hava dengesi
        bal_edges = self._astar_path(start_idx, end_idx, metrics["balanced_cost"], h_bal)

        def overlap(a: List[int], b: List[int]) -> float:
            if not a or not b:
                return 0.0
            sa = {e // 2 for e in a}
            sb = {e // 2 for e in b}
            return len(sa & sb) / max(1, len(sa))

        # Eğer Dengeli rota En Hızlı veya En Temiz ile %72+ çakışıyorsa,
        # çakışan sokaklara yumuşak ceza uygulayıp gerçek bir 3. alternatif cadde-sokak koridoru bul
        if fast_edges and clean_edges and (overlap(bal_edges, fast_edges) > 0.72 or overlap(bal_edges, clean_edges) > 0.72):
            pen_w = metrics["balanced_cost"].copy()
            for e in fast_edges:
                pen_w[e] *= 1.65
                pen_w[e ^ 1] *= 1.65
            for e in clean_edges:
                pen_w[e] *= 1.65
                pen_w[e ^ 1] *= 1.65
            alt_bal = self._astar_path(start_idx, end_idx, pen_w, h_bal)
            if alt_bal:
                bal_edges = alt_bal

        # Eğer En Temiz rota En Hızlı ile %85+ çakışıyorsa (ör. kısa mesafede),
        # ana arter/yüksek trafikli kenarları ek cezalandırıp daha temiz sokak alternatifi ara
        if fast_edges and overlap(clean_edges, fast_edges) > 0.85:
            pen_c = metrics["clean_cost"].copy()
            for e in fast_edges:
                if metrics["traffic_eff"][e] > 0.30:
                    pen_c[e] *= 2.2
                    pen_c[e ^ 1] *= 2.2
            alt_clean = self._astar_path(start_idx, end_idx, pen_c, h_clean)
            if alt_clean:
                clean_edges = alt_clean

        # Süre ve solunan yük tutarlılığı:
        # 1) En Hızlı rota hiçbir zaman diğer adaylardan daha yavaş olamaz (min duration).
        # 2) En Temiz rota her zaman en düşük solunan kirletici yüküne sahiptir (min load).
        # 3) Dengeli rota ikisi arasında kalır (yükü En Hızlı'dan yüksekse cezasız Dengeli'ye döner).
        def total_load(el: List[int]) -> float:
            return float(np.sum(metrics["inhaled_total_ug"][el])) if el else 0.0

        def total_dur(el: List[int]) -> float:
            return float(np.sum(metrics["travel_time_s"][el])) if el else 0.0

        candidates = [fast_edges, bal_edges, clean_edges]
        fast_edges = min(candidates, key=total_dur)
        clean_edges = min(candidates, key=total_load)
        remaining = [c for c in candidates if c is not fast_edges and c is not clean_edges]
        if remaining:
            bal_edges = remaining[0]
        if total_load(bal_edges) > total_load(fast_edges):
            unpen_bal = self._astar_path(start_idx, end_idx, metrics["balanced_cost"], h_bal)
            if unpen_bal and total_load(unpen_bal) <= total_load(fast_edges):
                bal_edges = unpen_bal
            else:
                bal_edges = clean_edges
        if total_load(bal_edges) < total_load(clean_edges):
            clean_edges = bal_edges

        r_fast = self._build_route_payload(
            "fastest", "En Hızlı Rota", "Klasik cadde/bulvar navigasyonu", "#f97316", True,
            fast_edges, metrics, start_lat, start_lon, end_lat, end_lon,
        )
        r_bal = self._build_route_payload(
            "balanced", "Dengeli Rota (Önerilen)", "Süre ve temiz hava optimizasyonu", "#38bdf8", False,
            bal_edges, metrics, start_lat, start_lon, end_lat, end_lon,
        )
        r_clean = self._build_route_payload(
            "cleanest", "En Temiz / Sağlıklı Rota", "Minimum kirletici maruziyeti — sahil & ara sokaklar", "#10b981", False,
            clean_edges, metrics, start_lat, start_lon, end_lat, end_lon,
        )

        baseline = max(0.01, r_fast["inhaled_total_ug"])
        for r in (r_fast, r_bal, r_clean):
            r["exposure_reduction_pct"] = round(((baseline - r["inhaled_total_ug"]) / baseline) * 100.0, 1)

        sn_id, _ = self.graph_engine.find_nearest_node(start_lat, start_lon)
        en_id, _ = self.graph_engine.find_nearest_node(end_lat, end_lon)
        sn = self.graph_engine.graph.nodes[sn_id]
        en = self.graph_engine.graph.nodes[en_id]

        start_label = self.node_street_name[start_idx] or sn["name"]
        end_label = self.node_street_name[end_idx] or en["name"]

        return {
            "meta": {
                "start": {
                    "lat": start_lat,
                    "lon": start_lon,
                    "snapped_node": start_label,
                    "district": sn["district"],
                },
                "end": {
                    "lat": end_lat,
                    "lon": end_lon,
                    "snapped_node": end_label,
                    "district": en["district"],
                },
                "mode": mode,
                "profile": profile_cfg,
                "scenario": env_data.get("scenario", "live"),
                "scenario_label": env_data.get("scenario_label", "Canlı Veri"),
                "data_source": env_data.get("source", ""),
                "updated_at": env_data.get("updated_at", ""),
                "routing_engine": f"Samsun Gerçek OSM Sokak Ağı ({self.num_nodes:,} kavşak)",
            },
            "routes": [r_fast, r_bal, r_clean],
        }

    def validate_point(self, lat: float, lon: float, max_snap_m: float = 400.0) -> Tuple[bool, float, str]:
        """Noktanın Samsun çalışma sahası (Kurupelit–Tekkeköy) ve kara/sokak ağı içinde olduğunu doğrular."""
        in_bbox = (41.198 <= lat <= 41.388) and (36.178 <= lon <= 36.482)
        if self.loaded:
            _, snap_dist_m = self._snap_node(lat, lon)
        else:
            _, snap_dist_m = self.graph_engine.find_nearest_node(lat, lon)
        if not in_bbox:
            return (
                False,
                snap_dist_m,
                "Seçilen nokta Samsun çalışma sahası (Kurupelit–Tekkeköy) dışında. Lütfen Samsun içi bir cadde veya sokak seçin.",
            )
        if snap_dist_m > max_snap_m:
            return (
                False,
                snap_dist_m,
                f"Seçilen nokta deniz üzerinde veya Samsun sokak ağına çok uzak (en yakın sokak {int(round(snap_dist_m))} m). Lütfen kara üzerinde bir sokak seçin.",
            )
        return True, snap_dist_m, ""

    async def reverse_geocode(self, lat: float, lon: float) -> Dict[str, Any]:
        """Haritada tıklanan/sürüklenen koordinatın gerçek cadde/sokak adını yerel OSM ağından anında (<1 ms) döner."""
        valid, snap_dist_m, reason = self.validate_point(lat, lon)
        sn_id, _ = self.graph_engine.find_nearest_node(lat, lon)
        district = self.graph_engine.graph.nodes[sn_id]["district"]

        if not valid:
            return {
                "lat": lat,
                "lon": lon,
                "label": "Samsun sokak ağı dışı",
                "district": district,
                "valid": False,
                "snap_dist_m": round(snap_dist_m, 1),
                "reason": reason,
            }

        if self.loaded:
            n_idx, _ = self._snap_node(lat, lon)
            st_name = self.node_street_name[n_idx]
            if not st_name:
                # Komşu sokaklardan ilk adlandırılmış olanı bul
                for nb, _ in self.adj[n_idx]:
                    if self.node_street_name[nb]:
                        st_name = self.node_street_name[nb]
                        break
            if st_name:
                return {
                    "lat": lat,
                    "lon": lon,
                    "label": f"{st_name}, {district}",
                    "district": district,
                    "valid": True,
                    "snap_dist_m": round(snap_dist_m, 1),
                    "reason": "",
                }

        sn_name = self.graph_engine.graph.nodes[sn_id]["name"]
        return {
            "lat": lat,
            "lon": lon,
            "label": f"{sn_name} Yakını ({district})",
            "district": district,
            "valid": True,
            "snap_dist_m": round(snap_dist_m, 1),
            "reason": "",
        }

    async def get_street_traffic_layer(self, env_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Gerçek OSM sokak geometrili ana arter & sahil trafik yoğunluğu katmanını yerel graf üzerinden döner."""
        if not self.loaded:
            return self.graph_engine.get_traffic_layer(env_data)

        traffic_mult = float(env_data.get("traffic_multiplier", 1.0))
        stations = env_data["stations"]
        profile_cfg = HEALTH_PROFILES["standard"]
        metrics = self._compute_edge_metrics_vectorized(stations, traffic_mult, "walk", profile_cfg)

        out: List[Dict[str, Any]] = []
        # Ana bulvarları (arterial, industrial) ve sahil ana yollarını gerçek geometrisiyle çiz
        for undir_i, rtype in enumerate(self.undir_type):
            if rtype not in ("arterial", "industrial") and not (
                rtype == "coastal_green" and self.undir_names[undir_i] and "adnan menderes" in self.undir_names[undir_i].lower()
            ):
                continue

            d_idx = undir_i * 2
            u = self.undir_u[undir_i]
            v = self.undir_v[undir_i]
            coords = [
                [round(float(self.lats[u]), 5), round(float(self.lons[u]), 5)],
                *self.undir_mids[undir_i],
                [round(float(self.lats[v]), 5), round(float(self.lons[v]), 5)],
            ]
            t_eff = float(metrics["traffic_eff"][d_idx])
            if t_eff >= 0.72:
                color = "#ef4444"
                level = "Yoğun"
            elif t_eff >= 0.42:
                color = "#f59e0b"
                level = "Orta"
            else:
                color = "#10b981"
                level = "Akıcı / Düşük"

            out.append(
                {
                    "coords": coords,
                    "from": coords[0],
                    "to": coords[-1],
                    "road_name": self.undir_names[undir_i] or "Ana Arter",
                    "road_type": rtype,
                    "traffic_pct": int(round(t_eff * 100)),
                    "level": level,
                    "color": color,
                    "pm25_est": round(float(metrics["local_pm25"][d_idx]), 1),
                }
            )
            if len(out) >= 450:
                break

        return out
