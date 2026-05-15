"""
Shared topics for the Environment Awareness subsystem.
Ensures consistency across collectors, engines, and JARVIS core.
"""

class EnvTopics:
    # Raw Collector Events
    RAW_WINDOW_INFO = "env.raw.window"  # {title, process, pid}
    RAW_METRICS = "env.raw.metrics"    # {cpu, ram, battery}
    RAW_IDLE = "env.raw.idle"          # {seconds}
    
    # Processed Events
    WINDOW_CHANGED = "env.window_changed"
    APP_CHANGED = "env.app_changed"
    BROWSER_DOMAIN_CHANGED = "env.browser_domain_changed"
    
    # Inference Events
    FOCUS_SCORE_CHANGED = "env.focus_changed"
    ACTIVITY_CLASSIFIED = "env.activity_changed"
    USER_IDLE_STATE = "env.idle_state_changed"
    
    # Phase 2: Cognitive & Presence
    PRESENCE_CHANGED = "env.presence_changed"
    COGNITIVE_STATE_CHANGED = "env.cognitive_changed"
    SESSION_STARTED = "env.session_started"
    SESSION_ENDED = "env.session_ended"
    ROUTINE_DETECTED = "env.routine_detected"
    
    # Phase 3: Autonomy
    INTENT_PREDICTED = "env.intent_predicted"
    AUTONOMOUS_ACTION_SUGGESTED = "env.action_suggested"
    AUTONOMOUS_ACTION_EXECUTED = "env.action_executed"
    TRUST_LEVEL_CHANGED = "env.trust_changed"
    
    # Phase 4: Persistence & Personality
    PERSONALITY_MODE_CHANGED = "env.personality_changed"
    CONTINUITY_RESTORED = "env.continuity_restored"
    BEHAVIOR_ALERT = "env.behavior_alert"
    ATTENTION_FRAGMENTED = "env.attention_fragmented"
    
    # Phase 5: Cognitive OS
    PLAN_CREATED = "env.plan_created"
    PLAN_STEP_COMPLETED = "env.plan_step"
    PLAN_COMPLETED = "env.plan_done"
    AGENT_STATUS_CHANGED = "env.agent_status"
    HEALTH_SELF_REPAIR = "env.self_repair"
    COGNITIVE_ORCHESTRATION_UPDATE = "env.orchestration_update"
    
    # Phase 6: Embodied Intelligence
    AMBIENT_CONDITIONS_CHANGED = "env.ambient_changed"
    ROOM_MODE_CHANGED = "env.room_mode_changed"
    PHYSICAL_PRESENCE_CHANGED = "env.physical_presence_changed"
    SPATIAL_CONTEXT_UPDATED = "env.spatial_updated"
    PRIVACY_BOUNDARY_ALERT = "env.privacy_alert"
    
    # Final Evolution Tier
    ECOSYSTEM_SYNC = "env.ecosystem_sync"
    DEVICE_TRANSITION = "env.device_transition"
    PREDICTION_VALIDATED = "env.prediction_validated"
    HEALING_ACTION = "env.healing_action"
    RESOURCE_THROTTLE = "env.resource_throttle"
    AMBIENT_PRESENCE_UPDATE = "env.presence_ambient"
    INTERACTION_OPTIMIZED = "env.interaction_optimized"
    
    # Adaptive Response
    ADAPTIVE_RESPONSE_SUGGESTED = "env.adaptive_response_suggested"
    
    # State Updates
    STATE_UPDATED = "env.state_updated"
    
    # Health/System
    COLLECTOR_HEALTH = "env.collector_health"
    SYSTEM_WARNING = "env.system_warning"
