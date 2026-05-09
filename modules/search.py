import logging
import os
import requests
import json
import re
from typing import Dict, Any, Optional, List
from modules.ai import IntentRouter

class SearchManager:
    """Fetches real-time search results and news."""
    
    SEARCH_KEYWORDS = ["news", "latest", "current", "happening", "updates", "today", "search", "find"]
    REALTIME_PATTERNS = [r"\bprice\b", r"\bstock\b", r"\bscore\b", r"\bipl\b", r"\bweather\b"]

    @staticmethod
    def search_google(query: str, num_results: int = 5) -> dict:
        api_key = os.getenv("SERPER_API_KEY")
        if not api_key: return {}
        try:
            url = "https://google.serper.dev/search"
            payload = {"q": query, "num": num_results}
            headers = {"X-API-KEY": api_key, "Content-Type": "application/json"}
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            return response.json() if response.status_code == 200 else {}
        except: return {}

    @staticmethod
    def fetch_news(query: str, max_articles: int = 5) -> Optional[str]:
        api_key = os.getenv("NEWS_API_KEY")
        if not api_key: return None
        try:
            url = f"https://newsapi.org/v2/everything"
            params = {"q": query, "sortBy": "publishedAt", "language": "en", "apiKey": api_key, "pageSize": max_articles}
            response = requests.get(url, params=params, timeout=10)
            if response.status_code == 200:
                articles = response.json().get("articles", [])
                return "\n".join([f"- {a['title']} ({a['source']['name']})" for a in articles])
        except: pass
        return None

    @staticmethod
    def answer_query(query: str) -> str:
        data = SearchManager.search_google(query)
        context = ""
        if data:
            results = data.get("organic", [])
            context = "\n".join([f"{r.get('title')}: {r.get('snippet')}" for r in results[:3]])
        
        if not context:
            context = SearchManager.fetch_news(query) or "No data found."
            
        # Grounding via AI
        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key: return f"Here is what I found: {context}"
        
        try:
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "You are J.A.R.V.I.S. Answer the user query using ONLY the provided search context. If context is missing, say you don't know."},
                    {"role": "user", "content": f"Context: {context}\nQuery: {query}"}
                ],
                "temperature": 0
            }
            response = requests.post(endpoint, headers=headers, json=payload, timeout=15)
            if response.status_code == 200:
                return response.json()['choices'][0]['message']['content'].strip()
        except: pass
        return context
