from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

@dataclass
class ActionStep:
    name: str
    action_type: str # e.g., 'command', 'api', 'state_change'
    payload: Dict[str, Any]
    optional: bool = False
    timeout_seconds: float = 10.0
    
@dataclass
class WorkflowTrigger:
    event_type: str
    conditions: Dict[str, Any] = field(default_factory=dict)
    
@dataclass
class Workflow:
    id: str
    name: str
    description: str
    triggers: List[WorkflowTrigger]
    steps: List[ActionStep]
    cooldown_seconds: float = 300.0 # 5 minutes default
    requires_confirmation: bool = False
    is_active: bool = True

class WorkflowRegistry:
    """Stores and loads predefined proactive workflows."""
    def __init__(self):
        self._workflows: Dict[str, Workflow] = {}
        self._load_defaults()

    def _load_defaults(self):
        """Hardcoded default proactive workflows for demonstration."""
        
        # 1. Coding Session Preparation
        coding_wf = Workflow(
            id="wf_coding_session",
            name="Prepare Coding Session",
            description="Launches IDE, silences phone, and sets presence context.",
            triggers=[
                WorkflowTrigger(event_type="presence_changed", conditions={"new_state": "active_on_desktop"}),
                WorkflowTrigger(event_type="habit_identified", conditions={"target": "app_opened:vscode"})
            ],
            steps=[
                ActionStep("Silence Notifications", "system_command", {"command": "set focus mode"}),
                ActionStep("Launch Environment", "system_command", {"command": "open vscode"}),
                ActionStep("Start Focus Music", "system_command", {"command": "play lofi"}, optional=True)
            ],
            cooldown_seconds=3600.0, # 1 hour
            requires_confirmation=True # Asking before mass-opening apps is safer
        )
        self.register(coding_wf)
        
        # 2. Meeting Mode Automation
        meeting_wf = Workflow(
            id="wf_meeting_mode",
            name="Meeting Mode Context",
            description="Mutes system audio and halts notifications.",
            triggers=[
                WorkflowTrigger(event_type="presence_changed", conditions={"new_state": "meeting_mode"})
            ],
            steps=[
                ActionStep("Mute System", "system_command", {"command": "mute volume"}),
                ActionStep("Suppress FRIDAY Alerts", "state_change", {"state": "notifications_paused"})
            ],
            cooldown_seconds=1800.0,
            requires_confirmation=False # Background action, safe to auto-run
        )
        self.register(meeting_wf)
        
        # 3. Nighttime Battery Check
        battery_wf = Workflow(
            id="wf_night_battery",
            name="Nighttime Battery Warning",
            description="Warns if battery is low late at night to ensure alarm wakes user.",
            triggers=[
                WorkflowTrigger(event_type="battery_low", conditions={"is_charging": False})
            ],
            steps=[
                ActionStep("Warn User", "jarvis_say", {"text": "Boss, your phone battery is low. Please charge it before sleeping."})
            ],
            cooldown_seconds=14400.0, # 4 hours
            requires_confirmation=False
        )
        self.register(battery_wf)

    def register(self, workflow: Workflow):
        self._workflows[workflow.id] = workflow

    def get_all(self) -> List[Workflow]:
        return list(self._workflows.values())
    
    def get(self, workflow_id: str) -> Optional[Workflow]:
        return self._workflows.get(workflow_id)
