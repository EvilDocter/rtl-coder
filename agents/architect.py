"""Hardware Architect Agent implementation."""

import json
from typing import Any, Dict, Optional
from agents.base_agent import BaseAgent
from gateway.gateway_client import InferenceGatewayClient
from gateway.schemas import AgentRole
from knowledge.patterns import get_pattern
from schemas.hardware import MicroArchitecture, Requirements


class ArchitectAgent(BaseAgent[Requirements, MicroArchitecture]):
    """Transforms structured Requirements into a machine-actionable micro-architecture plan."""

    def __init__(
        self,
        gateway_client: Optional[InferenceGatewayClient] = None,
        model: Optional[str] = None,
        temperature: float = 0.1,
    ):
        super().__init__(
            role=AgentRole.ARCHITECT,
            output_schema=MicroArchitecture,
            gateway_client=gateway_client,
            model=model,
            temperature=temperature,
        )

    def _detect_pattern(self, input_data: Requirements) -> tuple[Optional[str], Dict[str, str]]:
        summary_text = (input_data.summary or "").lower()
        reqs_text = " ".join(input_data.functional_requirements).lower()
        mod_name = input_data.module_name.lower()

        is_async_fifo = "fifo" in (mod_name + " " + summary_text) and "async" in (mod_name + " " + summary_text)
        is_fifo = ("fifo" in mod_name or "fifo" in summary_text) and not is_async_fifo
        is_uart = "uart" in mod_name or "uart" in summary_text
        is_spi_slave = "spi_slave" in mod_name
        is_spi = ("spi" in mod_name or "spi" in summary_text) and not is_spi_slave
        is_i2c_slave = "i2c_slave" in mod_name
        is_i2c_master = "i2c_master" in mod_name or ("i2c" in mod_name and not is_i2c_slave)
        is_divider = "divider" in mod_name
        is_bitloop = any(k in mod_name for k in ("priority_encoder", "leading_zero", "popcount"))
        is_cdc_pulse = "cdc_pulse" in mod_name
        is_axis = "axis_" in mod_name
        is_axi4 = "axi4_lite" in mod_name
        is_apb = "apb_csr" in mod_name
        is_dma = "dma" in mod_name
        is_lfsr = "lfsr" in mod_name
        is_gpio = "gpio" in mod_name
        is_quad = "quadrature" in mod_name
        is_alu = "alu" in mod_name or "arithmetic" in summary_text
        is_counter = ("counter" in mod_name or "counter" in summary_text or "count" in summary_text) and not is_bitloop
        is_fsm = (
            not (is_async_fifo or is_fifo or is_uart or is_spi_slave or is_spi or is_i2c_slave or is_i2c_master or is_divider or is_bitloop or is_cdc_pulse or is_axis or is_axi4 or is_apb or is_dma or is_lfsr or is_gpio or is_quad or is_alu or is_counter)
            and ("fsm" in mod_name or "fsm" in summary_text or "sequence" in summary_text or "fsm" in reqs_text)
        )

        pattern_key = None
        if is_async_fifo:
            pattern_key = "asynchronous_fifo"
        elif is_fifo:
            pattern_key = "synchronous_fifo"
        elif is_uart:
            pattern_key = "uart_transmitter"
        elif is_spi_slave:
            pattern_key = "spi_slave"
        elif is_spi:
            pattern_key = "spi_master"
        elif is_i2c_slave:
            pattern_key = "i2c_slave"
        elif is_i2c_master:
            pattern_key = "i2c_master"
        elif is_cdc_pulse:
            pattern_key = "cdc_pulse"
        elif is_axis:
            pattern_key = "axi_stream"
        elif is_axi4:
            pattern_key = "axi4_lite"
        elif is_apb:
            pattern_key = "apb_csr"
        elif is_dma:
            pattern_key = "dma_engine"
        elif is_lfsr:
            pattern_key = "lfsr"
        elif is_gpio:
            pattern_key = "gpio_ctrl"
        elif is_quad:
            pattern_key = "quadrature_enc"
        elif is_divider:
            pattern_key = "seq_divider"
        elif is_bitloop:
            pattern_key = "combinational_bitloop"
        elif is_alu:
            pattern_key = "alu"
        elif is_counter:
            pattern_key = "synchronous_counter"
        elif is_fsm:
            pattern_key = "sequence_fsm"

        pattern_info = get_pattern(pattern_key) if pattern_key else {}
        return pattern_key, pattern_info

    def execute(
        self,
        input_data: Requirements,
        run_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        max_repair_attempts: int = 2,
    ) -> MicroArchitecture:
        pattern_key, pattern_info = self._detect_pattern(input_data)
        curated_keys = {
            "asynchronous_fifo", "synchronous_fifo", "cdc_pulse", "axi_stream",
            "axi4_lite", "apb_csr", "dma_engine", "spi_master", "spi_slave",
            "i2c_master", "i2c_slave", "gpio_ctrl", "quadrature_enc",
            "combinational_bitloop", "seq_divider", "lfsr", "uart_transmitter",
        }
        if pattern_key in curated_keys and pattern_info.get("guidelines"):
            ctrl = [ln.strip() for ln in pattern_info["guidelines"].splitlines() if ln.strip()]
            return MicroArchitecture(
                module_name=input_data.module_name,
                architecture_overview=pattern_info.get("description", f"Microarchitecture for {input_data.module_name}"),
                internal_registers=[],
                internal_signals=[],
                fsm_states=[],
                datapath_blocks=[],
                control_logic=ctrl,
            )
        return super().execute(input_data, run_id=run_id, context=context, max_repair_attempts=max_repair_attempts)

    def format_prompt(self, input_data: Requirements, context: Optional[Dict[str, Any]] = None) -> str:
        summary_text = (input_data.summary or "").lower()
        mod_name = input_data.module_name.lower()
        pattern_key, pattern_info = self._detect_pattern(input_data)
        is_fifo = pattern_key == "synchronous_fifo"
        is_bitloop = pattern_key == "combinational_bitloop"
        is_counter = pattern_key == "synchronous_counter"
        is_fsm = pattern_key == "sequence_fsm"
        pattern_block = ""
        if pattern_info:
            pattern_block = (
                f"\nReference Hardware Pattern Guidelines ({pattern_key}):\n"
                f"{pattern_info.get('guidelines', '')}\n"
            )

        if is_fsm:
            example_arch = {
                "module_name": input_data.module_name,
                "architecture_overview": f"Finite State Machine microarchitecture for {input_data.module_name}",
                "internal_registers": [
                    {"name": "state", "width_bits": 3, "reset_value": "0", "description": "Current state register"}
                ],
                "internal_signals": [],
                "fsm_states": [
                    {"state_name": "S_IDLE", "encoding": "3'd0", "transitions": [{"condition": "in_bit == 1", "to_state": "S_1"}]},
                    {"state_name": "S_1", "encoding": "3'd1", "transitions": [{"condition": "in_bit == 0", "to_state": "S_10"}]}
                ],
                "datapath_blocks": [],
                "control_logic": ["Assert detected output when sequence pattern is matched"],
            }
        elif is_fifo:
            example_arch = {
                "module_name": input_data.module_name,
                "architecture_overview": f"Synchronous FIFO buffer with circular pointer tracking",
                "internal_registers": [
                    {"name": "wr_ptr", "width_bits": 4, "reset_value": "0", "description": "Write pointer"},
                    {"name": "rd_ptr", "width_bits": 4, "reset_value": "0", "description": "Read pointer"},
                    {"name": "count", "width_bits": 5, "reset_value": "0", "description": "Word counter (0 to 16)"}
                ],
                "internal_signals": [],
                "fsm_states": [],
                "datapath_blocks": [
                    {"name": "mem_array", "operation": "memory", "inputs": ["wr_data", "wr_ptr"], "outputs": ["rd_data", "rd_ptr"]}
                ],
                "control_logic": [
                    "assign empty = (count == 5'd0);",
                    "assign full = (count == 5'd16);"
                ],
            }
        elif is_counter:
            example_arch = {
                "module_name": input_data.module_name,
                "architecture_overview": f"Synchronous up-counter with direct register outputs",
                "internal_registers": [],
                "internal_signals": [],
                "fsm_states": [],
                "datapath_blocks": [],
                "control_logic": [
                    "Synchronous increment: on posedge clk when enable, count <= count + 1'b1"
                ],
            }
        elif is_bitloop:
            example_arch = {
                "module_name": input_data.module_name,
                "architecture_overview": f"Combinational bit-loop scan/accumulation for {input_data.module_name}",
                "internal_registers": [],
                "internal_signals": [],
                "fsm_states": [],
                "datapath_blocks": [],
                "control_logic": [
                    "Declare integer i (signed); initialize ALL outputs & temp regs to 0 at top of always @(*), then loop for (i = WIDTH-1; i >= 0; i = i - 1)"
                ],
            }
        else:
            ctrl = (
                [ln.strip() for ln in pattern_info.get("guidelines", "").splitlines() if ln.strip()]
                if pattern_info and pattern_info.get("guidelines")
                else ["Direct assignment to output ports based on functional requirements"]
            )
            example_arch = {
                "module_name": input_data.module_name,
                "architecture_overview": f"Microarchitecture plan for {input_data.module_name}",
                "internal_registers": [],
                "internal_signals": [],
                "fsm_states": [],
                "datapath_blocks": [],
                "control_logic": ctrl,
            }
        prompt = (
            f"Design a concise micro-architecture JSON plan for `{input_data.module_name}`.\n"
            f"Keep every description short (<= 8 words). Leave fsm_states=[] unless a multi-cycle FSM is required (max 6 states); NEVER invent fake states or write 'encoding'/English prose in actions.\n\n"
            f"Requirements:\n{json.dumps(input_data.model_dump(mode='json'), separators=(',', ':'))}\n"
            f"{pattern_block}\n"
            f"Respond with STRICT valid JSON matching:\n"
            f"{json.dumps(example_arch, separators=(',', ':'))}"
        )
        return prompt
