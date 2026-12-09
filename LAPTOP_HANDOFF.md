# RTL Coder (`RTL labs.`) — Laptop Migration & Debugging Pass-Down

> **Instructions for Antigravity on the New Laptop:**
> Read this entire file before modifying any code. It documents the complete verified architecture of `rtl-coder`, exact local setup (Ollama `qwen2.5-coder:1.5b` / `3b` + WSL2 EDA tools), all **50 catalog modules** (verified `50/50 SUCCESS` on `RTL FLASH 1.5B`), and the fast root-cause playbook to diagnose and fix any failing user prompts without wasting time.

---

## 1. Repository State & Local vs. Cloud Switch

- **GitHub Repo:** `https://github.com/EvilDocter/rtl-coder.git` (branch `master`)
- **Dual Inference Mode (`gateway/config.py` & `gateway/client.py`):**
  - **Local Mode (Default on Laptop):** Leave `GEMINI_API_KEY` **unset** (empty). All LLM inference runs locally on Ollama (`http://127.0.0.1:11434`) using `qwen2.5-coder:1.5b` (`fast_model`) and `qwen2.5-coder:3b` (`primary_model`).
  - **Cloud Mode (Render deployment only):** Triggered automatically **only** if `GEMINI_API_KEY` is set in environment variables (routes to `gemini-3.5-flash-lite` and locks local Qwen options in the UI).
  - **Important:** Before running locally on the laptop, verify `echo $env:GEMINI_API_KEY` is empty in PowerShell so traffic never routes to Gemini by accident.

---

## 2. Exact New-Laptop Setup Checklist

### A. Install System Prerequisites (Windows + WSL2)
1. **Python 3.12** (`>=3.11, <3.13` required per `pyproject.toml`).
2. **WSL2 Ubuntu** (`wsl --install -d Ubuntu`), then inside WSL Ubuntu install the open-source EDA toolchain:
   ```bash
   sudo apt-get update && sudo apt-get install -y verilator iverilog yosys gtkwave
   ```
3. **Ollama** (Windows native or WSL, serving at `http://127.0.0.1:11434`), then pull both quantized models:
   ```powershell
   ollama pull qwen2.5-coder:1.5b
   ollama pull qwen2.5-coder:3b
   ```
4. **Node.js** (optional, needed only if regenerating prompts directly from `web/rtlModulesCatalog.js` for automated sweeps).

### B. Clone & Bootstrap Virtual Environment
```powershell
git clone https://github.com/EvilDocter/rtl-coder.git "RTL CODER"
cd "RTL CODER"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### C. Verify Local Environment & Offline Tests
```powershell
# 1. Verify Ollama models + WSL2 Verilator / IVerilog / Yosys / GTKWave
.\.venv\Scripts\python.exe cli.py status

# 2. Verify all 24 offline unit + EDA wrapper checks pass
.\.venv\Scripts\pytest.exe tests/test_smoke.py tests/test_agent_framework.py tests/test_eda_wrappers.py tests/test_gateway.py -k "not test_live_local_inference_structured_output" -v

# 3. Start dashboard locally
.\.venv\Scripts\python.exe cli.py serve --host 127.0.0.1 --port 8000
```
Open **`http://127.0.0.1:8000`**. All modes (`RTL FLASH (1.5B Fast)`, `RTL ULTRA (3B + 1.5B)`, `RTL MAX (3B)`) and localhost admin actions (`Delete all runs`, `Restart`, `Open waveforms in GTKWave`) are enabled locally.

---

## 3. Architecture & File Map (What Runs Where)

