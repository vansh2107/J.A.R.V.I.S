import logging
import threading
import asyncio
import uvicorn
from fastapi import FastAPI, APIRouter, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import os

from .aggregator import LiveStateAggregator
from .bridge import RealtimeUpdateBridge

logger = logging.getLogger("DashboardManager")


class ChatMessage(BaseModel):
    """Body for POST /dashboard/chat/send — a message typed in the web UI."""
    text: str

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
        # Conversation channel: bridges the CLI dialogue (core.conversation_bus)
        # to the web chat UI. Set by _wire_conversation(); None until start().
        self._chat_clients = set()
        self._chat_loop = None
        self._turn_cb = None
        self._server = None

        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _lifespan(_app):
            self.bridge.start_broadcasting(interval_seconds=1.0)
            try:
                yield
            finally:
                self.bridge.stop_broadcasting()

        self.app = FastAPI(title="J.A.R.V.I.S. Dashboard", lifespan=_lifespan)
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

        # ── Service status (dashboard opens before boot finishes) ────────────
        # The UI polls this for the clock and per-service health, so it is
        # accurate from the first second and updates as boot progresses.
        @self.router.get("/status")
        async def dashboard_status():
            from .service_status import get_service_status
            return get_service_status(getattr(self, "_jarvis_engine", None))

        # ── Conversation chat (user inputs + JARVIS replies only) ────────────
        # Live-streams the CLI dialogue over WebSocket. Internal logs / VERONICA
        # / env events never reach this channel — only core.conversation_bus.
        @self.router.websocket("/chat/ws")
        async def chat_websocket(websocket: WebSocket):
            await websocket.accept()
            self._chat_clients.add(websocket)
            # Replay recent history so a newly-opened tab isn't empty.
            try:
                from core.conversation_bus import conversation_bus as _bus
                for turn in _bus.recent(50):
                    await websocket.send_json(turn)
            except Exception as e:
                logger.debug(f"chat replay failed: {e}")
            # Tell the fresh tab the system is online and where things stand.
            try:
                await websocket.send_json({"role": "status", "text": "JARVIS online", "ts": __import__("time").time()})
            except Exception:
                pass
            try:
                while True:
                    # Client→server messages are ignored here; input arrives via
                    # POST /chat/send (cleaner than multiplexing on the socket).
                    await websocket.receive_text()
            except WebSocketDisconnect:
                self._chat_clients.discard(websocket)

        @self.router.post("/chat/send")
        async def chat_send(msg: ChatMessage):
            """Accept a message typed in the web UI and route it into JARVIS.

            Runs handle_command on a worker thread so the event loop is never
            blocked by the (potentially slow, AI-backed) command processing.
            The typed input is echoed before execution so it appears immediately
            and independently of any CLI publisher.
            """
            text = (msg.text or "").strip()
            if not text:
                return {"ok": False, "error": "empty"}
            engine = getattr(self, "_jarvis_engine", None)
            if engine is None:
                return {"ok": False, "error": "engine not ready"}

            # Echo the typed turn immediately. Do not rely on handle_command:
            # the CLI loop has its own publisher, but dashboard HTTP/voice input
            # does not flow through that loop.
            try:
                from core.conversation_bus import conversation_bus as _bus
                _bus.publish_user(text)
                _bus.publish_typing(True)
            except Exception as exc:
                logger.debug(f"chat user echo failed: {exc}")

            def _run():
                try:
                    engine.handle_command(text)
                except Exception as e:
                    logger.debug(f"chat handle_command error: {e}")
                finally:
                    try:
                        from core.conversation_bus import conversation_bus as _bus
                        _bus.publish_typing(False)
                    except Exception:
                        pass

            threading.Thread(target=_run, daemon=True, name="ChatCommand").start()
            return {"ok": True}

        # Serve the chat UI
        @self.router.get("/chat", response_class=HTMLResponse)
        async def get_chat_html():
            html_path = os.path.join(os.path.dirname(__file__), "static", "chat.html")
            try:
                with open(html_path, "r", encoding="utf-8") as f:
                    return HTMLResponse(content=f.read())
            except FileNotFoundError:
                return HTMLResponse(content="<h1>Chat UI not found.</h1>", status_code=404)

        # ── Voice toggle ─────────────────────────────────────────────────────
        # Flips the shared continuous listening session (same engine the HUD
        # mic button drives). Recognised phrases are routed into JARVIS like
        # typed chat, and their text is echoed to the conversation channel.
        @self.router.post("/voice/toggle")
        async def voice_toggle():
            try:
                from modules.voice_input import voice_manager
            except Exception as e:
                return {"ok": False, "error": f"voice engine unavailable: {e}"}
            engine = getattr(self, "_jarvis_engine", None)
            if engine is None:
                return {"ok": False, "error": "engine not ready"}

            def _dispatch(text: str):
                try:
                    from core.conversation_bus import conversation_bus as _bus
                    _bus.publish_user(text)
                    _bus.publish_typing(True)
                except Exception:
                    pass
                try:
                    engine.handle_command(text)
                except Exception as e:
                    logger.debug(f"voice handle_command error: {e}")
                finally:
                    try:
                        from core.conversation_bus import conversation_bus as _bus
                        _bus.publish_typing(False)
                    except Exception:
                        pass

            def _on_result(text: str):
                # Run off the listening thread so a slow command doesn't
                # stall capture.
                threading.Thread(target=_dispatch, args=(text,),
                                 daemon=True, name="VoiceCommand").start()

            active = voice_manager.toggle_continuous(on_result=_on_result)
            return {"ok": True, "listening": active}

        @self.router.get("/voice/status")
        async def voice_status():
            try:
                from modules.voice_input import voice_manager
                return {"ok": True, "listening": voice_manager.is_continuous}
            except Exception as e:
                return {"ok": False, "listening": False, "error": str(e)}

    def _wire_conversation(self):
        """Subscribe to the conversation bus and fan every turn out to all
        connected chat WebSockets. Runs on the dashboard's asyncio loop so the
        (synchronous, CLI-thread) publisher can hand off safely via
        call_soon_threadsafe."""
        from core.conversation_bus import conversation_bus as _bus

        def _on_turn(turn: dict):
            loop = self._chat_loop
            if loop is None:
                return
            try:
                asyncio.run_coroutine_threadsafe(self._broadcast_turn(turn), loop)
            except Exception as e:
                logger.debug(f"chat fan-out failed: {e}")

        if self._turn_cb is not None:
            _bus.unsubscribe(self._turn_cb)
        self._turn_cb = _on_turn
        _bus.subscribe(_on_turn)

        # Announce that the system is online so a freshly-opened dashboard shows
        # it without waiting for the next turn.
        try:
            _bus.publish_status("JARVIS online")
        except Exception:
            pass

    async def _broadcast_turn(self, turn: dict):
        """Send one turn to every connected chat client, dropping dead ones."""
        dead = []
        for ws in list(self._chat_clients):
            try:
                await ws.send_json(turn)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._chat_clients.discard(ws)

    def start(self):
        """Called during system boot to start background streams and the server."""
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
            # Capture the running loop so _wire_conversation can hand turns to
            # it from the CLI thread via run_coroutine_threadsafe.
            self._chat_loop = loop
            config = uvicorn.Config(app=self.app, host=self.host, port=self.port, log_level="warning")
            server = uvicorn.Server(config)
            self._server = server
            try:
                loop.run_until_complete(server.serve())
            except Exception as e:
                logger.debug(f"Dashboard server could not bind to port {self.port}: {e}")
            finally:
                self._chat_loop = None

        # Wire the conversation bus to the chat WebSocket clients now that the
        # server thread exists (the loop is captured inside run_server, but the
        # subscription itself is loop-independent).
        self._wire_conversation()

        self._server_thread = threading.Thread(target=run_server, daemon=True, name="DashboardServer")
        self._server_thread.start()
        if self.host not in ("127.0.0.1", "localhost"):
            logger.warning(
                "Dashboard is listening on %s with NO authentication — "
                "only do this on a trusted network.", self.host)
        logger.info(f"Unified Intelligence Dashboard Engine started on {self.host}:{self.port}.")

    def stop(self):
        self.bridge.stop_broadcasting()
        if self._turn_cb is not None:
            try:
                from core.conversation_bus import conversation_bus as _bus
                _bus.unsubscribe(self._turn_cb)
            except Exception as e:
                logger.debug(f"conversation_bus unsubscribe failed: {e}")
            self._turn_cb = None
        server = self._server
        if server is not None:
            server.should_exit = True
        thread = self._server_thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=3.0)
        self._server = None
        self._server_thread = None
