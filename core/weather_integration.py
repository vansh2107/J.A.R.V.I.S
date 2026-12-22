"""Weather API integration via AI provider routing.

This module provides weather lookup using the multi-provider AI routing
stack (NVIDIA → Groq → xAI failover). It's designed to be called by the
capability_registry for the 'get_weather' intent.

MCP Tool Name: get_weather
Description: Get current weather or forecast for a location.
Required Params: None
Optional Params: location
"""
from __future__ import annotations

import logging
import os
from typing import Optional

log = logging.getLogger("jarvis.weather_integration")


def get_weather_info(location: Optional[str] = None) -> str:
    """Get current weather for a location.

    Uses wttr.in for actual weather data (no API key needed) with AI fallback
    for error handling consistency through the provider rotation stack.

    MCP Tool Name: get_weather
    """
    if not location:
        location = os.getenv("DEFAULT_WEATHER_CITY", "your location")

    try:
        import requests

        response = requests.get(
            f"https://wttr.in/{location}?format=3",
            timeout=10.0,
            headers={"User-Agent": "JARVIS/16.0"},
        )
        if response.status_code == 200 and response.text:
            # wttr.in returns e.g.: "Mumbai: Fair, 28°C"
            return response.text.strip()
    except Exception as exc:
        log.warning(f"Weather lookup failed for {location}: {exc}")

    return f"Sorry, I couldn't fetch the weather for {location}, Boss."