| Layer | File(s) | Exact Responsibility & Key Mechanics |
| :--- | :--- | :--- |
| **CLI & Web UI** | `cli.py`, `web/dashboard.py`, `web/rtlModulesCatalog.js` | FastAPI server + responsive desktop/phone UI (`50` catalog modules across `7` categories). Dashboard sets `temperature=0.0`, `max_iterations=8` (CLI default `5`), and caps `spec_text` at `12,000` chars / max `2` concurrent runs. `_classify_conversational_query()` separates chat greetings/QA from synthesis runs. |
| **Schemas & Layout** | `schemas/hardware.py`, `schemas/run_layout.py` | Strict Pydantic v2 contracts (`Requirements`, `MicroArchitecture`, `RTLArtefact`, `VerificationPlan`, `ReviewFinding`, `CorrectionTask`, `EDAScriptArtefact`). Isolated per-run layout under `runs/<run_id>/` (`rtl/`, `verification/`, `scripts/`, `reports/`, `logs/`, `waves/`, `history/`, `live_status.json`). |
| **Inference Gateway** | `gateway/config.py`, `gateway/client.py`, `gateway/prompts.py`, `gateway/gateway_client.py` | Ollama `/api/chat` with `format="json"`, `num_ctx=4096`, `num_predict=1000`, `repeat_penalty=1.15`, `keep_alive="15m"`, `timeout=120.0`s. `extract_and_parse_json()` runs 4-stage JSON repair (direct, fenced block, outermost braces, unclosed-string/brace truncation auto-repair). Logs every call to `runs/<run_id>/history/gateway_audit.jsonl`. |
| **Orchestrator FSM** | `orchestrator/state_machine.py`, `orchestrator/eda_executor.py` | States: `IDLE -> SPEC_ANALYSIS -> ARCHITECTURE_DESIGN -> RTL_GENERATION -> VERIFICATION_GENERATION (+ ScriptEngineer) -> EDA_EXECUTION -> REVIEW -> (PASS -> SUCCESS | FAIL -> REFLECTION -> CORRECTION -> target or HUMAN_ESCALATION)`. Keeps up to `10` rollback snapshots (`max_stage_retries = 3` per stage). At `iteration == 2`, identical sorted 3-defect signatures targeting `rtl_coder` escalate to `architect`. |
| **Spec Analyst** | `agents/spec_analyst.py` | `_try_parse_structured_spec()` parses specs containing `Port Specification:` / `Port Specifications:` deterministically via regex (0 ms). Freeform prose specs fall back to LLM. |
| **Architect** | `agents/architect.py`, `knowledge/patterns.py` | `_detect_pattern()` classifies 20 pattern keys; 17 `curated_keys` inject structural blueprints deterministically without an LLM call. |
| **RTL Coder** | `agents/rtl_coder.py` | Generates pure Verilog-2001. `execute()` escalates temperature (`0.2`, `0.25`, `0.4`) on repair or empty skeletons (`allow_model_escalation` upgrades `1.5b -> 3b` in `ultra` mode). `sanitize_rtl()` (lines 30–884) normalizes SV/VHDL/literals/C-braces/`reg`-vs-`wire`/latches/widths; `_ensure_required_ports()` restores truncated header ports. |
| **Verif & Script** | `agents/verif_engineer.py`, `agents/script_engineer.py` | `VerificationEngineerAgent` conditions strictly on `Requirements` (never sees candidate RTL). `sanitize_testbench()` injects `timescale`, `#1;` delta-cycle delays before checks, `waves.vcd`, multi-clock generators, and a `#50000` watchdog. `ScriptEngineerAgent` generates Yosys/IVerilog scripts deterministically. |
| **EDA Wrappers** | `eda/runner.py`, `eda/verilator.py`, `eda/iverilog.py`, `eda/yosys.py` | `WSLCommandRunner` wraps `wsl --exec` on Windows (`to_wsl_path()`). Runs `verilator --lint-only -Wall` (with `-Wno-DECLFILENAME -Wno-EOFNEWLINE -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-UNUSEDPARAM -Wno-BLKSEQ -Wno-UNSIGNED`), `iverilog -g2012 -Wall` + `vvp`, and `yosys` (`read_verilog -sv; hierarchy -check; proc; opt; fsm; opt; memory; opt; techmap; opt; stat;`). |
| **Reviewer & Reflection** | `agents/reviewer.py`, `agents/reflection.py` | `ReviewerAgent` returns `PASS`/`FAIL` deterministically from `ToolReport`s. `ReflectionAgent` routes lint/compile/synth failures straight to `rtl_coder` (0 ms) and invokes LLM attribution only for functional/simulation failures (`RTL_BUG`, `TESTBENCH_BUG`, `SCRIPT_ERROR`, `SPEC_AMBIGUITY`). |

---

## 4. Complete Reference: All 50 Catalog Modules

All **50/50** catalog modules in `web/rtlModulesCatalog.js` passed end-to-end closed-loop verification (`Verilator` + `IVerilog/vvp` + `Yosys`) in **`RTL FLASH (1.5B)`** (`46` passed on iteration `0`; `4` repaired cleanly on iteration `1`: `clock_divider`, `async_fifo`, `prog_delay_line`, `lifo_stack`). Notice all 50 catalog prompts use the structured grammar (`Port Specification:`), so `regex_spec=True` for all 50.

