"""
agents/testing_agent.py - J.A.R.V.I.S Central Testing Agent

The primary agent that coordinates all testing activities.
Inherits from Agent base class and integrates cleanly with the
existing Multi-Agent Architecture, Event Bus, and Orchestrator.

Does NOT duplicate:
  - Event Bus (reuses core/event_bus.py)
  - Operational monitoring (reuses core/operational.py)
  - Persistent memory (reuses persistent_memory.py)
  - Context engine (reuses context_engine.py)
  - Logging infrastructure (reuses logs/event_history.jsonl + logs.json)
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.agent import Agent
from core.event_bus import bus, EventPriority


# ---------------------------------------------------------------------------
# TEST RESULT STRUCTURES
# ---------------------------------------------------------------------------

class TestStatus(Enum):
    PENDING   = "pending"
    RUNNING   = "running"
    PASSED    = "passed"
    FAILED    = "failed"
    SKIPPED   = "skipped"
    ERROR     = "error"


class TestCategory(Enum):
    UNIT              = "unit"
    INTEGRATION       = "integration"
    WORKFLOW          = "workflow"
    STRESS            = "stress"
    FAILURE_RECOVERY  = "failure_recovery"
    PERFORMANCE       = "performance"
    CONVERSATIONAL    = "conversational"
    VISION            = "vision"
    CONTEXT           = "context"
    AGENT_COORDINATION = "agent_coordination"


@dataclass
class TestResult:
    test_id:      str
    test_name:    str
    category:     str
    status:       str = TestStatus.PENDING.value
    passed:       bool = False
    duration_ms:  float = 0.0
    confidence:   float = 0.0
    message:      str = ""
    details:      Dict[str, Any] = field(default_factory=dict)
    timestamp:    str = field(default_factory=lambda: datetime.now().isoformat())
    error:        Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TestSuiteResult:
    suite_id:     str
    suite_name:   str
    started_at:   str
    completed_at: str = ""
    total:        int = 0
    passed:       int = 0
    failed:       int = 0
    skipped:      int = 0
    errors:       int = 0
    duration_ms:  float = 0.0
    results:      List[TestResult] = field(default_factory=list)
    health_score: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["results"] = [r.to_dict() for r in self.results]
        return d


# ---------------------------------------------------------------------------
# CENTRAL TESTING AGENT
# ---------------------------------------------------------------------------

class TestingAgent(Agent):
    """
    Central Testing Agent for J.A.R.V.I.S.

    Coordinates all test execution, collects metrics, detects failures,
    generates reports, and monitors regressions. Operates independently
    and supports automated, scheduled, and manual testing modes.

    Integrates with:
      - Event Bus (publishes TestStarted, TestCompleted, TestFailed events)
      - Operational Manager (reuses health metrics)
      - Persistent Memory (reads sessions.json for regression baseline)
      - Context Engine (validates context accuracy)
      - All 10 specialized agents (coordination tests)
    """

    REPORT_DIR = "logs/test_reports"

    def __init__(self):
        super().__init__("testing")
        self._results:    List[TestResult]      = []
        self._suites:     List[TestSuiteResult] = []
        self._lock        = threading.Lock()
        self._stop_evt    = threading.Event()
        self._sched_thread: Optional[threading.Thread] = None
        self._baseline:   Optional[Dict[str, Any]] = None

        # Sub-engines (initialized lazily to avoid circular imports at module load)
        self._scenario_engine:   Optional["ScenarioExecutionEngine"]   = None
        self._stress_engine:     Optional["StressTestingSystem"]        = None
        self._failure_injector:  Optional["FailureInjectionSystem"]     = None
        self._perf_profiler:     Optional["PerformanceProfiler"]        = None
        self._regression_engine: Optional["RegressionDetectionEngine"]  = None
        self._reporter:          Optional["AutomatedReportingSystem"]   = None

        os.makedirs(self.REPORT_DIR, exist_ok=True)

    # ── Lifecycle ─────────────────────────────────────────────────────────

    def start(self):
        self.running = True
        self._init_sub_engines()
        self._setup_event_listeners()
        logging.info("TestingAgent: Online.")

    def stop(self):
        self.running = False
        self._stop_evt.set()
        if self._sched_thread and self._sched_thread.is_alive():
            self._sched_thread.join(timeout=5)
        logging.info("TestingAgent: Offline.")

    def _init_sub_engines(self):
        """Lazy-initialize sub-engines after all agents are registered."""
        from testing.scenario_engine    import ScenarioExecutionEngine
        from testing.stress_system      import StressTestingSystem
        from testing.failure_injector   import FailureInjectionSystem
        from testing.perf_profiler      import PerformanceProfiler
        from testing.regression_engine  import RegressionDetectionEngine
        from testing.report_system      import AutomatedReportingSystem

        self._scenario_engine   = ScenarioExecutionEngine(self)
        self._stress_engine     = StressTestingSystem(self)
        self._failure_injector  = FailureInjectionSystem(self)
        self._perf_profiler     = PerformanceProfiler(self)
        self._regression_engine = RegressionDetectionEngine(self)
        self._reporter          = AutomatedReportingSystem(self)

    def _setup_event_listeners(self):
        """Subscribe to bus events for passive monitoring during tests."""
        bus.subscribe("ActionFailed",   self._on_action_failed)
        bus.subscribe("AgentHeartbeat", self._on_agent_heartbeat)

    # ── Event Handlers ────────────────────────────────────────────────────

    def _on_action_failed(self, event):
        """Track failures observed during live operation."""
        self.publish_event("TestObservation", {
            "type": "action_failure",
            "payload": event.payload,
            "correlation_id": event.correlation_id,
        }, priority="LOW")

    def _on_agent_heartbeat(self, event):
        """Track agent liveness for coordination tests."""
        pass  # OperationalManager already handles this

    # ── Core Test Execution ───────────────────────────────────────────────

    def run_test(self, test_fn: Callable[[], Tuple[bool, str, Dict]],
                 test_name: str, category: TestCategory,
                 correlation_id: str = None) -> TestResult:
        """
        Execute a single test function and record the result.

        test_fn must return: (passed: bool, message: str, details: dict)
        """
        test_id = str(uuid.uuid4())[:8]
        cid = correlation_id or str(uuid.uuid4())

        result = TestResult(
            test_id=test_id,
            test_name=test_name,
            category=category.value,
            status=TestStatus.RUNNING.value,
        )

        self.publish_event("TestStarted", {
            "test_id": test_id,
            "test_name": test_name,
            "category": category.value,
        }, priority="LOW", correlation_id=cid)

        start = time.perf_counter()
        try:
            passed, message, details = test_fn()
            result.passed     = passed
            result.message    = message
            result.details    = details or {}
            result.status     = TestStatus.PASSED.value if passed else TestStatus.FAILED.value
            result.confidence = details.get("confidence", 1.0) if details else 1.0
        except Exception as exc:
            result.passed  = False
            result.status  = TestStatus.ERROR.value
            result.message = f"Exception: {exc}"
            result.error   = str(exc)
            logging.error(f"TestingAgent: Test '{test_name}' raised exception: {exc}")
        finally:
            result.duration_ms = (time.perf_counter() - start) * 1000

        with self._lock:
            self._results.append(result)

        event_type = "TestPassed" if result.passed else "TestFailed"
        self.publish_event(event_type, {
            "test_id": test_id,
            "test_name": test_name,
            "duration_ms": result.duration_ms,
            "message": result.message,
        }, priority="LOW", correlation_id=cid)

        status_icon = "✓" if result.passed else "✗"
        logging.info(f"[{status_icon}] {test_name} ({result.duration_ms:.1f}ms) — {result.message}")

        return result

    def run_suite(self, suite_name: str,
                  tests: List[Tuple[Callable, str, TestCategory]],
                  parallel: bool = False) -> TestSuiteResult:
        """
        Execute a named test suite.

        tests: list of (test_fn, test_name, category) tuples
        parallel: run tests concurrently (use only for independent tests)
        """
        suite_id = str(uuid.uuid4())[:8]
        suite = TestSuiteResult(
            suite_id=suite_id,
            suite_name=suite_name,
            started_at=datetime.now().isoformat(),
        )

        self.publish_event("SuiteStarted", {
            "suite_id": suite_id,
            "suite_name": suite_name,
            "test_count": len(tests),
        }, priority="MEDIUM")

        results: List[TestResult] = []

        if parallel:
            threads = []
            result_store: Dict[int, TestResult] = {}

            def _run(idx, fn, name, cat):
                result_store[idx] = self.run_test(fn, name, cat)

            for i, (fn, name, cat) in enumerate(tests):
                t = threading.Thread(target=_run, args=(i, fn, name, cat), daemon=True)
                threads.append(t)
                t.start()
            for t in threads:
                t.join(timeout=30)
            results = [result_store[i] for i in sorted(result_store)]
        else:
            for fn, name, cat in tests:
                results.append(self.run_test(fn, name, cat))

        suite.results      = results
        suite.total        = len(results)
        suite.passed       = sum(1 for r in results if r.status == TestStatus.PASSED.value)
        suite.failed       = sum(1 for r in results if r.status == TestStatus.FAILED.value)
        suite.skipped      = sum(1 for r in results if r.status == TestStatus.SKIPPED.value)
        suite.errors       = sum(1 for r in results if r.status == TestStatus.ERROR.value)
        suite.duration_ms  = sum(r.duration_ms for r in results)
        suite.completed_at = datetime.now().isoformat()
        suite.health_score = (suite.passed / suite.total * 100) if suite.total > 0 else 0.0

        with self._lock:
            self._suites.append(suite)

        self.publish_event("SuiteCompleted", {
            "suite_id": suite_id,
            "suite_name": suite_name,
            "passed": suite.passed,
            "failed": suite.failed,
            "health_score": suite.health_score,
        }, priority="MEDIUM")

        return suite

    # ── Scheduled Testing ─────────────────────────────────────────────────

    def start_scheduled_testing(self, interval_minutes: int = 60):
        """Run full validation suite on a schedule."""
        def _loop():
            while not self._stop_evt.is_set():
                self._stop_evt.wait(interval_minutes * 60)
                if not self._stop_evt.is_set():
                    logging.info("TestingAgent: Running scheduled validation...")
                    self.run_full_validation(mode="scheduled")

        self._sched_thread = threading.Thread(target=_loop, daemon=True,
                                               name="TestingAgent_Scheduler")
        self._sched_thread.start()
        logging.info(f"TestingAgent: Scheduled testing every {interval_minutes} min.")

    # ── Full Validation ───────────────────────────────────────────────────

    def run_full_validation(self, mode: str = "manual") -> Dict[str, Any]:
        """
        Run the complete validation suite across all test categories.
        Returns a summary dict with health scores and regression alerts.
        """
        from testing.test_suites import (
            get_unit_tests,
            get_integration_tests,
            get_workflow_tests,
            get_context_tests,
            get_memory_tests,
            get_agent_coordination_tests,
            get_conversational_tests,
            get_personality_tests,
            get_event_bus_tests,
            get_operational_tests,
        )

        logging.info(f"TestingAgent: Starting full validation [mode={mode}]")
        start = time.perf_counter()

        suites = [
            ("Unit Tests",               get_unit_tests(),               False),
            ("Integration Tests",        get_integration_tests(),        False),
            ("Context Tests",            get_context_tests(),            False),
            ("Memory Tests",             get_memory_tests(),             False),
            ("Conversational Tests",     get_conversational_tests(),     False),
            ("Personality Tests",        get_personality_tests(),        False),
            ("Event Bus Tests",          get_event_bus_tests(),          True),
            ("Agent Coordination Tests", get_agent_coordination_tests(), False),
            ("Workflow Tests",           get_workflow_tests(),           False),
            ("Operational Tests",        get_operational_tests(),        False),
        ]

        all_suites: List[TestSuiteResult] = []
        for suite_name, tests, parallel in suites:
            suite = self.run_suite(suite_name, tests, parallel=parallel)
            all_suites.append(suite)

        total_duration = (time.perf_counter() - start) * 1000

        # Regression check
        regression_alerts = []
        if self._regression_engine:
            regression_alerts = self._regression_engine.check(all_suites)

        # Generate report
        report_path = None
        if self._reporter:
            report_path = self._reporter.generate(all_suites, regression_alerts, mode)

        summary = self._build_summary(all_suites, total_duration, regression_alerts, report_path)
        logging.info(f"TestingAgent: Full validation complete. Health: {summary['overall_health']:.1f}%")
        return summary

    def _build_summary(self, suites: List[TestSuiteResult],
                       total_ms: float,
                       regression_alerts: List[str],
                       report_path: Optional[str]) -> Dict[str, Any]:
        total   = sum(s.total  for s in suites)
        passed  = sum(s.passed for s in suites)
        failed  = sum(s.failed for s in suites)
        errors  = sum(s.errors for s in suites)
        health  = (passed / total * 100) if total > 0 else 0.0

        return {
            "overall_health":    round(health, 1),
            "total_tests":       total,
            "passed":            passed,
            "failed":            failed,
            "errors":            errors,
            "duration_ms":       round(total_ms, 1),
            "regression_alerts": regression_alerts,
            "report_path":       report_path,
            "suites": [
                {
                    "name":         s.suite_name,
                    "health_score": round(s.health_score, 1),
                    "passed":       s.passed,
                    "failed":       s.failed,
                }
                for s in suites
            ],
        }

    # ── Scenario / Stress / Failure Injection ─────────────────────────────

    def run_scenario(self, scenario_name: str) -> TestSuiteResult:
        """Run a named workflow simulation scenario."""
        if self._scenario_engine:
            return self._scenario_engine.run(scenario_name)
        raise RuntimeError("ScenarioExecutionEngine not initialized")

    def run_stress_test(self, target: str = "event_bus",
                        duration_seconds: int = 30) -> Dict[str, Any]:
        """Run a stress test against a specific subsystem."""
        if self._stress_engine:
            return self._stress_engine.run(target, duration_seconds)
        raise RuntimeError("StressTestingSystem not initialized")

    def inject_failure(self, failure_type: str) -> Dict[str, Any]:
        """Inject a specific failure type and validate recovery."""
        if self._failure_injector:
            return self._failure_injector.inject(failure_type)
        raise RuntimeError("FailureInjectionSystem not initialized")

    def get_performance_report(self) -> Dict[str, Any]:
        """Return current performance profiling data."""
        if self._perf_profiler:
            return self._perf_profiler.get_report()
        return {}

    # ── handle_task (Orchestrator Interface) ──────────────────────────────

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """Handle tasks routed by the Orchestrator."""
        action = task.get("action", "")

        if action == "run_full_validation":
            result = self.run_full_validation(mode="orchestrator")
            return {"result": result, "confidence": 1.0}

        elif action == "run_scenario":
            scenario = task.get("scenario", "coding_session")
            suite = self.run_scenario(scenario)
            return {"result": suite.to_dict(), "confidence": 1.0}

        elif action == "run_stress":
            target   = task.get("target", "event_bus")
            duration = task.get("duration", 30)
            result   = self.run_stress_test(target, duration)
            return {"result": result, "confidence": 1.0}

        elif action == "inject_failure":
            failure_type = task.get("failure_type", "agent_crash")
            result = self.inject_failure(failure_type)
            return {"result": result, "confidence": 1.0}

        elif action == "get_health":
            from core.operational import operational
            health = operational.get_system_health()
            return {"result": health, "confidence": 1.0}

        elif action == "get_results":
            with self._lock:
                return {
                    "result": [r.to_dict() for r in self._results[-50:]],
                    "confidence": 1.0,
                }

        elif action == "get_performance":
            return {"result": self.get_performance_report(), "confidence": 1.0}

        return {"result": None, "confidence": 0.0, "reasoning": f"Unknown action: {action}"}

    # ── Utility ───────────────────────────────────────────────────────────

    def get_recent_results(self, n: int = 20) -> List[TestResult]:
        with self._lock:
            return list(self._results[-n:])

    def get_suite_history(self) -> List[TestSuiteResult]:
        with self._lock:
            return list(self._suites)

    def clear_results(self):
        with self._lock:
            self._results.clear()
            self._suites.clear()


# Singleton instance
testing_agent = TestingAgent()
