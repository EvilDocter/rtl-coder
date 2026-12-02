"""Specification Analyst Agent implementation."""

import json
import re
from typing import Any, Dict, List, Optional
from agents.base_agent import BaseAgent
from gateway.gateway_client import InferenceGatewayClient
from gateway.schemas import AgentRole
from schemas.hardware import ClockConfig, ParameterConfig, PortDirection, Requirements, ResetConfig, ResetType, SignalPort


class SpecificationAnalystAgent(BaseAgent[str, Requirements]):
    """Analyzes unstructured natural language specifications and outputs structured Requirements."""

    def __init__(
        self,
        gateway_client: Optional[InferenceGatewayClient] = None,
        model: Optional[str] = None,
        temperature: float = 0.1,
    ):
        super().__init__(
            role=AgentRole.SPECIFICATION_ANALYST,
            output_schema=Requirements,
            gateway_client=gateway_client,
            model=model,
            temperature=temperature,
        )

    @staticmethod
    def _try_parse_structured_spec(spec_text: str) -> Optional[Requirements]:
        """Fast deterministic extraction when the input already uses structured Port/Parameter sections."""
        if "Port Specification:" not in spec_text and "Port Specifications:" not in spec_text:
            return None

        mod_match = re.search(
            r"(?:Module\s+Name\s*:\s*|Module\s+Declaration:\s*`?module\s+|named\s+`?)([a-zA-Z_][a-zA-Z0-9_]*)",
            spec_text,
            flags=re.IGNORECASE,
        )
        if not mod_match:
            return None
        module_name = mod_match.group(1)

        # Extract parameters like "- parameter WIDTH = 8" or "- parameter [6:0] SLAVE_ADDR = 7'h42 (66)"
        params: List[ParameterConfig] = []
        for pm in re.finditer(r"^\s*-\s*parameter\s+(?:\[[^\]]+\]\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*([^\n(]+)", spec_text, flags=re.MULTILINE):
            pname = pm.group(1).strip()
            pval = pm.group(2).strip().rstrip(",")
            params.append(ParameterConfig(name=pname, default_value=pval, description="Module parameter"))

        # Extract ports (supports single-port lines and comma-grouped Port Specification lines)
        ports: List[SignalPort] = []
        port_sec = re.search(
            r"Port Specifications?:\s*\n([\s\S]*?)(?:\n\s*\n|Cycle-Accurate|$)",
            spec_text,
            flags=re.IGNORECASE,
        )
        port_block = port_sec.group(1) if port_sec else spec_text
        single_port_pat = re.compile(
            r"^\s*-\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:\[(\d+)\s*:\s*(\d+)\])?\s*:\s*(?:(\d+)-bit\s+)?(input|output|inout)\b(.*)$",
            re.IGNORECASE,
        )
        item_pat = re.compile(
            r"^(?:(input|output|inout)\s+)?(?:(?:reg|wire)\s+)?(?:\[(\d+)\s*:\s*(\d+)\]\s*)?([a-zA-Z_][a-zA-Z0-9_]*)(?:\s*\[(\d+)\s*:\s*(\d+)\])?$",
            re.IGNORECASE,
        )
        port_lines_raw = set()
        for ln in port_block.splitlines():
            s = ln.strip()
            if not s.startswith("- "):
                continue
            port_lines_raw.add(s)
            m = single_port_pat.match(s)
            if m:
                name = m.group(1)
                msb, lsb, bits_str, direction, desc = m.group(2), m.group(3), m.group(4), m.group(5).lower(), m.group(6).strip()
                width = 1
                if bits_str:
                    width = max(1, int(bits_str))
                elif msb is not None and lsb is not None:
                    width = max(1, abs(int(msb) - int(lsb)) + 1)
                ports.append(SignalPort(name=name, direction=PortDirection(direction), width_bits=width, description=desc[:100] or name))
                continue
            body_part = s[2:].strip()
            line_desc = ""
            parts = re.split(r":(?!\d+\])", body_part, maxsplit=1)
            if len(parts) == 2:
                body_part, line_desc = parts[0].strip(), parts[1].strip()
            line_default_dir = "output" if re.search(r"\boutput\b", line_desc, re.IGNORECASE) else ("inout" if re.search(r"\binout\b", line_desc, re.IGNORECASE) else "input")
            for chunk in body_part.split(","):
                c = chunk.strip()
                if not c:
                    continue
                im = item_pat.match(c)
                if im:
                    d_str, msb1, lsb1, name, msb2, lsb2 = im.groups()
                    direction = (d_str or line_default_dir).lower()
                    msb = msb1 if msb1 is not None else msb2
                    lsb = lsb1 if lsb1 is not None else lsb2
                    width = max(1, abs(int(msb) - int(lsb)) + 1) if (msb is not None and lsb is not None) else 1
                    ports.append(SignalPort(name=name, direction=PortDirection(direction), width_bits=width, description=line_desc[:100] or name))

        if not ports:
            return None

        # Infer clock & reset accurately (including combinational modules with no clk)
        port_names = {p.name: p for p in ports}
        clk_name = next((n for n in ("clk", "wr_clk", "pclk", "aclk", "dst_clk", "src_clk") if n in port_names), None)
        clk_edge = "negedge" if "negedge " + (clk_name or "clk") in spec_text else "posedge"
        clocking = ClockConfig(clock_name=clk_name or "clk", edge=clk_edge, frequency_mhz=None)

        resets: List[ResetConfig] = []
        for rn, lvl in (("rst_n", "low"), ("presetn", "low"), ("aresetn", "low"), ("arst_n", "low"), ("wr_rst_n", "low"), ("dst_rst_n", "low"), ("rst", "high"), ("preset", "high"), ("areset", "high")):
            if rn in port_names:
                rtype = ResetType.ASYNCHRONOUS if ("asynchronous" in spec_text.lower() or f"negedge {rn}" in spec_text.lower()) else ResetType.SYNCHRONOUS
                resets.append(ResetConfig(signal_name=rn, active_level=lvl, type=rtype))
                break

        funcs = [
            ln.strip()[2:].strip()
            for ln in spec_text.splitlines()
            if ln.strip().startswith("- ") and ln.strip() not in port_lines_raw and "parameter " not in ln
        ][:8]

        first_line = next((ln.strip() for ln in spec_text.splitlines() if ln.strip()), module_name)
        return Requirements(
            module_name=module_name,
            summary=first_line[:180],
            clocking=clocking,
            resets=resets,
            ports=ports,
            parameters=params,
            functional_requirements=funcs or [first_line[:180]],
            corner_cases=["Reset assertion during operation", "Boundary / saturation conditions"],
        )

    @staticmethod
    def _rescue_structured_ports(spec_text: str, reqs: Requirements) -> Requirements:
        """Ensures ports explicitly listed in structured Port Specifications are not dropped by 1.5B."""
        existing = {p.name: p for p in reqs.ports}
        # Match lines like "- clk: 1-bit input ..." or "- wr_data [7:0]: 8-bit input ..."
        pat = re.compile(
            r"^\s*-\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:\[(\d+)\s*:\s*(\d+)\])?\s*:\s*(?:(\d+)-bit\s+)?(input|output|inout)\b(.*)$",
            re.IGNORECASE | re.MULTILINE,
        )
        for m in pat.finditer(spec_text):
            name = m.group(1)
            msb, lsb, bits_str, direction, desc = m.group(2), m.group(3), m.group(4), m.group(5).lower(), m.group(6).strip()
            width = 1
            if bits_str:
                width = max(1, int(bits_str))
            elif msb is not None and lsb is not None:
                width = max(1, abs(int(msb) - int(lsb)) + 1)
            if name not in existing:
                reqs.ports.append(
                    SignalPort(
                        name=name,
                        direction=PortDirection(direction),
                        width_bits=width,
                        description=desc[:80],
                    )
                )
            else:
                existing[name].width_bits = width
        return reqs

    def execute(
        self,
        input_data: str,
        run_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        max_repair_attempts: int = 2,
    ) -> Requirements:
        parsed = self._try_parse_structured_spec(input_data)
        if parsed is not None:
            return parsed
        reqs = super().execute(input_data, run_id=run_id, context=context, max_repair_attempts=max_repair_attempts)
        return self._rescue_structured_ports(input_data, reqs)

    def format_prompt(self, input_data: str, context: Optional[Dict[str, Any]] = None) -> str:
        example_reqs = {
            "module_name": "example_module",
            "summary": "Module summary",
            "clocking": {"clock_name": "clk", "edge": "posedge", "frequency_mhz": None},
            "resets": [{"signal_name": "rst_n", "active_level": "low", "type": "synchronous"}],
            "ports": [
                {"name": "clk", "direction": "input", "width_bits": 1, "description": "Clock"},
                {"name": "rst_n", "direction": "input", "width_bits": 1, "description": "Active-low reset"},
                {"name": "out", "direction": "output", "width_bits": 8, "description": "Data output"},
            ],
            "parameters": [],
            "functional_requirements": ["Describe the primary functional operation specified in the text"],
            "corner_cases": ["Reset assertion during operation"],
        }
        prompt = (
            f"You are the Specification Analyst Agent. Analyze this hardware specification and extract a complete, "
            f"rigorous requirements document.\n\n"
            f"Specification Text:\n\"\"\"\n{input_data}\n\"\"\"\n\n"
            f"CRITICAL PORT EXTRACTION RULES:\n"
            f"1. Extract EVERY single signal mentioned in the Port Specifications without exception!\n"
            f"2. Do not omit any input, output, or flag signal (e.g. overflow, count, enable, full, empty, detected).\n"
            f"3. All ports must be present in the 'ports' array with exact name, direction, and width_bits.\n\n"
            f"Respond with a JSON object following this EXACT format (do NOT output schema definition):\n"
            f"{json.dumps(example_reqs, indent=2)}"
        )
        return prompt