| # | Module ID (`web/rtlModulesCatalog.js`) | Category | `ArchitectAgent` Pattern | Fast Arch? | Observed Flash Baseline (`iters`, `time`) |
| :-: | :--- | :--- | :--- | :---: | :--- |
| 01 | `up_down_counter` | `counters_timers` | `synchronous_counter` | No (guidelines+LLM) | `SUCCESS` (`0`, `56.43s`) |
| 02 | `reload_timer` | `counters_timers` | `None` (full LLM) | No | `SUCCESS` (`0`, `73.53s`) |
| 03 | `pwm_generator` | `counters_timers` | `None` (full LLM) | No | `SUCCESS` (`0`, `66.58s`) |
| 04 | `clock_divider` | `counters_timers` | `seq_divider` | Yes | `SUCCESS` (`1`, `94.14s`) |
| 05 | `watchdog_timer` | `counters_timers` | `None` (full LLM) | No | `SUCCESS` (`0`, `47.21s`) |
| 06 | `edge_detector` | `counters_timers` | `None` (full LLM) | No | `SUCCESS` (`0`, `51.27s`) |
| 07 | `debouncer` | `counters_timers` | `synchronous_counter` | No (guidelines+LLM) | `SUCCESS` (`0`, `55.37s`) |
| 08 | `pulse_stretcher` | `counters_timers` | `None` (full LLM) | No | `SUCCESS` (`0`, `74.58s`) |
| 09 | `mux_n_to_1` | `routing_arbitration` | `None` (full LLM) | No | `SUCCESS` (`0`, `33.18s`) |
| 10 | `demux_1_to_n` | `routing_arbitration` | `None` (full LLM) | No | `SUCCESS` (`0`, `44.64s`) |
| 11 | `priority_encoder` | `routing_arbitration` | `combinational_bitloop` | Yes | `SUCCESS` (`0`, `34.68s`) |
| 12 | `bin_onehot_codec` | `routing_arbitration` | `None` (full LLM) | No | `SUCCESS` (`0`, `35.41s`) |
| 13 | `fixed_priority_arbiter` | `routing_arbitration` | `None` (full LLM) | No | `SUCCESS` (`0`, `58.21s`) |
| 14 | `round_robin_arbiter` | `routing_arbitration` | `None` (full LLM) | No | `SUCCESS` (`0`, `51.83s`) |
| 15 | `crossbar_nxm` | `routing_arbitration` | `None` (full LLM) | No | `SUCCESS` (`0`, `33.99s`) |
| 16 | `skid_buffer` | `routing_arbitration` | `None` (full LLM) | No | `SUCCESS` (`0`, `85.88s`) |
| 17 | `sync_fifo` | `fifos_memory` | `synchronous_fifo` | Yes | `SUCCESS` (`0`, `56.07s`) |
| 18 | `async_fifo` | `fifos_memory` | `asynchronous_fifo` | Yes | `SUCCESS` (`1`, `88.11s`) |
| 19 | `shift_reg_sipo_piso` | `fifos_memory` | `None` (full LLM) | No | `SUCCESS` (`0`, `52.18s`) |
| 20 | `prog_delay_line` | `fifos_memory` | `None` (full LLM) | No | `SUCCESS` (`1`, `96.90s`) |
| 21 | `sp_sync_ram` | `fifos_memory` | `None` (full LLM) | No | `SUCCESS` (`0`, `65.42s`) |
| 22 | `sdp_ram_1r1w` | `fifos_memory` | `None` (full LLM) | No | `SUCCESS` (`0`, `62.19s`) |
| 23 | `lifo_stack` | `fifos_memory` | `None` (full LLM) | No | `SUCCESS` (`1`, `156.85s`) |
| 24 | `bus_gearbox` | `fifos_memory` | `None` (full LLM) | No | `SUCCESS` (`0`, `64.96s`) |
| 25 | `sat_adder_sub` | `arithmetic_datapath` | `None` (full LLM) | No | `SUCCESS` (`0`, `50.05s`) |
| 26 | `pipelined_multiplier` | `arithmetic_datapath` | `None` (full LLM) | No | `SUCCESS` (`0`, `57.01s`) |
| 27 | `mac_unit` | `arithmetic_datapath` | `None` (full LLM) | No | `SUCCESS` (`0`, `63.59s`) |
| 28 | `barrel_shifter` | `arithmetic_datapath` | `None` (full LLM) | No | `SUCCESS` (`0`, `43.68s`) |
| 29 | `leading_zero_counter` | `arithmetic_datapath` | `combinational_bitloop` | Yes | `SUCCESS` (`0`, `28.08s`) |
| 30 | `popcount_unit` | `arithmetic_datapath` | `combinational_bitloop` | Yes | `SUCCESS` (`0`, `28.68s`) |
| 31 | `seq_radix2_divider` | `arithmetic_datapath` | `seq_divider` | Yes | `SUCCESS` (`0`, `98.48s`) |
| 32 | `clamp_minmax_unit` | `arithmetic_datapath` | `None` (full LLM) | No | `SUCCESS` (`0`, `52.33s`) |
| 33 | `gray_binary_converter` | `arithmetic_datapath` | `None` (full LLM) | No | `SUCCESS` (`0`, `32.07s`) |
| 34 | `uart_tx` | `serial_peripherals` | `uart_transmitter` | Yes | `SUCCESS` (`0`, `66.22s`) |
| 35 | `uart_rx` | `serial_peripherals` | `uart_transmitter` | Yes | `SUCCESS` (`0`, `78.18s`) |
| 36 | `spi_master` | `serial_peripherals` | `spi_master` | Yes | `SUCCESS` (`0`, `44.64s`) |
| 37 | `spi_slave` | `serial_peripherals` | `spi_slave` | Yes | `SUCCESS` (`0`, `34.56s`) |
| 38 | `i2c_master` | `serial_peripherals` | `i2c_master` | Yes | `SUCCESS` (`0`, `63.31s`) |
| 39 | `i2c_slave` | `serial_peripherals` | `i2c_slave` | Yes | `SUCCESS` (`0`, `74.45s`) |
| 40 | `gpio_controller` | `serial_peripherals` | `gpio_ctrl` | Yes | `SUCCESS` (`0`, `41.47s`) |
| 41 | `quadrature_encoder` | `serial_peripherals` | `quadrature_enc` | Yes | `SUCCESS` (`0`, `34.82s`) |
| 42 | `apb_csr_bank` | `bus_csr` | `apb_csr` | Yes | `SUCCESS` (`0`, `48.08s`) |
| 43 | `axi4_lite_slave` | `bus_csr` | `axi4_lite` | Yes | `SUCCESS` (`0`, `106.52s`) |
| 44 | `axis_data_filter` | `bus_csr` | `axi_stream` | Yes | `SUCCESS` (`0`, `34.81s`) |
| 45 | `simple_dma_engine` | `bus_csr` | `dma_engine` | Yes | `SUCCESS` (`0`, `44.37s`) |
| 46 | `reset_synchronizer` | `clock_reset_debug` | `None` (full LLM) | No | `SUCCESS` (`0`, `46.85s`) |
| 47 | `cdc_bit_synchronizer` | `clock_reset_debug` | `None` (full LLM) | No | `SUCCESS` (`0`, `45.98s`) |
| 48 | `cdc_pulse_synchronizer` | `clock_reset_debug` | `cdc_pulse` | Yes | `SUCCESS` (`0`, `29.88s`) |
| 49 | `parallel_crc_gen` | `clock_reset_debug` | `None` (full LLM) | No | `SUCCESS` (`0`, `55.77s`) |
| 50 | `lfsr_prng` | `clock_reset_debug` | `lfsr` | Yes | `SUCCESS` (`0`, `77.89s`) |

