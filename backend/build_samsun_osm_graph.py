"""
Samsun (Kurupelit/OMÜ – Atakum – İlkadım – Canik – Tekkeköy) gerçek
OpenStreetMap cadde, sokak, yaya ve bisiklet yolu ağını Overpass API'den
indirir, kavşak-bazlı tam eğri geometrili (degree-2 contracted) ve gerçek
SRTM rakımlı kompakt graf dosyasına (backend/data/samsun_osm_graph.json.gz)
dönüştürür.
"""

from __future__ import annotations

import gzip
import json
import math
import ssl
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

import httpx
import networkx as nx

# Samsun kıyı-kent koridoru (Kurupelit/OMÜ -> Atakum -> İlkadım -> Canik -> Tekkeköy)
BBOX = (41.202, 36.185, 41.384, 36.475)  # south, west, north, east

OVERPASS_ENDPOINTS = [
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
]

ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"

OUT_FILE = Path(__file__).resolve().parent / "data" / "samsun_osm_graph.json.gz"

ALLOWED_HIGHWAYS = {
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
    "tertiary",
    "tertiary_link",
    "unclassified",
    "residential",
    "living_street",
    "pedestrian",
    "footway",
    "cycleway",
    "path",
    "track",
    "steps",
    "service",
}


def make_ssl_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if hasattr(ssl, "VERIFY_X509_STRICT"):
        ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return ctx


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def classify_osm_way(tags: Dict[str, str], mid_lat: float, mid_lon: float) -> Tuple[str, float]:
    """OSM highway etiketi + sokak adından AeroRoute yol sınıfı ve baz trafik katsayısını döner."""
    hw = tags.get("highway", "residential")
    name = (tags.get("name") or "").lower()
    ref = (tags.get("ref") or "").lower()
    text = f"{name} {ref}"

    # 1) Sahil / park / yaya / bisiklet yeşil koridorları
    if hw in ("pedestrian", "footway", "cycleway", "path", "steps", "living_street"):
        return "coastal_green", 0.12
    if any(
        kw in text
        for kw in (
            "adnan menderes",
            "sahil",
            "batıpark",
            "doğupark",
            "sevgi gölü",
            "kurtuluş yolu",
            "tütün iskelesi",
            "gazi caddesi",
            "marina",
            "park",
            "yürüyüş",
            "bisiklet",
            "kordon",
        )
    ):
        return "coastal_green", 0.14

    # 2) Sanayi / Karayolu (Doğu sanayi hattı veya D010/E70)
    if hw in ("trunk", "trunk_link") or any(
        kw in text for kw in ("d010", "e70", "osb", "organize sanayi", "gülsan", "sanayi", "karayolu", "çevre yolu")
    ):
        if mid_lon > 36.345 or any(kw in text for kw in ("osb", "sanayi", "gülsan", "kirazlık")):
            return "industrial", 0.93
        return "arterial", 0.90

    # 3) Ana arterler (Atatürk Blv., 100. Yıl Blv., primary/secondary büyük bulvarlar)
    if hw in ("primary", "primary_link") or any(
        kw in text for kw in ("atatürk bulvarı", "100. yıl", "anadolu bulvarı", "recep tayyip erdoğan")
    ):
        return "arterial", 0.87

    # 4) Toplayıcı bulvar ve ana caddeler
    if hw in ("secondary", "secondary_link"):
        return "collector", 0.60
    if hw in ("tertiary", "tertiary_link") or "bulvarı" in text or "caddesi" in text:
        return "collector", 0.44

    # 5) Mahalle ara sokakları
    if hw in ("residential", "unclassified", "track", "service"):
        return "residential", 0.20

    return "residential", 0.24


