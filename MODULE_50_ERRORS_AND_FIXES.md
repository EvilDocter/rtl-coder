# RTL Coder — All 50 Modules: Observed Errors & Exact Handling Playbook

> **Companion to:** `LAPTOP_HANDOFF.md`
> **Source Data:** Actual sweep diagnostics extracted from historical `rtl-coder` (`RTL FLASH 1.5B`) verification runs paired directly with fixes implemented in `agents/rtl_coder.py`, `knowledge/patterns.py`, `agents/architect.py`, `agents/verif_engineer.py`, `agents/spec_analyst.py`, `eda/verilator.py`, `gateway/client.py`, and `orchestrator/state_machine.py`.

---

## 1. Systemic Error Patterns & Where Each Fix Lives

Before editing any module prompt, understand the **six global handlers** that already stabilize small `qwen2.5-coder:1.5b/3b` runs:

1. **SystemVerilog / VHDL Leakage (`agents/rtl_coder.py` -> `sanitize_rtl()`):** Rewrites `typedef enum`/`enum` -> `localparam` + `reg`, `logic`/`int`/`bit` -> `reg`/`integer`, `{ ... }` C blocks -> `begin..end`, VHDL `end if` -> `end`, `break;` -> `_brk` flag, SV `function ... return`, non-synthesizable `#delay`/`initial`/`$display`/`assert`, and `PortDirection.*` enums into pure Verilog-2001.
2. **Literal, Slice & Array Normalizers (`agents/rtl_coder.py` -> `sanitize_rtl()`):** Repairs `'b` hex/decimal constants (`8'b255`, `8'b0C`), binary width overflows (`2'b100`), 0-bit constants, ascending slices (`[1:7]`), spaced `+ :`, unpacked bounds (`mem[DEPTH-1]` -> `[0:DEPTH-1]`), swapped vector declarations (`reg word_buf [DATA_WIDTH-1:0]`), and pointer width mismatches (`mem[wr_ptr[3:0]]`).
3. **Structural & Combinational Rescues (`agents/rtl_coder.py` -> `sanitize_rtl()` & `_ensure_required_ports()`):** Unwraps hallucinated `always @(posedge clk)` / `if (!rst_n)` in combinational specs, converts `<=` -> `=`, reconciles `output wire` vs `output reg`, inserts missing `default:` case arms, renames `localparam` collisions against ports (`push`), removes dummy `next_count`/`reg_data` shadow copies, restores truncated header ports, and retries empty skeletons (`temp=0.25, 0.4`).
4. **Architectural Blueprints (`knowledge/patterns.py` & `agents/architect.py`):** 20 pattern keys (`17` deterministic `curated_keys`) bypass bad 1.5B architecture improvisations on complex buses, CDC, serial protocols, and bit-scan loops.
5. **Testbench Stabilization (`agents/verif_engineer.py`):** Prompts on `Requirements` ONLY (never RTL code), reconciles DUT input `reg` / output `wire` bindings, generates staggered multi-clock blocks (`#5` vs `#7`), inserts `#1;` delta-cycle delays before assertions, injects `waves.vcd`, and adds a `#50000` watchdog.
6. **Runtime Resilience (`gateway/client.py`, `orchestrator/state_machine.py`, `eda/verilator.py`):** 4-stage `extract_and_parse_json()` closes truncated JSON strings/braces; `Orchestrator` maintains 10 rollback snapshots (`max_stage_retries=3`), deterministic compile/lint routing in `ReflectionAgent`, and `iteration == 2` repeated `defect_sig` escalation to `architect`; `VerilatorWrapper` suppresses non-blocking style noise (`-Wno-DECLFILENAME`, `-Wno-EOFNEWLINE`, `-Wno-WIDTHEXPAND`, `-Wno-WIDTHTRUNC`, `-Wno-UNUSEDPARAM`, `-Wno-BLKSEQ`, `-Wno-UNSIGNED`).

---

## 2. Per-Module Error & Handling Reference (Modules 01–50)

