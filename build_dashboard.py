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

# Wellington CBD weather
WEATHER_LAT = -41.2865
WEATHER_LON = 174.7762

# Lyall Bay surf (nearshore reference coordinates)
SURF_LAT = -41.3330
SURF_LON = 174.7990

# Metlink bus stop
STOP_ID = "7718"

# Timezone
TIMEZONE = "Pacific/Auckland"

# API endpoints
WEATHER_API = "https://api.open-meteo.com/v1/forecast"
MARINE_API = "https://marine-api.open-meteo.com/v1/marine"
METLINK_API = "https://api.opendata.metlink.org.nz/v1/stop-predictions"
RNZ_RSS = "https://www.rnz.co.nz/rss/national.xml"

REQ_HEADERS = {
    "User-Agent": "DailyBriefDashboard/1.0"
}


# ============================================================
# HELPERS
# ============================================================

def compass_direction(degrees):
    """Convert degrees to an eight-point compass direction."""

    if degrees is None:
        return "N/A"

    directions = [
        "N", "NE", "E", "SE",
        "S", "SW", "W", "NW"
    ]

    index = round(float(degrees) / 45) % 8

    return directions[index]


def safe_value(value, suffix=""):
    """Format values safely when forecast data is missing."""

    if value is None:
        return "N/A"

    return f"{value}{suffix}"


def first_value(data, key):
    """Return the first available value from a forecast series."""

    values = data.get(key, [])

    if not values:
        return None

    return values[0]


def get_json(url, params):
    """Request JSON from an API with useful error reporting."""

    response = requests.get(
        url,
        params=params,
        headers=REQ_HEADERS,
        timeout=15
    )

    response.raise_for_status()

    return response.json()


# ============================================================
# METLINK BUS DEPARTURES
# ============================================================

def get_buses():

    try:
        api_key = os.environ["METLINK_API_KEY"]

        headers = {
            "accept": "application/json",
            "x-api-key": api_key
        }

        params = {
            "stop_id": STOP_ID,
            "limit": 10
        }

        response = requests.get(
            METLINK_API,
            headers=headers,
            params=params,
            timeout=15
        )

        response.raise_for_status()

        departures = response.json().get("departures", [])

        if not departures:
            return "<li>No upcoming buses found.</li>"

        items = []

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

            # Convert ISO timestamp into Wellington local time.
            try:
                departure_dt = datetime.fromisoformat(
                    raw_time.replace("Z", "+00:00")
                )

                if departure_dt.tzinfo is not None:
                    departure_dt = departure_dt.astimezone(
                        ZoneInfo(TIMEZONE)
                    )

                hhmm = departure_dt.strftime("%H:%M")

            except (ValueError, TypeError):
                hhmm = "N/A"

            items.append(
                f"<li>"
                f"<strong>{route}</strong>"
                f" &rarr; {dest}"
                f"<span class='badge'>{hhmm}</span>"
                f"</li>"
            )

        return "\n".join(items)

    except Exception as e:

        return (
            "<li>Error fetching bus times: "
            f"{html.escape(str(e))}</li>"
        )


# ============================================================
# WEATHER AND SURF FORECAST
# ============================================================

