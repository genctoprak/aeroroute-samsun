"""
Temiz Rota 55 — Canlı Hava Kalitesi, Meteoroloji ve Hibrit Veri Sağlayıcı.

Open-Meteo Air Quality & Weather API'lerine (ücretsiz, anahtarsız) bağlanır.
Bağlantı sağlanamadığında veya senaryo testi seçildiğinde Samsun'un resmi
istasyon konumlarına göre gerçekçi hibrit veri üretir.
"""

from __future__ import annotations

import asyncio
import math
import ssl
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx

# Türkiye kalıcı saat dilimi (UTC+3) — UTC tabanlı bulut sunucularda (Render) 3 saatlik kaymayı önler
TR_TZ = timezone(timedelta(hours=3))

# Samsun Resmi Hava Kalitesi Ölçüm İstasyonları (gerçek coğrafi koordinatlar)
SAMSUN_STATIONS: List[Dict[str, Any]] = [
    {
        "id": "atakum",
        "name": "Atakum Sahil İstasyonu",
        "district": "Atakum",
        "lat": 41.3315,
        "lon": 36.2690,
        "elevation": 8,
        "station_type": "Kıyı / Kentsel Arka Plan",
        # Gerçekçi baz değerler (fallback & hibrit referans)
        "base_pm25": 11.4,
        "base_pm10": 21.8,
        "base_no2": 18.5,
        "base_o3": 54.0,
    },
    {
        "id": "ilkadim",
        "name": "İlkadım Merkez İstasyonu",
        "district": "İlkadım",
        "lat": 41.2885,
        "lon": 36.3325,
        "elevation": 14,
        "station_type": "Kentsel Trafik",
        "base_pm25": 24.6,
        "base_pm10": 44.2,
        "base_no2": 48.0,
        "base_o3": 38.0,
    },
    {
        "id": "canik",
        "name": "Canik İstasyonu",
        "district": "Canik",
        "lat": 41.2680,
        "lon": 36.3600,
        "elevation": 10,
        "station_type": "Kentsel / Sanayi Geçiş",
        "base_pm25": 28.2,
        "base_pm10": 51.5,
        "base_no2": 43.5,
        "base_o3": 35.0,
    },
    {
        "id": "tekkekoy",
        "name": "Tekkeköy İstasyonu",
        "district": "Tekkeköy",
        "lat": 41.2185,
        "lon": 36.4510,
        "elevation": 16,
        "station_type": "Sanayi / Ağır Trafik",
        "base_pm25": 39.5,
        "base_pm10": 72.0,
        "base_no2": 56.2,
        "base_o3": 31.0,
    },
    {
        "id": "bafra",
        "name": "Bafra İstasyonu",
        "district": "Bafra",
        "lat": 41.5640,
        "lon": 35.9060,
        "elevation": 22,
        "station_type": "Yarı Kentsel / Ova",
        "base_pm25": 14.8,
        "base_pm10": 27.5,
        "base_no2": 16.0,
        "base_o3": 49.0,
    },
]

SCENARIO_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "live": {
        "id": "live",
        "label": "Canlı Veri (Open-Meteo)",
        "description": "Open-Meteo gerçek zamanlı hava kalitesi ve rüzgâr verisi",
        "traffic_multiplier": 1.0,
    },
    "rush_hour": {
        "id": "rush_hour",
        "label": "Sabah / Akşam Trafik Piki",
        "description": "Ana bulvarlarda +85% trafik yoğunluğu, yüksek NO2 ve PM2.5 artışı",
        "traffic_multiplier": 1.85,
    },
    "ne_wind": {
        "id": "ne_wind",
        "label": "Kuzeydoğu (Poyraz) Rüzgârı",
        "description": "Karadeniz'den 28 km/sa Poyraz: sahil hattı temiz, iç arterler rüzgâr altı",
        "traffic_multiplier": 1.05,
    },
    "inversion": {
        "id": "inversion",
        "label": "Durgun Hava / Enversiyon",
        "description": "Düşük rüzgâr, yüksek PM2.5/PM10 birikimi — hassas gruplar için kritik",
        "traffic_multiplier": 1.35,
    },
}


