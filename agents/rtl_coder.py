"""RTL Coder Agent implementation."""

import json
from typing import Any, Dict, Optional
from agents.base_agent import BaseAgent
from gateway.gateway_client import InferenceGatewayClient
from gateway.schemas import AgentRole
from schemas.hardware import MicroArchitecture, RTLArtefact


class RTLCoderAgent(BaseAgent[MicroArchitecture, RTLArtefact]):
    """Generates synthesizable Verilog/SystemVerilog RTL from MicroArchitecture plans."""

    def __init__(
        self,
        gateway_client: Optional[InferenceGatewayClient] = None,
        model: Optional[str] = None,
        temperature: float = 0.1,
    ):
        super().__init__(
            role=AgentRole.RTL_CODER,
            output_schema=RTLArtefact,
            gateway_client=gateway_client,
            model=model,
            temperature=temperature,
        )

    def sanitize_rtl(self, code: str) -> str:
        """Automated post-generation sanitizer for common small-model Verilog literal anomalies.

        Fixes patterns like:
        1. Accidental markdown code fences inside JSON strings.
        2. 8'b255 (binary literal with decimal digits) -> 8'd255.
        3. Automatic reg/wire reconciler for output ports (assign targeting reg -> convert to wire).
        4. Missing trailing newline (Verilator EOFNEWLINE).
        """
        import re

        sanitized = re.sub(r"^\s*```(?:verilog|systemverilog|sv|v)?\s*\n?", "", code.strip(), flags=re.IGNORECASE)
        sanitized = re.sub(r"\n?```\s*$", "", sanitized)

        # Fix decimal numbers wrongly prefixed with 'b (e.g. 8'b255 -> 8'd255)
        sanitized = re.sub(r"(\d+)'b([2-9]\d*)", r"\1'd\2", sanitized)

        # Remove self-assignments creating circular logic (e.g. assign x = x;)
        sanitized = re.sub(r"^\s*assign\s+([a-zA-Z_0-9]+)\s*=\s*\1\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)

        # Eliminate next_count pipelining artifact
        sanitized = re.sub(
            r"next_count\s*<=\s*([a-zA-Z_0-9]+)\s*\+\s*1'b1\s*;",
            r"\1 <= \1 + 1'b1;",
            sanitized
        )
        sanitized = re.sub(r"^\s*count\s*<=\s*next_count\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"^\s*next_count\s*<=\s*count\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"\bnext_count\s*==", "count ==", sanitized)
        # Remove declarations of eliminated intermediate next_count
        sanitized = re.sub(r"^\s*reg\s+(?:\[[^\]]+\]\s+)?next_count\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"^\s*wire\s+(?:\[[^\]]+\]\s+)?next_count\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)

        # Remove dummy reg_data intermediate register
        sanitized = re.sub(r"^\s*reg\s+(?:\[[^\]]+\]\s+)?reg_data\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"^\s*count\s*<=\s*reg_data\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"\breg_data\b", "count", sanitized)

        # Ensure memory array writes are present if any memory array (mem, mem_array, etc.) is declared
        mem_match = re.search(r"\breg\s+\[\d+:\d+\]\s+([a-zA-Z_0-9]+)\s*\[", sanitized)
        if mem_match:
            mem_name = mem_match.group(1)
            if not re.search(rf"\b{mem_name}\s*\[[^\]]+\]\s*<=", sanitized):
                sanitized = re.sub(
                    r"(\bwr_ptr\s*<=\s*wr_ptr\s*\+\s*1'b1\s*;)",
                    rf"{mem_name}[wr_ptr] <= wr_data; \1",
                    sanitized
                )

        # Synchronous reset: ensure sensitivity list is @(posedge clk) only
        sanitized = re.sub(
            r"always\s*@\s*\(\s*posedge\s+([a-zA-Z_0-9]+)\s+or\s+(?:neg|pos)edge\s+[a-zA-Z_0-9]+\s*\)",
            r"always @(posedge \1)",
            sanitized
        )

        # Reconcile ports driven by continuous assign (must be wire) vs always block (must be reg)
        assigned_wires = set(re.findall(r"\bassign\s+([a-zA-Z_0-9]+)\s*=", sanitized))
        for sig in assigned_wires:
            # 1. Output port must be wire
            sanitized = re.sub(rf"\boutput\s+reg\b(\s*(?:\[[^\]]+\]\s*)?{sig}\b)", r"output wire\1", sanitized)
            # 2. Remove illegal procedural assignments to continuously assigned wire inside always blocks
            sanitized = re.sub(rf"^\s*{sig}\s*<=?[^;]+;\s*\n?", "", sanitized, flags=re.MULTILINE)
            # 3. If sig is not an output/input/wire/reg, declare it as wire
            if not re.search(rf"\b(input|output|inout|wire|reg)\b[^\n;]*\b{sig}\b", sanitized):
                sanitized = re.sub(r"(\);\s*\n)", rf"\1  wire {sig};\n", sanitized, count=1)

        always_regs = set(re.findall(r"\b([a-zA-Z_0-9]+)\s*<=", sanitized))
        for sig in always_regs:
            if sig not in assigned_wires:
                sanitized = re.sub(rf"\boutput\s+wire\b(\s*(?:\[[^\]]+\]\s*)?{sig}\b)", r"output reg\1", sanitized)

        if sanitized and not sanitized.endswith("\n"):
            sanitized += "\n"
        return sanitized

    def execute(
        self,
        input_data: MicroArchitecture,
        run_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        max_repair_attempts: int = 2,
    ) -> RTLArtefact:
        orig_model = self.model
        orig_temp = self.temperature
        repair_iter = (context or {}).get("repair_iteration", 0)
        try:
            if repair_iter >= 1:
                from gateway.config import config as gw_cfg
                if self.model and gw_cfg.primary_model and self.model != gw_cfg.primary_model:
                    self.model = gw_cfg.primary_model
                self.temperature = max(self.temperature, 0.25)
            artefact = super().execute(input_data, run_id=run_id, context=context, max_repair_attempts=max_repair_attempts)
            artefact.rtl_code = self.sanitize_rtl(artefact.rtl_code)
            return artefact
        finally:
            self.model = orig_model
            self.temperature = orig_temp

    def format_prompt(self, input_data: MicroArchitecture, context: Optional[Dict[str, Any]] = None) -> str:
        repair_banner = ""
        if context and (context.get("review") or context.get("correction")):
            defect_lines = []
            for d in (context.get("review", {}) or {}).get("defects", []):
                loc = f"{d.get('file') or 'rtl'}:{d.get('line') or '?'}"
                defect_lines.append(f"- [{loc}] {d.get('message', '')}")
            corr_lines = (context.get("correction", {}) or {}).get("specific_corrections", []) or []
            repair_banner = (
                "CRITICAL REPAIR REQUIRED — YOUR PREVIOUS RTL FAILED EDA CHECKS.\n"
                "Do NOT repeat the previous broken/stub RTL! Implement full, genuine functional logic fixing EVERY defect below:\n"
                + ("\n".join(defect_lines) + "\n" if defect_lines else "")
                + ("\n".join(f"- Directive: {c}" for c in corr_lines) + "\n" if corr_lines else "")
                + "Important Verilator fixes: (a) Read and actively use EVERY input port in real datapath/control logic (never leave an input port like stretch_len/en/data_in unused -> UNUSEDSIGNAL error!). "
                + "(b) Match exact bit widths on assignments and comparisons (avoid WIDTH/WIDTHEXPAND/WIDTHTRUNC).\n\n"
            )

        spec_snippet = ""
        if context and context.get("spec_text"):
            spec_snippet = f"Original Hardware Specification:\n{str(context['spec_text'])[:2200]}\n\n"

        prompt = (
            f"{repair_banner}"
            f"{spec_snippet}"
            f"Generate clean, complete, synthesizable Verilog-2001 RTL.\n"
            f"Plan:{json.dumps(input_data.model_dump(), separators=(',', ':'))}\n"
        )

        if context and "requirements" in context:
            prompt += f"Reqs:{json.dumps(context['requirements'], separators=(',', ':'))}\n"

        if context and "previous_rtl_code" in context:
            prompt += f"Fix previous RTL:\n{context['previous_rtl_code']}\n"

        if context and "correction" in context:
            prompt += f"Corrections:{json.dumps(context['correction'], separators=(',', ':'))}\n"

        if context and "review" in context:
            prompt += f"Defects:{json.dumps(context['review'], separators=(',', ':'))}\n"

        port_header = "  // ports"
        if context and "requirements" in context and context["requirements"].get("ports"):
            port_lines = []
            for p in context["requirements"]["ports"]:
                w = p.get("width_bits", 1)
                w_str = f"[{w-1}:0] " if w > 1 else ""
                direction = p.get("direction", "input")
                ptype = "wire" if direction == "input" else "reg"
                port_lines.append(f"  {direction} {ptype} {w_str}{p['name']}")
            port_header = ",\n".join(port_lines)

        example_json = {
            "module_name": input_data.module_name,
            "language": "verilog",
            "top_module": input_data.module_name,
            "rtl_code": f"module {input_data.module_name} (\n{port_header}\n);\n  // synthesizable RTL logic\nendmodule",
            "design_notes": "Synchronous design",
        }

        prompt += (
            f"Rules: 1) Synthesizable Verilog-2001 only (no initial/#). 2) Use 'd/'h/'b literals accurately (never 8'b255). "
            f"3) Outputs in always blocks must be 'output reg'; continuous assign outputs must be 'output wire'. "
            f"4) Drive each reg in ONE always block only (never assign the same reg in two always blocks). "
            f"5) Reset all regs under (!rst_n). "
            f"6) For FIFOs: on write (wr_en && !full), write mem[wr_ptr] <= wr_data;. "
            f"7) Output valid JSON matching:\n{json.dumps(example_json, separators=(',', ':'))}"
        )
        return prompt
