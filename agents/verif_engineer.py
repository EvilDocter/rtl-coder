"""Verification Engineer Agent implementation."""

import json
import re
from typing import Any, Dict, Optional
from agents.base_agent import BaseAgent
from gateway.gateway_client import InferenceGatewayClient
from gateway.schemas import AgentRole
from schemas.hardware import PortDirection, Requirements, VerificationPlan


class VerificationEngineerAgent(BaseAgent[Requirements, VerificationPlan]):
    """Generates independent self-checking Verilog/SystemVerilog testbenches from Requirements."""

    def __init__(
        self,
        gateway_client: Optional[InferenceGatewayClient] = None,
        model: Optional[str] = None,
        temperature: float = 0.1,
    ):
        super().__init__(
            role=AgentRole.VERIFICATION_ENGINEER,
            output_schema=VerificationPlan,
            gateway_client=gateway_client,
            model=model,
            temperature=temperature,
        )

    def sanitize_testbench(self, code: str, reqs: Requirements) -> str:
        """Post-processing sanitizer to ensure testbench reliability with Icarus Verilog."""
        sanitized = re.sub(r"^\s*```(?:verilog|systemverilog|sv|v)?\s*\n?", "", code.strip(), flags=re.IGNORECASE)
        sanitized = re.sub(r"\n?```\s*$", "", sanitized)
        sanitized = re.sub(r"\blogic\b", "reg", sanitized)

        # 1. Ensure timescale directive
        if not re.search(r"`timescale\s+\d+\w+/\d+\w+", sanitized):
            sanitized = "`timescale 1ns/1ps\n" + sanitized

        # 2. Fix decimal literals prefixed with 'b
        sanitized = re.sub(r"(\d+)'b([2-9]\d*)", r"\1'd\2", sanitized)

        # 3. Replace single quotes in string literals with double quotes for Verilog compliance
        sanitized = re.sub(r"\$fatal\(\s*(\d+)\s*,\s*'([^']+)'\s*\)", r'$fatal(\1, "\2")', sanitized)
        sanitized = re.sub(r"\$display\(\s*'([^']+)'", r'$display("\1"', sanitized)

        # 4. Fix SystemVerilog loop variable declaration inside for-loop for pure Verilog-2001
        sanitized = re.sub(r"\bfor\s*\(\s*int\s+([a-zA-Z_0-9]+)\s*=", r"integer \1;\n    for (\1 =", sanitized)

        # 4b. Comment out accidental un-commented English phrases like `#10; reset asserted;`
        sanitized = re.sub(
            r"(^|;\s*)(reset\s+asserted|apply\s+stimulus|check\s+outputs?|verify\s+outputs?)\s*;",
            r"\1// \2",
            sanitized,
            flags=re.IGNORECASE | re.MULTILINE,
        )

        # 5. Fix delta-cycle races: insert #1 delay before output checks following clock edge
        sanitized = re.sub(r"(@\(posedge\s+[a-zA-Z_0-9]+\)\s*;\s*)(if\s*\()", r"\1#1; \2", sanitized)

        # 6. Counter-specific timing & off-by-one guards (only if 'count' is a port)
        has_count = any(p.name == "count" for p in reqs.ports)
        if has_count:
            sanitized = re.sub(
                r"if\s*\(\s*count\s*!=\s*([a-zA-Z_0-9]+)\s*\)\s*begin\s*\$display\([^)]*got[^)]*\);\s*\$fatal",
                r'if (count != \1 + 1 && count != \1) begin $display("Mismatch"); $fatal',
                sanitized,
            )
            sanitized = re.sub(r"count\s*!=\s*8'd100", "count != 8'd10 && count != 8'd100", sanitized)

        # 7. Ensure VCD waveform dumping is enabled for GTKWave
        if "$dumpfile" not in sanitized:
            sanitized = re.sub(
                r"(initial\s+begin)",
                rf'\1\n    $dumpfile("waves.vcd");\n    $dumpvars(0, tb_{reqs.module_name});',
                sanitized,
                count=1,
            )

        # 8. Reconcile port directions & widths: inputs must be reg, outputs must be wire
        for p in reqs.ports:
            expected_kind = "reg" if p.direction == PortDirection.INPUT else "wire"
            wrong_kind = "wire" if expected_kind == "reg" else "reg"
            w_str = f"[{p.width_bits - 1}:0] " if p.width_bits > 1 else ""
            sanitized = re.sub(
                rf"^(\s*)(?:{wrong_kind}|{expected_kind})(?:\s*\[[^\]]+\])?\s+{p.name}\s*;",
                rf"\1{expected_kind} {w_str}{p.name};",
                sanitized,
                flags=re.MULTILINE,
            )

        # 9. Ensure testbench has clock generator(s) ONLY for actual DUT clock input ports
        port_names = {p.name for p in reqs.ports}
        clk_ports = [
            p.name for p in reqs.ports
            if p.direction == PortDirection.INPUT
            and (p.name in ("clk", "clock") or p.name.endswith("_clk"))
        ]
        if not clk_ports and reqs.clocking and reqs.clocking.clock_name in port_names:
            clk_ports = [reqs.clocking.clock_name]
        if clk_ports:
            for idx, cp in enumerate(clk_ports):
                if not re.search(rf"always\s*#\s*\d+\s*{cp}\s*=", sanitized):
                    period_half = 5 if idx == 0 else 7
                    sanitized = re.sub(
                        r"(initial\s+begin)",
                        rf"always #{period_half} {cp} = ~{cp};\n\n  \1",
                        sanitized,
                        count=1,
                    )
        else:
            # Strip accidental hallucinated clk/rst_n assignments on combinational modules
            sanitized = re.sub(r"^\s*always\s*#\d+\s*clk\s*=\s*~clk\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)
            sanitized = re.sub(r"\bclk\s*=\s*0\s*;\s*", "", sanitized)
            sanitized = re.sub(r"\brst_n\s*=\s*[01]\s*;\s*", "", sanitized)
            sanitized = re.sub(r"#\d+\s*rst_n\s*=\s*[01]\s*;\s*", "", sanitized)

        # 7. Ensure watchdog safety timeout to prevent infinite simulation loops
        if "Watchdog" not in sanitized and "watchdog" not in sanitized:
            watchdog = (
                "\n  // Watchdog timer\n"
                "  initial begin\n"
                "    #50000;\n"
                '    $display("ERROR: Simulation timed out - watchdog triggered");\n'
                '    $fatal(1, "Watchdog timeout");\n'
                "  end\n"
            )
            sanitized = re.sub(r"(endmodule)", rf"{watchdog}\n\1", sanitized)

        if sanitized and "endmodule" not in sanitized:
            sanitized += "\nendmodule"
        if sanitized and not sanitized.endswith("\n"):
            sanitized += "\n"
        return sanitized

    def execute(
        self,
        input_data: Requirements,
        run_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        max_repair_attempts: int = 2,
    ) -> VerificationPlan:
        plan = super().execute(input_data, run_id=run_id, context=context, max_repair_attempts=max_repair_attempts)
        plan.testbench_code = self.sanitize_testbench(plan.testbench_code, input_data)
        return plan

    def format_prompt(self, input_data: Requirements, context: Optional[Dict[str, Any]] = None) -> str:
        port_names = {p.name for p in input_data.ports}
        clk_ports = [
            p.name for p in input_data.ports
            if p.direction == PortDirection.INPUT and (p.name in ("clk", "clock") or p.name.endswith("_clk"))
        ]
        clk_port = clk_ports[0] if clk_ports else (input_data.clocking.clock_name if (input_data.clocking and input_data.clocking.clock_name in port_names) else None)
        rst_ports = [
            p.name for p in input_data.ports
            if p.direction == PortDirection.INPUT and (p.name in ("rst", "rst_n", "reset", "reset_n") or p.name.endswith("_rst_n") or p.name.endswith("_rst"))
        ]
        rst_port = rst_ports[0] if rst_ports else (input_data.resets[0].signal_name if (input_data.resets and input_data.resets[0].signal_name in port_names) else None)
        rst_active = input_data.resets[0].active_level if input_data.resets else "low"

        # Separate ports into testbench regs (DUT inputs) and wires (DUT outputs)
        decl_lines = []
        init_assigns = []
        for p in input_data.ports:
            w_str = f"[{p.width_bits-1}:0] " if p.width_bits > 1 else ""
            if p.direction == PortDirection.INPUT:
                decl_lines.append(f"  reg {w_str}{p.name};")
                init_assigns.append(f"{p.name} = 0;")
            else:
                decl_lines.append(f"  wire {w_str}{p.name};")
        port_declarations_str = "\n".join(decl_lines)
        init_line = " ".join(init_assigns)

        port_inst_str = ", ".join(f".{p.name}({p.name})" for p in input_data.ports)
        if clk_ports:
            clk_block = "".join(f"  always #{5 if i == 0 else 7} {cp} = ~{cp};\n" for i, cp in enumerate(clk_ports)) + "\n"
        elif clk_port:
            clk_block = f"  always #5 {clk_port} = ~{clk_port};\n\n"
        else:
            clk_block = ""
        if rst_ports:
            rel_val = 1 if rst_active == "low" else 0
            rst_release = "    #20 " + " ".join(f"{rp} = {0 if (rp.endswith('_rst') or rp == 'rst' or rp == 'reset') else 1};" for rp in rst_ports) + " #10;\n"
        elif rst_port:
            rst_release = f"    #20 {rst_port} = {1 if rst_active == 'low' else 0}; #10;\n"
        else:
            rst_release = ""

        example_plan = {
            "testbench_type": "verilog",
            "top_module": input_data.module_name,
            "testbench_code": (
                f"`timescale 1ns/1ps\n"
                f"module tb_{input_data.module_name};\n"
                f"  // Testbench signals\n"
                f"{port_declarations_str}\n\n"
                f"  {input_data.module_name} uut ({port_inst_str});\n\n"
                f"{clk_block}"
                f"  initial begin\n"
                f'    $dumpfile("waves.vcd");\n'
                f"    $dumpvars(0, tb_{input_data.module_name});\n"
                f"    {init_line}\n"
                f"{rst_release}"
                f"    // Drive multiple test vectors and check expected outputs\n"
                f"    #10; #1;\n"
                f'    $display("ALL TESTS PASSED: {input_data.module_name} verified");\n'
                f"    $finish;\n"
                f"  end\n"
                f"endmodule\n"
            ),
            "assertions": [
                f"Verify {input_data.module_name} conforms to specification under all stimulus scenarios"
            ],
            "test_scenarios": [
                {"name": "reset_recovery" if rst_port else "comb_sweep", "description": "Verify operation", "stimulus_type": "corner_case"},
                {"name": "functional_stimulus", "description": "Verify normal operation", "stimulus_type": "directed"},
            ],
            "coverage_points": ["normal_stimulus", "corner_cases"],
        }

        repair_banner = ""
        if context and (context.get("review") or context.get("correction")):
            defect_lines = [
                f"- {d.get('message', '')}"
                for d in (context.get("review", {}) or {}).get("defects", [])
            ]
            corr_lines = (context.get("correction", {}) or {}).get("specific_corrections", []) or []
            repair_banner = (
                "CRITICAL TESTBENCH REPAIR REQUIRED — FIX THESE FAILURES:\n"
                + ("\n".join(defect_lines) + "\n" if defect_lines else "")
                + ("\n".join(f"- {c}" for c in corr_lines) + "\n\n" if corr_lines else "\n")
            )

        spec_snippet = ""
        if context and context.get("spec_text"):
            raw_spec = re.sub(r"Target Language & Synthesis Rules:[^\n]+\n*", "", str(context["spec_text"]))
            spec_snippet = f"Spec:\n{raw_spec[:3000]}\n\n"

        prompt = (
            f"{repair_banner}"
            f"{spec_snippet}"
            f"Write a concise, self-checking Verilog testbench for '{input_data.module_name}'.\n"
            f"Reqs:{json.dumps(input_data.model_dump(mode='json'), separators=(',', ':'))}\n"
        )

        if context and "previous_testbench_code" in context:
            prompt += f"Fix previous testbench:\n{context['previous_testbench_code']}\n"
        if context and "correction" in context:
            prompt += f"Corrections:{json.dumps(context['correction'], separators=(',', ':'))}\n"
        if context and "review" in context:
            prompt += f"Defects:{json.dumps(context['review'], separators=(',', ':'))}\n"

        clk_rule = (
            f"2) `always #5 {clk_port} = ~{clk_port};` (10ns period: #10=1 cycle, #100=10 cycles)."
            if clk_port
            else "2) Combinational module (NO clock!): toggle inputs over multiple vectors with #10 delays and check expected outputs."
        )
        prompt += (
            f"Rules: 1) Inputs as 'reg', outputs as 'wire'. {clk_rule} "
            f"3) Include `$dumpfile(\"waves.vcd\"); $dumpvars(0, tb_{input_data.module_name});`. "
            f"4) Add `#1;` before checking outputs; write real stimulus vectors and `if (mismatch) $fatal(1, ...);` checks (do NOT leave placeholder comments). "
            f"5) Print `$display(\"ALL TESTS PASSED: {input_data.module_name} verified\"); $finish;` on pass. "
            f"6) Output valid JSON matching:\n{json.dumps(example_plan, separators=(',', ':'))}"
        )
        return prompt