def fetch_overpass(ctx: ssl.SSLContext) -> Dict[str, Any]:
    s, w, n, e = BBOX
    query = (
        "[out:json][timeout:90];"
        "("
        f'way["highway"~"^(trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link|unclassified|residential|living_street|pedestrian|footway|cycleway|path|track|steps|service)$"]["access"!="private"]["service"!~"^(parking_aisle|driveway|private)$"]({s},{w},{n},{e});'
        ");"
        "(._;>;);"
        "out body;"
    )
    headers = {"User-Agent": "AeroRouteSamsun/2.1 (Educational GIS Research)"}

    last_err = None
    for url in OVERPASS_ENDPOINTS:
        print(f"Fetching Samsun OSM network from {url} ...")
        try:
            with httpx.Client(timeout=120.0, verify=ctx, headers=headers) as client:
                resp = client.post(url, data={"data": query})
                print(f"  HTTP {resp.status_code}, {len(resp.content):,} bytes")
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("elements"):
                        return data
        except Exception as exc:
            last_err = exc
            print(f"  Failed ({url}): {exc}")

    raise RuntimeError(f"All Overpass endpoints failed: {last_err}")


def fetch_elevation_grid(ctx: ssl.SSLContext) -> Dict[str, Any]:
    """Samsun için 12x16 gerçek SRTM rakım ızgarası (192 nokta) çeker."""
    s, w, n, e = BBOX
    rows, cols = 12, 16
    lats = [s + (n - s) * i / (rows - 1) for i in range(rows)]
    lons = [w + (e - w) * j / (cols - 1) for j in range(cols)]

    pts = [(round(lat, 5), round(lon, 5)) for lat in lats for lon in lons]
    elevs: List[float] = []
    with httpx.Client(timeout=20.0, verify=ctx) as client:
        for start in range(0, len(pts), 80):
            chunk = pts[start : start + 80]
            lat_s = ",".join(str(p[0]) for p in chunk)
            lon_s = ",".join(str(p[1]) for p in chunk)
            resp = client.get(ELEVATION_URL, params={"latitude": lat_s, "longitude": lon_s})
            resp.raise_for_status()
            elevs.extend(float(x) for x in resp.json()["elevation"])

    grid = [elevs[i * cols : (i + 1) * cols] for i in range(rows)]
    print(f"Fetched Samsun DEM grid: {rows}x{cols} (min={min(elevs):.1f}m, max={max(elevs):.1f}m)")
    return {"s": s, "w": w, "n": n, "e": e, "rows": rows, "cols": cols, "grid": grid}


def interp_elev(lat: float, lon: float, dem: Dict[str, Any]) -> float:
    s, w, n, e = dem["s"], dem["w"], dem["n"], dem["e"]
    rows, cols, grid = dem["rows"], dem["cols"], dem["grid"]
    fy = max(0.0, min(rows - 1.0001, (lat - s) / (n - s) * (rows - 1)))
    fx = max(0.0, min(cols - 1.0001, (lon - w) / (e - w) * (cols - 1)))
    y0, x0 = int(fy), int(fx)
    dy, dx = fy - y0, fx - x0
    v00 = grid[y0][x0]
    v01 = grid[y0][x0 + 1]
    v10 = grid[y0 + 1][x0]
    v11 = grid[y0 + 1][x0 + 1]
    return (
        v00 * (1 - dy) * (1 - dx)
        + v01 * (1 - dy) * dx
        + v10 * dy * (1 - dx)
        + v11 * dy * dx
    )


