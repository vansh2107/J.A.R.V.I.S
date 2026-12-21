import asyncio
import logging
from .base_collector import BaseCollector
from ..environment_events import EnvTopics
from event_bus import bus

class MediaCollector(BaseCollector):
    """Tracks media playback state using Windows SMTC."""
    def __init__(self, poll_interval: float = 3.0):
        super().__init__("Media", poll_interval)

    def get_media_state(self):
        result = {"playing": False, "source": "", "title": "", "status": "nothing"}
        try:
            from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as _MM
            async def _fetch():
                mgr = await _MM.request_async()
                session = mgr.get_current_session()
                if session is None: return result
                pb = session.get_playback_info()
                status = {4: "playing", 5: "paused", 3: "stopped"}.get(pb.playback_status if pb else 0, "nothing")
                title = ""
                try:
                    props = await session.try_get_media_properties_async()
                    t = (props.title or "").strip()
                    a = (props.artist or "").strip()
                    title = f"{a} - {t}" if a else t
                except Exception: pass
                source = ""
                try:
                    raw = (session.source_app_user_model_id or "").lower()
                    for name in ("spotify","chrome","brave","edge","vlc","firefox"):
                        if name in raw:
                            source = name.capitalize()
                            break
                    if not source: source = raw.split("!")[-1].split(".")[0].capitalize()
                except Exception: pass
                return {"playing": status == "playing", "source": source, "title": title, "status": status}
            
            # Using a temporary loop for the async call
            return asyncio.run(_fetch())
        except Exception as e:
            self.logger.debug(f"MediaIntelligence error: {e}")
            return result

    def collect(self):
        if getattr(bus, "is_shut_down", False):
            return
        state = self.get_media_state()
        bus.publish("env.raw.media", state)
