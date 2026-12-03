"""
AeroRoute Samsun — Graf Tabanlı Sağlıklı Rota ve Maruziyet Hesaplama Motoru.

Samsun (Kurupelit / OMÜ -> Atakum -> İlkadım -> Canik -> Tekkeköy) gerçek
coğrafi koordinatlı çok koridorlu yol ağı grafı, Ters Mesafe Ağırlıklı
Enterpolasyon (IDW), rüzgâr dağıtım modeli, solunum hacmi bazlı eğim cezası
ve çok kriterli Dijkstra/A* algoritması ile 3 rota alternatifi üretir.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import networkx as nx
import numpy as np

from data_provider import aqi_category, compute_eu_aqi

# Samsun Popüler Başlangıç / Varış Noktaları (Dropdown & Hızlı Seçim)
SAMSUN_LANDMARKS: List[Dict[str, Any]] = [
    {
        "id": "atakum_sahil",
        "name": "Atakum Sahil (Çobanlı İskelesi)",
        "district": "Atakum",
        "node_id": "sahil_cobanli",
        "lat": 41.3395,
        "lon": 36.2650,
    },
    {
        "id": "kurupelit_marina",
        "name": "Kurupelit Marina",
        "district": "Atakum",
        "node_id": "sahil_kurupelit",
        "lat": 41.3755,
        "lon": 36.2245,
    },
    {
        "id": "omu_kampus",
        "name": "Ondokuz Mayıs Üniversitesi (OMÜ)",
        "district": "Atakum",
        "node_id": "omu_kampus",
        "lat": 41.3660,
        "lon": 36.2015,
    },
    {
        "id": "cumhuriyet_meydani",
        "name": "Cumhuriyet Meydanı",
        "district": "İlkadım",
        "node_id": "cumhuriyet_meydani",
        "lat": 41.2915,
        "lon": 36.3335,
    },
    {
        "id": "gazi_caddesi",
        "name": "İlkadım Gazi Caddesi",
        "district": "İlkadım",
        "node_id": "gazi_caddesi",
        "lat": 41.2895,
        "lon": 36.3300,
    },
    {
        "id": "batipark",
        "name": "Batıpark",
        "district": "İlkadım",
        "node_id": "sahil_batipark",
        "lat": 41.3055,
        "lon": 36.3130,
    },
    {
        "id": "dogupark",
        "name": "Doğupark (Bandırma Vapuru)",
        "district": "Canik",
        "node_id": "sahil_dogupark",
        "lat": 41.2775,
        "lon": 36.3565,
    },
    {
        "id": "tekkekoy",
        "name": "Tekkeköy Merkez",
        "district": "Tekkeköy",
        "node_id": "tekkekoy_merkez",
        "lat": 41.2125,
        "lon": 36.4590,
    },
]

# Sağlık Profilleri (Ağırlık Katsayıları)
HEALTH_PROFILES: Dict[str, Dict[str, Any]] = {
    "standard": {
        "id": "standard",
        "label": "Standart Birey",
        "description": "Süre odaklı, dengeli kirlilik koruması",
        "w_aqi": 0.90,
        "w_traffic": 0.85,
        "w_slope": 0.55,
        "w_wind": 0.35,
        "ventilation_mult": 1.0,
    },
    "sensitive": {
        "id": "sensitive",
        "label": "Hassas Grup (Astım / KOAH / Kalp)",
        "description": "Hava kalitesi ve trafik maruziyeti 2.5x cezalandırılır",
        "w_aqi": 2.25,      # 2.5x Standart
        "w_traffic": 2.15,  # 2.5x Standart
        "w_slope": 0.95,
        "w_wind": 0.50,
        "ventilation_mult": 0.95,
    },
    "athlete": {
        "id": "athlete",
        "label": "Aktif Spor / Koşu / Bisiklet",
        "description": "Yüksek solunum hacmi nedeniyle trafik ve eğim maksimum cezalandırılır",
        "w_aqi": 1.75,
        "w_traffic": 2.45,
        "w_slope": 1.95,
        "w_wind": 0.48,
        "ventilation_mult": 1.45,
    },
}

# Samsun Yol Ağı Düğümleri: (id, ad, lat, lon, rakım_m, bölge)
RAW_NODES: List[Tuple[str, str, float, float, float, str]] = [
    # --- 1. SAHİL KORİDORU (Adnan Menderes Blv. / Batıpark / Sevgi Gölü / Doğupark / Yeşil Hat) ---
    ("sahil_kurupelit", "Kurupelit Marina", 41.3755, 36.2245, 2.0, "Atakum"),
    ("sahil_korfez", "Körfez Sahil Yolu", 41.3605, 36.2420, 2.0, "Atakum"),
    ("sahil_yali", "Atakent Sahil Parkı", 41.3495, 36.2545, 2.0, "Atakum"),
    ("sahil_cobanli", "Atakum Sahil (Çobanlı İskelesi)", 41.3395, 36.2650, 2.0, "Atakum"),
    ("sahil_omurevleri", "Ömürevleri Sahil", 41.3270, 36.2785, 2.0, "Atakum"),
    ("sahil_turkis", "Türkiş Sahil Yolu", 41.3198, 36.2882, 2.0, "Atakum"),
    ("sahil_denizevleri", "Denizevleri Sahil", 41.3132, 36.2980, 2.0, "Atakum"),
    ("sahil_batipark", "Batıpark", 41.3055, 36.3130, 3.0, "İlkadım"),
    ("sahil_fener", "Fener Plajı / Baruthane Sahil", 41.3008, 36.3252, 3.0, "İlkadım"),
    ("sahil_sevgigolu", "Sevgi Gölü / Liman Parkı", 41.2952, 36.3372, 3.0, "İlkadım"),
    ("sahil_tutun", "Tütün İskelesi / Kurtuluş Yolu", 41.2888, 36.3422, 3.0, "İlkadım"),
    ("sahil_dogupark", "Doğupark (Bandırma Vapuru)", 41.2775, 36.3565, 3.0, "Canik"),
    ("sahil_mert", "Mert Irmağı Sahil Köprüsü", 41.2738, 36.3620, 3.0, "Canik"),
    ("sahil_maviisik", "Canik Sahil / Mavi Işıklar", 41.2665, 36.3735, 3.0, "Canik"),
    ("sahil_kirazlik", "Kirazlık Sahil Koridoru", 41.2512, 36.4040, 3.0, "Tekkeköy"),
    ("sahil_stadyum", "19 Mayıs Stadyumu Sahil Hattı", 41.2315, 36.4475, 5.0, "Tekkeköy"),

    # --- 2. ANA ARTER (Atatürk Bulvarı — Yüksek Trafik, Direkt Hat) ---
    ("ataturk_kurupelit", "Atatürk Blv. — Kurupelit", 41.3692, 36.2192, 16.0, "Atakum"),
    ("ataturk_korfez", "Atatürk Blv. — Körfez", 41.3562, 36.2372, 13.0, "Atakum"),
    ("ataturk_atakent", "Atatürk Blv. — Atakent", 41.3458, 36.2500, 14.0, "Atakum"),
    ("ataturk_cobanli", "Atatürk Blv. — Çobanlı", 41.3365, 36.2610, 14.0, "Atakum"),
    ("ataturk_omurevleri", "Atatürk Blv. — Ömürevleri", 41.3238, 36.2738, 13.0, "Atakum"),
    ("ataturk_turkis", "Atatürk Blv. — Türkiş", 41.3160, 36.2830, 11.0, "Atakum"),
    ("ataturk_denizevleri", "Atatürk Blv. — Denizevleri", 41.3095, 36.2925, 10.0, "Atakum"),
    ("ataturk_karayollari", "Atatürk Blv. — Karayolları", 41.2982, 36.3178, 9.0, "İlkadım"),
    ("cumhuriyet_meydani", "Cumhuriyet Meydanı", 41.2915, 36.3335, 6.0, "İlkadım"),
    ("ataturk_gar", "Atatürk Blv. — Gar Kavşağı", 41.2832, 36.3422, 8.0, "İlkadım"),
    ("ataturk_piazza", "Atatürk Blv. — Piazza / Canik", 41.2712, 36.3538, 8.0, "Canik"),
    ("ataturk_gulsan", "Atatürk Blv. — Gülsan / Sanayi", 41.2618, 36.3652, 9.0, "Canik"),
    ("ataturk_kirazlik", "Atatürk Blv. — Kirazlık", 41.2440, 36.3982, 11.0, "Tekkeköy"),
    ("ataturk_osb", "Atatürk Blv. — Organize Sanayi", 41.2325, 36.4255, 13.0, "Tekkeköy"),
    ("tekkekoy_kavsak", "Tekkeköy Kavşağı", 41.2210, 36.4530, 14.0, "Tekkeköy"),
    ("tekkekoy_merkez", "Tekkeköy Merkez", 41.2125, 36.4590, 19.0, "Tekkeköy"),

    # --- 3. ORTA PARALEL / ARA SOKAKLAR / ÜST BULVARLAR (İsmet İnönü Blv., OMÜ, Gazi Cd., 100. Yıl Blv.) ---
    ("omu_kampus", "Ondokuz Mayıs Üniversitesi (OMÜ)", 41.3660, 36.2015, 165.0, "Atakum"),
    ("omu_giris", "OMÜ Alt Kapı / Tıp Kavşağı", 41.3672, 36.2125, 78.0, "Atakum"),
    ("inonu_kurupelit", "İsmet İnönü Blv. — Kurupelit", 41.3615, 36.2240, 48.0, "Atakum"),
    ("inonu_korfez", "İsmet İnönü Blv. — Körfez", 41.3512, 36.2355, 42.0, "Atakum"),
    ("inonu_atakent", "İsmet İnönü Blv. — Atakent", 41.3418, 36.2470, 38.0, "Atakum"),
    ("inonu_yenimahalle", "İsmet İnönü Blv. — Yeni Mahalle", 41.3328, 36.2562, 35.0, "Atakum"),
    ("inonu_mimarsinan", "İsmet İnönü Blv. — Mimar Sinan", 41.3198, 36.2692, 33.0, "Atakum"),
    ("inonu_esenevler", "Esenevler / Cağaloğlu Ara Cadde", 41.3118, 36.2795, 36.0, "Atakum"),
    ("inonu_cumhuriyet", "Atakum Cumhuriyet Mah. Ara Yol", 41.3048, 36.2895, 28.0, "Atakum"),
    ("kalkanci_amisos", "Kalkancı / Amisos Tepesi Yolu", 41.3005, 36.3065, 66.0, "İlkadım"),
    ("baruthane_ust", "Baruthane / Derebahçe Ara Cadde", 41.2942, 36.3185, 34.0, "İlkadım"),
    ("gazi_caddesi", "İlkadım Gazi Caddesi", 41.2895, 36.3300, 15.0, "İlkadım"),
    ("istiklal_ciftlik", "İstiklal Caddesi (Çiftlik)", 41.2874, 36.3258, 26.0, "İlkadım"),
    ("yuzuncuyil_bati", "100. Yıl Bulvarı — Kılıçdede", 41.2855, 36.3208, 38.0, "İlkadım"),
    ("yuzuncuyil_orta", "100. Yıl Bulvarı — Saathane", 41.2862, 36.3328, 22.0, "İlkadım"),
    ("yuzuncuyil_dogu", "100. Yıl Bulvarı — Fuar", 41.2818, 36.3410, 12.0, "İlkadım"),
    ("canik_karsiyaka", "Canik Karşıyaka / Belediye", 41.2662, 36.3485, 32.0, "Canik"),
    ("canik_kuzeyyildizi", "Canik Kuzey Yıldızı Ara Yol", 41.2580, 36.3740, 26.0, "Canik"),
    ("tekkekoy_ic_yol", "Çiftlikköy — Tekkeköy İç Bağlantı", 41.2245, 36.4325, 25.0, "Tekkeköy"),
]

# Yol Segmentleri: (u, v, yol_adı, yol_tipi, baz_trafik)
# yol_tipi: 'coastal_green' | 'residential' | 'collector' | 'arterial' | 'industrial'
RAW_EDGES: List[Tuple[str, str, str, str, float]] = [
    # --- Sahil Koridoru (Düşük trafik, yüksek rüzgâr dağıtımı, bisiklet/yaya dostu) ---
    ("sahil_kurupelit", "sahil_korfez", "Adnan Menderes Sahil Yolu", "coastal_green", 0.10),
    ("sahil_korfez", "sahil_yali", "Adnan Menderes Sahil Yolu", "coastal_green", 0.11),
    ("sahil_yali", "sahil_cobanli", "Adnan Menderes Sahil Yolu", "coastal_green", 0.12),
    ("sahil_cobanli", "sahil_omurevleri", "Adnan Menderes Sahil Yolu", "coastal_green", 0.13),
    ("sahil_omurevleri", "sahil_turkis", "Adnan Menderes Sahil Yolu", "coastal_green", 0.14),
    ("sahil_turkis", "sahil_denizevleri", "Adnan Menderes Sahil Yolu", "coastal_green", 0.14),
    ("sahil_denizevleri", "sahil_batipark", "Batıpark Sahil Bisiklet Yolu", "coastal_green", 0.10),
    ("sahil_batipark", "sahil_fener", "Batıpark — Fener Sahil Yolu", "coastal_green", 0.12),
    ("sahil_fener", "sahil_sevgigolu", "Liman Parkı — Sevgi Gölü Yolu", "coastal_green", 0.14),
    ("sahil_sevgigolu", "sahil_tutun", "Kurtuluş Yolu Sahil Şeridi", "coastal_green", 0.16),
    ("sahil_tutun", "sahil_dogupark", "Doğupark Sahil Yürüyüş Yolu", "coastal_green", 0.11),
    ("sahil_dogupark", "sahil_mert", "Doğupark — Mert Irmağı Köprüsü", "coastal_green", 0.12),
    ("sahil_mert", "sahil_maviisik", "Canik Sahil Parkı Yolu", "coastal_green", 0.14),
    ("sahil_maviisik", "sahil_kirazlik", "Mavi Işıklar — Kirazlık Sahil Hattı", "coastal_green", 0.18),
    ("sahil_kirazlik", "sahil_stadyum", "Tekkeköy Sahil Yeşil Koridoru", "coastal_green", 0.20),
    ("sahil_stadyum", "tekkekoy_kavsak", "Stadyum Bulvarı", "collector", 0.35),

    # --- Ana Arter: Atatürk Bulvarı (Hızlı & düz ama yüksek trafik emisyonu) ---
    ("ataturk_kurupelit", "ataturk_korfez", "Atatürk Bulvarı", "arterial", 0.78),
    ("ataturk_korfez", "ataturk_atakent", "Atatürk Bulvarı", "arterial", 0.80),
    ("ataturk_atakent", "ataturk_cobanli", "Atatürk Bulvarı", "arterial", 0.84),
    ("ataturk_cobanli", "ataturk_omurevleri", "Atatürk Bulvarı", "arterial", 0.86),
    ("ataturk_omurevleri", "ataturk_turkis", "Atatürk Bulvarı", "arterial", 0.88),
    ("ataturk_turkis", "ataturk_denizevleri", "Atatürk Bulvarı", "arterial", 0.87),
    ("ataturk_denizevleri", "ataturk_karayollari", "Atatürk Bulvarı", "arterial", 0.90),
    ("ataturk_karayollari", "cumhuriyet_meydani", "Atatürk Bulvarı", "arterial", 0.94),
    ("cumhuriyet_meydani", "ataturk_gar", "Atatürk Bulvarı", "arterial", 0.92),
    ("ataturk_gar", "ataturk_piazza", "Atatürk Bulvarı", "arterial", 0.91),
    ("ataturk_piazza", "ataturk_gulsan", "Atatürk Bulvarı (Sanayi)", "industrial", 0.94),
    ("ataturk_gulsan", "ataturk_kirazlik", "Atatürk Bulvarı — Kirazlık", "industrial", 0.95),
    ("ataturk_kirazlik", "ataturk_osb", "Samsun-Ordu Karayolu (OSB)", "industrial", 0.96),
    ("ataturk_osb", "tekkekoy_kavsak", "Samsun-Ordu Karayolu", "industrial", 0.92),
    ("tekkekoy_kavsak", "tekkekoy_merkez", "Tekkeköy Cumhuriyet Caddesi", "collector", 0.62),

    # --- Orta / Üst Paralel Koridor: OMÜ -> İsmet İnönü Blv. -> Gazi Cd. -> 100. Yıl Blv. ---
    ("omu_kampus", "omu_giris", "OMÜ Kampüs Yolu", "collector", 0.42),
    ("omu_kampus", "inonu_kurupelit", "OMÜ — Kurupelit Yaya İnişi", "residential", 0.22),
    ("omu_giris", "ataturk_kurupelit", "OMÜ Kavşağı Bağlantısı", "arterial", 0.72),
    ("omu_giris", "inonu_kurupelit", "Kurupelit Üst Bağlantısı", "collector", 0.40),
    ("inonu_kurupelit", "inonu_korfez", "İsmet İnönü Bulvarı", "collector", 0.44),
    ("inonu_korfez", "inonu_atakent", "İsmet İnönü Bulvarı", "collector", 0.46),
    ("inonu_atakent", "inonu_yenimahalle", "İsmet İnönü Bulvarı", "collector", 0.48),
    ("inonu_yenimahalle", "inonu_mimarsinan", "İsmet İnönü Bulvarı", "collector", 0.46),
    ("inonu_mimarsinan", "inonu_esenevler", "İsmet İnönü Bulvarı", "collector", 0.45),
    ("inonu_esenevler", "inonu_cumhuriyet", "Cağaloğlu — Cumhuriyet Ara Yolu", "residential", 0.30),
    ("inonu_cumhuriyet", "kalkanci_amisos", "Kalkancı — Amisos Tepesi Yolu", "residential", 0.28),
    ("kalkanci_amisos", "baruthane_ust", "Baruthane Tepesi Bağlantısı", "residential", 0.32),
    ("baruthane_ust", "yuzuncuyil_bati", "Kılıçdede Bağlantı Caddesi", "collector", 0.55),
    ("baruthane_ust", "istiklal_ciftlik", "Derebahçe — Çiftlik Ara Sokağı", "residential", 0.28),
    ("baruthane_ust", "gazi_caddesi", "Kale Mahallesi Ara Sokakları", "residential", 0.24),
    ("gazi_caddesi", "cumhuriyet_meydani", "Gazi Caddesi (Yaya Bölgesi)", "coastal_green", 0.16),
    ("gazi_caddesi", "istiklal_ciftlik", "İstiklal — Gazi Bağlantısı", "residential", 0.25),
    ("gazi_caddesi", "yuzuncuyil_orta", "Mecidiye Geçidi", "residential", 0.30),
    ("istiklal_ciftlik", "yuzuncuyil_bati", "Çiftlik — 100. Yıl Bağlantısı", "collector", 0.58),
    ("yuzuncuyil_bati", "yuzuncuyil_orta", "100. Yıl Bulvarı", "arterial", 0.89),
    ("yuzuncuyil_orta", "yuzuncuyil_dogu", "100. Yıl Bulvarı", "arterial", 0.88),
    ("yuzuncuyil_dogu", "ataturk_gar", "Fuar — Gar Bağlantısı", "arterial", 0.82),
    ("yuzuncuyil_dogu", "canik_karsiyaka", "Kılıçdede — Karşıyaka Caddesi", "collector", 0.52),
    ("canik_karsiyaka", "ataturk_piazza", "Canik Belediye Caddesi", "collector", 0.56),
    ("canik_karsiyaka", "canik_kuzeyyildizi", "Canik İç Ara Yol", "residential", 0.30),
    ("canik_kuzeyyildizi", "ataturk_gulsan", "Gülsan Yan Bağlantı", "collector", 0.58),
    ("canik_kuzeyyildizi", "tekkekoy_ic_yol", "Canik — Çiftlikköy Yeşil İç Yol", "residential", 0.26),
    ("tekkekoy_ic_yol", "tekkekoy_merkez", "Tekkeköy İç Mahalle Yolu", "residential", 0.28),
    ("tekkekoy_ic_yol", "ataturk_osb", "OSB Yan Bağlantı", "collector", 0.54),

    # --- Dikey Bağlantılar (Sahil <-> Atatürk Blv. <-> İsmet İnönü Blv.) ---
    ("sahil_kurupelit", "ataturk_kurupelit", "Kurupelit Marina Caddesi", "residential", 0.26),
    ("sahil_korfez", "ataturk_korfez", "Körfez 5001. Sokak", "residential", 0.24),
    ("ataturk_korfez", "inonu_korfez", "Körfez Ara Caddesi", "residential", 0.32),
    ("sahil_yali", "ataturk_atakent", "Atakent 3161. Sokak", "residential", 0.25),
    ("ataturk_atakent", "inonu_atakent", "Atakent Bulvarı", "collector", 0.42),
    ("sahil_cobanli", "ataturk_cobanli", "Çobanlı İskelesi Caddesi", "residential", 0.28),
    ("ataturk_cobanli", "inonu_yenimahalle", "Atatürk — Yeni Mahalle Caddesi", "collector", 0.44),
    ("sahil_omurevleri", "ataturk_omurevleri", "Ömürevleri Bağlantı Sokağı", "residential", 0.26),
    ("ataturk_omurevleri", "inonu_mimarsinan", "Mimar Sinan Caddesi", "collector", 0.45),
    ("sahil_turkis", "ataturk_turkis", "Türkiş Ara Sokağı", "residential", 0.28),
    ("ataturk_turkis", "inonu_esenevler", "Esenevler Bağlantısı", "collector", 0.46),
    ("sahil_denizevleri", "ataturk_denizevleri", "Denizevleri Caddesi", "residential", 0.26),
    ("ataturk_denizevleri", "inonu_cumhuriyet", "Denizevleri Üst Sokağı", "residential", 0.30),
    ("sahil_batipark", "ataturk_karayollari", "Batıpark Köprü Bağlantısı", "collector", 0.42),
    ("sahil_batipark", "kalkanci_amisos", "Amisos Teleferik / Park Yokuşu", "residential", 0.20),
    ("ataturk_karayollari", "baruthane_ust", "Baruthane Caddesi", "collector", 0.48),
    ("sahil_fener", "ataturk_karayollari", "Fener Plajı Üst Geçidi", "residential", 0.26),
    ("sahil_fener", "cumhuriyet_meydani", "Liman — Cumhuriyet Yaya Bağlantısı", "residential", 0.24),
    ("sahil_sevgigolu", "cumhuriyet_meydani", "Cumhuriyet — Sahil Alt Geçidi", "coastal_green", 0.18),
    ("sahil_tutun", "cumhuriyet_meydani", "Tütün İskelesi — Meydan Yolu", "coastal_green", 0.20),
    ("sahil_tutun", "ataturk_gar", "Gar — Tütün İskelesi Bağlantısı", "collector", 0.44),
    ("sahil_dogupark", "ataturk_piazza", "Doğupark — Piazza Üst Geçidi", "collector", 0.38),
    ("sahil_mert", "ataturk_gulsan", "Mert Irmağı Yan Yolu", "collector", 0.44),
    ("sahil_maviisik", "canik_kuzeyyildizi", "Mavi Işıklar Bağlantısı", "residential", 0.28),
    ("sahil_kirazlik", "ataturk_kirazlik", "Kirazlık Liman Yolu", "collector", 0.50),
    ("sahil_stadyum", "tekkekoy_merkez", "Stadyum — Tekkeköy Ara Yolu", "residential", 0.26),
]

ROAD_TYPE_CONFIG: Dict[str, Dict[str, float]] = {
    "coastal_green": {
        "walk_kmh": 4.9,
        "bike_kmh": 17.5,
        "openness": 0.95,      # Açık sahil: rüzgâr kirliliği çok iyi dağıtır
        "micro_pm_bump": -2.5, # Yeşil/kıyı tamponu
        "micro_no2_bump": -6.0,
    },
    "residential": {
        "walk_kmh": 4.6,
        "bike_kmh": 14.5,
        "openness": 0.60,
        "micro_pm_bump": 0.5,
        "micro_no2_bump": 1.0,
    },
    "collector": {
        "walk_kmh": 4.8,
        "bike_kmh": 16.0,
        "openness": 0.55,
        "micro_pm_bump": 3.5,
        "micro_no2_bump": 9.0,
    },
    "arterial": {
        "walk_kmh": 5.3,       # Düz ve kesintisiz ana hat (klasik navigasyon için en hızlı)
        "bike_kmh": 19.5,
        "openness": 0.40,      # Kanyon etkisi & egzoz yakınlığı
        "micro_pm_bump": 10.5,
        "micro_no2_bump": 24.0,
    },
    "industrial": {
        "walk_kmh": 5.2,
        "bike_kmh": 19.0,
        "openness": 0.35,
        "micro_pm_bump": 16.0,
        "micro_no2_bump": 30.0,
    },
}


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """İki GPS koordinatı arasındaki mesafeyi metre cinsinden hesaplar."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def idw_interpolate(
    lat: float,
    lon: float,
    stations: List[Dict[str, Any]],
    power: float = 2.0,
) -> Dict[str, float]:
    """
    Ters Mesafe Ağırlıklı Enterpolasyon (IDW - Inverse Distance Weighting).
    Verilen koordinattaki yerel PM2.5, PM10, NO2, rüzgâr hızı ve yönünü hesaplar.
    """
    dists = np.array(
        [max(80.0, haversine_m(lat, lon, s["lat"], s["lon"])) for s in stations],
        dtype=np.float64,
    )
    weights = 1.0 / (dists ** power)
    weights /= np.sum(weights)

    pm25 = float(np.sum(weights * np.array([s["pm25"] for s in stations])))
    pm10 = float(np.sum(weights * np.array([s["pm10"] for s in stations])))
    no2 = float(np.sum(weights * np.array([s["no2"] for s in stations])))
    wind_speed = float(np.sum(weights * np.array([s["wind_speed"] for s in stations])))

    # Rüzgâr yönü için vektörel ortalama
    rads = np.radians([s["wind_direction"] for s in stations])
    sin_avg = float(np.sum(weights * np.sin(rads)))
    cos_avg = float(np.sum(weights * np.cos(rads)))
    wind_dir = (math.degrees(math.atan2(sin_avg, cos_avg)) + 360.0) % 360.0

    return {
        "pm25": pm25,
        "pm10": pm10,
        "no2": no2,
        "wind_speed": wind_speed,
        "wind_direction": wind_dir,
    }