### Category 01: `counters_timers` (Modules 01–08)

| # | Module ID | Historical Errors Observed | Exact Handling / Root-Cause Fix |
| :-: | :--- | :--- | :--- |
| **01** | `up_down_counter` | `0` historical sweep defects; clean pass (`iter 0`, `56.43s`). | Guided by `synchronous_counter` pattern in `knowledge/patterns.py`. Keep combinational `tc` separate from clocked `count <= ...` register. |
| **02** | `reload_timer` | `Can't find typedef: 'state_t'`, `unexpected TOK_ID`, `Invalid module item` (10 issues). | Small LLMs emit SV `typedef enum {IDLE, RUN} state_t;`. Handled by `sanitize_rtl()` `typedef enum` -> `localparam` + `reg [W-1:0]` conversion pass. |
| **03** | `pwm_generator` | `Use --timing or --no-timing to specify how timing controls should be handled` -> `HUMAN_ESCALATION` (3 issues). | Small model emitted behavioral `#delay` inside RTL. Handled by `sanitize_rtl()` non-synthesizable `#delay` stripping pass. |
| **04** | `clock_divider` | `Signal is not used: 'div_ratio'`, `Circular combinational logic: 'tick_en'`, `Signal is not driven: 'eff_div'` (7 issues; repaired `iter 1`, `94.14s`). | Uses `seq_divider` fast-path (`'divider' in mod_name`). Handled by `sanitize_rtl()` self-assignment removal + `format_prompt()` `Circular combinational logic` / `not driven` `REQUIRED FIX` hints. *(Note: consider adding dedicated `clock_divider` pattern if custom divide ratios fail.)* |
| **05** | `watchdog_timer` | `Signal is not used: 'timeout_val'` -> lint failure (3 issues). | LLM ignored fallback parameter/port. Handled by `format_prompt()` rule `3)` (`UNUSED input port`) + `REQUIRED FIX` targeted feedback on retry. |
| **06** | `edge_detector` | `Parameter is not used: 'SYNC_STAGES'`, `syntax error, unexpected IDENTIFIER, expecting '{'` (10 issues). | Broken replication `{SYNC_STAGES-1:0, ...}` and unused `SYNC_STAGES`. Handled by `sanitize_rtl()` `{PARAM-2:0, 1'b0}` replication rewrite + `sync_ff` auto-decl + parameter rule `3b)`. |
| **07** | `debouncer` | `Parameter is not used: 'STABLE_CYCLES'` (3 issues). | Guided by `synchronous_counter`. Handled by `format_prompt()` rule `3b)` forcing every declared `parameter` into counter threshold comparisons. |
| **08** | `pulse_stretcher` | `Parameter is not used: 'STRETCH_CYCLES'`, `Signal is not used: 'trig_d'` (4 issues). | Leftover unused pipeline flop + ignored parameter. Handled by `format_prompt()` `Signal is not used` removal/use directive + parameter rule `3b)`. |

---

### Category 02: `routing_arbitration` (Modules 09–16)

