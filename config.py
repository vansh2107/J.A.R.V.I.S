import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

class Config:
    ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
    
    BASE_DIR = Path(__file__).resolve().parent
    MEMORY_DIR = BASE_DIR / "logs"
    
    # Extract ALL API Keys
    GROQ_API_KEYS = [os.getenv(f"GROQ_API_KEY_{i}") for i in range(1, 10) if os.getenv(f"GROQ_API_KEY_{i}")]
    # Fallback to single key if numbered keys aren't set
    if not GROQ_API_KEYS and os.getenv("GROQ_API_KEY"):
        GROQ_API_KEYS = [os.getenv("GROQ_API_KEY")]
        
    XAI_API_KEY = os.getenv("XAI_API_KEY")
    SERPER_API_KEY = os.getenv("SERPER_API_KEY")
    NEWS_API_KEY = os.getenv("NEWS_API_KEY")

    # Constants
    SUPPORTED_BROWSERS = ["chrome", "brave", "edge", "msedge", "firefox"]
    SUPPORTED_PLATFORMS = ["youtube", "spotify"]
    WEB_APPS = {
        "snapchat": "snapchat.com",
        "whatsapp": "web.whatsapp.com",
        "instagram": "instagram.com"
    }

Config.MEMORY_DIR.mkdir(parents=True, exist_ok=True)
