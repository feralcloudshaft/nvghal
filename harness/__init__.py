# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
Production Options Strategy Harness Architecture.
"""
from .schema import OptionLeg, StrategyContract
from .engine import DeterministicPayoffSensor
from .guard import StrategyHarnessGuard

# Invariant alias satisfying AGENTS.md rule
OptionsMathSensor = DeterministicPayoffSensor

__all__ = ["OptionLeg", "StrategyContract", "DeterministicPayoffSensor", "OptionsMathSensor", "StrategyHarnessGuard"]