| # | Module ID | Historical Errors Observed | Exact Handling / Root-Cause Fix |
| :-: | :--- | :--- | :--- |
| **09** | `mux_n_to_1` | `Can't find definition of variable: 'clk'/'rst'`, `Unable to bind 'rst' in tb_mux_n_to_1.uut`, unused `WIDTH`/`NUM_INPUTS` (16 issues). | Combinational module hallucinated sequential `always @(posedge clk)` / `if (!rst)`. Handled by `sanitize_rtl()` combinational rescue (unwrapping `posedge clk`/`rst` blocks and changing `<=` to `=`). |
| **10** | `demux_1_to_n` | `0` historical sweep defects; clean pass (`iter 0`, `44.64s`). | Combinational module; watch for `always @(*)` default zero initialization on `out_buses` to avoid latches. |
| **11** | `priority_encoder` | `Procedural assignment to wire: 'grant_idx'/'valid'`, `Can't resolve task name '\break'` (35 issues). | C-style `break;` inside `for` loop + outputs typed as `wire`. Handled by `combinational_bitloop` pattern + `sanitize_rtl()` `break;` -> `_brk` flag transform + `wire`/`reg` reconciler. |
| **12** | `bin_onehot_codec` | `Signal is not used: 'en'`, `Bits [7:0] of signal 'onehot_out' have multiple combinational drivers` (5 issues). | Split multiple `always` / `assign` drivers on `onehot_out`. Handled by `format_prompt()` single-driver rule `6)` + unused input repair hint. |
| **13** | `fixed_priority_arbiter` | `0` historical sweep defects; clean pass (`iter 0`, `58.21s`). | Watch for combinational `for` loop default assignments (`grant = 0;`) at top of `always @(*)`. |
| **14** | `round_robin_arbiter` | `Circular combinational logic: 'next_grant'`, `Signal is not driven: 'state'`, `unexpected wire / '='` (20 issues). | Self-referential combinational update (`next_grant = next_grant + ...`) & internal decl inside `always`. Handled by `sanitize_rtl()` declaration hoisting + `format_prompt()` `Circular combinational logic` init hint. |
| **15** | `crossbar_nxm` | `Procedural assignment to wire: 'out_data'`, `out_data is not a valid l-value`, `unexpected always / '='` (28 issues). | Missing `SELW` localparam + `output wire out_data` assigned inside `always` + nested `always`. Handled by `sanitize_rtl()` `SELW` injection pass + nested-`always` unwrapper + `wire`/`reg` reconciler. |
| **16** | `skid_buffer` | `0` historical sweep defects; clean pass (`iter 0`, `85.88s`). | Pure valid/ready pipeline; ensure `m_valid` and `s_ready` update cleanly under reset without combinational loops. |

---

### Category 03: `fifos_memory` (Modules 17–24)

| # | Module ID | Historical Errors Observed | Exact Handling / Root-Cause Fix |
| :-: | :--- | :--- | :--- |
| **17** | `sync_fifo` | `Bit extraction of array[15:0] requires 4 bit index, not 5 bits`, unused `WIDTH`/`ALMOST_FULL_TH`/`ALMOST_EMPTY_TH`, `Case values incompletely covered` (27 issues). | Handled by `synchronous_fifo` pattern (`knowledge/patterns.py`) + `sanitize_rtl()` memory index bit-slicing (`mem[wr_ptr[3:0]]`) + `default:` case completion. |
| **18** | `async_fifo` | `rd_clk is not a valid l-value in tb_async_fifo`, `wr_gray_sync2`/`rd_gray_sync2` unused, `CONST '8'h0' unexpected in unpacked array`, `multiple driving blocks with different clocking: 'rd_ptr'` (126 issues; repaired `iter 1`, `88.11s`). | Handled by strict `asynchronous_fifo` pattern (`knowledge/patterns.py`) + `VerificationEngineerAgent.sanitize_testbench()` dual-clock bindings + `format_prompt()` unconditional 2-FF CDC Gray shift hints + single-clock domain rule. |
| **19** | `shift_reg_sipo_piso` | `syntax error, unexpected IDENTIFIER` (7 issues). | SV syntax or malformed shift concatenation. Handled by `sanitize_rtl()` ascending slice + concatenation + SV normalizers. |
| **20** | `prog_delay_line` | `Duplicate declaration of signal: 'i'`, `'i' has already been declared` (4 issues; repaired `iter 1`, `96.90s`). | Small model declared `integer i;` twice or inside `for (integer i=0;...)`. Handled by `sanitize_rtl()` duplicate declaration & loop-variable hoisting pass. |
| **21** | `sp_sync_ram` | `0` historical sweep defects; clean pass (`iter 0`, `65.42s`). | Watch for unpacked array syntax (`reg [DATA_WIDTH-1:0] mem [0:DEPTH-1];`) — `sanitize_rtl()` fixes missing `[0:...]`. |
| **22** | `sdp_ram_1r1w` | `0` historical sweep defects; clean pass (`iter 0`, `62.19s`). | Simple dual-port RAM; verify independent `wr_en` and `rd_en` indexing without multiple procedural drivers on the same slot. |
| **23** | `lifo_stack` | `syntax error unexpected default`, `'push'/'pop' has already been declared in this scope` (17 issues; repaired `iter 1`, `156.85s`). | LLM named FSM `localparam push = 1, pop = 2;` colliding with `input push, pop` ports! Handled by `sanitize_rtl()` localparam-vs-port collision renamer + `default:` wrapper. |
| **24** | `bus_gearbox` | `Signal is not driven: 'in_ready'` (3 issues). | Left `in_ready` undriven in RTL. Handled by `format_prompt()` `Signal is not driven` directive on retry. |

