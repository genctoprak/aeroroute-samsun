"""
AeroRoute Samsun — FastAPI Backend Uygulaması.

Endpoints:
  GET  /api/health           — Servis sağlık durumu
  GET  /api/stations         — Samsun resmi hava kalitesi istasyonları ve anlık ölçümleri
  GET  /api/weather          — Samsun genel meteoroloji ve rüzgâr özeti
  GET  /api/landmarks        — Popüler Samsun başlangıç/varış noktaları ve profiller
  GET  /api/traffic-layer    — Gerçek sokak geometrili trafik yoğunluğu katmanı
  GET  /api/reverse-geocode  — Haritadan seçilen koordinatın cadde/mahalle adı
  POST /api/route            — 3 alternatifli gerçek cadde-sokak sağlıklı rota analizi
"""

from __future__ import annotations

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from data_provider import SCENARIO_DEFINITIONS, SamsunDataProvider
from graph_engine import HEALTH_PROFILES, SAMSUN_LANDMARKS, SamsunGraphEngine
from street_router import RealStreetRouter

app = FastAPI(
    title="AeroRoute Samsun API",
    description="Samsun için Gerçek Zamanlı Hava Kalitesi, Trafik, Eğim ve Rüzgâr Destekli Cadde–Sokak Sağlıklı Rota Motoru",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

data_provider = SamsunDataProvider(cache_ttl_seconds=300)
graph_engine = SamsunGraphEngine()
street_router = RealStreetRouter(graph_engine)


class RouteRequest(BaseModel):
    start_lat: float = Field(41.3395, description="Başlangıç enlemi")
    start_lon: float = Field(36.2650, description="Başlangıç boylamı")
    end_lat: float = Field(41.2915, description="Varış enlemi")
    end_lon: float = Field(36.3335, description="Varış boylamı")
    mode: str = Field("walk", description="Ulaşım modu: 'walk' | 'bike'")
    profile: str = Field("sensitive", description="Sağlık profili: 'standard' | 'sensitive' | 'athlete'")
    scenario: str = Field("live", description="Senaryo: 'live' | 'rush_hour' | 'ne_wind' | 'inversion'")


@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "service": "AeroRoute Samsun",
        "version": "2.0.0",
        "routing": "OSM Street-by-Street + Samsun Macro Graph Fallback",
        "nodes": graph_engine.graph.number_of_nodes(),
        "edges": graph_engine.graph.number_of_edges(),
    }


@app.get("/api/stations")
async def get_stations(scenario: str = Query("live", description="live | rush_hour | ne_wind | inversion")):
    env_data = await data_provider.get_environment_data(scenario=scenario)
    return env_data


@app.get("/api/weather")
async def get_weather(scenario: str = Query("live", description="live | rush_hour | ne_wind | inversion")):
    env_data = await data_provider.get_environment_data(scenario=scenario)
    stations = env_data["stations"]
    ilkadim = next((s for s in stations if s["id"] == "ilkadim"), stations[0])
    avg_temp = round(sum(s["temperature"] for s in stations) / len(stations), 1)
    avg_wind = round(sum(s["wind_speed"] for s in stations) / len(stations), 1)
    avg_aqi = int(round(sum(s["aqi"] for s in stations) / len(stations)))

    return {
        "source": env_data["source"],
        "is_live": env_data["is_live"],
        "updated_at": env_data["updated_at"],
        "scenario": env_data.get("scenario", scenario),
        "scenario_label": env_data.get("scenario_label", "Canlı Veri"),
        "samsun_summary": {
            "temperature": avg_temp,
            "humidity": ilkadim["humidity"],
            "wind_speed": avg_wind,
            "wind_direction": ilkadim["wind_direction"],
            "wind_direction_label": ilkadim["wind_direction_label"],
            "avg_aqi": avg_aqi,
            "avg_pm25": round(sum(s["pm25"] for s in stations) / len(stations), 1),
        },
        "stations": stations,
    }


@app.get("/api/landmarks")
async def get_landmarks():
    return {
        "landmarks": SAMSUN_LANDMARKS,
        "profiles": list(HEALTH_PROFILES.values()),
        "scenarios": list(SCENARIO_DEFINITIONS.values()),
    }


@app.get("/api/reverse-geocode")
async def reverse_geocode(
    lat: float = Query(..., description="Enlem"),
    lon: float = Query(..., description="Boylam"),
):
    return await street_router.reverse_geocode(lat, lon)


@app.get("/api/traffic-layer")
async def get_traffic_layer(scenario: str = Query("live")):
    env_data = await data_provider.get_environment_data(scenario=scenario)
    return {
        "scenario": scenario,
        "traffic_multiplier": env_data.get("traffic_multiplier", 1.0),
        "segments": await street_router.get_street_traffic_layer(env_data),
    }


@app.post("/api/route")
async def calculate_route(req: RouteRequest):
    env_data = await data_provider.get_environment_data(scenario=req.scenario)
    return await street_router.compute_street_routes(
        start_lat=req.start_lat,
        start_lon=req.start_lon,
        end_lat=req.end_lat,
        end_lon=req.end_lon,
        mode=req.mode,
        profile=req.profile,
        env_data=env_data,
    )


@app.get("/api/route")
async def calculate_route_get(
    start_lat: float = Query(41.3395),
    start_lon: float = Query(36.2650),
    end_lat: float = Query(41.2915),
    end_lon: float = Query(36.3335),
    mode: str = Query("walk"),
    profile: str = Query("sensitive"),
    scenario: str = Query("live"),
):
    env_data = await data_provider.get_environment_data(scenario=scenario)
    return await street_router.compute_street_routes(
        start_lat=start_lat,
        start_lon=start_lon,
        end_lat=end_lat,
        end_lon=end_lon,
        mode=mode,
        profile=profile,
        env_data=env_data,
    )
