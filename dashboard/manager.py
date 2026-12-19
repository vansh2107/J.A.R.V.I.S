import logging
import threading
import uvicorn
from fastapi import FastAPI, APIRouter, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
import os

from .aggregator import LiveStateAggregator
from .bridge import RealtimeUpdateBridge

logger = logging.getLogger("DashboardManager")

class DashboardManager:
    """
    Constructs the operational dashboard routes, orchestrates the realtime bridge,
    and runs a standalone FastAPI/Uvicorn server.
    """
    def __init__(self, port: int = 8080, host: str | None = None):
        # The dashboard has no authentication, so it binds to localhost by
        # default. Set DASHBOARD_HOST=0.0.0.0 to expose it on the LAN.
        self.host = host or os.getenv("DASHBOARD_HOST", "127.0.0.1")
        self.port = port
        self.aggregator = LiveStateAggregator()
        self.bridge = RealtimeUpdateBridge(self.aggregator)
        
        self.app = FastAPI(title="J.A.R.V.I.S. Dashboard")
        self.router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
        
        self._setup_routes()
        self.app.include_router(self.router)
        self._server_thread = None

    def _setup_routes(self):
        """Mounts WebSocket and Static HTML routes."""
        
        @self.router.websocket("/ws")
        async def dashboard_websocket(websocket: WebSocket):
            await self.bridge.connect(websocket)
            try:
                while True:
                    # Keep connection alive, listen for potential dashboard commands
                    data = await websocket.receive_text()
                    logger.debug(f"Received command from dashboard: {data}")
            except WebSocketDisconnect:
                self.bridge.disconnect(websocket)
                
        # Serve the HTML entrypoint
        @self.router.get("/", response_class=HTMLResponse)
        async def get_dashboard_html():
            html_path = os.path.join(os.path.dirname(__file__), "static", "index.html")
            try:
                with open(html_path, "r", encoding="utf-8") as f:
                    return HTMLResponse(content=f.read())
            except FileNotFoundError:
                return HTMLResponse(content="<h1>Dashboard UI not found.</h1>", status_code=404)

    def start(self):
        """Called during system boot to start background streams and the server."""
        self.bridge.start_broadcasting(interval_seconds=1.0)
        
        # Check port availability synchronously before launching the thread
        import socket
        port_available = False
        for p in range(self.port, self.port + 10):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                # Set SO_REUSEADDR to avoid lingering socket bind failures
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((self.host, p))
                s.close()
                self.port = p
                port_available = True
                break
            except OSError:
                continue

        if not port_available:
            logger.warning(f"Unified Intelligence Dashboard Engine could not bind to any port in range {self.port}-{self.port + 9}. Dashboard server disabled.")
            return

        def run_server():
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            config = uvicorn.Config(app=self.app, host=self.host, port=self.port, log_level="warning")
            server = uvicorn.Server(config)
            try:
                loop.run_until_complete(server.serve())
            except Exception as e:
                logger.debug(f"Dashboard server could not bind to port {self.port}: {e}")
            
        self._server_thread = threading.Thread(target=run_server, daemon=True, name="DashboardServer")
        self._server_thread.start()
        if self.host not in ("127.0.0.1", "localhost"):
            logger.warning(
                "Dashboard is listening on %s with NO authentication — "
                "only do this on a trusted network.", self.host)
        logger.info(f"Unified Intelligence Dashboard Engine started on {self.host}:{self.port}.")

    def stop(self):
        self.bridge.stop_broadcasting()