---

### Category 04: `arithmetic_datapath` (Modules 25–33)

| # | Module ID | Historical Errors Observed | Exact Handling / Root-Cause Fix |
| :-: | :--- | :--- | :--- |
| **25** | `sat_adder_sub` | `0` historical sweep defects; clean pass (`iter 0`, `50.05s`). | Signed/unsigned overflow clamping; keep explicit signed casting or MSB sign-bit checks. |
| **26** | `pipelined_multiplier` | `0` historical sweep defects; clean pass (`iter 0`, `57.01s`). | Ensure pipeline stage registers advance identically on `en` without `out_valid` latency skew. |
| **27** | `mac_unit` | `Comparison is constant due to unsigned arithmetic` (3 issues). | Unsigned underflow comparison warning in Verilator. Handled by `-Wno-UNSIGNED` in `VerilatorWrapper.lint()` + `sanitize_rtl()` `integer` loop promotion. |
| **28** | `barrel_shifter` | `Non-blocking assignment '<=' in combinational logic process`, `syntax error unexpected endmodule` (10 issues). | Mixed `<=` inside combinational `always @(*)` + missing `end`. Handled by `sanitize_rtl()` combinational `<=` -> `=` pass + `end`/`endcase` balancing. |
| **29** | `leading_zero_counter` | `Can't find definition of variable: 'enable'/'i'`, `Illegal integer constant size of zero` (63 issues). | Missing `integer i;` + `0'b0` 0-bit literal + combinational latch risks. Handled by `combinational_bitloop` pattern + `sanitize_rtl()` 0-bit literal & loop var auto-declaration passes. |
| **30** | `popcount_unit` | `Circular combinational logic: 'ones_count'` (3 issues). | Wrote `ones_count = ones_count + in[i];` without initializing `ones_count = 0;` at top of `always @(*)`. Handled by `combinational_bitloop` + `format_prompt()` init hint. |
| **31** | `seq_radix2_divider` | `Signal is not used: 'quotient_bit'/'rd_ptr'`, `Second value of [a:b] isn't a constant, maybe you want +: or -:` (9 issues). | Dynamic slice `dividend[WIDTH-1:idx]` illegal in Verilog-2001. Handled by `seq_divider` pattern (uses shift register instead of variable part-select) + `format_prompt()` constant-slice ban. |
| **32** | `clamp_minmax_unit` | `0` historical sweep defects; clean pass (`iter 0`, `52.33s`). | Combinational comparator; ensure `default` assignment on `out_val` / `clamped` at top of `always @(*)`. |
| **33** | `gray_binary_converter` | `0` historical sweep defects; clean pass (`iter 0`, `32.07s`). | XOR reduction chain (`binary[i] = ^(gray >> i)` or `gray = bin ^ (bin >> 1)`). |

---

### Category 05: `serial_peripherals` (Modules 34–41)