### Re-Running Any/All 50 Catalog Modules on the New Laptop
Run this snippet from the repo root (uses Node.js to evaluate `web/rtlModulesCatalog.js` default prompts cleanly, then runs the pipeline in Python):

```powershell
# Step 1: Extract all 50 catalog prompts to a temp JSON file
node -e "const fs=require('fs'), os=require('os'), path=require('path'); require('./web/rtlModulesCatalog.js'); const out=globalThis.RTL_MODULES_CATALOG.map(m=>{const p={}; (m.defaultParams||[]).forEach(d=>p[d.key]=d.defaultValue); return {number:m.number,id:m.id,categoryId:m.categoryId,spec:m.buildPrompt(p,'async_low','posedge','')};}); fs.writeFileSync(path.join(os.tmpdir(),'catalog_prompts_local.json'), JSON.stringify(out,null,2)); console.log('Wrote', out.length);"

# Step 2: Run target module IDs (replace targets filter with `cats` to run all 50)
@'
import json, os, tempfile, time
from pathlib import Path
from agents import (
    ArchitectAgent, ReflectionAgent, ReviewerAgent, RTLCoderAgent,
    ScriptEngineerAgent, SpecificationAnalystAgent, VerificationEngineerAgent,
)
from gateway.config import config
from gateway.gateway_client import InferenceGatewayClient
from orchestrator import Orchestrator, PipelineContext, RealEDAExecutor
from schemas import create_run_layout

cats = json.loads((Path(tempfile.gettempdir()) / "catalog_prompts_local.json").read_text(encoding="utf-8"))
client = InferenceGatewayClient(in_process=True)
model = config.fast_model
wanted = {"up_down_counter", "async_fifo", "axi4_lite_slave"}  # change to None for all 50

for entry in cats:
    if wanted and entry["id"] not in wanted:
        continue
    run_id = f"sweep_{entry['id']}_{int(time.time())}"
    ctx = PipelineContext(run_id=run_id, run_paths=create_run_layout(run_id), spec_text=entry["spec"], max_iterations=5)
    orch = Orchestrator(
        spec_agent=SpecificationAnalystAgent(client, model, 0.0),
        arch_agent=ArchitectAgent(client, model, 0.0),
        rtl_agent=RTLCoderAgent(client, model, 0.0, allow_model_escalation=False),
        verif_agent=VerificationEngineerAgent(client, model, 0.0),
        script_agent=ScriptEngineerAgent(client, model, 0.0),
        eda_executor=RealEDAExecutor(),
        reviewer_agent=ReviewerAgent(client, model),
        reflection_agent=ReflectionAgent(client, model),
        enable_git_commits=False,
    )
    orch.run(ctx)
    print(f"[{entry['number']:02d}] {entry['id']}: {ctx.current_state.value} (iters={ctx.iteration})")
'@ | .\.venv\Scripts\python.exe -
```

