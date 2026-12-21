import html
import os
import json
import xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo

import requests


# ============================================================
# CONFIGURATION
# ============================================================

# Wellington CBD
WEATHER_LAT = -41.2865
WEATHER_LON = 174.7762

# Lyall Bay
SURF_LAT = -41.3330
SURF_LON = 174.7990

# Metlink
STOP_ID = "7718"

TIMEZONE = "Pacific/Auckland"

WEATHER_API = "https://api.open-meteo.com/v1/forecast"
MARINE_API = "https://marine-api.open-meteo.com/v1/marine"
METLINK_API = "https://api.opendata.metlink.org.nz/v1/stop-predictions"

REQ_HEADERS = {
    "User-Agent": "DailyBriefDashboard/1.0"
}


# ============================================================
# HELPERS
# ============================================================

def compass_direction(degrees):

    if degrees is None:
        return "N/A"

    directions = [
        "N", "NE", "E", "SE",
        "S", "SW", "W", "NW"
    ]

    return directions[round(float(degrees) / 45) % 8]


def safe_value(value, suffix=""):

    if value is None:
        return "N/A"

    return f"{value}{suffix}"


def first_value(data, key):

    values = data.get(key, [])

    return values[0] if values else None


def get_json(url, params):

    response = requests.get(
        url,
        params=params,
        headers=REQ_HEADERS,
        timeout=15
    )

    response.raise_for_status()

    return response.json()


def hourly_value(data, key, index):

    values = data.get(key, [])

    if index >= len(values):
        return None

    return values[index]


# ============================================================
# BUS DEPARTURES
# ============================================================

def get_buses():

    try:

        headers = {
            "accept": "application/json",
            "x-api-key": os.environ["METLINK_API_KEY"]
        }

        response = requests.get(
            METLINK_API,
            headers=headers,
            params={
                "stop_id": STOP_ID,
                "limit": 10
            },
            timeout=15
        )

        response.raise_for_status()

        departures = response.json().get("departures", [])

        if not departures:
            return "<li>No upcoming buses found.</li>"

        items = []

        now = datetime.now(ZoneInfo(TIMEZONE))

        for d in departures:

            route = html.escape(
                str(d.get("service_id", "?"))
            )

            destination = d.get("destination") or {}

            dest = html.escape(
                str(destination.get("name", ""))
            )

            departure = d.get("departure") or {}

            raw_time = (
                departure.get("expected")
                or departure.get("aimed")
                or ""
            )

            try:

                departure_dt = datetime.fromisoformat(
                    raw_time.replace("Z", "+00:00")
                )

                if departure_dt.tzinfo is None:
                    departure_dt = departure_dt.replace(
                        tzinfo=ZoneInfo(TIMEZONE)
                    )

                departure_dt = departure_dt.astimezone(
                    ZoneInfo(TIMEZONE)
                )

                hhmm = departure_dt.strftime("%H:%M")

                minutes = int(
                    (departure_dt - now).total_seconds() // 60
                )

                if minutes < 0:
                    countdown = "Due"
                elif minutes == 0:
                    countdown = "Now"
                else:
                    countdown = f"{minutes} min"

            except (ValueError, TypeError):

                hhmm = "N/A"
                countdown = ""

            items.append(
                f"<li>"
                f"<span><strong>{route}</strong> &rarr; {dest}</span>"
                f"<span class='badge'>{hhmm}"
                f"<small>{countdown}</small></span>"
                f"</li>"
            )

        return "\n".join(items)

    except Exception as e:

        return (
            "<li>Error fetching buses: "
            f"{html.escape(str(e))}</li>"
        )


# ============================================================
# WEATHER AND SURF
# ============================================================