| # | Module ID | Historical Errors Observed | Exact Handling / Root-Cause Fix |
| :-: | :--- | :--- | :--- |
| **34** | `uart_tx` | `Too many digits for 2 bit number: 2'b100 / 2'b101 / 2'b110 / 2'b111` (16 issues). | Undersized 2-bit literals for 3-bit FSM state encodings. Handled by `uart_transmitter` pattern + `sanitize_rtl()` binary literal width auto-widener. |
| **35** | `uart_rx` | `Illegal base character: A / 1`, `size cannot be provided with '0/'1: 3'10`, `Literal width 3 requires 4 bits`, `unexpected endmodule` (41 issues). | Malformed `'b` / `'1` literals + missing `end`. Fixed by `sanitize_rtl()` literal normalizer + `end` balancer. *(Note: `ArchitectAgent._detect_pattern()` maps `"uart"` -> `uart_transmitter`; consider adding a dedicated `uart_receiver` pattern if custom RX edge cases fail.)* |
| **36** | `spi_master` | `Assigning to input/const variable: 'tx_data'`, `unexpected endmodule` (77 issues). | Illegal write to `input tx_data` + shadow register `_reg` bug. Handled by `spi_master` pattern (direct `rx_data, busy, done, sclk, mosi, cs_n` outputs) + `sanitize_rtl()` input-port assignment stripper. |
| **37** | `spi_slave` | `unexpected endmodule, expecting TYPE-IDENTIFIER`, `Malformed event control expression` (67 issues). | Used `(posedge sclk)` + `output reg miso` simultaneously with continuous `assign miso`. Handled by `spi_slave` pattern (sync `sclk_d` to system `clk`, `output wire miso = tx_shift[WIDTH-1]`) + `wire`/`reg` reconciler. |
| **38** | `i2c_master` | `Duplicate declaration of signal: 'state'`, `Can't find definition of 'done_reg'/'ack_err_reg'` (101 issues). | Shadow `_reg` copies & conflicting `state` declarations. Handled by `i2c_master` pattern (single `always @(posedge clk)` driving every output directly, including `rd_data` in `STOP`). |
| **39** | `i2c_slave` | `unexpected end, expecting endcase`, `Incomprehensible case expression` (93 issues). | Missing `endcase` + malformed `case` arms. Handled by `i2c_slave` pattern (edge-sync `scl_d`/`sda_d`) + `sanitize_rtl()` `endcase` inserter & `case ((a) \| (b))` paren fix. |
| **40** | `gpio_controller` | `Signal is not used: 'gpio_in'/'sync0'/'gpio_in_sync0'`, `Signal is not driven: 'in_status'/'gpio_oe'` (22 issues). | Disconnected sync chain + shadow `_reg` copies. Handled by `gpio_ctrl` pattern (direct `sync0 -> in_status -> prev_in` chain + direct port writes). |
| **41** | `quadrature_encoder` | `unexpected ',' / ':-begin' / '{'` (`{4'b0001, 4'b0111}:`) (44 issues). | Curly-braced case labels + bare `if (clr)` outside `always`. Handled by `quadrature_enc` pattern + `sanitize_rtl()` curly-brace case-label stripper + module-level `if` cleanup. |

---

### Category 06: `bus_csr` (Modules 42–45)

