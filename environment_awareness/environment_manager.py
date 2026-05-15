import logging
from typing import Dict, List, Any
from core.event_bus import bus
from .environment_events import EnvTopics
from .state_aggregator import StateAggregator
from .activity_classifier import ActivityClassifier
from .focus_engine import FocusEngine
from .presence_engine import PresenceEngine
from .session_tracker import SessionTracker
from .temporal_engine import TemporalEngine
from .inference_engine import InferenceEngine
from .adaptive_response_engine import AdaptiveResponseEngine
from .habit_learning_engine import HabitLearningEngine
from .workflow_prediction_engine import WorkflowPredictionEngine
from .workspace_preparation_engine import WorkspacePreparationEngine
from .autonomous_task_manager import AutonomousTaskManager
from .interruption_manager import InterruptionManager
from .proactive_assistance_engine import ProactiveAssistanceEngine
from .relationship_memory_engine import RelationshipMemoryEngine
from .long_term_behavior_model import LongTermBehaviorModel
from .adaptive_personality_engine import AdaptivePersonalityEngine
from .attention_management_engine import AttentionManagementEngine
from .continuity_engine import ContinuityEngine
from .life_pattern_engine import LifePatternEngine
from .predictive_assistance_engine import PredictiveAssistanceEngine
from .context_restoration_engine import ContextRestorationEngine
from .digital_twin_engine import DigitalTwinEngine
from .trust_and_safety_manager import TrustAndSafetyManager
from .cognitive_orchestrator import CognitiveOrchestrator
from .autonomous_planning_engine import AutonomousPlanningEngine
from .self_optimization_engine import SelfOptimizationEngine
from .multi_agent_coordinator import MultiAgentCoordinator
from .workflow_orchestration_engine import WorkflowOrchestrationEngine
from .attention_protection_engine import AttentionProtectionEngine
from .strategic_assistance_engine import StrategicAssistanceEngine
from .autonomous_scheduler import AutonomousScheduler
from .privacy_boundary_manager import PrivacyBoundaryManager
from .ambient_audio_engine import AmbientAudioEngine
from .spatial_awareness_engine import SpatialAwarenessEngine
from .physical_presence_engine import PhysicalPresenceEngine
from .ambient_state_manager import AmbientStateManager
from .embodied_behavior_engine import EmbodiedBehaviorEngine
from .watchdog_manager import WatchdogManager
from .ecosystem_sync_engine import EcosystemSyncEngine
from .cognitive_refinement_engine import CognitiveRefinementEngine
from .ambient_presence_engine import AmbientPresenceEngine

from .vision_awareness_engine import VisionAwarenessEngine
from .wearable_integration_engine import WearableIntegrationEngine
from .smart_device_coordinator import SmartDeviceCoordinator
from .environmental_context_engine import EnvironmentalContextEngine

from .collectors.desktop_collector import DesktopCollector
from .collectors.browser_collector import BrowserCollector
from .collectors.idle_collector import IdleCollector
from .collectors.system_metrics_collector import SystemMetricsCollector
from .collectors.media_collector import MediaCollector
from .collectors.input_collector import InputCollector