def get_forecasts():

    weather_html = ""
    surf_html = ""

    chart_data = {
        "times": [],
        "rain": [],
        "rain_probability": [],
        "wind_speed": [],
        "wind_direction": [],
        "swell_height": [],
        "swell_period": [],
        "swell_direction": [],
        "sunrise": None,
        "sunset": None
    }

    # --------------------------------------------------------
    # WELLINGTON CBD
    # --------------------------------------------------------

    try:

        weather_params = {
            "latitude": WEATHER_LAT,
            "longitude": WEATHER_LON,

            "daily": (
                "temperature_2m_max,"
                "temperature_2m_min,"
                "precipitation_sum,"
                "wind_speed_10m_max,"
                "sunrise,"
                "sunset"
            ),

            "hourly": (
                "precipitation,"
                "precipitation_probability"
            ),

            "timezone": TIMEZONE,
            "forecast_days": 1
        }

        weather_data = get_json(
            WEATHER_API,
            weather_params
        )

        w = weather_data["daily"]
        wh = weather_data["hourly"]

        chart_data["times"] = wh.get("time", [])

        chart_data["rain"] = wh.get(
            "precipitation", []
        )

        chart_data["rain_probability"] = wh.get(
            "precipitation_probability", []
        )

        chart_data["sunrise"] = first_value(
            w, "sunrise"
        )

        chart_data["sunset"] = first_value(
            w, "sunset"
        )

        sunrise = chart_data["sunrise"]
        sunset = chart_data["sunset"]

        sunrise_text = sunrise[11:16] if sunrise else "N/A"
        sunset_text = sunset[11:16] if sunset else "N/A"

        weather_html = (
            "<p><strong>Location:</strong> Wellington CBD</p>"

            f"<p><strong>Temperature:</strong> "
            f"{safe_value(first_value(w, 'temperature_2m_min'), '°C')}"
            " to "
            f"{safe_value(first_value(w, 'temperature_2m_max'), '°C')}"
            "</p>"

            f"<p><strong>Rain:</strong> "
            f"{safe_value(first_value(w, 'precipitation_sum'), ' mm')}"
            "</p>"

            f"<p><strong>Max Wind:</strong> "
            f"{safe_value(first_value(w, 'wind_speed_10m_max'), ' km/h')}"
            "</p>"

            f"<p><strong>Sunrise:</strong> {sunrise_text}</p>"
            f"<p><strong>Sunset:</strong> {sunset_text}</p>"
        )

    except Exception as e:

        weather_html = (
            "<p>Error loading Wellington weather: "
            f"{html.escape(str(e))}</p>"
        )

    # --------------------------------------------------------
    # LYALL BAY MARINE
    # --------------------------------------------------------

    marine_daily = {}
    marine_hourly = {}

    try:

        marine_params = {
            "latitude": SURF_LAT,
            "longitude": SURF_LON,

            "daily": (
                "wave_height_max,"
                "swell_wave_height_max,"
                "swell_wave_period_max,"
                "swell_wave_direction_dominant"
            ),

            "hourly": (
                "swell_wave_height,"
                "swell_wave_period,"
                "swell_wave_direction"
            ),

            "timezone": TIMEZONE,
            "forecast_days": 1
        }

        marine_data = get_json(
            MARINE_API,
            marine_params
        )

        marine_daily = marine_data["daily"]
        marine_hourly = marine_data["hourly"]

    except Exception as e:

        surf_html = (
            "<p>Error loading marine forecast: "
            f"{html.escape(str(e))}</p>"
        )

    # --------------------------------------------------------
    # LYALL BAY WIND
    # --------------------------------------------------------

    wind_daily = {}
    wind_hourly = {}

    try:

        wind_params = {
            "latitude": SURF_LAT,
            "longitude": SURF_LON,

            "daily": (
                "wind_speed_10m_max,"
                "wind_direction_10m_dominant"
            ),

            "hourly": (
                "wind_speed_10m,"
                "wind_direction_10m"
            ),

            "timezone": TIMEZONE,
            "forecast_days": 1
        }

        wind_data = get_json(
            WEATHER_API,
            wind_params
        )

        wind_daily = wind_data["daily"]
        wind_hourly = wind_data["hourly"]

    except Exception as e:

        surf_html += (
            "<p>Error loading wind forecast: "
            f"{html.escape(str(e))}</p>"
        )

    # --------------------------------------------------------
    # SURF SUMMARY
    # --------------------------------------------------------

    if marine_daily:

        swell_dir = compass_direction(
            first_value(
                marine_daily,
                "swell_wave_direction_dominant"
            )
        )

        wind_dir = compass_direction(
            first_value(
                wind_daily,
                "wind_direction_10m_dominant"
            )
        )

        summary = (
            "<p><strong>Location:</strong> Lyall Bay</p>"

            f"<p><strong>Max Wave:</strong> "
            f"{safe_value(first_value(marine_daily, 'wave_height_max'), ' m')}"
            "</p>"

            f"<p><strong>Swell:</strong> "
            f"{safe_value(first_value(marine_daily, 'swell_wave_height_max'), ' m')}"
            " @ "
            f"{safe_value(first_value(marine_daily, 'swell_wave_period_max'), 's')}"
            "</p>"

            f"<p><strong>Swell Direction:</strong> {swell_dir}</p>"

            f"<p><strong>Wind:</strong> {wind_dir} @ "
            f"{safe_value(first_value(wind_daily, 'wind_speed_10m_max'), ' km/h')}"
            " (max)</p>"
        )

        surf_html = summary + surf_html

    # --------------------------------------------------------
    # ALIGN HOURLY DATA
    # --------------------------------------------------------

    if marine_hourly and wind_hourly:

        marine_lookup = {
            t: i
            for i, t in enumerate(
                marine_hourly.get("time", [])
            )
        }

        wind_lookup = {
            t: i
            for i, t in enumerate(
                wind_hourly.get("time", [])
            )
        }

        for time in chart_data["times"]:

            mi = marine_lookup.get(time)
            wi = wind_lookup.get(time)

            chart_data["swell_height"].append(
                hourly_value(
                    marine_hourly,
                    "swell_wave_height",
                    mi
                ) if mi is not None else None
            )

            chart_data["swell_period"].append(
                hourly_value(
                    marine_hourly,
                    "swell_wave_period",
                    mi
                ) if mi is not None else None
            )

            chart_data["swell_direction"].append(
                hourly_value(
                    marine_hourly,
                    "swell_wave_direction",
                    mi
                ) if mi is not None else None
            )

            chart_data["wind_speed"].append(
                hourly_value(
                    wind_hourly,
                    "wind_speed_10m",
                    wi
                ) if wi is not None else None
            )

            chart_data["wind_direction"].append(
                hourly_value(
                    wind_hourly,
                    "wind_direction_10m",
                    wi
                ) if wi is not None else None
            )

    return weather_html, surf_html, chart_data