def get_weather_and_surf():

    weather_html = ""
    surf_html = ""

    chart_data = {
        "times": [],
        "wind_speed": [],
        "wind_direction": [],
        "swell_height": [],
        "swell_period": [],
        "swell_direction": [],
        "sunrise": None,
        "sunset": None
    }

    # --------------------------------------------------------
    # WELLINGTON CBD WEATHER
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
            "timezone": TIMEZONE,
            "forecast_days": 1
        }

        weather_data = get_json(
            WEATHER_API,
            weather_params
        )

        w = weather_data["daily"]

        chart_data["sunrise"] = first_value(w, "sunrise")
        chart_data["sunset"] = first_value(w, "sunset")

        weather_html = (
            "<p><strong>Location:</strong> Wellington CBD</p>"

            f"<p><strong>Temp:</strong> "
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
        )

    except Exception as e:

        weather_html = (
            "<p>Error loading Wellington weather: "
            f"{html.escape(str(e))}</p>"
        )

    # --------------------------------------------------------
    # LYALL BAY MARINE FORECAST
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
            "<p>Error loading Lyall Bay marine forecast: "
            f"{html.escape(str(e))}</p>"
        )

    # --------------------------------------------------------
    # LYALL BAY WIND FORECAST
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

        if surf_html:
            surf_html += "<br>"

        surf_html += (
            "<p>Error loading Lyall Bay wind: "
            f"{html.escape(str(e))}</p>"
        )

    # --------------------------------------------------------
    # SURF SUMMARY
    # --------------------------------------------------------

    if marine_daily:

        swell_direction = compass_direction(
            first_value(
                marine_daily,
                "swell_wave_direction_dominant"
            )
        )

        wind_direction = compass_direction(
            first_value(
                wind_daily,
                "wind_direction_10m_dominant"
            )
        )

        surf_summary = (
            "<p><strong>Location:</strong> Lyall Bay</p>"

            f"<p><strong>Max Wave:</strong> "
            f"{safe_value(first_value(marine_daily, 'wave_height_max'), ' m')}"
            "</p>"

            f"<p><strong>Swell:</strong> "
            f"{safe_value(first_value(marine_daily, 'swell_wave_height_max'), ' m')}"
            " @ "
            f"{safe_value(first_value(marine_daily, 'swell_wave_period_max'), 's')}"
            "</p>"

            f"<p><strong>Swell Direction:</strong> "
            f"{swell_direction}</p>"

            f"<p><strong>Wind:</strong> "
            f"{wind_direction} @ "
            f"{safe_value(first_value(wind_daily, 'wind_speed_10m_max'), ' km/h')}"
            " (max)</p>"
        )

        surf_html = surf_summary + surf_html

    # --------------------------------------------------------
    # PREPARE HOURLY CHART DATA
    # --------------------------------------------------------

    # Match forecasts by their local hourly timestamps.
    # This avoids misalignment if an API returns missing hours.

    if marine_hourly and wind_hourly:

        marine_times = marine_hourly.get("time", [])
        wind_times = wind_hourly.get("time", [])

        marine_lookup = {
            time: i
            for i, time in enumerate(marine_times)
        }

        wind_lookup = {
            time: i
            for i, time in enumerate(wind_times)
        }

        common_times = [
            time
            for time in wind_times
            if time in marine_lookup
        ]

        def hourly_value(data, key, index):
            values = data.get(key, [])

            if index >= len(values):
                return None

            return values[index]

        for time in common_times:

            mi = marine_lookup[time]
            wi = wind_lookup[time]

            chart_data["times"].append(time)

            chart_data["wind_speed"].append(
                hourly_value(
                    wind_hourly,
                    "wind_speed_10m",
                    wi
                )
            )

            chart_data["wind_direction"].append(
                hourly_value(
                    wind_hourly,
                    "wind_direction_10m",
                    wi
                )
            )

            chart_data["swell_height"].append(
                hourly_value(
                    marine_hourly,
                    "swell_wave_height",
                    mi
                )
            )

            chart_data["swell_period"].append(
                hourly_value(
                    marine_hourly,
                    "swell_wave_period",
                    mi
                )
            )

            chart_data["swell_direction"].append(
                hourly_value(
                    marine_hourly,
                    "swell_wave_direction",
                    mi
                )
            )

    return weather_html, surf_html, chart_data


# ============================================================
# RNZ NEWS
# ============================================================

def get_news():

    try:

        response = requests.get(
            RNZ_RSS,
            headers=REQ_HEADERS,
            timeout=15
        )

        response.raise_for_status()

        root = ET.fromstring(response.content)

        items = root.findall("./channel/item")[:5]

        news_list = []

        for item in items:

            title = html.escape(
                item.findtext("title", default="")
            )

            link = html.escape(
                item.findtext("link", default="#"),
                quote=True
            )

            news_list.append(
                f"<li>"
                f"<a href='{link}' target='_blank' rel='noopener noreferrer'>"
                f"{title}"
                f"</a>"
                f"</li>"
            )

        if not news_list:
            return "<li>No headlines available.</li>"

        return "\n".join(news_list)

    except Exception as e:

        return (
            "<li>Error fetching news: "
            f"{html.escape(str(e))}</li>"
        )


# ============================================================
# BUILD DASHBOARD
# ============================================================