class EnvironmentManager:
    """Main entry point for the Environment Awareness subsystem (Step 2)."""
    def __init__(self):
        # Suppress verbose background logging to declutter the terminal
        logging.getLogger("EnvAwareness").setLevel(logging.WARNING)
        
        self.logger = logging.getLogger("EnvAwareness.Manager")
        self.state_aggregator = StateAggregator()
        
        # Engines
        self.activity_classifier = ActivityClassifier()
        self.focus_engine = FocusEngine()
        self.presence_engine = PresenceEngine()
        self.session_tracker = SessionTracker()
        self.temporal_engine = TemporalEngine()
        self.inference_engine = InferenceEngine(self.state_aggregator)
        self.adaptive_response = AdaptiveResponseEngine()
        
        # Phase 3 Engines
        self.habit_learning = HabitLearningEngine()
        self.workflow_prediction = WorkflowPredictionEngine(self.habit_learning)
        self.workspace_prep = WorkspacePreparationEngine()
        self.autonomous_tasks = AutonomousTaskManager()
        self.interruption_manager = InterruptionManager(self.state_aggregator)
        self.proactive_assistance = ProactiveAssistanceEngine(self.state_aggregator)
        
        # Phase 4 Engines
        self.relationship_memory = RelationshipMemoryEngine()
        self.behavior_model = LongTermBehaviorModel()
        self.personality_engine = AdaptivePersonalityEngine(self.state_aggregator)
        self.attention_manager = AttentionManagementEngine(self.state_aggregator)
        self.continuity_engine = ContinuityEngine(self.relationship_memory)
        self.life_pattern = LifePatternEngine()
        self.predictive_assistance = PredictiveAssistanceEngine(self.relationship_memory)
        self.context_restoration = ContextRestorationEngine(self.continuity_engine)
        
        # Phase 5 Engines
        self.digital_twin = DigitalTwinEngine(self.state_aggregator)
        self.trust_manager = TrustAndSafetyManager()
        self.orchestrator = CognitiveOrchestrator(self.state_aggregator)
        self.planning_engine = AutonomousPlanningEngine(self.trust_manager)
        self.self_optimization = SelfOptimizationEngine(self)
        self.multi_agent = MultiAgentCoordinator()
        self.workflow_orchestration = WorkflowOrchestrationEngine()
        self.attention_protection = AttentionProtectionEngine(self.state_aggregator)
        self.strategic_assistance = StrategicAssistanceEngine()
        self.autonomous_scheduler = AutonomousScheduler()
        
        # Final Evolution Tier
        self.watchdog = WatchdogManager(self)
        self.ecosystem_sync = EcosystemSyncEngine(self.state_aggregator)
        self.refinement_engine = CognitiveRefinementEngine()
        self.ambient_presence = AmbientPresenceEngine(self.state_aggregator)
        
        # Phase 6 Engines
        self.privacy_boundary = PrivacyBoundaryManager()
        self.ambient_audio = AmbientAudioEngine()
        self.spatial_awareness = SpatialAwarenessEngine(self.state_aggregator)
        self.physical_presence = PhysicalPresenceEngine(self.state_aggregator)
        self.ambient_state_manager = AmbientStateManager(self.state_aggregator)
        self.embodied_behavior = EmbodiedBehaviorEngine(self.state_aggregator)
        self.vision_awareness = VisionAwarenessEngine(self.privacy_boundary)
        self.wearable_integration = WearableIntegrationEngine(self.privacy_boundary)
        self.smart_devices = SmartDeviceCoordinator()
        self.environmental_context = EnvironmentalContextEngine(self.state_aggregator)
        
        self.collectors = {
            "desktop": DesktopCollector(),
            "browser": BrowserCollector(),
            "idle": IdleCollector(),
            "system": SystemMetricsCollector(),
            "media": MediaCollector(),
            "input": InputCollector()
        }

    def _on_system_speak(self, event):
        """Passes autonomous and adaptive responses to the JARVIS voice engine."""
        message = event.payload.get("message")
        if not message:
            return
        
        try:
            from jarvis import jarvis_say_sync
            from modules.colors import Colors
            jarvis_say_sync(message, Colors.CYAN)
        except ImportError:
            self.logger.error("Could not import jarvis_say_sync from jarvis.py")

    def start(self):
        self.logger.info("Initializing FINAL EVOLUTION: JARVIS Cognitive Ecosystem")
        
        # Subscribe to speech events
        bus.subscribe(EnvTopics.AUTONOMOUS_ACTION_SUGGESTED, self._on_system_speak)
        bus.subscribe(EnvTopics.ADAPTIVE_RESPONSE_SUGGESTED, self._on_system_speak)
        
        # 1. Start state aggregator
        self.state_aggregator.start()
        
        # 2. Start intelligence engines (Phases 1 & 2)
        self.activity_classifier.start()
        self.focus_engine.start()
        self.presence_engine.start()
        self.session_tracker.start()
        self.temporal_engine.start()
        self.inference_engine.start()
        self.adaptive_response.start()
        
        # 3. Start autonomy engines (Phase 3)
        self.habit_learning.start()
        self.workflow_prediction.start()
        self.workspace_prep.start()
        self.autonomous_tasks.start()
        self.interruption_manager.start()
        self.proactive_assistance.start()
        
        # 4. Start persistence & companion engines (Phase 4)
        self.relationship_memory.start()
        self.behavior_model.start()
        self.personality_engine.start()
        self.attention_manager.start()
        self.continuity_engine.start()
        self.life_pattern.start()
        self.predictive_assistance.start()
        self.context_restoration.start()
        
        # 5. Start Cognitive OS Tier (Phase 5)
        self.digital_twin.start()
        self.trust_manager.start()
        self.orchestrator.start()
        self.planning_engine.start()
        self.self_optimization.start()
        self.multi_agent.start()
        self.workflow_orchestration.start()
        self.attention_protection.start()
        self.strategic_assistance.start()
        self.autonomous_scheduler.start()
        
        # 6. Start Final Evolution Tier (Phases 7-11)
        self.watchdog.start()
        self.ecosystem_sync.start()
        self.refinement_engine.start()
        self.ambient_presence.start()
        
        # 7. Start Embodied Intelligence Tier (Phase 6)
        self.privacy_boundary.start()
        self.ambient_audio.start()
        self.spatial_awareness.start()
        self.physical_presence.start()
        self.ambient_state_manager.start()
        self.embodied_behavior.start()
        self.vision_awareness.start()
        self.wearable_integration.start()
        self.smart_devices.start()
        self.environmental_context.start()
        
        # 7. Start collectors
        for name, collector in self.collectors.items():
            try:
                collector.start()
            except Exception as e:
                self.logger.error(f"Failed to start {name} collector: {e}")

    def stop(self):
        self.logger.info("Shutting down Environment Awareness System")
        
        for name, collector in self.collectors.items():
            collector.stop()
            
        self.focus_engine.stop()
        self.activity_classifier.stop()
        self.state_aggregator.stop()

    def get_current_state(self):
        return self.state_aggregator.get_state()
