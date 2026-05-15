import time
from dataclasses import dataclass, field, asdict
from typing import Dict, Any, Optional, List

@dataclass
class ActivityProfile:
    """Represents a classified activity with confidence."""
    name: str  # coding, researching, gaming, etc.
    confidence: float  # 0.0 to 1.0
    reason: str
    timestamp: float = field(default_factory=time.time)

@dataclass
class PresenceState:
    device: str  # desktop, phone
    status: str  # active, idle, locked, charging, moving
    timestamp: float = field(default_factory=time.time)

class TrustLevel:
    MANUAL = 0      # Always ask
    SUGGEST = 1     # Suggest in HUD
    CONFIRM = 2     # Auto-perform but ask for confirmation after
    AUTONOMOUS = 3  # Fully silent (low-risk only)

@dataclass
class ActionAudit:
    id: str
    action: str
    timestamp: float = field(default_factory=time.time)
    status: str = "pending" # pending, confirmed, executed, reverted
    reason: str = ""

@dataclass
class SessionInfo:
    id: str
    type: str
    start_time: float
    duration: float = 0.0
    focus_quality: float = 1.0
    interruptions: int = 0
    dominant_apps: List[str] = field(default_factory=list)

@dataclass
class ProjectContext:
    name: str
    last_active: float
    status: str = "ongoing" # ongoing, completed, paused
    files_involved: List[str] = field(default_factory=list)
    tasks_pending: List[str] = field(default_factory=list)

@dataclass
class BehaviorSnapshot:
    peak_focus_hours: List[int] = field(default_factory=list)
    common_distractions: List[str] = field(default_factory=list)
    productivity_score: float = 0.0

@dataclass
class DigitalTwin:
    current_goal: Optional[str] = None
    stress_probability: float = 0.0
    engagement_level: float = 0.0
    workflow_bottleneck: Optional[str] = None

@dataclass
class TrustScore:
    level: int = 1 # TrustLevel.SUGGEST
    successful_actions: int = 0
    reverted_actions: int = 0

@dataclass
class PlanState:
    id: str
    goal: str
    steps: List[Dict[str, Any]]
    status: str = "planning" # planning, active, completed, failed

@dataclass
class AmbientMetrics:
    noise_db: float = 0.0
    lighting_lux: float = 500.0
    room_temp: Optional[float] = None
    is_quiet: bool = True

@dataclass
class RoomState:
    mode: str = "normal" # meeting, gaming, sleep, focus, travel
    occupancy: int = 1
    state: str = "quiet" # quiet, conversational, loud, media

@dataclass
class EcosystemState:
    primary_device: str = "desktop"
    active_devices: List[str] = field(default_factory=list)
    last_sync: float = field(default_factory=time.time)

@dataclass
class HealthReport:
    score: float = 1.0 # 0.0 to 1.0
    stalled_engines: List[str] = field(default_factory=list)
    latency_ms: float = 0.0

@dataclass
class AccuracyMetrics:
    prediction_count: int = 0
    correct_predictions: int = 0
    false_positives: int = 0

@dataclass
class EnvironmentState:
    """The unified live environment state."""
    active_window: str = "Unknown"
    active_app: str = "Unknown"
    browser_domain: Optional[str] = None
    focus_score: float = 1.0
    current_activity: str = "idle"
    activity_confidence: float = 0.0
    idle: bool = False
    idle_seconds: float = 0.0
    tab_switch_rate: int = 0
    youtube_duration: float = 0.0
    media_playing: bool = False
    media_title: Optional[str] = None
    media_source: Optional[str] = None
    system_health: str = "stable"
    cpu_usage: float = 0.0
    ram_usage: float = 0.0
    
    # Intelligence Layers (Phase 2-4)
    presence: str = "unknown"
    cognitive_state: str = "neutral"
    session_type: Optional[str] = None
    session_duration: float = 0.0
    routine_context: str = "unknown"
    predicted_intent: Optional[str] = None
    prediction_confidence: float = 0.0
    trust_level: int = TrustLevel.SUGGEST
    current_project: Optional[str] = None
    unfinished_business: List[str] = field(default_factory=list)
    personality_mode: str = "operational"
    attention_level: float = 1.0
    
    # Cognitive OS Tier (Phase 5-6)
    digital_twin: DigitalTwin = field(default_factory=DigitalTwin)
    trust_score: TrustScore = field(default_factory=TrustScore)
    active_plan: Optional[str] = None
    system_latency: float = 0.0
    ambient: AmbientMetrics = field(default_factory=AmbientMetrics)
    room: RoomState = field(default_factory=RoomState)
    physical_presence: str = "desktop"
    spatial_context: str = "workstation"
    
    # Final Evolution Tier (Phase 7-11)
    ecosystem: EcosystemState = field(default_factory=EcosystemState)
    health: HealthReport = field(default_factory=HealthReport)
    accuracy: AccuracyMetrics = field(default_factory=AccuracyMetrics)
    interaction_quality: float = 1.0
    
    last_updated: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

@dataclass
class CollectorHealth:
    name: str
    is_running: bool
    last_poll: float
    error_count: int = 0
    last_error: Optional[str] = None