---

## 5. Fast Failure-Diagnosis & Prompt-Fixing Playbook

When a prompt fails on the laptop, **never guess**. Inspect `runs/<run_id>/` in this exact order:

```text
runs/<run_id>/
  live_status.json            <- Current stage, logs, and exact exception
  requirements.json           <- Output of SpecificationAnalystAgent
  architecture.json           <- Output of ArchitectAgent
  rtl/*.v                     <- Synthesized RTL (post sanitize_rtl)
  verification/tb_*.v         <- Generated testbench (post sanitize_testbench)
  reports/verilator_lint.log  <- Lint warnings/errors
  reports/iverilog_compile.log
  reports/iverilog_sim.log    <- Simulation $display / FAILED / ALL TESTS PASSED
  reports/yosys_synth.log
  reports/review_iter_*.json  <- Exact Reviewer defects list
  history/gateway_audit.jsonl <- Exact raw prompts & raw JSON responses from Ollama
```

### Root Causes & Exact Fixes for Arbitrary / Free-Form Prompts

| Symptom / Stage Failed | Root Cause on Small Local Qwen (1.5B / 3B) | Immediate Fix (Code or Config) |
| :--- | :--- | :--- |
| **1. `SPEC_ANALYSIS` wrong ports, missing width, or invented `clk` on combinational module** | Casual NL prompts lack `"Port Specification:"`, so `_try_parse_structured_spec()` returns `None` and `1.5b` hallucinates schema fields. | **Quick user fix:** Switch UI dropdown from `RTL FLASH (1.5B Fast)` to `RTL ULTRA` or `RTL MAX` (`3B`), or format specs with `Module Name:` + `Port Specification:`. **Permanent code fix:** Broaden regex triggers in `agents/spec_analyst.py` (`_try_parse_structured_spec()`) or strengthen combinational no-clock extraction rules in `gateway/prompts.py` (`SPECIFICATION_ANALYST_PROMPT`). |
| **2. `Request timed out after 120.0s` or JSON truncated** | Slower laptop CPU takes `> 120s` per `3B` call, or RTL `> 65` lines hits `num_predict=1000`. | In `gateway/config.py`, raise `request_timeout_seconds` from `120.0` to `240.0`. In `gateway/client.py`, increase `"num_predict": 1000` (e.g., to `1600`) only if long valid designs truncate cleanly. Keep `RTL FLASH (1.5B)` as default for speed. |
| **3. Verilator fails with syntax/type/latch/width errors (`%Error`)** | Small models emit SV constructs (`enum`, `logic`, `int`), VHDL `end if`, ascending ranges `[1:7]`, continuous `assign` to `output reg`, missing `default:`, or dynamic part selects. | Inspect `reports/verilator_lint.log` and `rtl/*.v`. Add deterministic post-processing pass to `RTLCoderAgent.sanitize_rtl()` (`agents/rtl_coder.py`) and/or a targeted `REQUIRED FIX` pattern in `RTLCoderAgent.format_prompt()`. |
| **4. `ArchitectAgent` gives bad FSM/pipeline plan on custom domain** | New domain didn't hit any of the 20 keys in `knowledge/patterns.py` (`ArchitectAgent._detect_pattern()`), so `1.5b` improvised awkwardly. | Add a compact `< 50`-line architectural recipe to `HARDWARE_PATTERNS` in `knowledge/patterns.py`, map keywords in `ArchitectAgent._detect_pattern()`, and add the key to `curated_keys` if deterministic planning is safe. Note: check substring precedence in `_detect_pattern()` (`clock_divider` currently matches `seq_divider` and `uart_rx` matches `uart_transmitter`). |
| **5. `IVerilog` simulation fails (`FAILED`, `$fatal`, or `#50000` timeout)** | Compare `rtl/*.v` vs `verification/tb_*.v`! Often RTL is right and testbench sampled on wrong clock edge / missed reset cycle / used wrong port width, **OR** RTL has 1-cycle latency mismatch. | Check `reports/iverilog_sim.log` and `verification/tb_*.v`. Fix clock/reset/sampling or watchdog issues in `VerificationEngineerAgent.sanitize_testbench()` (`agents/verif_engineer.py`) or `VERIFICATION_ENGINEER_PROMPT` (`gateway/prompts.py`). Never relax `$fatal` checks in testbenches to force a pass. |
| **6. Prompt mistakenly routed to chat guide instead of pipeline (or vice versa)** | `_classify_conversational_query()` in `web/dashboard.py` checks `hardware_build_kw` and `build_verbs` heuristics. | Inspect `hardware_build_kw` in `web/dashboard.py` (`_classify_conversational_query()`) and add missing hardware domain nouns (e.g., `uart`, `fft`, `mac`, `fir`, `cordic`, `vga`). |
| **7. Wrong RTL/TB port widths on parameterized modules** | Prompt used non-standard parameter names not matching `WIDTH`/`BITS`/`N` in `_ensure_required_ports()`. | Inspect `agents/rtl_coder.py` (`_ensure_required_ports()` and `format_prompt()`) and extend width-parameter heuristics. |

