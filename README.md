# AeroRoute Samsun — Sağlıklı ve Düşük Maruziyetli Rota Planlama Platformu

Samsun ili (Kurupelit / OMÜ, Atakum, İlkadım, Canik ve Tekkeköy kıyı-şehir hattı) için **gerçek zamanlı hava kalitesi (AQI / PM2.5 / PM10 / NO₂)**, **trafik yoğunluğu**, **topografik eğim** ve **meteorolojik rüzgâr** verilerini birleştirerek en düşük kirletici maruziyetine sahip yaya ve bisiklet rotasını hesaplayan koyu temalı web uygulamasıdır.

## Mimari & Özellikler

- **Backend (FastAPI + NetworkX + NumPy + HTTPX):**
  - Open-Meteo Air Quality ve Weather API'lerine anahtarsız canlı bağlantı + çevrimdışı hibrit Samsun fallback modeli.
  - Samsun'un 5 resmi hava kalitesi istasyonundan (**Atakum, İlkadım, Canik, Tekkeköy, Bafra**) **Ters Mesafe Ağırlıklı Enterpolasyon (IDW)**.
  - Gerçek koordinatlı Samsun çok koridorlu yol ağı grafı (*Adnan Menderes Sahil Yolu, Atatürk Bulvarı, İsmet İnönü Bulvarı, 100. Yıl Bulvarı, Gazi Caddesi, Batıpark, Doğupark, OMÜ, Tekkeköy*).
  - Bilimsel maruziyet maliyet modeli ($C_e$) ve 3 sağlık hassasiyet profili (*Standart*, *Astım/KOAH 2.5×*, *Aktif Spor/Koşu/Bisiklet*).
  - Her sorguda 3 rota alternatifi: **En Hızlı**, **Dengeli (Önerilen)** ve **En Temiz / Sağlıklı Rota**.
- **Frontend (React + Vite + Tailwind CSS + Leaflet):**
  - CartoDB Dark Matter koyu tema haritası.
  - Popüler Samsun noktaları + haritaya tıklayarak özel başlangıç/varış seçimi.
  - Canlı veri ve anlık **Senaryo Testi** (*Sabah/Akşam Trafik Piki*, *Kuzeydoğu Poyraz Rüzgârı*, *Durgun Hava / Enversiyon*).
  - Açılıp kapatılabilen trafik yoğunluğu katmanı, istasyon popup'ları ve segment bazlı yerel AQI risk renklendirmesi.
  - Karşılaştırmalı Sağlık Karnesi ve kilometre bazlı etkileşimli PM2.5 / Rakım grafiği.

## Kurulum ve Çalıştırma

### 1. Backend (FastAPI)

```powershell
cd aeroroute-samsun/backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend (React + Vite)

Yeni bir terminalde:

```powershell
cd aeroroute-samsun/frontend
npm install
npm run dev
```

Tarayıcıda `http://127.0.0.1:5173` adresini açın.

## API Uç Noktaları

| Metod | Yol | Açıklama |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Servis sağlık durumu ve graf istatistikleri |
| `GET` | `/api/stations?scenario=live` | Samsun istasyonlarının anlık PM2.5, PM10, NO₂, AQI ve rüzgâr verileri |
| `GET` | `/api/weather?scenario=live` | Samsun genel meteoroloji ve hava kalitesi özeti |
| `GET` | `/api/landmarks` | Popüler Samsun noktaları, profiller ve senaryolar |
| `GET` | `/api/traffic-layer?scenario=live` | Harita trafik yoğunluğu çizgi katmanı |
| `POST` | `/api/route` | 3 alternatifli sağlıklı rota ve maruziyet karnesi |
