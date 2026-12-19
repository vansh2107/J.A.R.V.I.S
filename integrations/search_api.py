import os
import json
import time
import re
import sys
import logging
import requests
import urllib.parse
import subprocess
import threading
import datetime
from datetime import datetime, timedelta
import psutil
import pygetwindow as gw
import pyautogui
import pyperclip
import win32gui
from typing import Optional, Dict, Any, List, Tuple
import itertools
from utilities.colors import Colors
from modules.action_context import action_ctx, ActionType, PendingAction
from cognition.intent_router import IntentRouter

class SearchManager:
    """Fetches real-time search results and news, integrates with AI responses."""
    
    # Keywords that indicate the query needs live/current data
    SEARCH_KEYWORDS = [
        "news", "latest", "current", "what's going on", "what is going on",
        "happening", "updates", "recent", "today", "situation", "events",
        "search", "find", "look up", "tell me about"
    ]

    # Additional patterns that always need real-time data regardless of SEARCH_KEYWORDS
    REALTIME_PATTERNS = [
        # prices / markets
        r"\bprice\b", r"\bstock\b", r"\bcrypto\b", r"\bbitcoin\b", r"\brate\b",
        r"\bmarket\b", r"\bnifty\b", r"\bsensex\b",
        # scores / sports
        r"\bscore\b", r"\bmatch\b", r"\bipl\b", r"\bwinner\b", r"\bresult\b",
        # weather
        r"\bweather\b", r"\btemperature\b", r"\brain\b", r"\bforecast\b",
        # elections / politics
        r"\belection\b", r"\bvote\b", r"\bminister\b", r"\bgovernment\b",
        # general "who/what/when" about current events
        r"\bwho won\b", r"\bwho is\b", r"\bwhat happened\b", r"\bwhen did\b",
        r"\bhow much\b", r"\bhow many\b",
        # explicit recency
        r"\bright now\b", r"\bthis week\b", r"\bthis month\b", r"\bthis year\b",
        r"\b2024\b", r"\b2025\b", r"\b2026\b",
    ]

    @staticmethod
    def is_search_query(text: str) -> bool:
        """Check if user query is asking for real-time information (keyword-based)."""
        text_lower = text.lower()
        return any(keyword in text_lower for keyword in SearchManager.SEARCH_KEYWORDS)

    @staticmethod
    def needs_realtime(text: str) -> bool:
        """Broader check — returns True if the query needs live data.
        
        Covers both SEARCH_KEYWORDS and REALTIME_PATTERNS so queries like
        'bitcoin price', 'ipl score', 'weather today', 'who won the match'
        are all caught even if they don't contain a SEARCH_KEYWORD.
        """
        text_lower = text.lower()
        if SearchManager.is_search_query(text_lower):
            return True
        return any(re.search(p, text_lower) for p in SearchManager.REALTIME_PATTERNS)

    @staticmethod
    def answer_with_realtime(query: str) -> str:
        """Fetch live data, validate, and generate a grounded AI answer."""
        data = SearchManager.search_google(query)
        if data:
            context = SearchManager.build_search_context(data)
            if context:
                response = SearchManager.generate_search_response(query, context)
                if "INSUFFICIENT_DATA" not in response:
                    return response
        
        # Fallback to NewsAPI if Google lacked strict data
        news_context = SearchManager.fetch_news(query)
        if news_context:
            response = SearchManager.generate_search_response(query, news_context)
            if "INSUFFICIENT_DATA" not in response:
                return response
        
        return "I couldn't find verified live data for that right now, Boss."
    
    @staticmethod
    def search_google(query: str, num_results: int = 5) -> dict:
        """Search Google using Serper API. Returns full JSON response."""
        try:
            api_key = os.getenv("SERPER_API_KEY")
            if not api_key:
                logging.warning("SERPER_API_KEY not found in .env file")
                return {}
            
            url = "https://google.serper.dev/search"
            payload = {
                "q": query,
                "num": num_results
            }
            headers = {
                "X-API-KEY": api_key,
                "Content-Type": "application/json"
            }
            
            from core.http_service import CentralHTTPService
            response = CentralHTTPService.get_session().post(url, json=payload, headers=headers, timeout=10)
            
            if response.status_code != 200:
                logging.error(f"Serper API error ({response.status_code}): {response.text}")
                return {}
            
            return response.json()
            
        except Exception as e:
            logging.error(f"Google search failed: {e}")
            return {}
    
    @staticmethod
    def extract_content(url: str, max_paragraphs: int = 5) -> str:
        """Extract text content from a webpage."""
        try:
            from bs4 import BeautifulSoup
            
            from core.http_service import CentralHTTPService
            response = CentralHTTPService.get_session().get(url, timeout=5, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            })
            
            if response.status_code != 200:
                return ""
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Get text from paragraphs
            paragraphs = [p.get_text().strip() for p in soup.find_all("p") if p.get_text().strip()]
            
            # Limit content size
            content = " ".join(paragraphs[:max_paragraphs])
            
            # Truncate if too long
            if len(content) > 1000:
                content = content[:1000] + "..."
            
            return content
            
        except Exception as e:
            logging.debug(f"Content extraction failed for {url}: {e}")
            return ""
    
    @staticmethod
    def build_search_context(data: dict, extract_content: bool = False) -> str:
        """Build context from search results, prioritizing live boxes."""
        if not data:
            return None
        
        context = "Live Real-Time Search Results:\n\n"
        
        if "sports" in data:
            context += f"[LIVE SPORTS DATA]: {json.dumps(data['sports'])}\n\n"
            
        if "answerBox" in data:
            context += f"[DIRECT ANSWER BOX]: {json.dumps(data['answerBox'])}\n\n"
            
        if "knowledgeGraph" in data:
            context += f"[KNOWLEDGE GRAPH]: {json.dumps(data['knowledgeGraph'])}\n\n"
            
        if "topStories" in data:
            context += "[TOP STORIES]:\n"
            for story in data["topStories"][:3]:
                context += f"- {story.get('title')} ({story.get('date', '')})\n"
            context += "\n"
            
        results = data.get("organic", [])
        if results:
            context += "[ORGANIC SEARCH RESULTS]:\n"
            for i, result in enumerate(results[:4], 1):
                title = result.get("title", "No title")
                snippet = result.get("snippet", "")
                date = result.get("date", "")
                context += f"{i}. {title} (Date: {date})\n   Summary: {snippet}\n"
        
        return context
    
    @staticmethod
    def fetch_news(query: str, max_articles: int = 5) -> str:
        """Fetch latest news from NewsAPI (fallback)."""
        try:
            api_key = os.getenv("NEWS_API_KEY")
            if not api_key:
                return None
            
            # Clean query
            query_clean = query.lower()
            for keyword in SearchManager.SEARCH_KEYWORDS:
                query_clean = query_clean.replace(keyword, "")
            query_clean = query_clean.strip()
            
            if not query_clean:
                return None
            
            url = f"https://newsapi.org/v2/everything"
            params = {
                "q": query_clean,
                "sortBy": "publishedAt",
                "language": "en",
                "apiKey": api_key,
                "pageSize": max_articles
            }
            
            from core.http_service import CentralHTTPService
            response = CentralHTTPService.get_session().get(url, params=params, timeout=10)
            
            if response.status_code != 200:
                return None
            
            data = response.json()
            articles = data.get("articles", [])
            
            if not articles:
                return None
            
            news_text = "Latest news articles:\n\n"
            for i, article in enumerate(articles[:max_articles], 1):
                title = article.get("title", "No title")
                source = article.get("source", {}).get("name", "Unknown")
                description = article.get("description", "")
                
                news_text += f"{i}. {title}\n"
                news_text += f"   Source: {source}\n"
                if description:
                    news_text += f"   {description}\n"
                news_text += "\n"
            
            return news_text
            
        except Exception as e:
            logging.debug(f"News fetch failed: {e}")
            return None
    
    @staticmethod
    def fetch_realtime_info(query: str) -> str:
        """Fetch real-time information using Serper (primary) and NewsAPI (fallback)."""
        data = SearchManager.search_google(query)
        if data:
            context = SearchManager.build_search_context(data, extract_content=False)
            if context:
                return context
        
        # Fallback to NewsAPI
        news_context = SearchManager.fetch_news(query)
        if news_context:
            return news_context
        
        return None
    
    @staticmethod
    def generate_search_response(query: str, context: str) -> str:
        """Generate AI response with search context."""
        from trust.rate_limiter import get_rate_limiter
        global_limiter = get_rate_limiter()
        if global_limiter:
            estimated = int(len(query.split()) * 1.5) + int(len(context.split()) * 1.5) + 200
            allowed, msg = global_limiter.check_limit(estimated)
            if not allowed:
                return "Rate limit reached. Here's what I found:\n\n" + context

        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            return "My apologies, Boss, but the AI API key is missing."

        try:
            system_prompt = """You are JARVIS, a strict, factual AI assistant.
Your ONLY source of truth is the provided real-time search data.
CRITICAL RULES:
1. NEVER guess or use internal knowledge. NEVER use past match data.
2. If asked for a live score, verify the data contains BOTH teams, match status (live/completed), and current score.
3. If the context lacks exact, up-to-date data matching the query, you MUST reply EXACTLY with: INSUFFICIENT_DATA
4. Keep the answer concise, factual, and professional. Do NOT hallucinate.
Example: 'PBKS are currently 145/3 in 16 overs against GT.'
Do NOT add assumptions. Do NOT say 'Based on the search results...'."""

            user_prompt = f"""Search Context:\n{context}\n\nUser Question: {query}\n\nOutput only the answer or INSUFFICIENT_DATA."""

            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": 0.7
            }
            
            from core.http_service import CentralHTTPService
            response = CentralHTTPService.get_session().post(endpoint, headers=headers, json=payload, timeout=20)
            
            if response.status_code == 200:
                res_json = response.json()
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                full_res = res_json['choices'][0]['message']['content'].strip()
                if full_res.startswith("JARVIS:"):
                    full_res = full_res.replace("JARVIS:", "", 1).strip()
                return full_res
            elif response.status_code == 429:
                return "Rate limit reached. Here's what I found:\n\n" + context
            else:
                logging.error(f"AI API Error ({response.status_code}): {response.text}")
                return "Couldn't process the information, Boss. Here's what I found:\n\n" + context
                
        except Exception as e:
            logging.error(f"Search AI generation failed: {e}")
            return "Couldn't process the information, Boss. Here's what I found:\n\n" + context
