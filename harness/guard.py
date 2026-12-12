import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Tuple
from pydantic import ValidationError
from .schema import StrategyContract
from .engine import DeterministicPayoffSensor

class StrategyHarnessGuard:
    def __init__(self, trace_path: str = "audit_receipts.jsonl"):
        self.trace_file = Path(trace_path)
        self.sensor = DeterministicPayoffSensor()

    def inspect_and_certify(self, candidate_payload: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        # 1. Pydantic v2 Schema Gate
        try:
            contract = StrategyContract(**candidate_payload)
        except ValidationError as e:
            receipt = self._build_receipt(
                success=False,
                stage="SCHEMA_VALIDATION",
                errors=e.errors(),
                payload=candidate_payload
            )
            return False, receipt

        # 2. Computational Math Sensor Gate
        metrics = self.sensor.evaluate_strategy(contract)

        # 3. Policy & Guardrail Gates
        violations = []
        if not metrics["is_risk_defined"]:
            violations.append("POLICY_ERROR: Undefined risk detected. Unhedged options strictly banned.")
        if metrics["max_loss"] > contract.max_risk_tolerance:
            violations.append(f"RISK_ERROR: Max loss ₹{metrics['max_loss']} exceeds limit ₹{contract.max_risk_tolerance}")
        if metrics["margin_required"] > contract.max_capital_allocated:
            violations.append(f"MARGIN_ERROR: Required ₹{metrics['margin_required']} exceeds budget ₹{contract.max_capital_allocated}")

        if violations:
            contract.status = "REJECTED"
            receipt = self._build_receipt(
                success=False,
                stage="POLICY_VALIDATION",
                errors=violations,
                metrics=metrics,
                payload=contract.model_dump()
            )
            return False, receipt

        # 4. Certified Verification
        contract.status = "VERIFIED"
        receipt = self._build_receipt(
            success=True,
            stage="CERTIFIED",
            metrics=metrics,
            payload=contract.model_dump()
        )
        self._append_receipt(receipt)
        return True, receipt

    def _build_receipt(self, success: bool, stage: str, **kwargs) -> Dict[str, Any]:
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "passed": success,
            "gate_stage": stage,
            **kwargs
        }

    def _append_receipt(self, receipt: Dict[str, Any]):
        with self.trace_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(receipt) + "\n")