def build_html():

    now_nz = datetime.now(
        ZoneInfo(TIMEZONE)
    ).strftime("%a %d %b %Y, %I:%M %p NZT")

    buses = get_buses()

    weather, surf, chart_data = get_weather_and_surf()

    news = get_news()

    # Escape JSON safely for embedding in HTML.
    chart_json = json.dumps(chart_data).replace(
        "<", "\\u003c"
    ).replace(
        ">", "\\u003e"
    ).replace(
        "&", "\\u0026"
    )

    page = """<!DOCTYPE html>
<html lang="en">

<head>

<meta charset="UTF-8">

<meta name="viewport"
content="width=device-width, initial-scale=1.0">

<title>Daily Briefing Dashboard</title>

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
    max-width: 1000px;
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
    font-size: 1.5rem;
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
    padding: 16px;

    border: 1px solid #334155;

    margin-bottom: 16px;
}

.card h2 {
    margin-top: 0;

    font-size: 1.1rem;
    color: #38bdf8;

    border-bottom: 1px solid #334155;
    padding-bottom: 8px;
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
    padding: 8px 0;

    border-bottom: 1px solid #334155;

    display: flex;
    justify-content: space-between;
    align-items: center;

    gap: 8px;
}

li:last-child {
    border-bottom: none;
}

.badge {
    background: #0284c7;
    color: #fff;

    padding: 2px 8px;
    border-radius: 6px;

    font-weight: bold;
    font-size: 0.85rem;

    white-space: nowrap;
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
    height: 300px;
}

.chart-description {
    color: #94a3b8;
    font-size: 0.85rem;
    margin-bottom: 15px;
}

.chart-error {
    color: #fca5a5;
    font-size: 0.9rem;
}

.forecast-note {
    color: #94a3b8;
    font-size: 0.8rem;
    line-height: 1.5;
    margin-top: 12px;
}

@media (max-width: 600px) {

    body {
        padding: 12px;
    }

    .card {
        padding: 14px;
    }

    .chart-container {
        height: 260px;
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

<h1>Morning Dashboard</h1>

<span class="updated">
Updated: __UPDATED__
</span>

</header>


<!-- SUMMARY CARDS -->

<div class="grid">

<div class="card">

<h2>Bus Stop __STOP_ID__</h2>

<ul>
__BUSES__
</ul>

</div>


<div class="card">

<h2>Wellington Weather</h2>

__WEATHER__

</div>


<div class="card">

<h2>Lyall Bay Surf</h2>

__SURF__

</div>

</div>


<!-- WIND FORECAST -->

<div class="card">

<h2>Lyall Bay | Wind Forecast</h2>

<p class="chart-description">
Hourly wind speed (km/h). Hover or tap to see wind direction.
</p>

<div class="chart-container">
<canvas id="windChart"></canvas>
</div>

</div>


<!-- SWELL FORECAST -->

<div class="card">

<h2>Lyall Bay | Swell Forecast</h2>

<p class="chart-description">
Hourly swell height (m) and swell period (seconds).
Hover or tap to see swell direction.
</p>

<div class="chart-container">
<canvas id="swellChart"></canvas>
</div>

<p class="forecast-note">
Forecasts represent modelled marine conditions near Lyall Bay.
Actual breaking wave heights may differ.
</p>

</div>


<!-- NEWS -->

<div class="card">

<h2>Top NZ Headlines (RNZ)</h2>

<ul>
__NEWS__
</ul>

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
// CHART HELPERS
// ============================================================

function compassDirection(degrees) {

    if (degrees === null || degrees === undefined) {
        return "N/A";
    }

    const directions = [
        "N", "NE", "E", "SE",
        "S", "SW", "W", "NW"
    ];

    const index = Math.round(degrees / 45) % 8;

    return directions[index];
}


function directionArrow(degrees) {

    if (degrees === null || degrees === undefined) {
        return "";
    }

    // Meteorological directions indicate where wind comes FROM.
    // Rotate the arrow to show where it travels TO.

    const arrows = ["↑", "↗", "→", "↘", "↓", "↙", "←", "↖"];

    const index = Math.round(
        ((degrees + 180) % 360) / 45
    ) % 8;

    return arrows[index];
}


function formatHour(time) {

    return time.slice(11, 16);
}


function formatValue(value, unit) {

    if (value === null || value === undefined) {
        return "N/A";
    }

    return value + " " + unit;
}


// ============================================================
// DAYLIGHT HIGHLIGHTING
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

        const sunrise = forecast.sunrise;
        const sunset = forecast.sunset;

        const sunriseIndex = times.findIndex(
            t => t >= sunrise
        );

        const sunsetIndex = times.findIndex(
            t => t >= sunset
        );

        const xScale = chart.scales.x;
        const area = chart.chartArea;
        const ctx = chart.ctx;

        if (!xScale || !area) {
            return;
        }

        const startIndex = sunriseIndex < 0
            ? times.length - 1
            : sunriseIndex;

        const endIndex = sunsetIndex < 0
            ? times.length - 1
            : sunsetIndex;

        const startX = xScale.getPixelForValue(startIndex);
        const endX = xScale.getPixelForValue(endIndex);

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
// SHARED CHART SETTINGS
// ============================================================

const labels = forecast.times.map(formatHour);

const textColor = "#cbd5e1";
const gridColor = "rgba(148, 163, 184, 0.15)";

const commonOptions = {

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
        },

        y: {
            beginAtZero: true,

            ticks: {
                color: textColor
            },

            grid: {
                color: gridColor
            }
        }

    }

};


// ============================================================
// WIND CHART
// ============================================================

if (forecast.times.length > 0) {

    const windOptions = structuredClone(commonOptions);

    windOptions.scales.y.title = {
        display: true,
        text: "Wind speed (km/h)",
        color: textColor
    };

    windOptions.plugins.tooltip.callbacks = {

        afterBody: function(items) {

            if (!items.length) {
                return "";
            }

            const index = items[0].dataIndex;

            const direction = forecast.wind_direction[index];

            return (
                "Direction: " +
                compassDirection(direction) +
                " (" + (direction ?? "N/A") + "°)"
            );
        }

    };

    new Chart(
        document.getElementById("windChart"),
        {
            type: "line",

            data: {
                labels: labels,

                datasets: [
                    {
                        label: "Wind speed (km/h)",

                        data: forecast.wind_speed,

                        borderColor: "#38bdf8",
                        backgroundColor: "rgba(56, 189, 248, 0.15)",

                        borderWidth: 2,
                        tension: 0.3,

                        fill: true,

                        pointRadius: 3,
                        pointHoverRadius: 6,

                        spanGaps: false
                    }
                ]
            },

            options: windOptions,

            plugins: [daylightPlugin]
        }
    );


    // ========================================================
    // SWELL CHART
    // ========================================================

    const swellOptions = structuredClone(commonOptions);

    swellOptions.scales.y.title = {
        display: true,
        text: "Swell height (m)",
        color: "#34d399"
    };

    swellOptions.scales.y1 = {

        type: "linear",
        display: true,
        position: "right",
        beginAtZero: true,

        title: {
            display: true,
            text: "Period (seconds)",
            color: "#fbbf24"
        },

        ticks: {
            color: "#fbbf24"
        },

        grid: {
            drawOnChartArea: false
        }

    };

    swellOptions.plugins.tooltip.callbacks = {

        afterBody: function(items) {

            if (!items.length) {
                return "";
            }

            const index = items[0].dataIndex;

            const direction = forecast.swell_direction[index];

            return (
                "Swell direction: " +
                compassDirection(direction) +
                " (" + (direction ?? "N/A") + "°)"
            );
        }

    };

    new Chart(
        document.getElementById("swellChart"),
        {
            type: "line",

            data: {
                labels: labels,

                datasets: [

                    {
                        label: "Swell height (m)",

                        data: forecast.swell_height,

                        yAxisID: "y",

                        borderColor: "#34d399",
                        backgroundColor: "rgba(52, 211, 153, 0.12)",

                        borderWidth: 2,
                        tension: 0.3,

                        fill: true,

                        pointRadius: 3,
                        pointHoverRadius: 6,

                        spanGaps: false
                    },

                    {
                        label: "Swell period (s)",

                        data: forecast.swell_period,

                        yAxisID: "y1",

                        borderColor: "#fbbf24",

                        borderWidth: 2,
                        tension: 0.3,

                        borderDash: [5, 4],

                        pointRadius: 3,
                        pointHoverRadius: 6,

                        spanGaps: false
                    }

                ]
            },

            options: swellOptions,

            plugins: [daylightPlugin]
        }
    );

} else {

    document.querySelectorAll(".chart-container").forEach(
        container => {

            container.innerHTML =
                "<p class='chart-error'>" +
                "Hourly forecast data is currently unavailable." +
                "</p>";

        }
    );

}

</script>

</body>
</html>
"""

    # Replace dashboard placeholders.
    # This avoids escaping every CSS and JavaScript brace.

    replacements = {
        "__UPDATED__": html.escape(now_nz),
        "__STOP_ID__": html.escape(STOP_ID),
        "__BUSES__": buses,
        "__WEATHER__": weather,
        "__SURF__": surf,
        "__NEWS__": news,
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
