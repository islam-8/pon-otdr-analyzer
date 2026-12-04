"""ponotdr: OTDR trace simulation, event analysis and design-aware PON acceptance audit."""
from .analyzer import AnalysisParams, AnalysisResult, Event, Section, analyze
from .audit import AuditReport, Auditor, Finding, Limits, audit
from .link import Link, PointEvent, Span, Splitter, Termination, load_link, save_link
from .scenario import Acquisition, Scenario, apply_modifications, load_scenario, run_scenario
from .simulator import InstrumentModel, simulate_trace
from .trace import Trace

__version__ = "1.0.0"

__all__ = [
    "AnalysisParams", "AnalysisResult", "Event", "Section", "analyze",
    "AuditReport", "Auditor", "Finding", "Limits", "audit",
    "Link", "PointEvent", "Span", "Splitter", "Termination", "load_link", "save_link",
    "Acquisition", "Scenario", "apply_modifications", "load_scenario", "run_scenario",
    "InstrumentModel", "simulate_trace", "Trace", "__version__",
]