def build_contracted_graph(osm_data: Dict[str, Any], dem: Dict[str, Any]) -> Dict[str, Any]:
    raw_nodes: Dict[int, Tuple[float, float]] = {}
    ways: List[Dict[str, Any]] = []

    for el in osm_data["elements"]:
        if el["type"] == "node":
            raw_nodes[el["id"]] = (round(float(el["lat"]), 6), round(float(el["lon"]), 6))
        elif el["type"] == "way":
            tags = el.get("tags", {})
            if tags.get("highway") in ALLOWED_HIGHWAYS and len(el.get("nodes", [])) >= 2:
                ways.append(el)

    print(f"Raw OSM elements: {len(raw_nodes):,} nodes, {len(ways):,} ways")

    # Her düğümün kaç kez geçtiğini say (kavşaklar ve uç düğümler korunacak)
    node_use = Counter()
    for w in ways:
        nds = w["nodes"]
        for nid in nds:
            node_use[nid] += 1
        # Uç düğümleri mutlaka kavşak/uç olarak koru
        node_use[nds[0]] += 2
        node_use[nds[-1]] += 2

    # Kavşaklar arası gerçek sokak eğrisi segmentlerini çıkar
    temp_g = nx.Graph()
    raw_edges: List[Dict[str, Any]] = []

    for w in ways:
        tags = w.get("tags", {})
        nds = [nid for nid in w["nodes"] if nid in raw_nodes]
        if len(nds) < 2:
            continue

        road_name = (tags.get("name") or "").strip()
        hw = tags.get("highway", "residential")

        # Way'i kavşak noktalarından böl
        seg_start_idx = 0
        for i in range(1, len(nds)):
            is_junction = (i == len(nds) - 1) or (node_use[nds[i]] > 1)
            if is_junction:
                sub_ids = nds[seg_start_idx : i + 1]
                u_id, v_id = sub_ids[0], sub_ids[-1]
                if u_id != v_id:
                    coords = [list(raw_nodes[nid]) for nid in sub_ids]
                    dist_m = 0.0
                    for a, b in zip(coords[:-1], coords[1:]):
                        dist_m += haversine_m(a[0], a[1], b[0], b[1])
                    if dist_m >= 1.5:
                        mid = coords[len(coords) // 2]
                        road_type, base_traffic = classify_osm_way(tags, mid[0], mid[1])
                        temp_g.add_edge(u_id, v_id)
                        raw_edges.append(
                            {
                                "u": u_id,
                                "v": v_id,
                                "name": road_name,
                                "hw": hw,
                                "type": road_type,
                                "tr": base_traffic,
                                "dist": round(dist_m, 1),
                                "coords": coords,
                            }
                        )
                seg_start_idx = i

    # En büyük bağlı bileşeni (Samsun ana yol ağı) al — kopuk site içi adacıkları temizle
    largest_cc = max(nx.connected_components(temp_g), key=len)
    print(f"Junction nodes in largest connected component: {len(largest_cc):,} (out of {temp_g.number_of_nodes():,})")

    # Kompakt tam sayı indeksler ata (0..N-1)
    id_map: Dict[int, int] = {}
    nodes_out: List[List[Any]] = []  # [lat, lon, elev]
    for osm_id in sorted(largest_cc):
        lat, lon = raw_nodes[osm_id]
        elev = round(interp_elev(lat, lon, dem), 1)
        id_map[osm_id] = len(nodes_out)
        nodes_out.append([round(lat, 5), round(lon, 5), elev])

    # Paralel aynı (u,v) kenarlarında en kısa/temiz olanı koru, geometrileri 5 ondalığa sıkıştır
    best_edge: Dict[Tuple[int, int], Dict[str, Any]] = {}
    for e in raw_edges:
        if e["u"] not in id_map or e["v"] not in id_map:
            continue
        ui, vi = id_map[e["u"]], id_map[e["v"]]
        coords = [[round(c[0], 5), round(c[1], 5)] for c in e["coords"]]
        if ui > vi:
            ui, vi = vi, ui
            coords = list(reversed(coords))
        key = (ui, vi)
        # Sadece ara kırılım noktalarını sakla (uç noktalar zaten nodes_out[ui] ve nodes_out[vi]'de!)
        mid_coords = coords[1:-1]
        if key not in best_edge or e["dist"] < best_edge[key]["d"]:
            best_edge[key] = {
                "u": ui,
                "v": vi,
                "n": e["name"],
                "t": e["type"],
                "tr": round(e["tr"], 2),
                "d": e["dist"],
                "m": mid_coords,
            }

    edges_out = list(best_edge.values())
    print(f"Contracted street graph ready: {len(nodes_out):,} junctions, {len(edges_out):,} real street segments")
    return {"bbox": list(BBOX), "nodes": nodes_out, "edges": edges_out}


def main() -> None:
    ctx = make_ssl_ctx()
    osm_data = fetch_overpass(ctx)
    dem = fetch_elevation_grid(ctx)
    packed = build_contracted_graph(osm_data, dem)

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT_FILE, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(packed, fh, ensure_ascii=False, separators=(",", ":"))

    size_mb = OUT_FILE.stat().st_size / (1024 * 1024)
    print(f"Saved {OUT_FILE} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
