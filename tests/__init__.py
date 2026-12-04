"""Test package: makes ``src`` importable and exposes the repository paths."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
DATA = os.path.join(ROOT, "data")
DESIGN = os.path.join(DATA, "designs", "gpon_odn.json")
SCENARIOS = os.path.join(DATA, "scenarios")
TRACES = os.path.join(DATA, "traces")