---

## 6. Known Limitations Already Audited (Do Not Waste Time Rediscovering)

1. `benchmarks/__init__.py`, `evaluation/__init__.py`, and `rag/__init__.py` are currently **single-line docstring stubs** (`chromadb`, `sentence-transformers`, `cocotb`, and `pyuvm` are optional dependencies in `pyproject.toml`, not wired into the pipeline).
2. Passing Yosys synthesis checks structural elaborability, not formal equivalence (`Yosys equiv_induct` is not integrated).
3. `VerilatorWrapper.lint()` suppresses `-Wno-DECLFILENAME -Wno-EOFNEWLINE -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-UNUSEDPARAM -Wno-BLKSEQ -Wno-UNSIGNED` to keep small models unblocked—keep those in mind if debugging subtle width truncation bugs.
4. `cli.py inspect --wave` invokes `wsl --exec` directly on Windows (`WSLCommandRunner` handles Linux/Windows elsewhere), and CLI defaults to `max_iterations=5` whereas web workers use `max_iterations=8`.

---

## 7. Complete History of Observed Errors & Exact Fixes Applied

All recurring errors encountered across the **50/50 local sweep**, **global Render/Cloudflare/Gemini deployment**, and **mobile UI adaptation**, along with the exact implemented fixes:

### A. Local `qwen2.5-coder:1.5b/3b` & Verilog-2001 Synthesis Errors (`agents/`, `gateway/`, `orchestrator/`)
1. **SystemVerilog & VHDL leakage into `iverilog`/`yosys`:**
   - **Errors hit:** `typedef enum` / `enum` state declarations, `logic`/`int`/`bit` types, C-style braces `if (...) { ... }`, `break;` / `i++`, VHDL `end if`, SV `function ... return`, non-synthesizable `#delay` / `initial` / `$display` / SVA `assert`, and leaked Python enum strings (`PortDirection.INPUT`).
   - **Fix applied:** `RTLCoderAgent.sanitize_rtl()` (`agents/rtl_coder.py`, lines 30–884) rewrites these deterministically into pure Verilog-2001 before EDA execution.
