import html
import os
import xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo
import requests

# Coordinates set to Lyall Bay / Wellington (update to your exact spot)
LAT, LON = -41.328, 174.796
STOP_ID = "7718"
REQ_HEADERS = {"User-Agent": "DailyBriefDashboard/1.0"}

def get_buses():
    url = "https://api.opendata.metlink.org.nz/v1/stop-predictions"
    params = {
        "stop_id": STOP_ID,
        "limit": 5
    }
    headers = {
        "accept": "application/json",
        "x-api-key": os.environ["METLINK_API_KEY"]
    }
    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        response.raise_for_status()
        departures = response.json().get("departures", [])
        if not departures:
            return "<li>No upcoming buses found.</li>"
        items = []
        for d in departures:
            route = html.escape(str(d.get("service_id", "?")))
            dest = html.escape(d.get("destination", {}).get("name", ""))
            raw_time = d.get("departure", {}).get("expected") or d.get("departure", {}).get("aimed", "")
            hhmm = html.escape(raw_time[11:16]) if len(raw_time) >= 16 else "N/A"
            items.append(f"<li><strong>{route}</strong> &rarr; {dest} <span class='badge'>{hhmm}</span></li>")
        return "\n".join(items)
    except Exception as e:
        return f"<li>Error fetching bus times: {html.escape(str(e))}</li>"

def get_weather_and_surf():
    try:
        w_url = "https://open-meteo.com"
        w_params = {
            "latitude": LAT,
            "longitude": LON,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max",
            "timezone": "Pacific/Auckland",
            "forecast_days": 1
        }
        w_res = requests.get(w_url, params=w_params, headers=REQ_HEADERS, timeout=10)
        w_res.raise_for_status()
        w = w_res.json()["daily"]

        s_url = "https://open-meteo.com"
        s_params = {
            "latitude": LAT,
            "longitude": LON,
            "daily": "wave_height_max,swell_wave_height_max,swell_wave_period_max",
            "timezone": "Pacific/Auckland",
            "forecast_days": 1
        }
        s_res = requests.get(s_url, params=s_params, headers=REQ_HEADERS, timeout=10)
        s_res.raise_for_status()
        s = s_res.json()["daily"]

        weather_html = (
            f"<p><strong>Temp:</strong> {w['temperature_2m_min'][0]}°C – {w['temperature_2m_max'][0]}°C</p>"
            f"<p><strong>Rain:</strong> {w['precipitation_sum'][0]} mm</p>"
            f"<p><strong>Max Wind:</strong> {w['wind_speed_10m_max'][0]} km/h</p>"
        )
        surf_html = (
            f"<p><strong>Max Wave:</strong> {s['wave_height_max'][0]} m</p>"
            f"<p><strong>Swell:</strong> {s['swell_wave_height_max'][0]} m @ {s['swell_wave_period_max'][0]}s</p>"
        )
        return weather_html, surf_html
    except Exception as e:
        err = f"<p>Error loading forecast: {html.escape(str(e))}</p>"
        return err, err

def get_news():
    try:
        res = requests.get("https://rnz.co.nz", headers=REQ_HEADERS, timeout=10)
        res.raise_for_status()
        root = ET.fromstring(res.content)
        items = root.findall("./channel/item")[:5]
        news_list = []
        for item in items:
            title = html.escape(item.find("title").text or "")
            link = html.escape(item.find("link").text or "#")
            news_list.append(f"<li><a href='{link}' target='_blank'>{title}</a></li>")
        return "\n".join(news_list)
    except Exception as e:
        return f"<li>Error fetching news: {html.escape(str(e))}</li>"

def build_html():
    now_nz = datetime.now(ZoneInfo("Pacific/Auckland")).strftime("%a %d %b %Y, %I:%M %p NZT")
    buses = get_buses()
    weather, surf = get_weather_and_surf()
    news = get_news()

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Daily Briefing Dashboard</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 20px; }}
    .container {{ max-width: 800px; margin: 0 auto; }}
    header {{ display: flex; justify-content: space-between; align-items: baseline; border-bottom: 1px solid #334155; padding-bottom: 12px; margin-bottom: 20px; flex-wrap: wrap; }}
    h1 {{ margin: 0; font-size: 1.5rem; }}
    .updated {{ color: #94a3b8; font-size: 0.85rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 16px; margin-bottom: 16px; }}
    .card {{ background: #1e293b; border-radius: 10px; padding: 16px; border: 1px solid #334155; }}
    .card h2 {{ margin-top: 0; font-size: 1.1rem; color: #38bdf8; border-bottom: 1px solid #334155; padding-bottom: 8px; }}
    ul {{ list-style: none; padding: 0; margin: 0; }}
    li {{ padding: 8px 0; border-bottom: 1px solid #334155; display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
    li:last-child {{ border-bottom: none; }}
    .badge {{ background: #0284c7; color: #fff; padding: 2px 8px; border-radius: 6px; font-weight: bold; font-size: 0.85rem; white-space: nowrap; }}
    a {{ color: #e2e8f0; text-decoration: none; }}
    a:hover {{ color: #38bdf8; text-decoration: underline; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>Morning Dashboard</h1>
      <span class="updated">Updated: {now_nz}</span>
    </header>
    <div class="grid">
      <div class="card">
        <h2>Bus Stop {STOP_ID}</h2>
        <ul>{buses}</ul>
      </div>
      <div class="card">
        <h2>Weather</h2>
        {weather}
      </div>
      <div class="card">
        <h2>Surf</h2>
        {surf}
      </div>
    </div>
    <div class="card">
      <h2>Top NZ Headlines (RNZ)</h2>
      <ul>{news}</ul>
    </div>
  </div>
</body>
</html>
"""
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(page)

if __name__ == "__main__":
    build_html()
    print("Dashboard built successfully.")
