"""Reflection Agent implementation."""

import json
from typing import Any, Dict, Optional
from agents.base_agent import BaseAgent
from gateway.gateway_client import InferenceGatewayClient
from gateway.schemas import AgentRole
from schemas.hardware import CorrectionTask, FaultClassification


class ReflectionAgent(BaseAgent[Dict[str, Any], CorrectionTask]):
    """Analyzes EDA failures, identifies root causes, and issues targeted correction tasks."""

    def __init__(
        self,
        gateway_client: Optional[InferenceGatewayClient] = None,
        model: Optional[str] = None,
        temperature: float = 0.1,
    ):
        super().__init__(
            role=AgentRole.REFLECTION,
            output_schema=CorrectionTask,
            gateway_client=gateway_client,
            model=model,
            temperature=temperature,
        )

    def execute(
        self,
        input_data: Dict[str, Any],
        run_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        max_repair_attempts: int = 2,
    ) -> CorrectionTask:
        """Analyzes EDA failures with deterministic fault routing & safe fallback."""
        review = input_data.get("review", {}) if isinstance(input_data, dict) else {}
        lint_clean = review.get("lint_clean", True)
        comp_clean = review.get("compilation_clean", True)
        synth_clean = review.get("synthesis_clean", True)
        sim_clean = review.get("simulation_clean", True)
        defects = review.get("defects", []) or []
        defect_msgs = [
            f"{d.get('file') or 'module'}:{d.get('line') or '?'} - {d.get('message', '')}"
            for d in defects
        ]

        # Deterministic fast-path for compile/lint/synthesis defects (saves 20s LLM round-trip)
        if (not lint_clean or not comp_clean or not synth_clean) and defect_msgs:
            return CorrectionTask(
                root_cause_analysis="Lint, compilation, or synthesis defect detected in RTL.",
                target_agent="rtl_coder",
                fault_classification=FaultClassification.RTL_BUG,
                specific_corrections=defect_msgs,
                requires_human_escalation=False,
                escalation_reason=None,
            )

        try:
            task = super().execute(
                input_data,
                run_id=run_id,
                context=context,
                max_repair_attempts=max_repair_attempts,
            )
            # Enforce deterministic routing when lint/compile/synth clearly failed
            if not lint_clean or not comp_clean or not synth_clean:
                task.target_agent = "rtl_coder"
                task.fault_classification = FaultClassification.RTL_BUG
                task.requires_human_escalation = False
                if not task.specific_corrections and defect_msgs:
                    task.specific_corrections = defect_msgs
            elif not sim_clean:
                task.requires_human_escalation = False
                if task.target_agent not in ("rtl_coder", "verification_engineer"):
                    task.target_agent = "rtl_coder"
            return task
        except Exception:
            if not lint_clean or not comp_clean or not synth_clean:
                target = "rtl_coder"
                fault = FaultClassification.RTL_BUG
                cause = "Lint, compilation, or synthesis defect detected in RTL."
            else:
                target = "verification_engineer" if any("tb_" in (d.get("file") or "") or "$fatal" in (d.get("message") or "") for d in defects) else "rtl_coder"
                fault = FaultClassification.VERIFICATION_BUG if target == "verification_engineer" else FaultClassification.RTL_BUG
                cause = "Simulation assertion or timing mismatch detected during verification."
            return CorrectionTask(
                root_cause_analysis=cause,
                target_agent=target,
                fault_classification=fault,
                specific_corrections=defect_msgs or [review.get("summary", "Fix failing EDA check")],
                requires_human_escalation=False,
                escalation_reason=None,
            )

    def format_prompt(self, input_data: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> str:
        example_task = {
            "root_cause_analysis": "Summary of failure root cause from EDA diagnostics",
            "target_agent": "rtl_coder",
            "fault_classification": "RTL_BUG",
            "specific_corrections": [
                "Detailed correction directive 1",
                "Detailed correction directive 2"
            ],
            "requires_human_escalation": False,
            "escalation_reason": None
        }
        prompt = (
            f"You are the Reflection and Error Diagnosis Agent. Analyze these EDA failure reports and determine "
            f"the exact root cause and target agent responsible for fixing the defect.\n\n"
            f"Review Finding & Defect Log:\n{json.dumps(input_data, indent=2)}\n\n"
            f"Guidelines:\n"
            f"1. Accurately assign blame:\n"
            f"   - If compilation, linting, or synthesis failed, or simulation failed with 'x'/'unknown' outputs, this is an **RTL_BUG** -> set 'target_agent': 'rtl_coder'.\n"
            f"   - If lint, compile, and synthesis all passed (`lint_clean: true`, `synthesis_clean: true`), and the failure is a `$fatal` in `tb_*.v` caused by wrong testbench stimulus/timing (e.g. waiting `#100` = 10 cycles while asserting count==1), set 'target_agent': 'verification_engineer' and 'fault_classification': 'VERIFICATION_BUG'.\n"
            f"2. Provide concrete, actionable lines/changes in 'specific_corrections'.\n"
            f"Respond with a JSON object following this EXACT format (do NOT output the schema itself):\n"
            f"{json.dumps(example_task, indent=2)}"
        )
        return prompt