2. **Literal, bit-width, array & slice compiler errors:**
   - **Errors hit:** Decimal/hex digits prefixed with `'b` (`8'b255`, `8'b0C`, `8'b04`), unprefixed Python `'b1'`, ascending bit-slices (`[1:7]`), spaced `+ :` indexed part-selects, dynamic `[MSB:idx]` variable part-selects, `reg [N:N]` 1-bit typos, `reg[idx]` reserved-keyword array typos, unpacked arrays missing lower bound (`mem[DEPTH-1]`), swapped vector/array bounds (`reg word_buf [DATA_WIDTH-1:0]`), 1-bit `reg state` with `>= 3` states, pointer width mismatches (`mem[wr_ptr]`), and `wire` vs `reg` port-driver mismatches.
   - **Fix applied:** Deterministic literal/width/array normalization + `wire`/`reg` driver reconciliation in `RTLCoderAgent.sanitize_rtl()`, plus targeted `REQUIRED FIX` diagnostics injected by `RTLCoderAgent.format_prompt()`.
3. **Inferred latches, combinational clock hallucinations, & empty skeletons:**
   - **Errors hit:** Incomplete `case` blocks missing `default:` (`CASEINCOMPLETE` / latch warnings), combinational designs hallucinating `always @(posedge clk)` / `if (!rst_n)`, self-assignments (`assign x = x;`), `localparam` identifiers colliding with ports (`push`), nested `always` inside `always`, bare statements outside `always`, dummy `next_count`/`reg_data` shadow registers, truncated ports, and empty module bodies.
   - **Fix applied:** `sanitize_rtl()` inserts `default:`, strips hallucinated sequential wrappers from combinational specs, hoists/removes illegal blocks, and cleans shadow assigns; `_ensure_required_ports()` restores truncated module ports; `RTLCoderAgent.execute()` retries empty skeletons at raised temperatures (`0.25`, `0.4`) and optional escalation (`allow_model_escalation`).
4. **Malformed or truncated JSON responses (`num_predict=1000`):**
   - **Errors hit:** Markdown fences, raw unescaped newlines inside `"rtl_code"`, trailing commas, and truncated closing braces/quotes from small models.
   - **Fix applied:** Four-stage `OllamaClient.extract_and_parse_json()` (`gateway/client.py`) auto-repairs incomplete JSON structures + `BaseAgent.execute()` retries schema validation (`max_repair_attempts=2`).
5. **Testbench delta-cycle races, hangs, and bug-mirroring:**
   - **Errors hit:** Assertions sampling at 0 ns clock-edge races, missing `waves.vcd`, wrong port `reg`/`wire` bindings, missing multi-clock drivers, infinite `vvp` hangs, or testbenches copying RTL bugs.
   - **Fix applied:** `VerificationEngineerAgent` receives `Requirements` ONLY (never RTL code), and `sanitize_testbench()` injects `timescale 1ns/1ps`, `#1;` delta-cycle delays, multi-clock generators, and `#50000` watchdogs.
6. **CPU latency stalls & repeating identical-defect loops:**
   - **Errors hit:** Sequential LLM calls burning >20s per stage on deterministic steps or looping infinitely on the same 3 defects; stage exceptions losing context.
   - **Fix applied:** Deterministic fast paths (`SpecificationAnalystAgent._try_parse_structured_spec()`, 17 `curated_keys` in `ArchitectAgent`, `ScriptEngineerAgent`, `ReviewerAgent`, `ReflectionAgent`), 10-slot `_save_checkpoint()` / `_rollback_checkpoint()` (`max_stage_retries=3`), and repeated `defect_sig` escalation at `iteration == 2` to `architect`.

### B. Cloud Hosting, Gemini API, Cloudflare DNS & Security Errors
1. **512 MB Free PaaS OOM (`Render Free` vs Ollama):**
   - **Error:** Loading `qwen2.5-coder:1.5b/3b` (~1–1.9 GB) crashes 512 MB free cloud containers.
   - **Fix applied:** Added optional `GEMINI_API_KEY` REST backend (`gateway/config.py`, `gateway/client.py`) and updated `start.sh` to skip starting/pulling Ollama when `GEMINI_API_KEY` is present.
2. **Gemini API `HTTP 404` deprecated model (`gemini-2.5-flash`):**
   - **Error hit:** `404: models/gemini-2.5-flash is no longer available to new users` (and default `httpx` 5s timeout hit `ReadTimeout` on cold probes).
   - **Fix applied:** Switched `GatewayConfig.gemini_model` default to `gemini-3.5-flash-lite` (verified `200 OK` with `timeout=20.0s` / `120.0s`).