class SamsunGraphEngine:
    """Samsun çok koridorlu yol ağı grafı ve bilimsel maruziyet rota hesaplayıcısı."""

    def __init__(self) -> None:
        self.graph = nx.DiGraph()
        self._build_graph()

    def _build_graph(self) -> None:
        for nid, name, lat, lon, elev, district in RAW_NODES:
            self.graph.add_node(
                nid,
                id=nid,
                name=name,
                lat=lat,
                lon=lon,
                elevation=elev,
                district=district,
            )

        for u, v, road_name, road_type, base_traffic in RAW_EDGES:
            nu = self.graph.nodes[u]
            nv = self.graph.nodes[v]
            # Gerçek yol kıvrım katsayısı (1.08x kuş uçuşu)
            straight_m = haversine_m(nu["lat"], nu["lon"], nv["lat"], nv["lon"])
            curvature = 1.04 if road_type in ("arterial", "industrial") else 1.10
            dist_m = round(straight_m * curvature, 1)

            # Çift yönlü kenar ekle (eğim yönüne göre + veya - olur)
            for src, dst in ((u, v), (v, u)):
                ns = self.graph.nodes[src]
                nd = self.graph.nodes[dst]
                elev_diff = nd["elevation"] - ns["elevation"]
                slope_pct = (elev_diff / max(dist_m, 1.0)) * 100.0
                self.graph.add_edge(
                    src,
                    dst,
                    road_name=road_name,
                    road_type=road_type,
                    base_traffic=base_traffic,
                    distance_m=dist_m,
                    elev_diff=elev_diff,
                    slope_pct=slope_pct,
                )

    def find_nearest_node(self, lat: float, lon: float) -> Tuple[str, float]:
        """Verilen GPS koordinatına en yakın graf düğümünü ve mesafesini (m) döner."""
        best_id = ""
        best_dist = float("inf")
        for nid, data in self.graph.nodes(data=True):
            d = haversine_m(lat, lon, data["lat"], data["lon"])
            if d < best_dist:
                best_dist = d
                best_id = nid
        return best_id, best_dist

    def _evaluate_edge(
        self,
        u: str,
        v: str,
        edge_data: Dict[str, Any],
        stations: List[Dict[str, Any]],
        traffic_multiplier: float,
        mode: str,
        profile_cfg: Dict[str, Any],
    ) -> Dict[str, float]:
        """
        Tek bir yol segmenti (e) için yerel kirlilik, solunum hacmi, rüzgâr dağıtımı,
        geçiş süresi ve solunan kirletici yükünü hesaplar.
        """
        nu = self.graph.nodes[u]
        nv = self.graph.nodes[v]
        mid_lat = (nu["lat"] + nv["lat"]) * 0.5
        mid_lon = (nu["lon"] + nv["lon"]) * 0.5

        road_type = edge_data["road_type"]
        rcfg = ROAD_TYPE_CONFIG[road_type]
        dist_m = edge_data["distance_m"]
        slope_pct = edge_data["slope_pct"]
        uphill_pct = max(0.0, slope_pct)

        # 1) Geçiş Süresi T_e (saniye) — yokuş çıkışında hız doğal olarak düşer
        base_speed_kmh = rcfg["bike_kmh"] if mode == "bike" else rcfg["walk_kmh"]
        slope_slowdown = 1.0 + (0.09 if mode == "bike" else 0.065) * uphill_pct
        eff_speed_mps = (base_speed_kmh / slope_slowdown) / 3.6
        travel_time_s = dist_m / max(0.6, eff_speed_mps)

        # 2) IDW Enterpolasyon + Mikro-Ölçek Yol Emisyonu
        env = idw_interpolate(mid_lat, mid_lon, stations)
        traffic_eff = min(1.0, edge_data["base_traffic"] * traffic_multiplier)

        # Trafik yoğunluğuna ve yol tipine bağlı yerel mikro-ölçek kirlilik artışı
        local_pm25 = max(
            4.0,
            env["pm25"] + rcfg["micro_pm_bump"] * (0.65 + 0.55 * traffic_eff),
        )
        local_pm10 = max(
            8.0,
            env["pm10"] + rcfg["micro_pm_bump"] * 1.45 * (0.65 + 0.55 * traffic_eff),
        )
        local_no2 = max(
            5.0,
            env["no2"] + rcfg["micro_no2_bump"] * (0.55 + 0.70 * traffic_eff),
        )

        # 3) Rüzgâr Dağıtım Katsayısı (Karadeniz'den gelen rüzgâr açık sahil yollarını daha iyi temizler)
        wind_speed = env["wind_speed"]
        wind_dir = env["wind_direction"]
        # Karadeniz Samsun'un kuzeydoğusundadır (~35°-45°). Onshore rüzgâr bonusu:
        onshore_alignment = max(0.0, math.cos(math.radians(wind_dir - 38.0)))
        wind_dispersion = min(
            1.0,
            (wind_speed / 30.0) * rcfg["openness"] * (0.75 + 0.45 * onshore_alignment),
        )
        # Sahilde güçlü Poyraz mikro PM2.5 ve NO2'yi fiziksel olarak seyreltir
        dispersion_relief = 1.0 - 0.24 * wind_dispersion
        local_pm25 = max(3.5, local_pm25 * dispersion_relief)
        local_no2 = max(4.5, local_no2 * dispersion_relief)

        local_aqi = compute_eu_aqi(local_pm25, local_pm10, local_no2)
        aqi_norm = min(1.8, local_aqi / 100.0)

        # 4) Solunum Hacmi (Dakika Ventilasyonu V_solunum, L/dk)
        # Yürüyüş: ~22 L/dk, Bisiklet: ~42 L/dk, Yokuş çıkışında solunum hızı artar
        base_vent_lpm = (42.0 if mode == "bike" else 22.0) * profile_cfg["ventilation_mult"]
        vent_slope_factor = 1.0 + (0.11 if mode == "bike" else 0.085) * uphill_pct
        ventilation_lpm = base_vent_lpm * vent_slope_factor
        v_solunum_norm = ventilation_lpm / 22.0  # Normalize edilmiş solunum faktörü

        # 5) Segment Boyunca Solunan Kirletici Yükü (µg)
        # PM2.5 (µg/m³) + ağırlıklandırılmış NO2 eşdeğeri (0.35x) * solunan hava hacmi (m³)
        inhaled_air_m3 = (ventilation_lpm / 1000.0) * (travel_time_s / 60.0)
        inhaled_pm25_ug = local_pm25 * inhaled_air_m3
        inhaled_total_ug = (local_pm25 + 0.35 * local_no2) * inhaled_air_m3

        # 6) Bilimsel Maliyet Formülü:
        # C_e = T_e * (1 + w_aqi*AQI_norm + w_traffic*Trafik_e + w_slope*Eğim_e*V_solunum - w_wind*RüzgarDağıtım_e)
        slope_norm = uphill_pct / 8.0
        cost_multiplier = max(
            0.30,
            1.0
            + profile_cfg["w_aqi"] * aqi_norm
            + profile_cfg["w_traffic"] * traffic_eff
            + profile_cfg["w_slope"] * slope_norm * v_solunum_norm
            - profile_cfg["w_wind"] * wind_dispersion,
        )
        balanced_cost = travel_time_s * cost_multiplier

        # En Temiz Rota maliyeti: süre yerine solunan kirletici ve sağlık riskini baskın kılar
        clean_multiplier = max(
            0.25,
            0.45
            + (profile_cfg["w_aqi"] * 2.8) * aqi_norm
            + (profile_cfg["w_traffic"] * 3.2) * traffic_eff
            + (profile_cfg["w_slope"] * 1.15) * slope_norm * v_solunum_norm
            - (profile_cfg["w_wind"] * 1.1) * wind_dispersion,
        )
        clean_cost = travel_time_s * clean_multiplier

        return {
            "distance_m": dist_m,
            "travel_time_s": travel_time_s,
            "local_pm25": local_pm25,
            "local_pm10": local_pm10,
            "local_no2": local_no2,
            "local_aqi": float(local_aqi),
            "aqi_norm": aqi_norm,
            "traffic_eff": traffic_eff,
            "slope_pct": slope_pct,
            "uphill_pct": uphill_pct,
            "wind_dispersion": wind_dispersion,
            "ventilation_lpm": ventilation_lpm,
            "inhaled_pm25_ug": inhaled_pm25_ug,
            "inhaled_total_ug": inhaled_total_ug,
            "balanced_cost": balanced_cost,
            "clean_cost": clean_cost,
        }

    def _build_route_summary(
        self,
        route_key: str,
        title: str,
        subtitle: str,
        color: str,
        dashed: bool,
        node_path: List[str],
        eval_map: Dict[Tuple[str, str], Dict[str, float]],
        custom_start: Optional[Tuple[float, float]] = None,
        custom_end: Optional[Tuple[float, float]] = None,
    ) -> Dict[str, Any]:
        """Düğüm listesinden harita geometrisi, sağlık karnesi ve km bazlı profil verisi oluşturur."""
        total_dist_m = 0.0
        total_time_s = 0.0
        weighted_pm25_sum = 0.0
        weighted_no2_sum = 0.0
        weighted_aqi_sum = 0.0
        weighted_traffic_sum = 0.0
        total_inhaled_pm25_ug = 0.0
        total_inhaled_total_ug = 0.0
        total_elev_gain = 0.0

        segments: List[Dict[str, Any]] = []
        coordinates: List[List[float]] = []
        profile_points: List[Dict[str, Any]] = []
        road_names_seen: List[str] = []

        if custom_start is not None:
            coordinates.append([round(custom_start[0], 5), round(custom_start[1], 5)])

        first_node = self.graph.nodes[node_path[0]]
        coordinates.append([first_node["lat"], first_node["lon"]])

        # Başlangıç profil noktası
        if len(node_path) >= 2:
            first_ev = eval_map[(node_path[0], node_path[1])]
            first_road = self.graph.edges[node_path[0], node_path[1]]["road_name"]
            profile_points.append(
                {
                    "dist_km": 0.0,
                    "pm25": round(first_ev["local_pm25"], 1),
                    "aqi": int(round(first_ev["local_aqi"])),
                    "elevation": round(first_node["elevation"], 1),
                    "traffic": int(round(first_ev["traffic_eff"] * 100)),
                    "road_name": first_road,
                }
            )
        else:
            profile_points.append(
                {
                    "dist_km": 0.0,
                    "pm25": 12.0,
                    "aqi": 28,
                    "elevation": round(first_node["elevation"], 1),
                    "traffic": 15,
                    "road_name": first_node["name"],
                }
            )

        for i in range(len(node_path) - 1):
            u, v = node_path[i], node_path[i + 1]
            nu = self.graph.nodes[u]
            nv = self.graph.nodes[v]
            edata = self.graph.edges[u, v]
            ev = eval_map[(u, v)]

            dist = ev["distance_m"]
            t_s = ev["travel_time_s"]

            total_dist_m += dist
            total_time_s += t_s
            weighted_pm25_sum += ev["local_pm25"] * t_s
            weighted_no2_sum += ev["local_no2"] * t_s
            weighted_aqi_sum += ev["local_aqi"] * t_s
            weighted_traffic_sum += ev["traffic_eff"] * dist
            total_inhaled_pm25_ug += ev["inhaled_pm25_ug"]
            total_inhaled_total_ug += ev["inhaled_total_ug"]

            if edata["elev_diff"] > 0:
                total_elev_gain += edata["elev_diff"]

            if edata["road_name"] not in road_names_seen:
                road_names_seen.append(edata["road_name"])

            seg_aqi = int(round(ev["local_aqi"]))
            seg_cat = aqi_category(seg_aqi)

            segments.append(
                {
                    "from": [nu["lat"], nu["lon"]],
                    "to": [nv["lat"], nv["lon"]],
                    "road_name": edata["road_name"],
                    "road_type": edata["road_type"],
                    "distance_m": round(dist, 0),
                    "pm25": round(ev["local_pm25"], 1),
                    "no2": round(ev["local_no2"], 1),
                    "aqi": seg_aqi,
                    "risk_color": seg_cat["color"],
                    "traffic_pct": int(round(ev["traffic_eff"] * 100)),
                    "slope_pct": round(ev["slope_pct"], 1),
                }
            )

            coordinates.append([nv["lat"], nv["lon"]])
            profile_points.append(
                {
                    "dist_km": round(total_dist_m / 1000.0, 2),
                    "pm25": round(ev["local_pm25"], 1),
                    "aqi": seg_aqi,
                    "elevation": round(nv["elevation"], 1),
                    "traffic": int(round(ev["traffic_eff"] * 100)),
                    "road_name": edata["road_name"],
                }
            )

        if custom_end is not None:
            coordinates.append([round(custom_end[0], 5), round(custom_end[1], 5)])

        avg_pm25 = weighted_pm25_sum / max(total_time_s, 1.0)
        avg_no2 = weighted_no2_sum / max(total_time_s, 1.0)
        avg_aqi = int(round(weighted_aqi_sum / max(total_time_s, 1.0)))
        avg_traffic_pct = int(round((weighted_traffic_sum / max(total_dist_m, 1.0)) * 100.0))
        cat = aqi_category(avg_aqi)

        return {
            "id": route_key,
            "title": title,
            "subtitle": subtitle,
            "color": color,
            "dashed": dashed,
            "distance_km": round(total_dist_m / 1000.0, 2),
            "duration_min": round(total_time_s / 60.0, 1),
            "avg_pm25": round(avg_pm25, 1),
            "avg_no2": round(avg_no2, 1),
            "avg_aqi": avg_aqi,
            "aqi_category": cat["label"],
            "aqi_color": cat["color"],
            "avg_traffic_pct": avg_traffic_pct,
            "elevation_gain_m": int(round(total_elev_gain)),
            "inhaled_pm25_ug": round(total_inhaled_pm25_ug, 2),
            "inhaled_total_ug": round(total_inhaled_total_ug, 1),
            "exposure_reduction_pct": 0.0,  # En hızlı rotaya kıyasla sonra doldurulur
            "corridors": road_names_seen[:5],
            "coordinates": coordinates,
            "segments": segments,
            "profile_points": profile_points,
        }

    def compute_routes(
        self,
        start_lat: float,
        start_lon: float,
        end_lat: float,
        end_lon: float,
        mode: str,
        profile: str,
        env_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Verilen başlangıç-varış, ulaşım modu ve sağlık profili için 3 rota alternatifi üretir."""
        profile_cfg = HEALTH_PROFILES.get(profile, HEALTH_PROFILES["standard"])
        mode = "bike" if mode == "bike" else "walk"
        stations = env_data["stations"]
        traffic_mult = float(env_data.get("traffic_multiplier", 1.0))

        start_node, start_snap_m = self.find_nearest_node(start_lat, start_lon)
        end_node, end_snap_m = self.find_nearest_node(end_lat, end_lon)

        if start_node == end_node:
            # Aynı düğüme denk gelirse en yakın komşuyu hedef seç
            neighbors = list(self.graph.neighbors(start_node))
            if neighbors:
                end_node = neighbors[0]

        # Tüm kenarlar için dinamik maliyet ve maruziyet hesapla
        eval_map: Dict[Tuple[str, str], Dict[str, float]] = {}
        for u, v, edata in self.graph.edges(data=True):
            ev = self._evaluate_edge(u, v, edata, stations, traffic_mult, mode, profile_cfg)
            eval_map[(u, v)] = ev
            self.graph.edges[u, v]["w_fast"] = ev["travel_time_s"]
            self.graph.edges[u, v]["w_balanced"] = ev["balanced_cost"]
            self.graph.edges[u, v]["w_clean"] = ev["clean_cost"]

        # A* heuristic (hızlı en kısa yol için kabul edilebilir mesafe/hız alt sınırı)
        max_speed_mps = (22.0 if mode == "bike" else 6.0) / 3.6

        def heuristic_time(a: str, b: str) -> float:
            na, nb = self.graph.nodes[a], self.graph.nodes[b]
            return haversine_m(na["lat"], na["lon"], nb["lat"], nb["lon"]) / max_speed_mps

        # 1) En Hızlı Rota (Klasik navigasyon)
        fast_path = nx.astar_path(self.graph, start_node, end_node, heuristic=heuristic_time, weight="w_fast")
        fast_edges = set(zip(fast_path[:-1], fast_path[1:]))

        # 2) En Temiz / Sağlıklı Rota (Minimum maruziyet — sahil ve ara sokak öncelikli)
        clean_path = nx.dijkstra_path(self.graph, start_node, end_node, weight="w_clean")
        clean_edges = set(zip(clean_path[:-1], clean_path[1:]))

        # 3) Dengeli Rota (Önerilen) — k-en kısa yol taraması ile hızlı ve temiz rota arasında
        # görsel ve bilimsel olarak gerçekten ayrışan en iyi orta koridoru seç
        for u, v in self.graph.edges():
            ev = eval_map[(u, v)]
            self.graph.edges[u, v]["w_mid"] = (
                ev["travel_time_s"] * 0.62 + ev["balanced_cost"] * 0.38
            )

        def edge_overlap_ratio(path_a: List[str], edges_b: set) -> float:
            edges_a = set(zip(path_a[:-1], path_a[1:]))
            if not edges_a:
                return 1.0
            return len(edges_a & edges_b) / len(edges_a)

        balanced_path = None
        try:
            gen = nx.shortest_simple_paths(self.graph, start_node, end_node, weight="w_mid")
            best_fallback = None
            for idx, cand in enumerate(gen):
                if idx >= 18:
                    break
                if cand == fast_path or cand == clean_path:
                    continue
                ov_fast = edge_overlap_ratio(cand, fast_edges)
                ov_clean = edge_overlap_ratio(cand, clean_edges)
                if best_fallback is None:
                    best_fallback = cand
                # Her iki rotadan da en az %35 ayrışan ilk en iyi dengeli koridoru seç
                if ov_fast <= 0.65 and ov_clean <= 0.65:
                    balanced_path = cand
                    break
            if balanced_path is None:
                balanced_path = best_fallback or nx.dijkstra_path(self.graph, start_node, end_node, weight="w_mid")
        except Exception:
            balanced_path = nx.dijkstra_path(self.graph, start_node, end_node, weight="w_mid")

        # Çok kısa mesafede temiz rota hızlı ile aynıysa bile en düşük PM2.5 alternatifini kontrol et
        if clean_path == fast_path:
            for u, v in self.graph.edges():
                base_w = eval_map[(u, v)]["clean_cost"]
                penalty = 1.55 if (u, v) in fast_edges else 1.0
                self.graph.edges[u, v]["w_clean_div"] = base_w * penalty
            alt_clean = nx.dijkstra_path(self.graph, start_node, end_node, weight="w_clean_div")
            clean_path = alt_clean

        # Temiz rotanın solunan kirletici yükü dengeli rotadan yüksek çıkarsa rollerini hizala
        bal_load = sum(eval_map[(u, v)]["inhaled_total_ug"] for u, v in zip(balanced_path[:-1], balanced_path[1:]))
        cln_load = sum(eval_map[(u, v)]["inhaled_total_ug"] for u, v in zip(clean_path[:-1], clean_path[1:]))
        if bal_load < cln_load:
            balanced_path, clean_path = clean_path, balanced_path

        custom_start = (start_lat, start_lon) if start_snap_m > 120 else None
        custom_end = (end_lat, end_lon) if end_snap_m > 120 else None

        route_fast = self._build_route_summary(
            route_key="fastest",
            title="En Hızlı Rota",
            subtitle="Klasik navigasyon — ana arter odaklı",
            color="#f97316",
            dashed=True,
            node_path=fast_path,
            eval_map=eval_map,
            custom_start=custom_start,
            custom_end=custom_end,
        )
        route_balanced = self._build_route_summary(
            route_key="balanced",
            title="Dengeli Rota (Önerilen)",
            subtitle="Süre ve temiz hava optimizasyonu",
            color="#38bdf8",
            dashed=False,
            node_path=balanced_path,
            eval_map=eval_map,
            custom_start=custom_start,
            custom_end=custom_end,
        )
        route_clean = self._build_route_summary(
            route_key="cleanest",
            title="En Temiz / Sağlıklı Rota",
            subtitle="Minimum kirletici maruziyeti — sahil & yeşil koridor",
            color="#10b981",
            dashed=False,
            node_path=clean_path,
            eval_map=eval_map,
            custom_start=custom_start,
            custom_end=custom_end,
        )

        # En hızlı rotaya kıyasla "% Daha Az Kirletici Maruziyeti" hesapla
        baseline_load = max(0.01, route_fast["inhaled_total_ug"])
        for r in (route_fast, route_balanced, route_clean):
            reduction = ((baseline_load - r["inhaled_total_ug"]) / baseline_load) * 100.0
            r["exposure_reduction_pct"] = round(reduction, 1)

        sn = self.graph.nodes[start_node]
        en = self.graph.nodes[end_node]

        return {
            "meta": {
                "start": {
                    "lat": start_lat,
                    "lon": start_lon,
                    "snapped_node": sn["name"],
                    "district": sn["district"],
                },
                "end": {
                    "lat": end_lat,
                    "lon": end_lon,
                    "snapped_node": en["name"],
                    "district": en["district"],
                },
                "mode": mode,
                "profile": profile_cfg,
                "scenario": env_data.get("scenario", "live"),
                "scenario_label": env_data.get("scenario_label", "Canlı Veri"),
                "data_source": env_data.get("source", ""),
                "updated_at": env_data.get("updated_at", ""),
            },
            "routes": [route_fast, route_balanced, route_clean],
        }

    def get_traffic_layer(self, env_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Harita üzerinde açılıp kapatılabilen Samsun trafik yoğunluğu çizgi katmanını döner."""
        traffic_mult = float(env_data.get("traffic_multiplier", 1.0))
        stations = env_data["stations"]
        seen = set()
        lines: List[Dict[str, Any]] = []

        for u, v, edata in self.graph.edges(data=True):
            pair = tuple(sorted((u, v)))
            if pair in seen:
                continue
            seen.add(pair)

            nu = self.graph.nodes[u]
            nv = self.graph.nodes[v]
            mid_lat = (nu["lat"] + nv["lat"]) * 0.5
            mid_lon = (nu["lon"] + nv["lon"]) * 0.5
            env = idw_interpolate(mid_lat, mid_lon, stations)
            t_eff = min(1.0, edata["base_traffic"] * traffic_mult)

            if t_eff >= 0.72:
                color = "#ef4444"
                level = "Yoğun"
            elif t_eff >= 0.42:
                color = "#f59e0b"
                level = "Orta"
            else:
                color = "#10b981"
                level = "Akıcı / Düşük"

            lines.append(
                {
                    "from": [nu["lat"], nu["lon"]],
                    "to": [nv["lat"], nv["lon"]],
                    "road_name": edata["road_name"],
                    "road_type": edata["road_type"],
                    "traffic_pct": int(round(t_eff * 100)),
                    "level": level,
                    "color": color,
                    "pm25_est": round(env["pm25"] + ROAD_TYPE_CONFIG[edata["road_type"]]["micro_pm_bump"] * t_eff, 1),
                }
            )

        return lines
