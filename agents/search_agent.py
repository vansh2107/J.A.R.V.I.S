import logging
from typing import Any, Dict
from core.agent import Agent
from modules.search import SearchManager

class SearchAgent(Agent):
    """
    Agent responsible for web research, news retrieval, and real-time information.
    """
    
    def __init__(self):
        super().__init__("search")

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        query = task.get("input") or task.get("query")
        
        if query:
            answer = SearchManager.answer_query(query)
            return {
                "result": answer,
                "confidence": 0.9,
                "reasoning": "Retrieved via Google Search/NewsAPI and grounded by AI."
            }

        return {"result": None, "confidence": 0.0}

# Singleton instance
search_agent = SearchAgent()