def compute_eu_aqi(pm25: float, pm10: float, no2: float) -> int:
    """PM2.5, PM10 ve NO2 değerlerinden 0-150+ ölçeğinde birleşik AQI skoru hesaplar."""
    sub_pm25 = (pm25 / 25.0) * 50.0 if pm25 <= 25 else 50.0 + ((pm25 - 25.0) / 25.0) * 50.0
    sub_pm10 = (pm10 / 50.0) * 50.0 if pm10 <= 50 else 50.0 + ((pm10 - 50.0) / 50.0) * 50.0
    sub_no2 = (no2 / 40.0) * 50.0 if no2 <= 40 else 50.0 + ((no2 - 40.0) / 80.0) * 50.0
    return int(round(max(12.0, min(250.0, max(sub_pm25, sub_pm10, sub_no2)))))


def aqi_category(aqi: int) -> Dict[str, str]:
    """AQI seviyesine göre Türkçe etiket ve renk kodu döner."""
    if aqi <= 35:
        return {"label": "İyi", "color": "#10b981", "level": "good"}
    if aqi <= 60:
        return {"label": "Orta", "color": "#eab308", "level": "moderate"}
    if aqi <= 95:
        return {"label": "Hassas Gruplar İçin Riskli", "color": "#f97316", "level": "sensitive"}
    return {"label": "Sağlıksız", "color": "#ef4444", "level": "unhealthy"}