3. **Gemini API `HTTP 400 FAILED_PRECONDITION` (`User location is not supported for the API use`):**
   - **Error hit:** Calls from non-US Render regions (e.g. Frankfurt/EU) failed geo-check even though the API key worked locally.
   - **Fix applied:** Recreated/moved Render Docker service to a US region (`Oregon` / `Virginia`), detached domain from the old service first, and repointed Cloudflare DNS.
4. **Stale Render deployment after GitHub push (`installed_models: ["gemini-2.5-flash"]`):**
   - **Error hit:** Auto-deploy did not fire automatically after pushes, leaving `rtllabs.co.in` on older commit `bac571a`.
   - **Fix applied:** Verified live `/api/system/status` JSON and triggered **Manual Deploy -> Deploy latest commit** + **Auto-Deploy: On Commit**.
5. **Cloudflare Tunnel `Could not resolve host: rtllabs.co.in` & Duplicate CNAME error:**
   - **Error hit:** Healthy tunnel had `Routes: 0` (no DNS CNAME created yet); later adding Render's `@` CNAME failed because `cfargotunnel.com` CNAME already existed.
   - **Fix applied:** Removed the old tunnel route, then edited the existing `@` and `www` CNAME targets to `*.onrender.com` with Proxy **DNS only (gray cloud)**.
6. **`HTTP 403` on "Delete past executions" via `https://rtllabs.co.in`:**
   - **Error hit:** `_require_local_client()` blocked `DELETE /api/runs`, `POST /api/system/restart`, and GTKWave launch through Cloudflare/Render proxy headers (`cf-connecting-ip`, `x-forwarded-for`).
   - **Behavior:** Expected security boundary; destructive/GUI actions are restricted to `http://127.0.0.1:8000` locally.

### C. Phone-Compatible UI & Windows Tooling Errors (`web/dashboard.py`, PowerShell, TeX)
1. **Severe Mobile Center Collapse (`main#main-col` = `width: 0px` when drawers closed at `<= 800px` / `<= 1100px`):**
   - **Error hit:** `.app-shell.sidebar-collapsed.inspector-collapsed` (3-class specificity) overrode `@media (max-width: 800px)` `.app-shell` (1–2 class specificity), pinning 3 grid tracks `[0px, 1fr, 0px]` so the in-flow `main#main-col` shrank to `0px` Track 1.
   - **Fix applied:** Added explicit `.app-shell.inspector-collapsed` and `.app-shell.sidebar-collapsed.inspector-collapsed` single/two-column overrides inside `@media (max-width: 1100px)` and `@media (max-width: 800px)`.
2. **Severe Mobile Z-Index Inversion (`.drawer-backdrop` blurred & blocked open `#sidebar`/`#inspector`):**
   - **Error hit:** `z-index: 1` on `.app-shell` created a stacking context trapping `z-index: 40` drawers underneath sibling `.drawer-backdrop` (`z-index: 35`).
   - **Fix applied:** Removed `z-index: 1` from `.app-shell` and moved `z-index: 1` onto `.center-col`.
3. **Code Viewer Toolbar Clipping & Mobile Ergonomics (`390x844` verified):**
   - **Error hit:** `.code-toolbar` buttons (`Copy`, `.v`, `.md`, `.doc`, `.pdf`, `.txt`) overflowed `354px` mobile run cards and clipped `.txt`; `100%` height ignored mobile browser bars; `<16px` inputs triggered iOS auto-zoom.
   - **Fix applied:** Added `100dvh`, `viewport-fit=cover` + `safe-area-inset-*`, `16px` mobile inputs, `42–44px` tap targets, mutually exclusive mobile drawers, and `flex-wrap: wrap` on `.code-toolbar` / `.code-toolbar-actions` (verified `0` clipping & `0` console errors at `390x844`).
4. **Windows PowerShell 5.1 & Sandbox Execution Gotchas:**
   - **Errors hit:** `&&` fails in PowerShell 5.1; `\"` inside `python -c "..."` triggers parser errors; Windows terminal sandbox blocks `wsl --exec` (`test_eda_wrappers.py`) and localhost/external HTTP (`test_fastapi_health_endpoint`).
   - **Fix applied:** Use `;` and `@' ... '@ | python -` here-strings in PowerShell 5.1, run `wsl` before bash commands, and run live/WSL2 checks outside restricted sandboxes.
