import asyncio
import logging
import json
from typing import List
from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger("RealtimeUpdateBridge")

class RealtimeUpdateBridge:
    """
    Manages active WebSocket connections to the Dashboard UI.
    Broadcasts state diffs and handles client lifecycle.
    """
    def __init__(self, aggregator):
        self.aggregator = aggregator
        self.active_connections: List[WebSocket] = []
        self._running = False
        self._broadcast_task = None

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"Dashboard client connected. Active clients: {len(self.active_connections)}")
        
        # Send initial full state immediately upon connection
        await self.send_full_snapshot(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f"Dashboard client disconnected. Active clients: {len(self.active_connections)}")

    async def send_full_snapshot(self, websocket: WebSocket):
        """Pushes the entire aggregated state to a specific client."""
        snapshot = self.aggregator.get_snapshot()
        try:
            await websocket.send_json({"type": "full_snapshot", "data": snapshot})
        except Exception as e:
            logger.error(f"Failed to send snapshot to client: {e}")

    async def broadcast_state(self):
        """Pushes the current state to all connected clients."""
        if not self.active_connections:
            return
            
        snapshot = self.aggregator.get_snapshot()
        payload = {"type": "state_update", "data": snapshot}
        
        dead_connections = []
        for connection in self.active_connections:
            try:
                await connection.send_json(payload)
            except Exception:
                dead_connections.append(connection)
                
        for dead in dead_connections:
            self.disconnect(dead)

    def start_broadcasting(self, interval_seconds: float = 1.0):
        """Starts a background asyncio task to stream updates periodically."""
        if self._running:
            return
        self._running = True
        
        async def broadcast_loop():
            while self._running:
                await self.broadcast_state()
                await asyncio.sleep(interval_seconds)
                
        # Since the JARVIS orchestrator handles the event loop, we submit the task
        try:
            self._broadcast_task = asyncio.create_task(broadcast_loop())
            logger.info("Realtime Dashboard broadcast bridge online.")
        except RuntimeError:
            logger.debug("Cannot start broadcast bridge: No active asyncio event loop found.")

    def stop_broadcasting(self):
        self._running = False
        if self._broadcast_task:
            self._broadcast_task.cancel()
            self._broadcast_task = None