# ============================================================
# DASHBOARD
# ============================================================

def build_html():

    now = datetime.now(
        ZoneInfo(TIMEZONE)
    )

    updated = now.strftime(
        "%a %d %b %Y, %I:%M %p NZT"
    )

    buses = get_buses()

    weather, surf, chart_data = get_forecasts()

    chart_json = (
        json.dumps(chart_data)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )

    page = """<!DOCTYPE html>
<html lang="en">

<head>

<meta charset="UTF-8">

<meta name="viewport"
content="width=device-width, initial-scale=1.0">

<title>Morning Dashboard</title>

<script src="https://cdn.jsdelivr.net/npm/chart.js@4/dist/chart.umd.min.js"></script>

<style>

* {
    box-sizing: border-box;
}

body {
    font-family: -apple-system, BlinkMacSystemFont,
        "Segoe UI", Roboto, sans-serif;

    background: #0f172a;
    color: #f8fafc;

    margin: 0;
    padding: 20px;
}

.container {
    max-width: 1050px;
    margin: 0 auto;
}

header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 10px;

    border-bottom: 1px solid #334155;

    padding-bottom: 12px;
    margin-bottom: 20px;
}

h1 {
    margin: 0;
    font-size: 1.6rem;
}

.updated {
    color: #94a3b8;
    font-size: 0.85rem;
}

.grid {
    display: grid;

    grid-template-columns:
        repeat(auto-fit, minmax(240px, 1fr));

    gap: 16px;
    margin-bottom: 16px;
}

.card {
    background: #1e293b;
    border-radius: 10px;
    padding: 18px;

    border: 1px solid #334155;

    margin-bottom: 16px;
}

.card h2 {
    margin-top: 0;

    font-size: 1.1rem;
    color: #38bdf8;

    border-bottom: 1px solid #334155;

    padding-bottom: 10px;
}

.card p {
    margin: 10px 0;
    font-size: 0.95rem;
}

ul {
    list-style: none;
    padding: 0;
    margin: 0;
}

li {
    padding: 10px 0;

    border-bottom: 1px solid #334155;

    display: flex;
    justify-content: space-between;
    align-items: center;

    gap: 10px;
}

li:last-child {
    border-bottom: none;
}

.badge {
    background: #0284c7;
    color: white;

    padding: 5px 9px;
    border-radius: 6px;

    font-weight: bold;
    font-size: 0.85rem;

    white-space: nowrap;
    text-align: center;
}

.badge small {
    display: block;
    font-size: 0.7rem;
    font-weight: normal;
    margin-top: 2px;
}

a {
    color: #e2e8f0;
    text-decoration: none;
}

a:hover {
    color: #38bdf8;
    text-decoration: underline;
}

.chart-container {
    position: relative;
    width: 100%;
    height: 340px;
}

.chart-description {
    color: #94a3b8;
    font-size: 0.85rem;
}

.note {
    color: #94a3b8;
    font-size: 0.8rem;
    line-height: 1.5;
}

.link-grid {
    display: grid;
    grid-template-columns:
        repeat(auto-fit, minmax(180px, 1fr));
    gap: 10px;
}

.quick-link {
    display: block;
    background: #334155;
    padding: 12px;
    border-radius: 8px;
    font-size: 0.9rem;
}

.quick-link:hover {
    background: #475569;
}

@media (max-width: 600px) {

    body {
        padding: 12px;
    }

    .card {
        padding: 14px;
    }

    .chart-container {
        height: 300px;
    }

    h1 {
        font-size: 1.3rem;
    }
}

</style>

</head>

<body>

<div class="container">

<header>

<h1>Good Morning ☀️</h1>

<span class="updated">
Updated: __UPDATED__
</span>

</header>


<!-- SUMMARY -->

<div class="grid">

<div class="card">

<h2>🚌 Bus Stop __STOP_ID__</h2>

<ul>
__BUSES__
</ul>

<p class="note">
Countdowns are calculated when the dashboard updates.
</p>

</div>


<div class="card">

<h2>🌦️ Wellington Weather</h2>

__WEATHER__

</div>


<div class="card">

<h2>🏄 Lyall Bay Surf</h2>

__SURF__

</div>

</div>


<!-- COMBINED SURF GRAPH -->

<div class="card">

<h2>Lyall Bay | Surf & Wind Forecast</h2>

<p class="chart-description">
Hourly wind speed, swell height and swell period.
Hover or tap for directions and exact values.
</p>

<div class="chart-container">

<canvas id="surfChart"></canvas>

</div>

<p class="note">
Modelled conditions near Lyall Bay.
Actual breaking waves may differ.
</p>

</div>


<!-- WELLINGTON RAIN GRAPH -->

<div class="card">

<h2>Wellington | Hourly Rain Forecast</h2>

<p class="chart-description">
Expected hourly precipitation and probability of rain.
</p>

<div class="chart-container">

<canvas id="rainChart"></canvas>

</div>

</div>


<!-- NEWS -->

<div class="grid">

<div class="card">

<h2>📰 New Zealand News</h2>

<p>
Catch up on the latest national headlines.
</p>

<a class="quick-link"
href="https://www.rnz.co.nz/news/national"
target="_blank"
rel="noopener noreferrer">
RNZ National News ↗
</a>

</div>


<div class="card">

<h2>🌍 World News</h2>

<p>
International developments and global affairs.
</p>

<a class="quick-link"
href="https://www.rnz.co.nz/news/world"
target="_blank"
rel="noopener noreferrer">
RNZ World News ↗
</a>

</div>

</div>


<!-- PROFESSIONAL LINKS -->

<div class="card">

<h2>🚨 Emergency Management & Sector Updates</h2>

<div class="link-grid">

<a class="quick-link"
href="https://www.civildefence.govt.nz/"
target="_blank"
rel="noopener noreferrer">
NEMA / Civil Defence ↗
</a>

<a class="quick-link"
href="https://www.civildefence.govt.nz/about/e-bulletin"
target="_blank"
rel="noopener noreferrer">
NEMA e-Bulletin ↗
</a>

<a class="quick-link"
href="https://www.metservice.com/warnings/home"
target="_blank"
rel="noopener noreferrer">
MetService Warnings ↗
</a>

<a class="quick-link"
href="https://www.geonet.org.nz/"
target="_blank"
rel="noopener noreferrer">
GeoNet ↗
</a>

</div>

<p class="note">
These links lead to authoritative sources.
They are not live operational alerts within this dashboard.
</p>

</div>


</div>


<script id="forecast-data" type="application/json">
__CHART_DATA__
</script>


<script>

const forecast = JSON.parse(
    document.getElementById("forecast-data").textContent
);


// ============================================================
// HELPERS
// ============================================================

function compassDirection(degrees) {

    if (degrees === null || degrees === undefined) {
        return "N/A";
    }

    const directions = [
        "N", "NE", "E", "SE",
        "S", "SW", "W", "NW"
    ];

    return directions[
        Math.round(degrees / 45) % 8
    ];
}


function formatHour(time) {
    return time.slice(11, 16);
}


const labels = forecast.times.map(formatHour);

const textColor = "#cbd5e1";
const gridColor = "rgba(148, 163, 184, 0.15)";


// ============================================================
// SHARED OPTIONS
// ============================================================

function baseOptions() {

    return {

        responsive: true,
        maintainAspectRatio: false,

        interaction: {
            mode: "index",
            intersect: false
        },

        plugins: {

            legend: {
                labels: {
                    color: textColor,
                    usePointStyle: true
                }
            },

            tooltip: {
                backgroundColor: "#0f172a",
                titleColor: "#f8fafc",
                bodyColor: "#e2e8f0",
                borderColor: "#475569",
                borderWidth: 1
            }

        },

        scales: {

            x: {
                ticks: {
                    color: textColor,
                    maxTicksLimit: 9,
                    maxRotation: 0
                },

                grid: {
                    color: gridColor
                }
            }

        }

    };
}


// ============================================================
// DAYLIGHT BACKGROUND
// ============================================================

const daylightPlugin = {

    id: "daylightBackground",

    beforeDatasetsDraw(chart) {

        if (!forecast.sunrise || !forecast.sunset) {
            return;
        }

        const times = forecast.times;

        if (!times.length) {
            return;
        }

        const sunriseIndex = times.findIndex(
            t => t >= forecast.sunrise
        );

        const sunsetIndex = times.findIndex(
            t => t >= forecast.sunset
        );

        if (sunriseIndex < 0) {
            return;
        }

        const xScale = chart.scales.x;
        const area = chart.chartArea;
        const ctx = chart.ctx;

        if (!xScale || !area) {
            return;
        }

        const startX = xScale.getPixelForValue(
            sunriseIndex
        );

        const endX = sunsetIndex < 0
            ? area.right
            : xScale.getPixelForValue(sunsetIndex);

        ctx.save();

        ctx.fillStyle = "rgba(250, 204, 21, 0.055)";

        ctx.fillRect(
            startX,
            area.top,
            Math.max(0, endX - startX),
            area.bottom - area.top
        );

        ctx.restore();
    }

};


// ============================================================
// COMBINED SURF CHART
// ============================================================

const surfOptions = baseOptions();

surfOptions.scales.wind = {

    type: "linear",
    position: "left",
    beginAtZero: true,

    title: {
        display: true,
        text: "Wind speed (km/h)",
        color: "#38bdf8"
    },

    ticks: {
        color: "#38bdf8"
    },

    grid: {
        color: gridColor
    }
};

surfOptions.scales.swell = {

    type: "linear",
    position: "right",
    beginAtZero: true,

    title: {
        display: true,
        text: "Swell height (m)",
        color: "#34d399"
    },

    ticks: {
        color: "#34d399"
    },

    grid: {
        drawOnChartArea: false
    }
};

surfOptions.scales.period = {

    type: "linear",
    position: "right",
    beginAtZero: true,

    display: false,

    grid: {
        drawOnChartArea: false
    }
};

surfOptions.plugins.tooltip.callbacks = {

    afterBody: function(items) {

        if (!items.length) {
            return "";
        }

        const i = items[0].dataIndex;

        return [
            "Wind direction: " +
            compassDirection(
                forecast.wind_direction[i]
            ),

            "Swell direction: " +
            compassDirection(
                forecast.swell_direction[i]
            )
        ];
    }

};


const hasSurfData = forecast.wind_speed.some(
    v => v !== null && v !== undefined
) || forecast.swell_height.some(
    v => v !== null && v !== undefined
);

if (typeof Chart !== "undefined" && labels.length && hasSurfData) {

    new Chart(
        document.getElementById("surfChart"),
        {
            type: "line",

            data: {

                labels: labels,

                datasets: [

                    {
                        label: "Wind (km/h)",

                        data: forecast.wind_speed,

                        yAxisID: "wind",

                        borderColor: "#38bdf8",
                        backgroundColor: "#38bdf8",

                        borderWidth: 2,
                        tension: 0.3,

                        pointRadius: 2,
                        pointHoverRadius: 6,

                        spanGaps: false
                    },

                    {
                        label: "Swell (m)",

                        data: forecast.swell_height,

                        yAxisID: "swell",

                        borderColor: "#34d399",
                        backgroundColor: "#34d399",

                        borderWidth: 2,
                        tension: 0.3,

                        pointRadius: 2,
                        pointHoverRadius: 6,

                        spanGaps: false
                    },

                    {
                        label: "Period (s)",

                        data: forecast.swell_period,

                        yAxisID: "period",

                        borderColor: "#fbbf24",
                        backgroundColor: "#fbbf24",

                        borderWidth: 2,
                        borderDash: [5, 4],

                        tension: 0.3,

                        pointRadius: 2,
                        pointHoverRadius: 6,

                        spanGaps: false
                    }

                ]
            },

            options: surfOptions,

            plugins: [daylightPlugin]
        }
    );

} else {

    document.getElementById("surfChart").replaceWith(
        document.createTextNode(
            "Surf chart unavailable."
        )
    );

}


// ============================================================
// WELLINGTON RAIN CHART
// ============================================================

const rainOptions = baseOptions();

rainOptions.scales.rain = {

    type: "linear",
    position: "left",
    beginAtZero: true,

    title: {
        display: true,
        text: "Rainfall (mm)",
        color: "#38bdf8"
    },

    ticks: {
        color: "#38bdf8"
    },

    grid: {
        color: gridColor
    }
};

rainOptions.scales.probability = {

    type: "linear",
    position: "right",

    min: 0,
    max: 100,

    title: {
        display: true,
        text: "Rain probability (%)",
        color: "#fbbf24"
    },

    ticks: {
        color: "#fbbf24"
    },

    grid: {
        drawOnChartArea: false
    }
};


if (typeof Chart !== "undefined" && labels.length && forecast.rain.length) {

    new Chart(
        document.getElementById("rainChart"),
        {
            data: {

                labels: labels,

                datasets: [

                    {
                        type: "bar",

                        label: "Rainfall (mm)",

                        data: forecast.rain,

                        yAxisID: "rain",

                        backgroundColor:
                            "rgba(56, 189, 248, 0.65)",

                        borderColor: "#38bdf8",
                        borderWidth: 1,

                        borderRadius: 3
                    },

                    {
                        type: "line",

                        label: "Rain probability (%)",

                        data: forecast.rain_probability,

                        yAxisID: "probability",

                        borderColor: "#fbbf24",
                        backgroundColor: "#fbbf24",

                        borderWidth: 2,
                        tension: 0.3,

                        pointRadius: 2,
                        pointHoverRadius: 6,

                        spanGaps: false
                    }

                ]
            },

            options: rainOptions,

            plugins: [daylightPlugin]
        }
    );

} else {

    document.getElementById("rainChart").replaceWith(
        document.createTextNode(
            "Rain forecast unavailable."
        )
    );

}

</script>

</body>
</html>
"""

    replacements = {
        "__UPDATED__": html.escape(updated),
        "__STOP_ID__": html.escape(STOP_ID),
        "__BUSES__": buses,
        "__WEATHER__": weather,
        "__SURF__": surf,
        "__CHART_DATA__": chart_json
    }

    for placeholder, value in replacements.items():
        page = page.replace(placeholder, value)

    with open(
        "index.html",
        "w",
        encoding="utf-8"
    ) as f:

        f.write(page)


# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":

    build_html()

    print("Dashboard built successfully.")