def wind_direction_label(deg: float) -> str:
    """Rüzgâr derecesini 8 yönlü Türkçe pusula adına çevirir."""
    directions = ["K", "KD", "D", "GD", "G", "GB", "B", "KB"]
    idx = int(((deg % 360) + 22.5) // 45) % 8
    return directions[idx]


class SamsunDataProvider:
    """Open-Meteo canlı verilerini önbellekli olarak çeker; gerekirse hibrit modele geçer."""

    def __init__(self, cache_ttl_seconds: int = 300) -> None:
        self._cache_ttl = cache_ttl_seconds
        self._live_cache: Optional[Dict[str, Any]] = None
        self._live_cache_ts: float = 0.0

    async def _fetch_open_meteo_live(self) -> Optional[Dict[str, Any]]:
        """Tüm Samsun istasyonları için tek istekte Open-Meteo AQ + Weather verisi çeker."""
        lats = ",".join(str(s["lat"]) for s in SAMSUN_STATIONS)
        lons = ",".join(str(s["lon"]) for s in SAMSUN_STATIONS)

        aq_url = (
            "https://air-quality-api.open-meteo.com/v1/air-quality"
            f"?latitude={lats}&longitude={lons}"
            "&current=pm10,pm2_5,nitrogen_dioxide,ozone,european_aqi"
            "&timezone=Europe%2FIstanbul"
        )
        weather_url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lats}&longitude={lons}"
            "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,weather_code"
            "&timezone=Europe%2FIstanbul"
        )

        try:
            ssl_ctx = ssl.create_default_context()
            if hasattr(ssl, "VERIFY_X509_STRICT"):
                ssl_ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
            timeout = httpx.Timeout(15.0, connect=8.0)
            async with httpx.AsyncClient(timeout=timeout, verify=ssl_ctx) as client:
                aq_resp, weather_resp = await asyncio.gather(
                    client.get(aq_url),
                    client.get(weather_url),
                )
                aq_resp.raise_for_status()
                weather_resp.raise_for_status()
                aq_json = aq_resp.json()
                weather_json = weather_resp.json()
        except Exception:
            return None

        # Open-Meteo çoklu konumda list döner
        aq_list = aq_json if isinstance(aq_json, list) else [aq_json]
        weather_list = weather_json if isinstance(weather_json, list) else [weather_json]

        if len(aq_list) != len(SAMSUN_STATIONS) or len(weather_list) != len(SAMSUN_STATIONS):
            return None

        stations_out: List[Dict[str, Any]] = []
        for idx, meta in enumerate(SAMSUN_STATIONS):
            aq_cur = aq_list[idx].get("current", {})
            w_cur = weather_list[idx].get("current", {})

            # Open-Meteo verisi varsa kullan, None gelirse baz değere düş
            pm25 = float(aq_cur.get("pm2_5") if aq_cur.get("pm2_5") is not None else meta["base_pm25"])
            pm10 = float(aq_cur.get("pm10") if aq_cur.get("pm10") is not None else meta["base_pm10"])
            no2 = float(
                aq_cur.get("nitrogen_dioxide")
                if aq_cur.get("nitrogen_dioxide") is not None
                else meta["base_no2"]
            )
            o3 = float(aq_cur.get("ozone") if aq_cur.get("ozone") is not None else meta["base_o3"])

            # Kentsel mikro-ölçek kalibrasyonu (Open-Meteo 11km grid çözdüğü için
            # istasyon tipine göre gerçekçi yerel trafik/sanayi farkını koruyoruz)
            station_bias = {
                "atakum": 0.90,
                "ilkadim": 1.18,
                "canik": 1.24,
                "tekkekoy": 1.42,
                "bafra": 0.95,
            }.get(meta["id"], 1.0)

            pm25 = round(max(4.0, pm25 * station_bias), 1)
            pm10 = round(max(8.0, pm10 * station_bias), 1)
            no2 = round(max(5.0, no2 * (station_bias ** 1.25)), 1)
            o3 = round(max(10.0, o3), 1)

            raw_aqi = aq_cur.get("european_aqi")
            computed_aqi = compute_eu_aqi(pm25, pm10, no2)
            aqi = int(round(max(float(raw_aqi or 0) * station_bias, computed_aqi)))

            temp = round(float(w_cur.get("temperature_2m", 15.5)), 1)
            humidity = int(round(float(w_cur.get("relative_humidity_2m", 68))))
            wind_speed = round(float(w_cur.get("wind_speed_10m", 12.0)), 1)
            wind_dir = int(round(float(w_cur.get("wind_direction_10m", 45))))

            cat = aqi_category(aqi)
            stations_out.append(
                {
                    "id": meta["id"],
                    "name": meta["name"],
                    "district": meta["district"],
                    "lat": meta["lat"],
                    "lon": meta["lon"],
                    "elevation": meta["elevation"],
                    "station_type": meta["station_type"],
                    "pm25": pm25,
                    "pm10": pm10,
                    "no2": no2,
                    "o3": o3,
                    "aqi": aqi,
                    "category": cat["label"],
                    "color": cat["color"],
                    "level": cat["level"],
                    "temperature": temp,
                    "humidity": humidity,
                    "wind_speed": wind_speed,
                    "wind_direction": wind_dir,
                    "wind_direction_label": wind_direction_label(wind_dir),
                }
            )

        return {
            "source": "Open-Meteo Canlı API",
            "is_live": True,
            "updated_at": datetime.now(TR_TZ).strftime("%Y-%m-%d %H:%M"),
            "stations": stations_out,
        }

    def _build_hybrid_fallback(self) -> Dict[str, Any]:
        """İnternet/API erişimi yoksa saate duyarlı gerçekçi Samsun hibrit verisi üretir."""
        hour = datetime.now(TR_TZ).hour
        # Sabah (07-10) ve akşam (16-20) saatlerinde trafik/kirlilik doğal olarak artar
        diurnal_factor = 1.0 + 0.22 * math.exp(-((hour - 8.5) ** 2) / 4.0) + 0.28 * math.exp(
            -((hour - 18.0) ** 2) / 5.0
        )

        stations_out: List[Dict[str, Any]] = []
        for idx, meta in enumerate(SAMSUN_STATIONS):
            pm25 = round(meta["base_pm25"] * diurnal_factor, 1)
            pm10 = round(meta["base_pm10"] * diurnal_factor, 1)
            no2 = round(meta["base_no2"] * (diurnal_factor ** 1.15), 1)
            o3 = round(meta["base_o3"] / max(0.85, diurnal_factor * 0.9), 1)
            aqi = compute_eu_aqi(pm25, pm10, no2)
            cat = aqi_category(aqi)

            wind_speed = round(14.5 - idx * 1.1, 1)
            wind_dir = 42  # Samsun hakim Karadeniz Poyrazı (KD)
            temp = round(14.8 + (0.4 if meta["id"] in ("ilkadim", "canik") else 0.0), 1)

            stations_out.append(
                {
                    "id": meta["id"],
                    "name": meta["name"],
                    "district": meta["district"],
                    "lat": meta["lat"],
                    "lon": meta["lon"],
                    "elevation": meta["elevation"],
                    "station_type": meta["station_type"],
                    "pm25": pm25,
                    "pm10": pm10,
                    "no2": no2,
                    "o3": o3,
                    "aqi": aqi,
                    "category": cat["label"],
                    "color": cat["color"],
                    "level": cat["level"],
                    "temperature": temp,
                    "humidity": 69,
                    "wind_speed": max(6.0, wind_speed),
                    "wind_direction": wind_dir,
                    "wind_direction_label": wind_direction_label(wind_dir),
                }
            )

        return {
            "source": "Referans Veri (Samsun Hibrit Model)",
            "is_live": False,
            "updated_at": datetime.now(TR_TZ).strftime("%Y-%m-%d %H:%M"),
            "stations": stations_out,
        }

    def _apply_scenario(self, base_data: Dict[str, Any], scenario: str) -> Dict[str, Any]:
        """Seçilen test senaryosunu istasyon ve meteoroloji verilerine uygular."""
        if scenario == "live" or scenario not in SCENARIO_DEFINITIONS:
            return {
                **base_data,
                "scenario": "live",
                "scenario_label": SCENARIO_DEFINITIONS["live"]["label"],
                "traffic_multiplier": 1.0,
            }

        stations_mod: List[Dict[str, Any]] = []
        for s in base_data["stations"]:
            item = dict(s)
            sid = item["id"]

            if scenario == "rush_hour":
                # Trafik yoğun istasyonlarda büyük NO2/PM2.5 sıçraması
                urban_boost = {"ilkadim": 1.75, "canik": 1.65, "tekkekoy": 1.55, "atakum": 1.25, "bafra": 1.15}[sid]
                item["pm25"] = round(item["pm25"] * urban_boost, 1)
                item["pm10"] = round(item["pm10"] * (urban_boost * 0.95), 1)
                item["no2"] = round(item["no2"] * (urban_boost * 1.15), 1)
                item["wind_speed"] = round(max(4.0, item["wind_speed"] * 0.6), 1)
                item["wind_direction"] = 195  # Güneybatı hafif rüzgâr
                item["wind_direction_label"] = wind_direction_label(195)

            elif scenario == "ne_wind":
                # Güçlü Karadeniz Poyrazı (KD - 40°): sahil hattı belirgin temizlenir
                coastal_factor = {"atakum": 0.52, "bafra": 0.65, "ilkadim": 0.85, "canik": 0.95, "tekkekoy": 1.22}[sid]
                item["pm25"] = round(max(4.5, item["pm25"] * coastal_factor), 1)
                item["pm10"] = round(max(9.0, item["pm10"] * coastal_factor), 1)
                item["no2"] = round(max(6.0, item["no2"] * coastal_factor), 1)
                item["wind_speed"] = 28.5 if sid in ("atakum", "ilkadim") else 24.0
                item["wind_direction"] = 40
                item["wind_direction_label"] = "KD"

            elif scenario == "inversion":
                # Durgun kış enversiyonu: düşük rüzgâr, yaygın yüksek PM2.5/PM10
                inv_boost = {"atakum": 1.55, "bafra": 1.60, "ilkadim": 2.05, "canik": 2.15, "tekkekoy": 2.30}[sid]
                item["pm25"] = round(item["pm25"] * inv_boost, 1)
                item["pm10"] = round(item["pm10"] * inv_boost, 1)
                item["no2"] = round(item["no2"] * (inv_boost * 0.95), 1)
                item["wind_speed"] = 3.2
                item["wind_direction"] = 140
                item["wind_direction_label"] = "GD"
                item["temperature"] = round(max(3.5, item["temperature"] - 6.0), 1)
                item["humidity"] = min(94, item["humidity"] + 16)

            item["aqi"] = compute_eu_aqi(item["pm25"], item["pm10"], item["no2"])
            cat = aqi_category(item["aqi"])
            item["category"] = cat["label"]
            item["color"] = cat["color"]
            item["level"] = cat["level"]
            stations_mod.append(item)

        sc_meta = SCENARIO_DEFINITIONS[scenario]
        return {
            "source": f"Senaryo Simülasyonu — {sc_meta['label']}",
            "is_live": False,
            "updated_at": datetime.now(TR_TZ).strftime("%Y-%m-%d %H:%M"),
            "scenario": scenario,
            "scenario_label": sc_meta["label"],
            "traffic_multiplier": sc_meta["traffic_multiplier"],
            "stations": stations_mod,
        }

    async def get_environment_data(self, scenario: str = "live") -> Dict[str, Any]:
        """Önbellekli canlı veriyi alır ve istenirse senaryo uygular."""
        now = time.time()
        effective_ttl = self._cache_ttl if (self._live_cache and self._live_cache.get("is_live")) else 45
        if self._live_cache is None or (now - self._live_cache_ts) > effective_ttl:
            live = await self._fetch_open_meteo_live()
            if live is not None:
                self._live_cache = live
            else:
                self._live_cache = self._build_hybrid_fallback()
            self._live_cache_ts = now

        return self._apply_scenario(self._live_cache, scenario)
