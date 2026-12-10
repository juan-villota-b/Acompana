"""Optional online tools: weather and news, with graceful offline fallback."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from urllib.parse import quote

import httpx

WEATHER_CODES = {
    0: "despejado",
    1: "mayormente despejado",
    2: "parcialmente nublado",
    3: "nublado",
    45: "con niebla",
    48: "con niebla helada",
    51: "con llovizna ligera",
    53: "con llovizna",
    55: "con llovizna intensa",
    61: "con lluvia ligera",
    63: "con lluvia",
    65: "con lluvia intensa",
    71: "con nieve ligera",
    73: "con nieve",
    75: "con nieve intensa",
    80: "con chubascos",
    81: "con chubascos moderados",
    82: "con chubascos fuertes",
    95: "con tormenta",
}

NO_CONNECTION = "No hay conexión a internet. Revisa el Wi-Fi o los datos móviles."


def weather(city: str | None) -> str:
    name = (city or "").strip()
    try:
        with httpx.Client(timeout=4.0) as client:
            if name:
                geo = client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": name, "count": 1, "language": "es", "format": "json"},
                )
                geo.raise_for_status()
                results = geo.json().get("results") or []
                if not results:
                    return f"No encontré la ciudad {name}."
                place = results[0]
                latitude, longitude = place["latitude"], place["longitude"]
                label = place.get("name") or name
            else:
                latitude, longitude, label = 4.711, -74.0721, "Bogotá"
            response = client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": latitude,
                    "longitude": longitude,
                    "current": "temperature_2m,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min",
                    "timezone": "auto",
                },
            )
            response.raise_for_status()
            payload = response.json()
        current = payload["current"]
        daily = payload["daily"]
        code = int(current.get("weather_code", 0))
        return (
            f"En {label} hay {round(current['temperature_2m'])} grados, "
            f"{WEATHER_CODES.get(code, 'con clima variable')}. "
            f"Máxima {round(daily['temperature_2m_max'][0])}, "
            f"mínima {round(daily['temperature_2m_min'][0])}."
        )
    except (httpx.HTTPError, KeyError, TypeError, ValueError, IndexError):
        return NO_CONNECTION


def news(topic: str | None = None, count: int = 1, exclude: set[str] | None = None) -> list[str]:
    query = (topic or "").strip()
    url = "https://news.google.com/rss"
    if query:
        url = f"https://news.google.com/rss/search?q={quote(query)}"
    url += "?hl=es-419&gl=CO&ceid=CO:es-419" if "?" not in url else "&hl=es-419&gl=CO&ceid=CO:es-419"
    try:
        with httpx.Client(timeout=5.0, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
        root = ET.fromstring(response.content)
    except (httpx.HTTPError, ET.ParseError):
        return []
    banned = exclude or set()
    titles: list[str] = []
    for item in root.findall(".//item"):
        title = _clean(item.findtext("title") or "")
        if title and title not in banned and title not in titles:
            titles.append(title)
        if len(titles) >= max(1, count):
            break
    return titles


def _clean(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw)
    text = (
        text.replace("&amp;", "&")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
    )
    text = re.sub(r"\s+", " ", text).strip()
    for separator in (" - ", " | "):
        index = text.rfind(separator)
        if index > 20:
            text = text[:index].strip()
    return text[:160]