| # | Module ID | Historical Errors Observed | Exact Handling / Root-Cause Fix |
| :-: | :--- | :--- | :--- |
| **42** | `apb_csr_bank` | `Signal is not used: 'pwrite'/'pwdata'/'hw_status_in'/'hw_irq_events'/'wr_ptr'`, `Signal is not driven: 'ctrl_reg0_out'/'ctrl_reg1_out'` (126 issues). | Model wrote invalid `8'h00..8'h0C` or skipped APB decode branches. Handled by `apb_csr` pattern with explicit `8'h00`/`8'h04`/`8'h08`/`8'h0C` decode and forbidden-syntax guard. |
| **43** | `axi4_lite_slave` | `Input/output/inout does not appear in port list: 'bready'/'arready'/'rvalid'/'rready'`, `Can't find definition of variable: 'awstrb'` (162 issues). | 1.5B truncated 19-port AXI4-Lite header! Handled by `axi4_lite` pattern + `RTLCoderAgent._ensure_required_ports()` restoring every missing port from `requirements.json` + `reg0_out..reg3_out` continuous assign hint. |
| **44** | `axis_data_filter` | `Signal is not used: 's_axis_tlast'/'m_axis_tready'`, `Signal is not driven: 'm_axis_tlast'`, `unexpected end` (57 issues). | Left `s_axis_tready` / `m_axis_tlast` disconnected or misnested `end`. Handled by `axi_stream` pattern + `format_prompt()` exact `assign s_axis_tready = !m_axis_tvalid \|\| m_axis_tready;` hint. |
| **45** | `simple_dma_engine` | `Signal is not driven: 'mem_wr_addr'/'mem_wr_data'`, `Signal is not used: 'word'`, `unexpected ';' / endcase` (56 issues). | Declared `reg word_buf [DATA_WIDTH-1:0];` (1-bit unpacked array!) dropping 31 bits of `mem_rd_data`, plus `assert (...)` inside case arm. Handled by `dma_engine` pattern + `sanitize_rtl()` swapped-dimension vector fix + SVA `assert` stripper + `word_buf` prompt hint. |

---

### Category 07: `clock_reset_debug` (Modules 46–50)

| # | Module ID | Historical Errors Observed | Exact Handling / Root-Cause Fix |
| :-: | :--- | :--- | :--- |
| **46** | `reset_synchronizer` | `0` historical sweep defects; clean pass (`iter 0`, `46.85s`). | Async-assert / sync-deassert FF chain (`always @(posedge clk or negedge async_rst_n)`). Check `Verilator` warnings if async reset mixes sync/async flops in same module. |
| **47** | `cdc_bit_synchronizer` | `0` historical sweep defects; clean pass (`iter 0`, `45.98s`). | 2-FF / 3-FF shift register (`{sync_ff[STAGES-2:0], async_in}`); ensure `STAGES >= 2`. |
| **48** | `cdc_pulse_synchronizer` | `Signal is not used: 'dst_rst_n'`, `syntax error, unexpected ':'` (50 issues). | Combined `src_clk` and `dst_clk` into one block or malformed bit slice. Handled by `cdc_pulse` pattern enforcing TWO separate `always` blocks (`src_clk` and `dst_clk`). |
| **49** | `parallel_crc_gen` | `0` historical sweep defects; clean pass (`iter 0`, `55.77s`). | Unrolled LFSR XOR tree (`for (i = 0; i < DATA_WIDTH; i = i + 1)` inside clocked or combinational CRC loop). |
| **50** | `lfsr_prng` | `syntax error, unexpected localparam / '='`, `Syntax error in typedef clause` (17 issues). | Trailing comma on `localparam` / SV `typedef` enum leakage. Handled by `lfsr` pattern (non-zero lockup guard `SEED == 0`) + `sanitize_rtl()` trailing-comma stripper & typedef normalizer. |

---

## 3. Fast Checklist When Adding a New Module or Fixing a New Custom Prompt

1. Check `runs/<run_id>/requirements.json` -> if ports/clocking are wrong, fix regex in `agents/spec_analyst.py` (`_try_parse_structured_spec()`) or run `RTL ULTRA` / `RTL MAX`.
2. Check `runs/<run_id>/reports/verilator_lint.log` -> if the same Verilator syntax error recurs across prompts, add a deterministic pass to `RTLCoderAgent.sanitize_rtl()` or `format_prompt()` in `agents/rtl_coder.py`.
3. Check `runs/<run_id>/reports/iverilog_sim.log` -> compare `rtl/*.v` vs `verification/tb_*.v` to verify whether RTL logic failed or `VerificationEngineerAgent.sanitize_testbench()` misbound clock/reset timing.
4. For any repeated multi-state domain (like `uart_rx`, `pwm_generator`, `round_robin_arbiter`, `watchdog_timer`), adding a `< 45`-line architectural blueprint to `knowledge/patterns.py` + `ArchitectAgent._detect_pattern()` turns multi-iteration failures into 1-shot `PASS`.
