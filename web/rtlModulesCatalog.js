/**
 * @typedef {'counters_timers' | 'routing_arbitration' | 'fifos_memory' | 'arithmetic_datapath' | 'serial_peripherals' | 'bus_csr' | 'clock_reset_debug'} RtlCategoryId
 * @typedef {'async_low' | 'sync_low' | 'sync_high'} ResetStyle
 * @typedef {'posedge' | 'negedge'} ClockEdge
 *
 * @typedef {Object} ParamOption
 * @property {string|number} value
 * @property {string} label
 *
 * @typedef {Object} ParamDef
 * @property {string} key
 * @property {string} label
 * @property {'number' | 'select'} type
 * @property {number|string} defaultValue
 * @property {number} [min]
 * @property {number} [max]
 * @property {ParamOption[]} [options]
 *
 * @typedef {Object} RtlCategory
 * @property {RtlCategoryId} id
 * @property {string} index
 * @property {string} title
 * @property {string} summary
 * @property {number} count
 * @property {string} iconName
 *
 * @typedef {Object} RtlModuleSpec
 * @property {string} id
 * @property {number} number
 * @property {RtlCategoryId} categoryId
 * @property {string} title
 * @property {string} shortDesc
 * @property {string[]} tags
 * @property {ParamDef[]} defaultParams
 * @property {(params: Record<string, any>, resetStyle: ResetStyle, clockEdge: ClockEdge, extraConstraint: string) => string} buildPrompt
 */

(function (globalScope) {
  'use strict';

  /** @type {RtlCategory[]} */
  const RTL_CATEGORIES = [
    {
      id: 'counters_timers',
      index: '01',
      title: 'Counters, Timers & Pulse Generators',
      summary: 'Up/down counters, programmable reload timers, PWM with dead-time, clock dividers, watchdog timer, edge detectors, pin debouncers, and pulse stretchers.',
      count: 8,
      iconName: 'timer'
    },
    {
      id: 'routing_arbitration',
      index: '02',
      title: 'Data Routing, Muxing & Arbitration',
      summary: 'N-to-1 muxes, 1-to-N demuxes, priority encoders, binary/one-hot decoders, fixed-priority & round-robin arbiters, crossbars, and valid/ready skid buffers.',
      count: 8,
      iconName: 'route'
    },
    {
      id: 'fifos_memory',
      index: '03',
      title: 'FIFOs, Shift Registers & Memory Buffers',
      summary: 'Synchronous FIFOs, dual-clock asynchronous FIFOs, SIPO/PISO shift registers, delay lines, single/dual-port RAM wrappers, LIFO stacks, and bus width gearboxes.',
      count: 8,
      iconName: 'layers'
    },
    {
      id: 'arithmetic_datapath',
      index: '04',
      title: 'Arithmetic & Bit-Manipulation Datapaths',
      summary: 'Saturating adders/subtractors, pipelined multipliers, MAC units, barrel shifters, leading-zero counters, popcount, sequential dividers, clamp/min-max units, and Gray converters.',
      count: 9,
      iconName: 'cpu'
    },
    {
      id: 'serial_peripherals',
      index: '05',
      title: 'Serial & Chip-to-Chip Peripherals',
      summary: 'UART TX & RX, SPI Master & Slave, I2C Master & Slave, GPIO controller, and quadrature encoder interface.',
      count: 8,
      iconName: 'radio'
    },
    {
      id: 'bus_csr',
      index: '06',
      title: 'Bus Interfaces & Register Maps',
      summary: 'APB3 slave CSR register bank, AXI4-Lite slave wrapper, AXI4-Stream packet filter/passthrough, and simple memory-to-memory DMA engine.',
      count: 4,
      iconName: 'bus'
    },
    {
      id: 'clock_reset_debug',
      index: '07',
      title: 'Clock, Reset, Integrity & Debug',
      summary: 'Async-assert/sync-deassert reset synchronizer, 2-FF/3-FF CDC bit synchronizer, toggle CDC pulse synchronizer, parallel CRC-8/16 generator/checker, and LFSR PRNG.',
      count: 5,
      iconName: 'shield'
    }
  ];

  function clog2(n) {
    const val = Math.max(1, Number(n) || 1);
    if (val <= 1) return 1;
    return Math.ceil(Math.log2(val));
  }

  function toNum(v, fallback) {
    const n = Number(v);
    return Number.isFinite(n) ? n : fallback;
  }

  function getClockNameEdge(clockEdge, clkSig) {
    const sig = clkSig || 'clk';
    return clockEdge === 'negedge' ? `negedge ${sig}` : `posedge ${sig}`;
  }

  function getResetMeta(resetStyle, clkSig, rstLowName, rstHighName) {
    const clk = clkSig || 'clk';
    const low = rstLowName || 'rst_n';
    const high = rstHighName || 'rst';
    if (resetStyle === 'sync_high') {
      return {
        portName: high,
        polarityLabel: 'active-high synchronous reset',
        sensSuffix: '',
        ifCond: `if (${high})`,
        edgeDesc: `synchronous to ${clk} when ${high} == 1'b1`
      };
    }
    if (resetStyle === 'sync_low') {
      return {
        portName: low,
        polarityLabel: 'active-low synchronous reset',
        sensSuffix: '',
        ifCond: `if (!${low})`,
        edgeDesc: `synchronous to ${clk} when ${low} == 1'b0`
      };
    }
    return {
      portName: low,
      polarityLabel: 'active-low asynchronous reset',
      sensSuffix: ` or negedge ${low}`,
      ifCond: `if (!${low})`,
      edgeDesc: `asynchronous on negedge ${low} (active when ${low} == 1'b0)`
    };
  }

  const VERILOG_2001_RULES =
    'Target Language & Synthesis Rules: Synthesizable Verilog-2001 (IEEE 1364-2001) compatible with Yosys synthesis and Verilator/Icarus Verilog simulation. No # delays, no initial blocks, use non-blocking (<=) in sequential always blocks, use blocking (=) in combinational always @(*) blocks, and provide complete default assignments to prevent inferred latches.';

  function buildPromptDoc({
    moduleId,
    title,
    paramLines,
    portLines,
    clockingSummary,
    behaviorLines,
    extraConstraint
  }) {
    const parts = [
      `Design a synthesizable Verilog-2001 module named \`${moduleId}\` (${title}).`,
      '',
      VERILOG_2001_RULES,
      '',
      `Module Declaration: \`module ${moduleId}\``
    ];

    if (paramLines && paramLines.length > 0) {
      parts.push('Parameters (exact defaults):');
      paramLines.forEach(p => parts.push(`- ${p}`));
    } else {
      parts.push('Parameters: None');
    }

    if (clockingSummary) {
      parts.push('', `Clock & Reset Strategy: ${clockingSummary}`);
    }

    parts.push('', 'Port Specification:');
    portLines.forEach(p => parts.push(`- ${p}`));

    parts.push('', 'Cycle-Accurate Functional Behavior & Edge Cases:');
    behaviorLines.forEach(b => parts.push(`- ${b}`));

    const trimmedExtra = (extraConstraint || '').trim();
    if (trimmedExtra) {
      parts.push('', `Additional User Constraint: ${trimmedExtra}`);
    }

    return parts.join('\n');
  }

  /** @type {RtlModuleSpec[]} */
  const RTL_MODULES_CATALOG = [
    // =========================================================================
    // CATEGORY 1: COUNTERS, TIMERS & PULSE GENERATORS (1 - 8)
    // =========================================================================
    {
      id: 'up_down_counter',
      number: 1,
      categoryId: 'counters_timers',
      title: 'Up/Down Counter with Load & Enable',
      shortDesc: 'Parameterized synchronous up/down counter with parallel load, enable, and terminal count flag.',
      tags: ['Counter', 'Load', 'TC Flag'],
      defaultParams: [
        { key: 'WIDTH', label: 'Bit Width (WIDTH)', type: 'number', defaultValue: 8, min: 2, max: 64 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'up_down_counter',
          title: 'Up/Down Counter with Load & Enable',
          paramLines: [`parameter WIDTH = ${W}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge} triggered)`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'en: 1-bit input count enable',
            'load: 1-bit input synchronous parallel load (higher priority than en)',
            'up_down: 1-bit input direction (1 = count up, 0 = count down)',
            `data_in [${W - 1}:0]: ${W}-bit input parallel load value ([WIDTH-1:0])`,
            `count [${W - 1}:0]: ${W}-bit output reg counter value ([WIDTH-1:0])`,
            'tc: 1-bit output terminal count flag'
          ],
          behaviorLines: [
            `On reset (${rst.ifCond}), clear count <= {WIDTH{1'b0}}.`,
            'When load == 1\'b1 on active clock edge, load count <= data_in regardless of en.',
            'Else when en == 1\'b1: if up_down == 1\'b1 increment count <= count + 1\'b1 (wrapping from {WIDTH{1\'b1}} to 0); if up_down == 1\'b0 decrement count <= count - 1\'b1 (wrapping from 0 to {WIDTH{1\'b1}}).',
            'Terminal count tc is combinational: 1\'b1 when (up_down == 1\'b1 && count == {WIDTH{1\'b1}}) || (up_down == 1\'b0 && count == {WIDTH{1\'b0}}), else 1\'b0.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'reload_timer',
      number: 2,
      categoryId: 'counters_timers',
      title: 'Modulo-N Programmable Reload Timer',
      shortDesc: 'Down-counter timer with programmable reload value and single-cycle timeout interrupt strobe.',
      tags: ['Timer', 'Reload', 'IRQ Pulse'],
      defaultParams: [
        { key: 'WIDTH', label: 'Counter Width (WIDTH)', type: 'number', defaultValue: 16, min: 4, max: 64 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 16);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'reload_timer',
          title: 'Modulo-N Programmable Reload Timer',
          paramLines: [`parameter WIDTH = ${W}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'en: 1-bit input timer enable',
            'load: 1-bit input synchronous load trigger',
            `reload_val [${W - 1}:0]: ${W}-bit input reload target ([WIDTH-1:0])`,
            `count [${W - 1}:0]: ${W}-bit output reg current countdown value ([WIDTH-1:0])`,
            'timeout_irq: 1-bit output reg single-cycle interrupt pulse'
          ],
          behaviorLines: [
            `On reset (${rst.ifCond}), set count <= {WIDTH{1'b0}} and timeout_irq <= 1'b0.`,
            'Default timeout_irq <= 1\'b0 on every clock cycle unless timeout occurs.',
            'When load == 1\'b1, set count <= reload_val and timeout_irq <= 1\'b0.',
            'Else when en == 1\'b1: if count == {WIDTH{1\'b0}}, reload count <= reload_val and pulse timeout_irq <= 1\'b1 for one clock cycle; otherwise decrement count <= count - 1\'b1.',
            'If en == 1\'b0 and load == 1\'b0, hold count steady and keep timeout_irq at 1\'b0.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'pwm_generator',
      number: 3,
      categoryId: 'counters_timers',
      title: 'PWM Generator with Programmable Dead-Time',
      shortDesc: 'Variable period and duty-cycle PWM modulator with complementary non-overlapping dead-time outputs.',
      tags: ['PWM', 'Dead-Time', 'Complementary'],
      defaultParams: [
        { key: 'WIDTH', label: 'Counter Width (WIDTH)', type: 'number', defaultValue: 8, min: 4, max: 32 },
        { key: 'DEAD_TIME', label: 'Dead-Time Cycles (DEAD_TIME)', type: 'number', defaultValue: 2, min: 0, max: 32 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const DT = toNum(params.DEAD_TIME, 2);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'pwm_generator',
          title: 'PWM Generator with Programmable Dead-Time',
          paramLines: [`parameter WIDTH = ${W}`, `parameter DEAD_TIME = ${DT}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'en: 1-bit input PWM enable',
            `period [${W - 1}:0]: ${W}-bit input PWM period count ([WIDTH-1:0])`,
            `duty [${W - 1}:0]: ${W}-bit input high-time threshold ([WIDTH-1:0])`,
            'pwm_out: 1-bit output reg primary PWM output',
            'pwm_out_n: 1-bit output reg complementary PWM output with dead-time'
          ],
          behaviorLines: [
            `On reset (${rst.ifCond}), clear internal counter, pwm_out <= 1'b0, and pwm_out_n <= 1'b0.`,
            'When en == 1\'b0, hold counter at 0 and force both pwm_out <= 1\'b0 and pwm_out_n <= 1\'b0.',
            'When en == 1\'b1, increment internal counter each cycle up to period (wrapping back to 0 when cnt >= period).',
            'Compute raw_pwm = (cnt < duty) && (duty != 0).',
            `Enforce non-overlapping DEAD_TIME (${DT} cycles): whenever raw_pwm transitions, wait DEAD_TIME clock cycles with both pwm_out == 1'b0 and pwm_out_n == 1'b0 before asserting the newly active leg so pwm_out and pwm_out_n are never simultaneously 1'b1.`
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'clock_divider',
      number: 4,
      categoryId: 'counters_timers',
      title: 'Programmable Integer Clock Divider',
      shortDesc: 'Generates an approximately 50% duty-cycle divided clock plus a synchronous single-cycle tick enable.',
      tags: ['Clock Divider', '50% Duty', 'Tick Strobe'],
      defaultParams: [
        { key: 'DIV_WIDTH', label: 'Divisor Width (DIV_WIDTH)', type: 'number', defaultValue: 8, min: 2, max: 32 },
        { key: 'DEFAULT_DIV', label: 'Fallback Divisor (DEFAULT_DIV)', type: 'number', defaultValue: 4, min: 2, max: 256 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const DW = toNum(params.DIV_WIDTH, 8);
        const DD = toNum(params.DEFAULT_DIV, 4);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'clock_divider',
          title: 'Programmable Integer Clock Divider',
          paramLines: [`parameter DIV_WIDTH = ${DW}`, `parameter DEFAULT_DIV = ${DD}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input reference clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'en: 1-bit input divider enable',
            `div_ratio [${DW - 1}:0]: ${DW}-bit input division ratio ([DIV_WIDTH-1:0])`,
            'clk_out: 1-bit output reg divided clock (~50% duty cycle)',
            'tick_en: 1-bit output reg single-cycle enable strobe'
          ],
          behaviorLines: [
            `Guard effective divisor eff_div = (div_ratio < 2) ? DEFAULT_DIV : div_ratio.`,
            `On reset (${rst.ifCond}), clear counter <= 0, clk_out <= 1'b0, and tick_en <= 1'b0.`,
            'When en == 1\'b0, hold counter <= 0, clk_out <= 1\'b0, tick_en <= 1\'b0.',
            'When en == 1\'b1, count from 0 to eff_div - 1 and wrap to 0.',
            'Drive clk_out <= (cnt < (eff_div >> 1)) ? 1\'b1 : 1\'b0 so even divisors give exact 50% duty cycle and odd divisors give near-50% duty cycle.',
            'Assert tick_en <= 1\'b1 for exactly one input clk cycle when counter reaches eff_div - 1, else 1\'b0.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'watchdog_timer',
      number: 5,
      categoryId: 'counters_timers',
      title: 'Watchdog Timer (WDT)',
      shortDesc: 'Fail-safe countdown timer that asserts a watchdog reset signal if software fails to kick in time.',
      tags: ['WDT', 'Safety', 'Timeout'],
      defaultParams: [
        { key: 'WIDTH', label: 'Counter Width (WIDTH)', type: 'number', defaultValue: 16, min: 8, max: 32 },
        { key: 'DEFAULT_TIMEOUT', label: 'Default Timeout (DEFAULT_TIMEOUT)', type: 'number', defaultValue: 1000, min: 4, max: 1000000 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 16);
        const DT = toNum(params.DEFAULT_TIMEOUT, 1000);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'watchdog_timer',
          title: 'Watchdog Timer (WDT)',
          paramLines: [`parameter WIDTH = ${W}`, `parameter DEFAULT_TIMEOUT = ${DT}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'en: 1-bit input watchdog enable',
            'kick: 1-bit input service/pet pulse to reload timer and clear fault',
            `timeout_val [${W - 1}:0]: ${W}-bit input timeout reload value (if 0, fall back to DEFAULT_TIMEOUT)`,
            'wdt_rst_out: 1-bit output reg latched watchdog reset output'
          ],
          behaviorLines: [
            `Compute safe_timeout = (timeout_val == 0) ? DEFAULT_TIMEOUT : timeout_val.`,
            `On reset (${rst.ifCond}), load counter <= DEFAULT_TIMEOUT and deassert wdt_rst_out <= 1'b0.`,
            'When kick == 1\'b1, reload counter <= safe_timeout and clear wdt_rst_out <= 1\'b0.',
            'Else when en == 1\'b1: if counter == 0, latch wdt_rst_out <= 1\'b1 and hold counter at 0 until kick or reset; else decrement counter <= counter - 1\'b1.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'edge_detector',
      number: 6,
      categoryId: 'counters_timers',
      title: 'Dual Edge Detector',
      shortDesc: 'Optional input synchronizer followed by single-cycle rising, falling, and any-edge pulse outputs.',
      tags: ['Edge Detect', 'Sync', 'Strobe'],
      defaultParams: [
        { key: 'SYNC_STAGES', label: 'Sync Flip-Flop Stages (SYNC_STAGES)', type: 'number', defaultValue: 2, min: 0, max: 3 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const SS = toNum(params.SYNC_STAGES, 2);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'edge_detector',
          title: 'Dual Edge Detector',
          paramLines: [`parameter SYNC_STAGES = ${SS}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'sig_in: 1-bit input signal to monitor',
            'rise_pulse: 1-bit output reg 1-cycle strobe on 0->1 transition',
            'fall_pulse: 1-bit output reg 1-cycle strobe on 1->0 transition',
            'any_edge_pulse: 1-bit output reg 1-cycle strobe on either transition'
          ],
          behaviorLines: [
            `Pass sig_in through a ${SS}-stage flip-flop synchronizer (if SYNC_STAGES == 0, sample sig_in directly into sig_d1).`,
            'Maintain a 1-cycle delayed signal sig_prev of the synchronized signal.',
            'Compute rise_cond = sig_curr & ~sig_prev and fall_cond = ~sig_curr & sig_prev.',
            `On reset (${rst.ifCond}), clear synchronizer pipeline, sig_prev <= 1'b0, rise_pulse <= 1'b0, fall_pulse <= 1'b0, and any_edge_pulse <= 1'b0.`,
            'Register rise_pulse <= rise_cond, fall_pulse <= fall_cond, and any_edge_pulse <= rise_cond | fall_cond so each edge produces an exact single-cycle glitch-free strobe.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'debouncer',
      number: 7,
      categoryId: 'counters_timers',
      title: 'Counter-Based Pin Debouncer & Glitch Filter',
      shortDesc: 'Synchronizes mechanical button/switch inputs and updates output only after N consecutive stable cycles.',
      tags: ['Debounce', 'Glitch Filter', 'GPIO'],
      defaultParams: [
        { key: 'STABLE_CYCLES', label: 'Stable Cycles (STABLE_CYCLES)', type: 'number', defaultValue: 16, min: 2, max: 1024 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const SC = toNum(params.STABLE_CYCLES, 16);
        const CW = clog2(SC);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'debouncer',
          title: 'Counter-Based Pin Debouncer & Glitch Filter',
          paramLines: [`parameter STABLE_CYCLES = ${SC}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'noisy_in: 1-bit input asynchronous bouncing pin',
            'clean_out: 1-bit output reg debounced output'
          ],
          behaviorLines: [
            'First pass noisy_in through a 2-FF synchronizer (sync_ff0, sync_ff1) to eliminate metastability.',
            `Maintain a ${CW}-bit stability counter and clean_out.`,
            `On reset (${rst.ifCond}), clear sync_ff0 <= 1'b0, sync_ff1 <= 1'b0, clean_out <= 1'b0, and counter <= 0.`,
            `When sync_ff1 == clean_out, reset counter <= 0.`,
            `When sync_ff1 != clean_out, increment counter each clock; once counter reaches STABLE_CYCLES - 1 (${SC - 1}), update clean_out <= sync_ff1 and reset counter <= 0.`
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'pulse_stretcher',
      number: 8,
      categoryId: 'counters_timers',
      title: 'Monostable One-Shot Pulse Stretcher',
      shortDesc: 'Stretches a brief rising-edge trigger into a deterministic programmable-width output pulse.',
      tags: ['One-Shot', 'Monostable', 'Pulse'],
      defaultParams: [
        { key: 'WIDTH', label: 'Duration Width (WIDTH)', type: 'number', defaultValue: 8, min: 2, max: 32 },
        { key: 'STRETCH_CYCLES', label: 'Default Stretch (STRETCH_CYCLES)', type: 'number', defaultValue: 8, min: 1, max: 256 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const SC = toNum(params.STRETCH_CYCLES, 8);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'pulse_stretcher',
          title: 'Monostable One-Shot Pulse Stretcher',
          paramLines: [`parameter WIDTH = ${W}`, `parameter STRETCH_CYCLES = ${SC}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'trig_in: 1-bit input trigger pulse',
            `stretch_len [${W - 1}:0]: ${W}-bit input desired pulse length in clock cycles (if 0, use STRETCH_CYCLES)`,
            'pulse_out: 1-bit output reg stretched output pulse'
          ],
          behaviorLines: [
            'Detect rising edge of trig_in using a 1-cycle delayed register trig_d (trig_rise = trig_in & ~trig_d).',
            `On reset (${rst.ifCond}), clear trig_d <= 1'b0, timer <= 0, and pulse_out <= 1'b0.`,
            'When trig_rise == 1\'b1, compute eff_len = (stretch_len == 0) ? STRETCH_CYCLES : stretch_len, assert pulse_out <= 1\'b1, and load timer <= eff_len - 1\'b1.',
            'While pulse_out == 1\'b1 (and no new trigger): if timer == 0, deassert pulse_out <= 1\'b0; else decrement timer <= timer - 1\'b1.'
          ],
          extraConstraint
        });
      }
    },

    // =========================================================================
    // CATEGORY 2: DATA ROUTING, MUXING & ARBITRATION (9 - 16)
    // =========================================================================
    {
      id: 'mux_n_to_1',
      number: 9,
      categoryId: 'routing_arbitration',
      title: 'Parameterized N-to-1 Multiplexer',
      shortDesc: 'Purely combinational packed-vector N-to-1 multiplexer with safe out-of-range zero default.',
      tags: ['Combinational', 'Mux', 'Datapath'],
      defaultParams: [
        { key: 'WIDTH', label: 'Channel Width (WIDTH)', type: 'number', defaultValue: 8, min: 1, max: 128 },
        { key: 'NUM_INPUTS', label: 'Number of Inputs (NUM_INPUTS)', type: 'number', defaultValue: 4, min: 2, max: 16 }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const N = toNum(params.NUM_INPUTS, 4);
        const SEL_W = clog2(N);
        return buildPromptDoc({
          moduleId: 'mux_n_to_1',
          title: 'Parameterized N-to-1 Multiplexer',
          paramLines: [`parameter WIDTH = ${W}`, `parameter NUM_INPUTS = ${N}`],
          clockingSummary: 'Purely combinational logic (`always @(*)`). No clock or reset required.',
          portLines: [
            `data_in [${N * W - 1}:0]: ${N * W}-bit input packed array of ${N} channels ([NUM_INPUTS*WIDTH-1:0])`,
            `sel [${SEL_W - 1}:0]: ${SEL_W}-bit input channel select ([$clog2(NUM_INPUTS)-1:0])`,
            `data_out [${W - 1}:0]: ${W}-bit output reg selected channel ([WIDTH-1:0])`
          ],
          behaviorLines: [
            'Default data_out = {WIDTH{1\'b0}} at the top of always @(*) to prevent inferred latches.',
            `Use a Verilog-2001 indexed part-select or integer loop: if (sel < NUM_INPUTS) data_out = data_in[sel*WIDTH +: WIDTH]; else data_out = {WIDTH{1'b0}};`,
            'Note: avoid SystemVerilog unpacked array ports; keep data_in as a flat packed bus.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'demux_1_to_n',
      number: 10,
      categoryId: 'routing_arbitration',
      title: 'Parameterized 1-to-N Demultiplexer',
      shortDesc: 'Combinational enable-gated 1-to-N demultiplexer clearing all non-selected output lanes to zero.',
      tags: ['Combinational', 'Demux', 'Routing'],
      defaultParams: [
        { key: 'WIDTH', label: 'Channel Width (WIDTH)', type: 'number', defaultValue: 8, min: 1, max: 128 },
        { key: 'NUM_OUTPUTS', label: 'Number of Outputs (NUM_OUTPUTS)', type: 'number', defaultValue: 4, min: 2, max: 16 }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const N = toNum(params.NUM_OUTPUTS, 4);
        const SEL_W = clog2(N);
        return buildPromptDoc({
          moduleId: 'demux_1_to_n',
          title: 'Parameterized 1-to-N Demultiplexer',
          paramLines: [`parameter WIDTH = ${W}`, `parameter NUM_OUTPUTS = ${N}`],
          clockingSummary: 'Purely combinational logic (`always @(*)`). No clock or reset required.',
          portLines: [
            'en: 1-bit input output enable',
            `data_in [${W - 1}:0]: ${W}-bit input data lane ([WIDTH-1:0])`,
            `sel [${SEL_W - 1}:0]: ${SEL_W}-bit input destination lane select ([$clog2(NUM_OUTPUTS)-1:0])`,
            `data_out [${N * W - 1}:0]: ${N * W}-bit output reg packed array of ${N} output lanes ([NUM_OUTPUTS*WIDTH-1:0])`
          ],
          behaviorLines: [
            'Assign data_out = {(NUM_OUTPUTS*WIDTH){1\'b0}} by default at the start of always @(*).',
            'When en == 1\'b1 and sel < NUM_OUTPUTS, route data_in to slice data_out[sel*WIDTH +: WIDTH] = data_in.',
            'All unselected output slices and out-of-range sel values must remain 0.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'priority_encoder',
      number: 11,
      categoryId: 'routing_arbitration',
      title: 'Parameterized Priority Encoder',
      shortDesc: 'Combinational priority encoder supporting LSB-first or MSB-first priority order and valid indicator.',
      tags: ['Combinational', 'Encoder', 'Priority'],
      defaultParams: [
        { key: 'WIDTH', label: 'Request Width (WIDTH)', type: 'number', defaultValue: 8, min: 2, max: 64 },
        {
          key: 'PRIORITY_DIR',
          label: 'Priority Direction',
          type: 'select',
          defaultValue: 'LSB_FIRST',
          options: [
            { value: 'LSB_FIRST', label: 'LSB_FIRST (bit 0 highest)' },
            { value: 'MSB_FIRST', label: 'MSB_FIRST (bit WIDTH-1 highest)' }
          ]
        }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const DIR = params.PRIORITY_DIR || 'LSB_FIRST';
        const IDX_W = clog2(W);
        return buildPromptDoc({
          moduleId: 'priority_encoder',
          title: 'Parameterized Priority Encoder',
          paramLines: [`parameter WIDTH = ${W}`, `parameter PRIORITY_DIR = "${DIR}"`],
          clockingSummary: 'Purely combinational logic (`always @(*)`). No clock or reset required.',
          portLines: [
            `req [${W - 1}:0]: ${W}-bit input request vector ([WIDTH-1:0])`,
            `grant_idx [${IDX_W - 1}:0]: ${IDX_W}-bit output reg binary index of winning request ([$clog2(WIDTH)-1:0])`,
            'valid: 1-bit output reg high when at least one bit in req is 1\'b1'
          ],
          behaviorLines: [
            'Initialize grant_idx = 0 and valid = 1\'b0 at the top of always @(*).',
            `Selected priority direction is "${DIR}":`,
            DIR === 'LSB_FIRST'
              ? '- Scan i from WIDTH-1 down to 0 (or stop on first match from 0 up to WIDTH-1) so the lowest-index asserted bit req[i] wins.'
              : '- Scan i from 0 up to WIDTH-1 (or stop on first match from WIDTH-1 down to 0) so the highest-index asserted bit req[i] wins.',
            'Assert valid = |req and output the winning index in grant_idx; if req == 0, valid = 1\'b0 and grant_idx = 0.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'bin_onehot_codec',
      number: 12,
      categoryId: 'routing_arbitration',
      title: 'Binary-to-One-Hot & One-Hot-to-Binary Decoder',
      shortDesc: 'Configurable codec converting between binary indices and one-hot vectors with enable gating.',
      tags: ['Codec', 'One-Hot', 'Decoder'],
      defaultParams: [
        { key: 'BIN_WIDTH', label: 'Binary Width (BIN_WIDTH)', type: 'number', defaultValue: 3, min: 2, max: 6 },
        {
          key: 'MODE',
          label: 'Codec Mode',
          type: 'select',
          defaultValue: 'BIN_TO_ONEHOT',
          options: [
            { value: 'BIN_TO_ONEHOT', label: 'BIN_TO_ONEHOT (Decoder)' },
            { value: 'ONEHOT_TO_BIN', label: 'ONEHOT_TO_BIN (Encoder)' }
          ]
        }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const BW = toNum(params.BIN_WIDTH, 3);
        const OH_W = 1 << BW;
        const MODE = params.MODE || 'BIN_TO_ONEHOT';
        const isDecode = MODE === 'BIN_TO_ONEHOT';
        return buildPromptDoc({
          moduleId: 'bin_onehot_codec',
          title: 'Binary-to-One-Hot & One-Hot-to-Binary Decoder',
          paramLines: [`parameter BIN_WIDTH = ${BW}`, `parameter MODE = "${MODE}"`],
          clockingSummary: 'Purely combinational logic (`always @(*)`). No clock or reset required.',
          portLines: isDecode
            ? [
                'en: 1-bit input decoder enable',
                `bin_in [${BW - 1}:0]: ${BW}-bit input binary value ([BIN_WIDTH-1:0])`,
                `onehot_out [${OH_W - 1}:0]: ${OH_W}-bit output reg one-hot output ([(1<<BIN_WIDTH)-1:0])`
              ]
            : [
                'en: 1-bit input encoder enable',
                `onehot_in [${OH_W - 1}:0]: ${OH_W}-bit input one-hot vector ([(1<<BIN_WIDTH)-1:0])`,
                `bin_out [${BW - 1}:0]: ${BW}-bit output reg binary index ([BIN_WIDTH-1:0])`,
                'valid: 1-bit output reg high when en && |onehot_in'
              ],
          behaviorLines: isDecode
            ? [
                'Default onehot_out = {(1<<BIN_WIDTH){1\'b0}}.',
                'When en == 1\'b1, assert exactly one bit: onehot_out = ({{(1<<BIN_WIDTH)-1{1\'b0}}, 1\'b1} << bin_in).',
                'When en == 1\'b0, keep onehot_out all zeros.'
              ]
            : [
                'Default bin_out = {BIN_WIDTH{1\'b0}} and valid = 1\'b0.',
                'When en == 1\'b1, loop i from 0 to (1<<BIN_WIDTH)-1: if onehot_in[i] == 1\'b1, set bin_out = i[BIN_WIDTH-1:0] and valid = 1\'b1.'
              ],
          extraConstraint
        });
      }
    },
    {
      id: 'fixed_priority_arbiter',
      number: 13,
      categoryId: 'routing_arbitration',
      title: 'Fixed-Priority Bus Arbiter',
      shortDesc: 'One-hot bus arbiter granting the lowest-index requester with optional output registration.',
      tags: ['Arbiter', 'Fixed Priority', 'Bus'],
      defaultParams: [
        { key: 'NUM_REQ', label: 'Number of Requesters (NUM_REQ)', type: 'number', defaultValue: 4, min: 2, max: 32 },
        {
          key: 'REGISTERED',
          label: 'Output Registration',
          type: 'select',
          defaultValue: '1',
          options: [
            { value: '1', label: '1 = Registered Outputs' },
            { value: '0', label: '0 = Combinational Outputs' }
          ]
        }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const N = toNum(params.NUM_REQ, 4);
        const REG = toNum(params.REGISTERED, 1);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'fixed_priority_arbiter',
          title: 'Fixed-Priority Bus Arbiter',
          paramLines: [`parameter NUM_REQ = ${N}`, `parameter REGISTERED = ${REG}`],
          clockingSummary:
            REG === 1
              ? `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`
              : 'REGISTERED == 0: combinational grant outputs (keep clk and reset ports for interface compatibility).',
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            `req [${N - 1}:0]: ${N}-bit input active-high request lines ([NUM_REQ-1:0])`,
            `grant [${N - 1}:0]: ${N}-bit output reg one-hot grant lines (bit 0 highest priority)`,
            'grant_valid: 1-bit output reg high when any grant bit is asserted'
          ],
          behaviorLines: [
            'Compute combinational next_grant = req & (~req + 1\'b1) (or priority loop from i=0 to NUM_REQ-1) so only the lowest asserted bit is granted.',
            'Compute next_valid = |req.',
            REG === 1
              ? `Since REGISTERED == 1: on reset (${rst.ifCond}), clear grant <= 0 and grant_valid <= 1'b0; on active clock edge, register grant <= next_grant and grant_valid <= next_valid.`
              : 'Since REGISTERED == 0: drive grant = next_grant and grant_valid = next_valid combinationally.',
            'Guarantee grant is strictly one-hot (at most 1 bit set at any cycle).'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'round_robin_arbiter',
      number: 14,
      categoryId: 'routing_arbitration',
      title: 'Round-Robin Rotating Bus Arbiter',
      shortDesc: 'Starvation-free rotating arbiter that advances the priority pointer after each granted cycle.',
      tags: ['Arbiter', 'Round-Robin', 'Fairness'],
      defaultParams: [
        { key: 'NUM_REQ', label: 'Number of Requesters (NUM_REQ)', type: 'number', defaultValue: 4, min: 2, max: 32 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const N = toNum(params.NUM_REQ, 4);
        const PTR_W = clog2(N);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'round_robin_arbiter',
          title: 'Round-Robin Rotating Bus Arbiter',
          paramLines: [`parameter NUM_REQ = ${N}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            `req [${N - 1}:0]: ${N}-bit input request bus ([NUM_REQ-1:0])`,
            `grant [${N - 1}:0]: ${N}-bit output reg one-hot grant bus ([NUM_REQ-1:0])`,
            'grant_valid: 1-bit output reg high when a grant is issued'
          ],
          behaviorLines: [
            `Maintain a ${PTR_W}-bit rotating priority pointer ptr (0 to NUM_REQ-1) initialized to 0 on reset.`,
            'Using two-pass or masked-request logic (masked_req = req & mask where bits >= ptr are unmasked; fallback to raw req if masked_req == 0), pick the first asserted requester starting circularly from ptr.',
            `On reset (${rst.ifCond}), clear ptr <= 0, grant <= 0, and grant_valid <= 1'b0.`,
            'On each active clock edge when |req is true, register the one-hot grant <= next_grant, grant_valid <= 1\'b1, and advance ptr <= (winner_idx == NUM_REQ-1) ? 0 : (winner_idx + 1\'b1).',
            'When req == 0, deassert grant <= 0, grant_valid <= 1\'b0, and keep ptr unchanged.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'crossbar_nxm',
      number: 15,
      categoryId: 'routing_arbitration',
      title: 'Non-Blocking N×M Crossbar Switch',
      shortDesc: 'Combinational multi-port crossbar routing N input channels to M output ports independently.',
      tags: ['Crossbar', 'Switch', 'Multi-Port'],
      defaultParams: [
        { key: 'WIDTH', label: 'Data Width (WIDTH)', type: 'number', defaultValue: 8, min: 1, max: 64 },
        { key: 'N_IN', label: 'Input Ports (N_IN)', type: 'number', defaultValue: 2, min: 2, max: 8 },
        { key: 'M_OUT', label: 'Output Ports (M_OUT)', type: 'number', defaultValue: 2, min: 2, max: 8 }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const NIN = toNum(params.N_IN, 2);
        const MOUT = toNum(params.M_OUT, 2);
        const SELW = clog2(NIN);
        return buildPromptDoc({
          moduleId: 'crossbar_nxm',
          title: 'Non-Blocking N×M Crossbar Switch',
          paramLines: [`parameter WIDTH = ${W}`, `parameter N_IN = ${NIN}`, `parameter M_OUT = ${MOUT}`],
          clockingSummary: 'Purely combinational switch fabric (`always @(*)` or `generate`). No clock or reset required.',
          portLines: [
            `in_data [${NIN * W - 1}:0]: ${NIN * W}-bit input packed N_IN inputs ([N_IN*WIDTH-1:0])`,
            `out_sel [${MOUT * SELW - 1}:0]: ${MOUT * SELW}-bit input packed select slice per output ([M_OUT*$clog2(N_IN)-1:0])`,
            `out_data [${MOUT * W - 1}:0]: ${MOUT * W}-bit output reg packed M_OUT outputs ([M_OUT*WIDTH-1:0])`
          ],
          behaviorLines: [
            `For each output lane j from 0 to M_OUT-1 (${MOUT - 1}), extract sel_j = out_sel[j*SELW +: SELW].`,
            'Default out_data = {(M_OUT*WIDTH){1\'b0}}.',
            'If sel_j < N_IN, route out_data[j*WIDTH +: WIDTH] = in_data[sel_j*WIDTH +: WIDTH]; otherwise output 0 on lane j.',
            'Allows multicast (multiple outputs selecting the same input) and non-blocking permutation simultaneously.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'skid_buffer',
      number: 16,
      categoryId: 'routing_arbitration',
      title: 'Valid/Ready Pipeline Skid Buffer',
      shortDesc: 'Full-throughput registered pipeline stage breaking both forward valid/data and backward ready paths.',
      tags: ['Handshake', 'Skid Buffer', 'AXI-Stream'],
      defaultParams: [
        { key: 'WIDTH', label: 'Payload Width (WIDTH)', type: 'number', defaultValue: 8, min: 1, max: 256 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'skid_buffer',
          title: 'Valid/Ready Pipeline Skid Buffer',
          paramLines: [`parameter WIDTH = ${W}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            's_valid: 1-bit input upstream valid',
            's_ready: 1-bit output reg upstream ready (registered)',
            `s_data [${W - 1}:0]: ${W}-bit input upstream data ([WIDTH-1:0])`,
            'm_valid: 1-bit output reg downstream valid (registered)',
            'm_ready: 1-bit input downstream ready',
            `m_data [${W - 1}:0]: ${W}-bit output reg downstream data ([WIDTH-1:0])`
          ],
          behaviorLines: [
            'Implement 2-slot storage: primary output register (m_data, m_valid) plus 1-entry skid register (skid_data, skid_valid).',
            `On reset (${rst.ifCond}), set m_valid <= 1'b0, skid_valid <= 1'b0, s_ready <= 1'b1, m_data <= 0, skid_data <= 0.`,
            'When downstream cannot accept (!m_ready) while m_valid is high and upstream sends (s_valid && s_ready), capture s_data into skid_data, set skid_valid <= 1\'b1, and deassert s_ready <= 1\'b0.',
            'When m_ready is high and skid_valid is high, transfer skid_data into m_data, keep m_valid <= 1\'b1, clear skid_valid <= 1\'b0, and reassert s_ready <= 1\'b1.',
            'When skid_valid is low and (m_ready || !m_valid), accept s_valid directly into m_valid/m_data with zero-bubble 100% throughput and zero data loss.'
          ],
          extraConstraint
        });
      }
    },

    // =========================================================================
    // CATEGORY 3: FIFOs, SHIFT REGISTERS & MEMORY BUFFERS (17 - 24)
    // =========================================================================
    {
      id: 'sync_fifo',
      number: 17,
      categoryId: 'fifos_memory',
      title: 'Synchronous Circular FIFO',
      shortDesc: 'Single-clock circular FIFO with full, empty, programmable almost-full/empty flags, and occupancy count.',
      tags: ['FIFO', 'Memory', 'Flags'],
      defaultParams: [
        { key: 'WIDTH', label: 'Data Width (WIDTH)', type: 'number', defaultValue: 8, min: 1, max: 128 },
        { key: 'DEPTH', label: 'FIFO Depth (DEPTH)', type: 'number', defaultValue: 16, min: 4, max: 1024 },
        { key: 'ALMOST_FULL_TH', label: 'Almost Full Threshold', type: 'number', defaultValue: 14, min: 1, max: 1023 },
        { key: 'ALMOST_EMPTY_TH', label: 'Almost Empty Threshold', type: 'number', defaultValue: 2, min: 0, max: 1023 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const D = toNum(params.DEPTH, 16);
        const AF = toNum(params.ALMOST_FULL_TH, Math.max(1, D - 2));
        const AE = toNum(params.ALMOST_EMPTY_TH, Math.min(2, D - 1));
        const PTR_W = clog2(D);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'sync_fifo',
          title: 'Synchronous Circular FIFO',
          paramLines: [
            `parameter WIDTH = ${W}`,
            `parameter DEPTH = ${D}`,
            `parameter ALMOST_FULL_TH = ${AF}`,
            `parameter ALMOST_EMPTY_TH = ${AE}`
          ],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'wr_en: 1-bit input write enable',
            `wr_data [${W - 1}:0]: ${W}-bit input write data ([WIDTH-1:0])`,
            'rd_en: 1-bit input read enable',
            `rd_data [${W - 1}:0]: ${W}-bit output reg read data ([WIDTH-1:0])`,
            'full: 1-bit output full status flag',
            'empty: 1-bit output empty status flag',
            'almost_full: 1-bit output high when count >= ALMOST_FULL_TH',
            'almost_empty: 1-bit output high when count <= ALMOST_EMPTY_TH',
            `count [${PTR_W}:0]: ${PTR_W + 1}-bit output reg occupancy count ([$clog2(DEPTH):0])`
          ],
          behaviorLines: [
            `Declare internal memory reg [WIDTH-1:0] mem [0:DEPTH-1] and ${PTR_W}-bit pointers wr_ptr, rd_ptr.`,
            `On reset (${rst.ifCond}), clear wr_ptr <= 0, rd_ptr <= 0, count <= 0, rd_data <= 0.`,
            'Gate writes with do_write = wr_en & ~full and reads with do_read = rd_en & ~empty to prevent overflow/underflow.',
            'Handle simultaneous do_write && do_read in the same cycle cleanly: advance both wr_ptr and rd_ptr and keep count unchanged.',
            'Combinational status flags: full = (count == DEPTH), empty = (count == 0), almost_full = (count >= ALMOST_FULL_TH), almost_empty = (count <= ALMOST_EMPTY_TH).'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'async_fifo',
      number: 18,
      categoryId: 'fifos_memory',
      title: 'Dual-Clock Asynchronous FIFO (Gray-Code Pointers)',
      shortDesc: 'CDC-safe dual-clock FIFO using Gray-coded read/write pointers and 2-FF cross-domain synchronizers.',
      tags: ['CDC', 'Async FIFO', 'Gray Code'],
      defaultParams: [
        { key: 'WIDTH', label: 'Data Width (WIDTH)', type: 'number', defaultValue: 8, min: 1, max: 128 },
        { key: 'DEPTH', label: 'Power-of-2 Depth (DEPTH)', type: 'number', defaultValue: 16, min: 4, max: 512 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const D = toNum(params.DEPTH, 16);
        const AW = clog2(D);
        const wrClkEv = getClockNameEdge(clockEdge, 'wr_clk');
        const rdClkEv = getClockNameEdge(clockEdge, 'rd_clk');
        const wrRst = getResetMeta(resetStyle, 'wr_clk', 'wr_rst_n', 'wr_rst');
        const rdRst = getResetMeta(resetStyle, 'rd_clk', 'rd_rst_n', 'rd_rst');
        return buildPromptDoc({
          moduleId: 'async_fifo',
          title: 'Dual-Clock Asynchronous FIFO (Gray-Code Pointers)',
          paramLines: [`parameter WIDTH = ${W}`, `parameter DEPTH = ${D} (must be power of 2)`],
          clockingSummary: `Independent write (${wrClkEv}${wrRst.sensSuffix}) and read (${rdClkEv}${rdRst.sensSuffix}) domains using ${wrRst.polarityLabel}.`,
          portLines: [
            `wr_clk: 1-bit input write domain clock (${clockEdge})`,
            `${wrRst.portName}: 1-bit input write domain ${wrRst.polarityLabel}`,
            'wr_en: 1-bit input write enable',
            `wr_data [${W - 1}:0]: ${W}-bit input write data ([WIDTH-1:0])`,
            'full: 1-bit output reg write-domain full flag',
            `rd_clk: 1-bit input read domain clock (${clockEdge})`,
            `${rdRst.portName}: 1-bit input read domain ${rdRst.polarityLabel}`,
            'rd_en: 1-bit input read enable',
            `rd_data [${W - 1}:0]: ${W}-bit output reg read data ([WIDTH-1:0])`,
            'empty: 1-bit output reg read-domain empty flag'
          ],
          behaviorLines: [
            `Use ${AW + 1}-bit binary and Gray pointers (addr bits [${AW - 1}:0] plus 1 wrap bit [${AW}]).`,
            'Convert binary pointer to Gray: gray = bin ^ (bin >> 1).',
            'Synchronize rd_ptr_gray into wr_clk domain via a 2-FF register chain; synchronize wr_ptr_gray into rd_clk domain via a 2-FF register chain.',
            `Full condition in wr_clk domain: wr_gray_next == {~rd_gray_sync2[${AW}:${AW - 1}], rd_gray_sync2[${AW - 2}:0]}.`,
            'Empty condition in rd_clk domain: rd_gray_next == wr_gray_sync2.',
            'Never read when empty or write when full.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'shift_reg_sipo_piso',
      number: 19,
      categoryId: 'fifos_memory',
      title: 'Configurable SIPO / PISO Shift Register',
      shortDesc: 'Bidirectional-configurable shift register supporting parallel load, serial shift, and simultaneous SIPO/PISO output.',
      tags: ['Shift Register', 'SIPO', 'PISO'],
      defaultParams: [
        { key: 'WIDTH', label: 'Register Width (WIDTH)', type: 'number', defaultValue: 8, min: 2, max: 64 },
        {
          key: 'SHIFT_DIR',
          label: 'Shift Direction',
          type: 'select',
          defaultValue: 'LEFT',
          options: [
            { value: 'LEFT', label: 'LEFT (MSB out, ser_in -> LSB)' },
            { value: 'RIGHT', label: 'RIGHT (LSB out, ser_in -> MSB)' }
          ]
        }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const DIR = params.SHIFT_DIR || 'LEFT';
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'shift_reg_sipo_piso',
          title: 'Configurable SIPO / PISO Shift Register',
          paramLines: [`parameter WIDTH = ${W}`, `parameter SHIFT_DIR = "${DIR}"`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'load: 1-bit input synchronous parallel load (higher priority than shift_en)',
            'shift_en: 1-bit input shift enable',
            'ser_in: 1-bit input serial data input',
            `par_in [${W - 1}:0]: ${W}-bit input parallel load data ([WIDTH-1:0])`,
            'ser_out: 1-bit output serial data output',
            `par_out [${W - 1}:0]: ${W}-bit output reg parallel register state ([WIDTH-1:0])`
          ],
          behaviorLines: [
            `On reset (${rst.ifCond}), clear par_out <= {WIDTH{1'b0}}.`,
            'When load == 1\'b1, capture par_out <= par_in.',
            DIR === 'LEFT'
              ? 'When shift_en == 1\'b1 (and !load), shift LEFT: par_out <= {par_out[WIDTH-2:0], ser_in}; drive ser_out = par_out[WIDTH-1].'
              : 'When shift_en == 1\'b1 (and !load), shift RIGHT: par_out <= {ser_in, par_out[WIDTH-1:1]}; drive ser_out = par_out[0].'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'prog_delay_line',
      number: 20,
      categoryId: 'fifos_memory',
      title: 'Programmable Cycle Delay Line',
      shortDesc: 'Tapped shift-register pipeline delaying an N-bit bus by a runtime-selectable cycle count.',
      tags: ['Delay Line', 'Pipeline', 'Tap'],
      defaultParams: [
        { key: 'WIDTH', label: 'Bus Width (WIDTH)', type: 'number', defaultValue: 8, min: 1, max: 64 },
        { key: 'MAX_DELAY', label: 'Max Delay Cycles (MAX_DELAY)', type: 'number', defaultValue: 16, min: 2, max: 128 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const MD = toNum(params.MAX_DELAY, 16);
        const SW = clog2(MD);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'prog_delay_line',
          title: 'Programmable Cycle Delay Line',
          paramLines: [`parameter WIDTH = ${W}`, `parameter MAX_DELAY = ${MD}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'en: 1-bit input pipeline shift enable',
            `delay_sel [${SW - 1}:0]: ${SW}-bit input tap selection ([$clog2(MAX_DELAY)-1:0], 0 = 1-cycle delay, k = k+1 cycles)`,
            `data_in [${W - 1}:0]: ${W}-bit input data ([WIDTH-1:0])`,
            `data_out [${W - 1}:0]: ${W}-bit output delayed data ([WIDTH-1:0])`
          ],
          behaviorLines: [
            `Maintain MAX_DELAY (${MD}) stage registers: reg [WIDTH-1:0] pipe [0:MAX_DELAY-1].`,
            `On reset (${rst.ifCond}), clear all pipeline stages pipe[0..MAX_DELAY-1] <= 0.`,
            'When en == 1\'b1, shift pipe[0] <= data_in and pipe[i] <= pipe[i-1] for i = 1 to MAX_DELAY-1.',
            'Output tap combinationally: assign data_out = pipe[delay_sel]; (clamped safely if delay_sel >= MAX_DELAY).'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'sp_sync_ram',
      number: 21,
      categoryId: 'fifos_memory',
      title: 'Single-Port Synchronous RAM with Byte Enables',
      shortDesc: 'Block-RAM friendly single-port synchronous memory with per-byte write strobes.',
      tags: ['BRAM', 'Single-Port', 'Byte Enable'],
      defaultParams: [
        { key: 'DATA_WIDTH', label: 'Data Width (DATA_WIDTH)', type: 'number', defaultValue: 32, min: 8, max: 128 },
        { key: 'ADDR_WIDTH', label: 'Address Width (ADDR_WIDTH)', type: 'number', defaultValue: 8, min: 4, max: 16 }
      ],
      buildPrompt: (params, _resetStyle, clockEdge, extraConstraint) => {
        const DW = toNum(params.DATA_WIDTH, 32);
        const AW = toNum(params.ADDR_WIDTH, 8);
        const BE_W = Math.max(1, Math.floor(DW / 8));
        const DEPTH = 1 << AW;
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        return buildPromptDoc({
          moduleId: 'sp_sync_ram',
          title: 'Single-Port Synchronous RAM with Byte Enables',
          paramLines: [`parameter DATA_WIDTH = ${DW}`, `parameter ADDR_WIDTH = ${AW}`],
          clockingSummary: `always @(${clkEv}) synchronous RAM read/write (no reset on memory array so Yosys infers BRAM).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            'en: 1-bit input memory chip enable',
            'we: 1-bit input global write enable',
            `be [${BE_W - 1}:0]: ${BE_W}-bit input byte write enables ([(DATA_WIDTH/8)-1:0])`,
            `addr [${AW - 1}:0]: ${AW}-bit input word address ([ADDR_WIDTH-1:0], depth ${DEPTH})`,
            `wdata [${DW - 1}:0]: ${DW}-bit input write data ([DATA_WIDTH-1:0])`,
            `rdata [${DW - 1}:0]: ${DW}-bit output reg synchronous read data ([DATA_WIDTH-1:0])`
          ],
          behaviorLines: [
            `Declare reg [DATA_WIDTH-1:0] mem [0:(1<<ADDR_WIDTH)-1].`,
            'When en == 1\'b1 on active clock edge:',
            `- Read-first or write-through synchronous read: rdata <= mem[addr].`,
            `- If we == 1'b1, loop b from 0 to (DATA_WIDTH/8)-1: if (be[b]) mem[addr][b*8 +: 8] <= wdata[b*8 +: 8].`
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'sdp_ram_1r1w',
      number: 22,
      categoryId: 'fifos_memory',
      title: 'Simple Dual-Port RAM (1 Read, 1 Write)',
      shortDesc: 'Concurrent 1-read, 1-write synchronous memory array suitable for FIFOs and stream buffers.',
      tags: ['BRAM', '1R1W', 'Dual-Port'],
      defaultParams: [
        { key: 'DATA_WIDTH', label: 'Data Width (DATA_WIDTH)', type: 'number', defaultValue: 8, min: 1, max: 128 },
        { key: 'ADDR_WIDTH', label: 'Address Width (ADDR_WIDTH)', type: 'number', defaultValue: 8, min: 4, max: 16 }
      ],
      buildPrompt: (params, _resetStyle, clockEdge, extraConstraint) => {
        const DW = toNum(params.DATA_WIDTH, 8);
        const AW = toNum(params.ADDR_WIDTH, 8);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        return buildPromptDoc({
          moduleId: 'sdp_ram_1r1w',
          title: 'Simple Dual-Port RAM (1 Read, 1 Write)',
          paramLines: [`parameter DATA_WIDTH = ${DW}`, `parameter ADDR_WIDTH = ${AW}`],
          clockingSummary: `always @(${clkEv}) synchronous dual-port RAM (no array reset for clean BRAM inference).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            'wr_en: 1-bit input write enable',
            `wr_addr [${AW - 1}:0]: ${AW}-bit input write address ([ADDR_WIDTH-1:0])`,
            `wr_data [${DW - 1}:0]: ${DW}-bit input write data ([DATA_WIDTH-1:0])`,
            'rd_en: 1-bit input read enable',
            `rd_addr [${AW - 1}:0]: ${AW}-bit input read address ([ADDR_WIDTH-1:0])`,
            `rd_data [${DW - 1}:0]: ${DW}-bit output reg registered read data ([DATA_WIDTH-1:0])`
          ],
          behaviorLines: [
            'Declare reg [DATA_WIDTH-1:0] mem [0:(1<<ADDR_WIDTH)-1].',
            'On active clock edge: if (wr_en) mem[wr_addr] <= wr_data;',
            'On the same active clock edge: if (rd_en) rd_data <= mem[rd_addr];',
            'Keep write and read ports independent so simultaneous read and write on different addresses execute in one cycle.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'lifo_stack',
      number: 23,
      categoryId: 'fifos_memory',
      title: 'Hardware LIFO Stack',
      shortDesc: 'Synchronous Last-In First-Out stack memory with push/pop collision protection and status flags.',
      tags: ['LIFO', 'Stack', 'Push/Pop'],
      defaultParams: [
        { key: 'WIDTH', label: 'Word Width (WIDTH)', type: 'number', defaultValue: 8, min: 1, max: 128 },
        { key: 'DEPTH', label: 'Stack Depth (DEPTH)', type: 'number', defaultValue: 16, min: 4, max: 256 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const D = toNum(params.DEPTH, 16);
        const CW = clog2(D);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'lifo_stack',
          title: 'Hardware LIFO Stack',
          paramLines: [`parameter WIDTH = ${W}`, `parameter DEPTH = ${D}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'push: 1-bit input push strobe',
            'pop: 1-bit input pop strobe',
            `data_in [${W - 1}:0]: ${W}-bit input push data ([WIDTH-1:0])`,
            `data_out [${W - 1}:0]: ${W}-bit output reg popped data ([WIDTH-1:0])`,
            'full: 1-bit output high when count == DEPTH',
            'empty: 1-bit output high when count == 0',
            `count [${CW}:0]: ${CW + 1}-bit output reg stack pointer / item count ([$clog2(DEPTH):0])`
          ],
          behaviorLines: [
            `On reset (${rst.ifCond}), clear count <= 0 and data_out <= 0.`,
            'If push && !pop && !full: write stack_mem[count] <= data_in and increment count <= count + 1\'b1.',
            'If pop && !push && !empty: output data_out <= stack_mem[count - 1\'b1] and decrement count <= count - 1\'b1.',
            'If simultaneous push && pop && !empty: replace top-of-stack stack_mem[count - 1\'b1] <= data_in and output previous top data_out <= stack_mem[count - 1\'b1] while keeping count unchanged.',
            'Drive full = (count == DEPTH) and empty = (count == 0).'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'bus_gearbox',
      number: 24,
      categoryId: 'fifos_memory',
      title: 'Bus Width Gearbox (Narrow-to-Wide Packer)',
      shortDesc: 'Valid/ready streaming width converter packing RATIO narrow beats into one wide output word.',
      tags: ['Gearbox', 'Packer', 'Valid/Ready'],
      defaultParams: [
        { key: 'IN_WIDTH', label: 'Input Width (IN_WIDTH)', type: 'number', defaultValue: 8, min: 4, max: 32 },
        { key: 'RATIO', label: 'Packing Ratio (RATIO)', type: 'number', defaultValue: 4, min: 2, max: 8 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const IW = toNum(params.IN_WIDTH, 8);
        const R = toNum(params.RATIO, 4);
        const OW = IW * R;
        const CNT_W = clog2(R);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'bus_gearbox',
          title: 'Bus Width Gearbox (Narrow-to-Wide Packer)',
          paramLines: [`parameter IN_WIDTH = ${IW}`, `parameter RATIO = ${R}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'in_valid: 1-bit input narrow beat valid',
            'in_ready: 1-bit output ready to accept narrow beat',
            `in_data [${IW - 1}:0]: ${IW}-bit input narrow beat data ([IN_WIDTH-1:0])`,
            'out_valid: 1-bit output reg wide word valid',
            'out_ready: 1-bit input downstream ready',
            `out_data [${OW - 1}:0]: ${OW}-bit output reg packed wide word ([IN_WIDTH*RATIO-1:0])`
          ],
          behaviorLines: [
            `Maintain a ${CNT_W}-bit beat counter beat_cnt (0 to RATIO-1) and packing register.`,
            'Drive in_ready = !out_valid || out_ready so backpressure propagates cleanly without dropping beats.',
            `On reset (${rst.ifCond}), clear beat_cnt <= 0, out_valid <= 1'b0, and out_data <= 0.`,
            'When out_valid && out_ready, clear out_valid <= 1\'b0 (unless simultaneously completing the next full packet).',
            'When in_valid && in_ready: store in_data into out_data[beat_cnt*IN_WIDTH +: IN_WIDTH]; if beat_cnt == RATIO - 1, reset beat_cnt <= 0 and assert out_valid <= 1\'b1; else increment beat_cnt <= beat_cnt + 1\'b1.'
          ],
          extraConstraint
        });
      }
    },

    // =========================================================================
    // CATEGORY 4: ARITHMETIC & BIT-MANIPULATION DATAPATHS (25 - 33)
    // =========================================================================
    {
      id: 'sat_adder_sub',
      number: 25,
      categoryId: 'arithmetic_datapath',
      title: 'Saturating Signed/Unsigned Adder-Subtractor',
      shortDesc: 'Combinational adder/subtractor clamping overflow/underflow to min/max bounds with overflow flag.',
      tags: ['Arithmetic', 'Saturating', 'DSP'],
      defaultParams: [
        { key: 'WIDTH', label: 'Operand Width (WIDTH)', type: 'number', defaultValue: 16, min: 4, max: 64 },
        {
          key: 'IS_SIGNED',
          label: 'Arithmetic Mode',
          type: 'select',
          defaultValue: '1',
          options: [
            { value: '1', label: '1 = Signed Two\'s Complement' },
            { value: '0', label: '0 = Unsigned' }
          ]
        }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 16);
        const SGN = toNum(params.IS_SIGNED, 1);
        return buildPromptDoc({
          moduleId: 'sat_adder_sub',
          title: 'Saturating Signed/Unsigned Adder-Subtractor',
          paramLines: [`parameter WIDTH = ${W}`, `parameter IS_SIGNED = ${SGN}`],
          clockingSummary: 'Purely combinational datapath (`always @(*)`). No clock or reset required.',
          portLines: [
            'sub: 1-bit input operation select (0 = a + b, 1 = a - b)',
            `a [${W - 1}:0]: ${W}-bit input operand A ([WIDTH-1:0])`,
            `b [${W - 1}:0]: ${W}-bit input operand B ([WIDTH-1:0])`,
            `result [${W - 1}:0]: ${W}-bit output reg saturated result ([WIDTH-1:0])`,
            'ovf: 1-bit output reg saturation/overflow indicator'
          ],
          behaviorLines: SGN === 1
            ? [
                'IS_SIGNED == 1: perform (WIDTH+1)-bit sign-extended addition/subtraction so true result fits without wrap.',
                'MAX_POS = {1\'b0, {(WIDTH-1){1\'b1}}}, MIN_NEG = {1\'b1, {(WIDTH-1){1\'b0}}}.',
                'If extended sum > MAX_POS (sign bit 0 while MSB of WIDTH-1 overflows), saturate result = MAX_POS and ovf = 1\'b1.',
                'If extended sum < MIN_NEG, saturate result = MIN_NEG and ovf = 1\'b1; otherwise result = full_sum[WIDTH-1:0] and ovf = 1\'b0.'
              ]
            : [
                'IS_SIGNED == 0: perform (WIDTH+1)-bit unsigned operation.',
                'For add (sub == 0): if carry_out == 1\'b1, saturate result = {WIDTH{1\'b1}} and ovf = 1\'b1.',
                'For sub (sub == 1): if a < b (borrow), clamp result = {WIDTH{1\'b0}} and ovf = 1\'b1; else result = a - b and ovf = 1\'b0.'
              ],
          extraConstraint
        });
      }
    },
    {
      id: 'pipelined_multiplier',
      number: 26,
      categoryId: 'arithmetic_datapath',
      title: '2-Stage Pipelined Multiplier',
      shortDesc: 'Two-cycle registered signed/unsigned hardware multiplier with enable for high-frequency timing closure.',
      tags: ['Multiplier', '2-Stage', 'Pipeline'],
      defaultParams: [
        { key: 'WIDTH', label: 'Input Width (WIDTH)', type: 'number', defaultValue: 16, min: 4, max: 32 },
        {
          key: 'IS_SIGNED',
          label: 'Signedness',
          type: 'select',
          defaultValue: '0',
          options: [
            { value: '0', label: '0 = Unsigned' },
            { value: '1', label: '1 = Signed' }
          ]
        }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 16);
        const SGN = toNum(params.IS_SIGNED, 0);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'pipelined_multiplier',
          title: '2-Stage Pipelined Multiplier',
          paramLines: [`parameter WIDTH = ${W}`, `parameter IS_SIGNED = ${SGN}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'en: 1-bit input pipeline advance enable',
            `a [${W - 1}:0]: ${W}-bit input multiplicand ([WIDTH-1:0])`,
            `b [${W - 1}:0]: ${W}-bit input multiplier ([WIDTH-1:0])`,
            `product [${2 * W - 1}:0]: ${2 * W}-bit output reg 2-cycle pipelined product ([2*WIDTH-1:0])`
          ],
          behaviorLines: [
            `On reset (${rst.ifCond}), clear stage-1 operand/partial registers and stage-2 product <= {(2*WIDTH){1'b0}}.`,
            SGN === 1
              ? 'IS_SIGNED == 1: use $signed(a_reg) * $signed(b_reg) in stage 1/2 so negative two\'s complement operands produce an exact 2*WIDTH-bit signed product.'
              : 'IS_SIGNED == 0: perform unsigned multiplication a_reg * b_reg yielding a 2*WIDTH-bit unsigned product.',
            'Stage 1 (when en == 1\'b1): register operands a_r <= a, b_r <= b (or partial product); Stage 2 (when en == 1\'b1): register product <= stage1_mult.',
            'When en == 1\'b0, stall both pipeline stages without losing state.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'mac_unit',
      number: 27,
      categoryId: 'arithmetic_datapath',
      title: 'Multiply-Accumulate (MAC) Unit with Saturation',
      shortDesc: 'Synchronous multiply-accumulate DSP slice with synchronous clear and saturating accumulator.',
      tags: ['MAC', 'DSP', 'Saturating'],
      defaultParams: [
        { key: 'IN_WIDTH', label: 'Input Width (IN_WIDTH)', type: 'number', defaultValue: 8, min: 4, max: 32 },
        { key: 'ACC_WIDTH', label: 'Accumulator Width (ACC_WIDTH)', type: 'number', defaultValue: 24, min: 16, max: 64 },
        {
          key: 'IS_SIGNED',
          label: 'Signedness',
          type: 'select',
          defaultValue: '1',
          options: [
            { value: '1', label: '1 = Signed' },
            { value: '0', label: '0 = Unsigned' }
          ]
        }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const IW = toNum(params.IN_WIDTH, 8);
        const AW = toNum(params.ACC_WIDTH, 24);
        const SGN = toNum(params.IS_SIGNED, 1);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'mac_unit',
          title: 'Multiply-Accumulate (MAC) Unit with Saturation',
          paramLines: [`parameter IN_WIDTH = ${IW}`, `parameter ACC_WIDTH = ${AW}`, `parameter IS_SIGNED = ${SGN}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'clr: 1-bit input synchronous accumulator clear',
            'en: 1-bit input accumulate enable',
            `a [${IW - 1}:0]: ${IW}-bit input operand A ([IN_WIDTH-1:0])`,
            `b [${IW - 1}:0]: ${IW}-bit input operand B ([IN_WIDTH-1:0])`,
            `acc_out [${AW - 1}:0]: ${AW}-bit output reg saturated accumulator ([ACC_WIDTH-1:0])`,
            'sat_flag: 1-bit output reg sticky/current saturation flag'
          ],
          behaviorLines: [
            `On reset (${rst.ifCond}), clear acc_out <= 0 and sat_flag <= 1'b0.`,
            'When clr == 1\'b1, reset acc_out <= 0 and sat_flag <= 1\'b0 (if en is also high on clr, load just the new product; otherwise 0).',
            `Compute product in ${2 * IW} bits (${SGN === 1 ? 'signed' : 'unsigned'}), sign/zero-extend to ACC_WIDTH+1 bits, and add to acc_out.`,
            SGN === 1
              ? 'If extended sum exceeds max signed value or falls below min signed value, clamp acc_out to the boundary and assert sat_flag <= 1\'b1.'
              : 'If extended sum overflows ACC_WIDTH bits, clamp acc_out to {ACC_WIDTH{1\'b1}} and assert sat_flag <= 1\'b1.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'barrel_shifter',
      number: 28,
      categoryId: 'arithmetic_datapath',
      title: 'Single-Cycle Barrel Shifter',
      shortDesc: 'Combinational multi-bit shifter supporting logical left, logical right, and arithmetic right shifts.',
      tags: ['Shifter', 'SLL/SRL/SRA', 'Combinational'],
      defaultParams: [
        { key: 'WIDTH', label: 'Data Width (WIDTH)', type: 'number', defaultValue: 32, min: 8, max: 64 }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 32);
        const SHW = clog2(W);
        return buildPromptDoc({
          moduleId: 'barrel_shifter',
          title: 'Single-Cycle Barrel Shifter',
          paramLines: [`parameter WIDTH = ${W}`],
          clockingSummary: 'Purely combinational logic (`always @(*)`). No clock or reset required.',
          portLines: [
            'mode [1:0]: 2-bit input shift mode (2\'b00 = SLL, 2\'b01 = SRL, 2\'b10 = SRA)',
            `data_in [${W - 1}:0]: ${W}-bit input operand ([WIDTH-1:0])`,
            `shamt [${SHW - 1}:0]: ${SHW}-bit input shift amount ([$clog2(WIDTH)-1:0])`,
            `data_out [${W - 1}:0]: ${W}-bit output reg shifted result ([WIDTH-1:0])`
          ],
          behaviorLines: [
            'Use case (mode) inside always @(*) with default data_out = {WIDTH{1\'b0}}:',
            '- 2\'b00 (SLL): data_out = data_in << shamt;',
            '- 2\'b01 (SRL): data_out = data_in >> shamt;',
            '- 2\'b10 (SRA): data_out = $signed(data_in) >>> shamt;',
            '- default (2\'b11): data_out = data_in;'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'leading_zero_counter',
      number: 29,
      categoryId: 'arithmetic_datapath',
      title: 'Leading-Zero Counter (LZC)',
      shortDesc: 'Combinational MSB-first leading-zero counter with all-zero flag for normalization and floating-point datapaths.',
      tags: ['LZC', 'Bit-Manip', 'Normalizer'],
      defaultParams: [
        { key: 'WIDTH', label: 'Input Width (WIDTH)', type: 'number', defaultValue: 16, min: 4, max: 64 }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 16);
        const CW = clog2(W);
        return buildPromptDoc({
          moduleId: 'leading_zero_counter',
          title: 'Leading-Zero Counter (LZC)',
          paramLines: [`parameter WIDTH = ${W}`],
          clockingSummary: 'Purely combinational logic (`always @(*)`). No clock or reset required.',
          portLines: [
            `data_in [${W - 1}:0]: ${W}-bit input word ([WIDTH-1:0])`,
            `lzc_count [${CW}:0]: ${CW + 1}-bit output reg count of leading zeros from MSB ([$clog2(WIDTH):0])`,
            'all_zero: 1-bit output reg high when data_in == 0'
          ],
          behaviorLines: [
            'Default all_zero = (data_in == {WIDTH{1\'b0}}) and lzc_count = WIDTH.',
            'Scan from MSB (WIDTH-1) down to LSB (0) using a for loop and a found flag: on the first bit where data_in[i] == 1\'b1, set lzc_count = (WIDTH - 1) - i.',
            'Ensure every branch sets both lzc_count and all_zero deterministically with zero inferred latches.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'popcount_unit',
      number: 30,
      categoryId: 'arithmetic_datapath',
      title: 'Population Count (Ones Counter)',
      shortDesc: 'Combinational Hamming weight counter returning the exact number of set bits in a word.',
      tags: ['Popcount', 'Hamming', 'Combinational'],
      defaultParams: [
        { key: 'WIDTH', label: 'Input Width (WIDTH)', type: 'number', defaultValue: 16, min: 4, max: 64 }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 16);
        const CW = clog2(W);
        return buildPromptDoc({
          moduleId: 'popcount_unit',
          title: 'Population Count (Ones Counter)',
          paramLines: [`parameter WIDTH = ${W}`],
          clockingSummary: 'Purely combinational logic (`always @(*)`). No clock or reset required.',
          portLines: [
            `data_in [${W - 1}:0]: ${W}-bit input vector ([WIDTH-1:0])`,
            `ones_count [${CW}:0]: ${CW + 1}-bit output reg total number of 1-bits ([$clog2(WIDTH):0])`
          ],
          behaviorLines: [
            'Initialize ones_count = 0 at the top of always @(*).',
            'Loop integer i from 0 to WIDTH-1 and accumulate ones_count = ones_count + data_in[i] (zero-extended).',
            'Result ranges from 0 (when data_in == 0) to WIDTH (when data_in == all 1s).'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'seq_radix2_divider',
      number: 31,
      categoryId: 'arithmetic_datapath',
      title: 'Sequential Radix-2 Unsigned Divider',
      shortDesc: 'Area-efficient shift-and-subtract iterative divider with divide-by-zero detection and busy/done handshaking.',
      tags: ['Divider', 'Radix-2', 'Iterative'],
      defaultParams: [
        { key: 'WIDTH', label: 'Operand Width (WIDTH)', type: 'number', defaultValue: 16, min: 4, max: 32 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 16);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'seq_radix2_divider',
          title: 'Sequential Radix-2 Unsigned Divider',
          paramLines: [`parameter WIDTH = ${W}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'start: 1-bit input start division pulse',
            `dividend [${W - 1}:0]: ${W}-bit input unsigned dividend ([WIDTH-1:0])`,
            `divisor [${W - 1}:0]: ${W}-bit input unsigned divisor ([WIDTH-1:0])`,
            `quotient [${W - 1}:0]: ${W}-bit output reg unsigned quotient ([WIDTH-1:0])`,
            `remainder [${W - 1}:0]: ${W}-bit output reg unsigned remainder ([WIDTH-1:0])`,
            'busy: 1-bit output reg high during iterative computation',
            'done: 1-bit output reg 1-cycle completion strobe',
            'div_by_zero: 1-bit output reg asserted if start triggers with divisor == 0'
          ],
          behaviorLines: [
            `On reset (${rst.ifCond}), clear busy <= 1'b0, done <= 1'b0, div_by_zero <= 1'b0, quotient <= 0, remainder <= 0.`,
            'Default done <= 1\'b0 every cycle.',
            'When start && !busy: if divisor == 0, assert div_by_zero <= 1\'b1, done <= 1\'b1, quotient <= {WIDTH{1\'b1}}, remainder <= dividend; else capture operands, set busy <= 1\'b1, div_by_zero <= 1\'b0, iter_cnt <= WIDTH.',
            `Perform ${W} radix-2 restoring shift-subtract iterations: shift MSB of dividend into partial remainder, subtract divisor if rem >= divisor to set quotient bit 1 else 0.`,
            'On final iteration, latch quotient and remainder, clear busy <= 1\'b0, and pulse done <= 1\'b1.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'clamp_minmax_unit',
      number: 32,
      categoryId: 'arithmetic_datapath',
      title: 'Bounds Comparator & Clamp Unit',
      shortDesc: 'Combinational signed/unsigned range limiter saturating inputs to [min_val, max_val] with clamped flag.',
      tags: ['Clamp', 'Min/Max', 'Comparator'],
      defaultParams: [
        { key: 'WIDTH', label: 'Data Width (WIDTH)', type: 'number', defaultValue: 16, min: 4, max: 64 },
        {
          key: 'IS_SIGNED',
          label: 'Comparison Mode',
          type: 'select',
          defaultValue: '1',
          options: [
            { value: '1', label: '1 = Signed' },
            { value: '0', label: '0 = Unsigned' }
          ]
        }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 16);
        const SGN = toNum(params.IS_SIGNED, 1);
        return buildPromptDoc({
          moduleId: 'clamp_minmax_unit',
          title: 'Bounds Comparator & Clamp Unit',
          paramLines: [`parameter WIDTH = ${W}`, `parameter IS_SIGNED = ${SGN}`],
          clockingSummary: 'Purely combinational logic (`always @(*)`). No clock or reset required.',
          portLines: [
            `data_in [${W - 1}:0]: ${W}-bit input value ([WIDTH-1:0])`,
            `min_val [${W - 1}:0]: ${W}-bit input lower clamp bound ([WIDTH-1:0])`,
            `max_val [${W - 1}:0]: ${W}-bit input upper clamp bound ([WIDTH-1:0])`,
            `data_out [${W - 1}:0]: ${W}-bit output reg clamped output ([WIDTH-1:0])`,
            'clamped: 1-bit output reg high if data_in was outside [min_val, max_val]'
          ],
          behaviorLines: [
            SGN === 1
              ? 'IS_SIGNED == 1: perform signed comparisons using $signed(data_in) < $signed(min_val) and $signed(data_in) > $signed(max_val).'
              : 'IS_SIGNED == 0: perform unsigned comparisons (data_in < min_val and data_in > max_val).',
            'If input < min_val: data_out = min_val, clamped = 1\'b1.',
            'Else if input > max_val: data_out = max_val, clamped = 1\'b1.',
            'Else: data_out = data_in, clamped = 1\'b0.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'gray_binary_converter',
      number: 33,
      categoryId: 'arithmetic_datapath',
      title: 'Parameterized Binary-to-Gray & Gray-to-Binary Converter',
      shortDesc: 'Combinational multi-bit Gray-code encoder/decoder for CDC pointer and rotary encoder logic.',
      tags: ['Gray Code', 'CDC', 'Combinational'],
      defaultParams: [
        { key: 'WIDTH', label: 'Bus Width (WIDTH)', type: 'number', defaultValue: 8, min: 2, max: 64 },
        {
          key: 'DIR',
          label: 'Conversion Direction',
          type: 'select',
          defaultValue: 'BIN_TO_GRAY',
          options: [
            { value: 'BIN_TO_GRAY', label: 'BIN_TO_GRAY (Binary -> Gray)' },
            { value: 'GRAY_TO_BIN', label: 'GRAY_TO_BIN (Gray -> Binary)' }
          ]
        }
      ],
      buildPrompt: (params, _resetStyle, _clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const DIR = params.DIR || 'BIN_TO_GRAY';
        return buildPromptDoc({
          moduleId: 'gray_binary_converter',
          title: 'Parameterized Binary-to-Gray & Gray-to-Binary Converter',
          paramLines: [`parameter WIDTH = ${W}`, `parameter DIR = "${DIR}"`],
          clockingSummary: 'Purely combinational XOR network (`always @(*)` or `assign`). No clock or reset required.',
          portLines: [
            `in_val [${W - 1}:0]: ${W}-bit input value ([WIDTH-1:0])`,
            `out_val [${W - 1}:0]: ${W}-bit output reg converted value ([WIDTH-1:0])`
          ],
          behaviorLines: DIR === 'BIN_TO_GRAY'
            ? [
                'Selected mode BIN_TO_GRAY: out_val = in_val ^ (in_val >> 1).'
              ]
            : [
                'Selected mode GRAY_TO_BIN: compute prefix XOR from MSB down to LSB:',
                '- out_val[WIDTH-1] = in_val[WIDTH-1];',
                '- for (i = WIDTH-2; i >= 0; i = i - 1) out_val[i] = out_val[i+1] ^ in_val[i];'
              ],
          extraConstraint
        });
      }
    },

    // =========================================================================
    // CATEGORY 5: SERIAL & CHIP-TO-CHIP PERIPHERALS (34 - 41)
    // =========================================================================
    {
      id: 'uart_tx',
      number: 34,
      categoryId: 'serial_peripherals',
      title: 'UART Transmitter (8-N-1 with Configurable Baud Divisor)',
      shortDesc: 'Finite-state machine UART serial transmitter with configurable baud rate divisor and optional parity bit.',
      tags: ['UART', 'Serial TX', 'FSM'],
      defaultParams: [
        { key: 'CLKS_PER_BIT', label: 'Clocks Per Bit (CLKS_PER_BIT)', type: 'number', defaultValue: 868, min: 4, max: 65535 },
        {
          key: 'PARITY_MODE',
          label: 'Parity Mode',
          type: 'select',
          defaultValue: 'NONE',
          options: [
            { value: 'NONE', label: 'NONE (8-N-1)' },
            { value: 'EVEN', label: 'EVEN (8-E-1)' },
            { value: 'ODD', label: 'ODD (8-O-1)' }
          ]
        }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const CPB = toNum(params.CLKS_PER_BIT, 868);
        const PAR = params.PARITY_MODE || 'NONE';
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'uart_tx',
          title: 'UART Transmitter (8-N-1 with Configurable Baud Divisor)',
          paramLines: [`parameter CLKS_PER_BIT = ${CPB}`, `parameter PARITY_MODE = "${PAR}"`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input system clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'tx_start: 1-bit input start transmission pulse',
            'tx_data [7:0]: 8-bit input byte to transmit (LSB first)',
            'tx_serial: 1-bit output reg serial TX line (idle high = 1\'b1)',
            'tx_busy: 1-bit output reg high during active frame',
            'tx_done: 1-bit output reg single-cycle frame completion pulse'
          ],
          behaviorLines: [
            'FSM states: IDLE, START_BIT, DATA_BITS (8 bits LSB-first), ' + (PAR !== 'NONE' ? 'PARITY_BIT, ' : '') + 'STOP_BIT.',
            `On reset (${rst.ifCond}), enter IDLE with tx_serial <= 1'b1, tx_busy <= 1'b0, tx_done <= 1'b0.`,
            'In IDLE, wait for tx_start == 1\'b1; latch tx_data into shift register, set tx_busy <= 1\'b1, drive START_BIT (tx_serial <= 1\'b0).',
            `Hold each bit for exactly CLKS_PER_BIT (${CPB}) clock cycles before advancing.`,
            PAR === 'NONE'
              ? 'PARITY_MODE == "NONE": skip parity and transition directly from bit 7 to STOP_BIT (tx_serial <= 1\'b1).'
              : `PARITY_MODE == "${PAR}": transmit ${PAR.toLowerCase()} parity bit (^latched_data ${PAR === 'ODD' ? '^ 1\'b1' : ''}) after bit 7, then STOP_BIT (1\'b1).`,
            'At completion of STOP_BIT, pulse tx_done <= 1\'b1 for 1 clock, clear tx_busy <= 1\'b0, and return to IDLE.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'uart_rx',
      number: 35,
      categoryId: 'serial_peripherals',
      title: 'UART Receiver (Oversampling with Framing Error Check)',
      shortDesc: 'Mid-bit sampling UART receiver with 2-FF input sync, valid strobe, and stop-bit framing error flag.',
      tags: ['UART', 'Serial RX', 'FSM'],
      defaultParams: [
        { key: 'CLKS_PER_BIT', label: 'Clocks Per Bit (CLKS_PER_BIT)', type: 'number', defaultValue: 868, min: 4, max: 65535 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const CPB = toNum(params.CLKS_PER_BIT, 868);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'uart_rx',
          title: 'UART Receiver (Oversampling with Framing Error Check)',
          paramLines: [`parameter CLKS_PER_BIT = ${CPB}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input system clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'rx_serial: 1-bit input asynchronous serial RX line',
            'rx_data [7:0]: 8-bit output reg received byte',
            'rx_valid: 1-bit output reg single-cycle valid pulse on clean stop bit',
            'frame_err: 1-bit output reg high for 1 cycle if stop bit sampled as 0'
          ],
          behaviorLines: [
            'Synchronize rx_serial through a 2-FF synchronizer before FSM sampling.',
            `On reset (${rst.ifCond}), enter IDLE, clear rx_valid <= 1'b0, frame_err <= 1'b0, rx_data <= 8'h00.`,
            `In IDLE, detect falling start bit (rx_sync == 1'b0); wait CLKS_PER_BIT/2 (${Math.floor(CPB / 2)}) cycles to verify mid-start bit is still 1'b0 (otherwise abort back to IDLE as glitch).`,
            `Sample all 8 data bits LSB-first at CLKS_PER_BIT (${CPB}) intervals.`,
            'In STOP_BIT, sample line at mid-bit: if 1\'b1, assert rx_valid <= 1\'b1 and frame_err <= 1\'b0; if 1\'b0, assert frame_err <= 1\'b1 and keep rx_valid <= 1\'b0.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'spi_master',
      number: 36,
      categoryId: 'serial_peripherals',
      title: 'SPI Master Controller (CPOL/CPHA Modes 0–3)',
      shortDesc: 'Full-duplex SPI master controller supporting all 4 CPOL/CPHA clock polarity & phase modes.',
      tags: ['SPI', 'Master', 'Modes 0-3'],
      defaultParams: [
        { key: 'WIDTH', label: 'Transfer Width (WIDTH)', type: 'number', defaultValue: 8, min: 4, max: 32 },
        { key: 'CLK_DIV', label: 'SCLK Half-Period Div (CLK_DIV)', type: 'number', defaultValue: 4, min: 2, max: 256 },
        {
          key: 'CPOL',
          label: 'Clock Polarity (CPOL)',
          type: 'select',
          defaultValue: '0',
          options: [
            { value: '0', label: '0 (Idle Low)' },
            { value: '1', label: '1 (Idle High)' }
          ]
        },
        {
          key: 'CPHA',
          label: 'Clock Phase (CPHA)',
          type: 'select',
          defaultValue: '0',
          options: [
            { value: '0', label: '0 (Sample Leading Edge)' },
            { value: '1', label: '1 (Sample Trailing Edge)' }
          ]
        }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const DIV = toNum(params.CLK_DIV, 4);
        const CPOL = toNum(params.CPOL, 0);
        const CPHA = toNum(params.CPHA, 0);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'spi_master',
          title: 'SPI Master Controller (CPOL/CPHA Modes 0–3)',
          paramLines: [
            `parameter WIDTH = ${W}`,
            `parameter CLK_DIV = ${DIV}`,
            `parameter CPOL = ${CPOL}`,
            `parameter CPHA = ${CPHA}`
          ],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input system clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'start: 1-bit input start SPI frame pulse',
            `tx_data [${W - 1}:0]: ${W}-bit input transmit word MSB-first ([WIDTH-1:0])`,
            `rx_data [${W - 1}:0]: ${W}-bit output reg received word ([WIDTH-1:0])`,
            'busy: 1-bit output reg transaction active',
            'done: 1-bit output reg single-cycle completion strobe',
            'sclk: 1-bit output reg SPI clock',
            'mosi: 1-bit output reg Master-Out Slave-In',
            'miso: 1-bit input Master-In Slave-Out',
            'cs_n: 1-bit output reg active-low chip select'
          ],
          behaviorLines: [
            `On reset (${rst.ifCond}), set cs_n <= 1'b1, sclk <= CPOL[0], mosi <= 1'b0, busy <= 1'b0, done <= 1'b0, rx_data <= 0.`,
            `Generate SCLK edges every CLK_DIV (${DIV}) system clocks (2*WIDTH edges per frame).`,
            `Respect Mode (CPOL=${CPOL}, CPHA=${CPHA}):`,
            CPHA === 0
              ? '- CPHA == 0: place MSB on mosi before leading SCLK edge when cs_n asserts; sample miso on leading edge and shift mosi on trailing edge.'
              : '- CPHA == 1: shift mosi on leading SCLK edge and sample miso on trailing SCLK edge.',
            'After all WIDTH bits complete, deassert cs_n <= 1\'b1, return sclk <= CPOL[0], latch rx_data, clear busy <= 1\'b0, and pulse done <= 1\'b1.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'spi_slave',
      number: 37,
      categoryId: 'serial_peripherals',
      title: 'SPI Slave Controller (Mode 0)',
      shortDesc: 'Oversampled SPI Mode 0 slave with 2-FF synchronization of SCLK/MOSI/CS_n to system clock.',
      tags: ['SPI', 'Slave', 'Mode 0'],
      defaultParams: [
        { key: 'WIDTH', label: 'Word Width (WIDTH)', type: 'number', defaultValue: 8, min: 4, max: 32 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 8);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'spi_slave',
          title: 'SPI Slave Controller (Mode 0)',
          paramLines: [`parameter WIDTH = ${W}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) oversampling synchronized SPI pins with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input system clock (${clockEdge}, >= 4x SCLK frequency)`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            `tx_data [${W - 1}:0]: ${W}-bit input transmit data loaded on cs_n falling edge ([WIDTH-1:0])`,
            `rx_data [${W - 1}:0]: ${W}-bit output reg received byte/word ([WIDTH-1:0])`,
            'rx_valid: 1-bit output reg 1-cycle strobe when WIDTH bits received',
            'sclk: 1-bit input SPI clock',
            'mosi: 1-bit input SPI MOSI',
            'miso: 1-bit output reg SPI MISO',
            'cs_n: 1-bit input active-low chip select'
          ],
          behaviorLines: [
            'Synchronize sclk, mosi, and cs_n into clk domain using 2-FF synchronizers plus 1-cycle edge-detection registers.',
            `On reset (${rst.ifCond}), clear rx_valid <= 1'b0, rx_data <= 0, miso <= 1'b0, bit_cnt <= 0.`,
            'On falling edge of synced cs_n, preload tx_shift <= tx_data, present tx_data[WIDTH-1] on miso, and reset bit_cnt <= 0.',
            'While synced cs_n == 1\'b0 (Mode 0: CPOL=0, CPHA=0): on rising edge of synced sclk, sample synced mosi into rx_shift; on falling edge of synced sclk, shift tx_shift and drive next MSB onto miso.',
            `When bit_cnt == WIDTH (${W}) inside active cs_n, output rx_data <= rx_shift and pulse rx_valid <= 1'b1.`
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'i2c_master',
      number: 38,
      categoryId: 'serial_peripherals',
      title: 'I2C Master Single-Byte Controller',
      shortDesc: 'I2C master FSM executing START, 7-bit address + R/W, ACK check, data byte read/write, and STOP.',
      tags: ['I2C', 'Master', 'FSM'],
      defaultParams: [
        { key: 'CLK_DIV', label: 'Quarter-Bit Clock Divider (CLK_DIV)', type: 'number', defaultValue: 100, min: 8, max: 2048 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const DIV = toNum(params.CLK_DIV, 100);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'i2c_master',
          title: 'I2C Master Single-Byte Controller',
          paramLines: [`parameter CLK_DIV = ${DIV}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input system clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'start: 1-bit input trigger transaction',
            'rw: 1-bit input transfer type (0 = write, 1 = read)',
            'slave_addr [6:0]: 7-bit input I2C slave address',
            'wr_data [7:0]: 8-bit input byte to write',
            'rd_data [7:0]: 8-bit output reg byte read from slave',
            'ack_err: 1-bit output reg asserted if NACK received',
            'busy: 1-bit output reg transaction in progress',
            'done: 1-bit output reg 1-cycle completion strobe',
            'scl: 1-bit output reg I2C serial clock',
            'sda_in: 1-bit input sampled SDA bus line',
            'sda_out: 1-bit output reg driven SDA output value (0 for pull-low)',
            'sda_oe: 1-bit output reg SDA output enable (1 = master drives, 0 = Hi-Z/slave drives)'
          ],
          behaviorLines: [
            `Divide clk by CLK_DIV (${DIV}) to step through 4 I2C clock phases per bit (SCL low setup, SCL rising/high sample, SCL high hold, SCL falling).`,
            `On reset (${rst.ifCond}), idle bus with scl <= 1'b1, sda_out <= 1'b1, sda_oe <= 1'b0, busy <= 1'b0, done <= 1'b0, ack_err <= 1'b0.`,
            'Sequence: IDLE -> START (SDA falls while SCL high) -> ADDR_RW (8 bits MSB-first: {slave_addr, rw}) -> ADDR_ACK (release sda_oe=0 and check sda_in==0; set ack_err on NACK) -> DATA (8 bits write or read) -> DATA_ACK (check slave ACK on write, drive master NACK on single-byte read) -> STOP (SDA rises while SCL high) -> DONE.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'i2c_slave',
      number: 39,
      categoryId: 'serial_peripherals',
      title: 'I2C Slave Register Transceiver',
      shortDesc: 'Address-matching I2C slave detecting START/STOP conditions and transferring register address and read/write bytes.',
      tags: ['I2C', 'Slave', 'Transceiver'],
      defaultParams: [
        { key: 'SLAVE_ADDR', label: '7-bit Slave Address (0-127)', type: 'number', defaultValue: 66, min: 0, max: 127 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const SA = toNum(params.SLAVE_ADDR, 66);
        const hexStr = "7'h" + SA.toString(16).toUpperCase().padStart(2, '0');
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'i2c_slave',
          title: 'I2C Slave Register Transceiver',
          paramLines: [`parameter [6:0] SLAVE_ADDR = ${hexStr} (${SA})`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) oversampling synchronized SCL/SDA with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input system clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'reg_addr [7:0]: 8-bit output reg captured register pointer byte',
            'wr_data [7:0]: 8-bit output reg received write payload',
            'wr_valid: 1-bit output reg 1-cycle pulse on completed write byte',
            'rd_data [7:0]: 8-bit input register read data supplied to master',
            'scl: 1-bit input I2C clock',
            'sda_in: 1-bit input I2C SDA line',
            'sda_out: 1-bit output reg SDA driven level',
            'sda_oe: 1-bit output reg SDA drive enable (active during ACK and slave read data)'
          ],
          behaviorLines: [
            'Synchronize scl and sda_in via 2-FF synchronizers; detect START (sda_in falls while scl==1), STOP (sda_in rises while scl==1), and SCL rise/fall edges.',
            `On reset (${rst.ifCond}), enter IDLE with sda_oe <= 1'b0, sda_out <= 1'b1, wr_valid <= 1'b0, reg_addr <= 8'h00, wr_data <= 8'h00.`,
            `On START, capture 7-bit address + R/W bit; if addr == SLAVE_ADDR (${hexStr}), drive ACK (sda_oe <= 1'b1, sda_out <= 1'b0) for 1 SCL cycle, else return to IDLE.`,
            'If write mode (rw==0): first byte updates reg_addr (and sends ACK); subsequent bytes update wr_data, pulse wr_valid <= 1\'b1, send ACK, and auto-increment reg_addr.',
            'If read mode (rw==1): shift rd_data MSB-first onto sda_out with sda_oe <= 1\'b1 on SCL falling edges and check master ACK/NACK.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'gpio_controller',
      number: 40,
      categoryId: 'serial_peripherals',
      title: 'Parameterized GPIO Controller with Interrupts',
      shortDesc: 'Multi-pin bidirectional GPIO peripheral with direction, output data, edge-triggered interrupt mask, and W1C status.',
      tags: ['GPIO', 'Interrupts', 'Peripheral'],
      defaultParams: [
        { key: 'NUM_PINS', label: 'Number of Pins (NUM_PINS)', type: 'number', defaultValue: 8, min: 1, max: 32 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const NP = toNum(params.NUM_PINS, 8);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'gpio_controller',
          title: 'Parameterized GPIO Controller with Interrupts',
          paramLines: [`parameter NUM_PINS = ${NP}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            `dir_reg [${NP - 1}:0]: ${NP}-bit input pin direction (1=output, 0=input)`,
            `out_reg [${NP - 1}:0]: ${NP}-bit input desired output levels`,
            `int_en [${NP - 1}:0]: ${NP}-bit input per-pin interrupt enable`,
            `int_clr [${NP - 1}:0]: ${NP}-bit input write-1-to-clear interrupt status bits`,
            `in_status [${NP - 1}:0]: ${NP}-bit output reg 2-FF synchronized input pin levels`,
            `int_status [${NP - 1}:0]: ${NP}-bit output reg latched interrupt pending bits`,
            'irq: 1-bit output combined interrupt request (|int_status)',
            `gpio_in [${NP - 1}:0]: ${NP}-bit input pad inputs`,
            `gpio_out [${NP - 1}:0]: ${NP}-bit output reg pad outputs`,
            `gpio_oe [${NP - 1}:0]: ${NP}-bit output reg pad output enables`
          ],
          behaviorLines: [
            'Drive registered pad outputs: gpio_out <= out_reg and gpio_oe <= dir_reg.',
            'Double-register gpio_in through sync0 and in_status to prevent metastability; retain previous in_status_d for edge detection.',
            `On reset (${rst.ifCond}), clear sync0, in_status, in_status_d, int_status, gpio_out, gpio_oe <= 0.`,
            'Detect input transitions: edge_evt = (in_status ^ in_status_d) & int_en & ~dir_reg.',
            'Update int_status <= (int_status & ~int_clr) | edge_evt so interrupts latch until explicitly cleared via int_clr.',
            'Drive irq = |(int_status & int_en).'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'quadrature_encoder',
      number: 41,
      categoryId: 'serial_peripherals',
      title: 'Quadrature A/B Decoder & Position Counter',
      shortDesc: '4x resolution quadrature decoder tracking CW/CCW direction, step pulse, and position count.',
      tags: ['Quadrature', 'Motor Control', 'Decoder'],
      defaultParams: [
        { key: 'WIDTH', label: 'Position Counter Width (WIDTH)', type: 'number', defaultValue: 16, min: 8, max: 32 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 16);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'quadrature_encoder',
          title: 'Quadrature A/B Decoder & Position Counter',
          paramLines: [`parameter WIDTH = ${W}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'clr: 1-bit input synchronous position counter clear',
            'quad_a: 1-bit input encoder channel A',
            'quad_b: 1-bit input encoder channel B',
            `count [${W - 1}:0]: ${W}-bit output reg signed/unsigned position counter ([WIDTH-1:0])`,
            'dir: 1-bit output reg last step direction (1=CW, 0=CCW)',
            'step_pulse: 1-bit output reg 1-cycle strobe on each valid quadrature transition'
          ],
          behaviorLines: [
            'Synchronize quad_a and quad_b via 2-FF synchronizers, and retain 1-cycle delayed values {prev_a, prev_b}.',
            'Decode 4-bit transition {prev_a, prev_b, curr_a, curr_b}:',
            '- Valid CW states (4\'b0001, 4\'b0111, 4\'b1110, 4\'b1000): increment count <= count + 1\'b1, set dir <= 1\'b1, step_pulse <= 1\'b1.',
            '- Valid CCW states (4\'b0010, 4\'b1011, 4\'b1101, 4\'b0100): decrement count <= count - 1\'b1, set dir <= 1\'b0, step_pulse <= 1\'b1.',
            '- All other states (no change or simultaneous double-edge error): hold count and dir, set step_pulse <= 1\'b0.',
            'When clr == 1\'b1, clear count <= 0.'
          ],
          extraConstraint
        });
      }
    },

    // =========================================================================
    // CATEGORY 6: BUS INTERFACES & REGISTER MAPS (42 - 45)
    // =========================================================================
    {
      id: 'apb_csr_bank',
      number: 42,
      categoryId: 'bus_csr',
      title: 'AMBA APB3 Slave Register Bank (RW, RO, W1C)',
      shortDesc: 'APB3 Control & Status Register block with zero-wait-state pready, RW control, RO status, and W1C IRQ flags.',
      tags: ['AMBA APB3', 'CSR', 'Bus'],
      defaultParams: [
        { key: 'ADDR_WIDTH', label: 'Address Width (ADDR_WIDTH)', type: 'number', defaultValue: 8, min: 4, max: 16 },
        { key: 'DATA_WIDTH', label: 'Data Width (DATA_WIDTH)', type: 'number', defaultValue: 32, min: 32, max: 32 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const AW = toNum(params.ADDR_WIDTH, 8);
        const DW = toNum(params.DATA_WIDTH, 32);
        const clkEv = getClockNameEdge(clockEdge, 'pclk');
        const rst = getResetMeta(resetStyle, 'pclk', 'presetn', 'preset');
        return buildPromptDoc({
          moduleId: 'apb_csr_bank',
          title: 'AMBA APB3 Slave Register Bank (RW, RO, W1C)',
          paramLines: [`parameter ADDR_WIDTH = ${AW}`, `parameter DATA_WIDTH = ${DW}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) using APB3 clock pclk and ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `pclk: 1-bit input APB clock (${clockEdge})`,
            `${rst.portName}: 1-bit input APB ${rst.polarityLabel}`,
            'psel: 1-bit input APB slave select',
            'penable: 1-bit input APB access phase enable',
            'pwrite: 1-bit input write (1) / read (0)',
            `paddr [${AW - 1}:0]: ${AW}-bit input byte address ([ADDR_WIDTH-1:0])`,
            `pwdata [${DW - 1}:0]: ${DW}-bit input write data ([DATA_WIDTH-1:0])`,
            `prdata [${DW - 1}:0]: ${DW}-bit output reg read data ([DATA_WIDTH-1:0])`,
            'pready: 1-bit output APB ready (1\'b1)',
            'pslverr: 1-bit output reg slave error on unmapped address',
            'hw_status_in [31:0]: 32-bit input read-only hardware status',
            'hw_irq_events [31:0]: 32-bit input sticky hardware interrupt triggers',
            'ctrl_reg0_out [31:0]: 32-bit output reg RW control register 0 (offset 0x00)',
            'ctrl_reg1_out [31:0]: 32-bit output reg RW control register 1 (offset 0x04)'
          ],
          behaviorLines: [
            'Address map (word-aligned offsets): 0x00 = CTRL0 (RW), 0x04 = CTRL1 (RW), 0x08 = STATUS (RO: hw_status_in), 0x0C = IRQ_STATUS (W1C: latches hw_irq_events, cleared by writing 1 bits).',
            'APB access occurs when psel && penable.',
            `On reset (${rst.ifCond}), clear ctrl_reg0_out <= 32'h0, ctrl_reg1_out <= 32'h0, irq_reg <= 32'h0, prdata <= 32'h0, pslverr <= 1'b0.`,
            'Drive pready = 1\'b1. Set pslverr <= 1\'b1 during access phase to an unmapped address, else 1\'b0.',
            'For IRQ_STATUS W1C register: irq_reg <= (irq_reg & ~(write_0x0C ? pwdata : 32\'h0)) | hw_irq_events.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'axi4_lite_slave',
      number: 43,
      categoryId: 'bus_csr',
      title: 'AXI4-Lite Slave Wrapper (4× 32-Bit Registers)',
      shortDesc: 'Compliant AXI4-Lite slave with independent AW/W/B write and AR/R read channels backing 4 32-bit registers.',
      tags: ['AXI4-Lite', 'Slave', 'AMBA'],
      defaultParams: [
        { key: 'ADDR_WIDTH', label: 'Address Width (ADDR_WIDTH)', type: 'number', defaultValue: 4, min: 4, max: 12 },
        { key: 'DATA_WIDTH', label: 'Data Width (DATA_WIDTH)', type: 'number', defaultValue: 32, min: 32, max: 32 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const AW = toNum(params.ADDR_WIDTH, 4);
        const DW = toNum(params.DATA_WIDTH, 32);
        const clkEv = getClockNameEdge(clockEdge, 'aclk');
        const rst = getResetMeta(resetStyle, 'aclk', 'aresetn', 'areset');
        return buildPromptDoc({
          moduleId: 'axi4_lite_slave',
          title: 'AXI4-Lite Slave Wrapper (4× 32-Bit Registers)',
          paramLines: [`parameter ADDR_WIDTH = ${AW}`, `parameter DATA_WIDTH = ${DW}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) on aclk with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `aclk: 1-bit input AXI clock (${clockEdge})`,
            `${rst.portName}: 1-bit input AXI ${rst.polarityLabel}`,
            `awaddr [${AW - 1}:0], awvalid, output reg awready`,
            `wdata [${DW - 1}:0], wstrb [${DW / 8 - 1}:0], wvalid, output reg wready`,
            'output reg [1:0] bresp, output reg bvalid, input bready',
            `araddr [${AW - 1}:0], arvalid, output reg arready`,
            `output reg [${DW - 1}:0] rdata, output reg [1:0] rresp, output reg rvalid, input rready`,
            'reg0_out [31:0], reg1_out [31:0], reg2_out [31:0], reg3_out [31:0]: 4x 32-bit output reg registers'
          ],
          behaviorLines: [
            `On reset (${rst.ifCond}), clear awready, wready, bvalid, arready, rvalid <= 1'b0, bresp/rresp <= 2'b00, rdata <= 0, and reg0_out..reg3_out <= 32'h0.`,
            'Accept AW and W handshakes when awvalid && wvalid && !bvalid (or independently capture awaddr/wdata when either arrives first), assert awready/wready for 1 cycle, apply wstrb byte enables to reg[addr[3:2]], and assert bvalid <= 1\'b1 with bresp <= 2\'b00 until bready.',
            'Accept AR handshake when arvalid && !rvalid: assert arready for 1 cycle, mux selected reg0..reg3 onto rdata, and assert rvalid <= 1\'b1 with rresp <= 2\'b00 until rready.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'axis_data_filter',
      number: 44,
      categoryId: 'bus_csr',
      title: 'AXI4-Stream Packet Filter & Passthrough',
      shortDesc: 'Registered AXI4-Stream stage that forwards or cleanly drops full packets while honoring tready/tlast.',
      tags: ['AXI4-Stream', 'Packet Filter', 'TLAST'],
      defaultParams: [
        { key: 'DATA_WIDTH', label: 'Stream Data Width (DATA_WIDTH)', type: 'number', defaultValue: 32, min: 8, max: 128 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const DW = toNum(params.DATA_WIDTH, 32);
        const clkEv = getClockNameEdge(clockEdge, 'aclk');
        const rst = getResetMeta(resetStyle, 'aclk', 'aresetn', 'areset');
        return buildPromptDoc({
          moduleId: 'axis_data_filter',
          title: 'AXI4-Stream Packet Filter & Passthrough',
          paramLines: [`parameter DATA_WIDTH = ${DW}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) on aclk with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `aclk: 1-bit input AXI-Stream clock (${clockEdge})`,
            `${rst.portName}: 1-bit input AXI-Stream ${rst.polarityLabel}`,
            'drop_enable: 1-bit input drop packet control (sampled cleanly at start-of-packet)',
            `s_axis_tdata [${DW - 1}:0]: ${DW}-bit input stream data ([DATA_WIDTH-1:0])`,
            's_axis_tvalid: 1-bit input slave valid',
            's_axis_tready: 1-bit output slave ready',
            's_axis_tlast: 1-bit input end-of-packet marker',
            `m_axis_tdata [${DW - 1}:0]: ${DW}-bit output reg master data ([DATA_WIDTH-1:0])`,
            'm_axis_tvalid: 1-bit output reg master valid',
            'm_axis_tready: 1-bit input master ready',
            'm_axis_tlast: 1-bit output reg end-of-packet marker'
          ],
          behaviorLines: [
            'Track packet boundary state in_packet (0 = awaiting start of packet, 1 = mid-packet) and latched dropping flag drop_pkt.',
            'At start of packet (!in_packet && s_axis_tvalid && s_axis_tready), latch drop_pkt <= drop_enable.',
            'When dropping the packet (eff_drop == 1\'b1): sink incoming beats without propagating to m_axis_tvalid (so s_axis_tready can stay 1\'b1 once downstream drains).',
            'When passing through (eff_drop == 1\'b0): register beat onto m_axis_tdata, m_axis_tvalid, m_axis_tlast and backpressure s_axis_tready = !m_axis_tvalid || m_axis_tready.',
            'Reset in_packet <= 1\'b0 when an accepted beat has s_axis_tlast == 1\'b1.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'simple_dma_engine',
      number: 45,
      categoryId: 'bus_csr',
      title: 'Simple Memory-to-Memory Burst DMA Engine',
      shortDesc: 'Autonomous FSM copying transfer_len words from src_addr to dst_addr over split read/write memory ports.',
      tags: ['DMA', 'Burst', 'FSM'],
      defaultParams: [
        { key: 'ADDR_WIDTH', label: 'Address Width (ADDR_WIDTH)', type: 'number', defaultValue: 16, min: 8, max: 32 },
        { key: 'DATA_WIDTH', label: 'Data Width (DATA_WIDTH)', type: 'number', defaultValue: 32, min: 8, max: 64 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const AW = toNum(params.ADDR_WIDTH, 16);
        const DW = toNum(params.DATA_WIDTH, 32);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'simple_dma_engine',
          title: 'Simple Memory-to-Memory Burst DMA Engine',
          paramLines: [`parameter ADDR_WIDTH = ${AW}`, `parameter DATA_WIDTH = ${DW}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'start: 1-bit input start DMA transfer pulse',
            `src_addr [${AW - 1}:0]: ${AW}-bit input starting source address ([ADDR_WIDTH-1:0])`,
            `dst_addr [${AW - 1}:0]: ${AW}-bit input starting destination address ([ADDR_WIDTH-1:0])`,
            'transfer_len [15:0]: 16-bit input number of words to copy',
            'busy: 1-bit output reg transfer active',
            'done: 1-bit output reg 1-cycle transfer complete strobe',
            'mem_rd_en: 1-bit output reg memory read request',
            `mem_rd_addr [${AW - 1}:0]: ${AW}-bit output reg read address`,
            `mem_rd_data [${DW - 1}:0]: ${DW}-bit input read data`,
            'mem_rd_valid: 1-bit input read data valid handshake',
            'mem_wr_en: 1-bit output reg memory write strobe',
            `mem_wr_addr [${AW - 1}:0]: ${AW}-bit output reg write address`,
            `mem_wr_data [${DW - 1}:0]: ${DW}-bit output reg write data`
          ],
          behaviorLines: [
            'FSM states: IDLE, ISSUE_RD, WAIT_RD, ISSUE_WR, DONE_ST.',
            `On reset (${rst.ifCond}), clear busy, done, mem_rd_en, mem_wr_en <= 1'b0 and address/counter registers <= 0.`,
            'On start in IDLE: if transfer_len == 0, pulse done <= 1\'b1 immediately; else latch cur_src <= src_addr, cur_dst <= dst_addr, rem_cnt <= transfer_len, busy <= 1\'b1, and enter ISSUE_RD.',
            'ISSUE_RD: pulse mem_rd_en <= 1\'b1 with mem_rd_addr <= cur_src, move to WAIT_RD.',
            'WAIT_RD: wait until mem_rd_valid == 1\'b1, latch word <= mem_rd_data, enter ISSUE_WR.',
            'ISSUE_WR: pulse mem_wr_en <= 1\'b1 with mem_wr_addr <= cur_dst, mem_wr_data <= word; increment cur_src, cur_dst by 1 and decrement rem_cnt by 1; loop to ISSUE_RD if rem_cnt > 1 else enter DONE_ST (pulse done <= 1\'b1, clear busy <= 1\'b0).'
          ],
          extraConstraint
        });
      }
    },

    // =========================================================================
    // CATEGORY 7: CLOCK, RESET, INTEGRITY & DEBUG (46 - 50)
    // =========================================================================
    {
      id: 'reset_synchronizer',
      number: 46,
      categoryId: 'clock_reset_debug',
      title: 'Async-Assert, Sync-Deassert Reset Synchronizer',
      shortDesc: 'Standard reset bridge guaranteeing glitch-free asynchronous assertion and clock-synchronized release.',
      tags: ['Reset Bridge', 'CDC', 'Reliability'],
      defaultParams: [
        { key: 'STAGES', label: 'Synchronizer Stages (STAGES)', type: 'number', defaultValue: 2, min: 2, max: 4 }
      ],
      buildPrompt: (params, _resetStyle, clockEdge, extraConstraint) => {
        const ST = toNum(params.STAGES, 2);
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        return buildPromptDoc({
          moduleId: 'reset_synchronizer',
          title: 'Async-Assert, Sync-Deassert Reset Synchronizer',
          paramLines: [`parameter STAGES = ${ST}`],
          clockingSummary: `always @(${clkEv} or negedge arst_n) asynchronous assert, synchronous deassert.`,
          portLines: [
            `clk: 1-bit input target clock (${clockEdge})`,
            'arst_n: 1-bit input asynchronous active-low reset',
            'srst_n: 1-bit output synchronized active-low reset'
          ],
          behaviorLines: [
            `Declare shift register reg [STAGES-1:0] sync_chain.`,
            'When !arst_n (asynchronous assert), immediately force sync_chain <= {STAGES{1\'b0}}.',
            'When arst_n == 1\'b1 on active clock edge, shift 1\'b1 cleanly into LSB: sync_chain <= {sync_chain[STAGES-2:0], 1\'b1}.',
            'Drive assign srst_n = sync_chain[STAGES-1]; so reset release is strictly synchronous to clk.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'cdc_bit_synchronizer',
      number: 47,
      categoryId: 'clock_reset_debug',
      title: 'Multi-Stage CDC Bit Synchronizer',
      shortDesc: '2-to-4 stage flip-flop chain synchronizing a single-bit control signal safely across clock domains.',
      tags: ['CDC', '2-FF/3-FF', 'Metastability'],
      defaultParams: [
        { key: 'STAGES', label: 'Synchronizer Stages (STAGES)', type: 'number', defaultValue: 2, min: 2, max: 4 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const ST = toNum(params.STAGES, 2);
        const clkEv = getClockNameEdge(clockEdge, 'dst_clk');
        const rst = getResetMeta(resetStyle, 'dst_clk', 'dst_rst_n', 'dst_rst');
        return buildPromptDoc({
          moduleId: 'cdc_bit_synchronizer',
          title: 'Multi-Stage CDC Bit Synchronizer',
          paramLines: [`parameter STAGES = ${ST}`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) in destination domain with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `dst_clk: 1-bit input destination clock (${clockEdge})`,
            `${rst.portName}: 1-bit input destination ${rst.polarityLabel}`,
            'async_in: 1-bit input asynchronous single-bit signal',
            'sync_out: 1-bit output synchronized destination signal'
          ],
          behaviorLines: [
            `Declare reg [STAGES-1:0] sync_ff (with optional (* ASYNC_REG = "TRUE" *) attribute if desired, kept Verilog-2001 compliant).`,
            `On reset (${rst.ifCond}), clear sync_ff <= {STAGES{1'b0}}.`,
            'On each active dst_clk edge, shift async_in cleanly through all STAGES flip-flops: sync_ff <= {sync_ff[STAGES-2:0], async_in}.',
            'Drive assign sync_out = sync_ff[STAGES-1];.'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'cdc_pulse_synchronizer',
      number: 48,
      categoryId: 'clock_reset_debug',
      title: 'Toggle-Based CDC Pulse Synchronizer',
      shortDesc: 'Transfers single-cycle pulses reliably between unrelated fast/slow clock domains using toggle handoff.',
      tags: ['CDC', 'Pulse Sync', 'Toggle'],
      defaultParams: [
        { key: 'SYNC_STAGES', label: 'Sync Stages (SYNC_STAGES)', type: 'number', defaultValue: 2, min: 2, max: 4 }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const ST = toNum(params.SYNC_STAGES, 2);
        const srcClkEv = getClockNameEdge(clockEdge, 'src_clk');
        const dstClkEv = getClockNameEdge(clockEdge, 'dst_clk');
        const srcRst = getResetMeta(resetStyle, 'src_clk', 'src_rst_n', 'src_rst');
        const dstRst = getResetMeta(resetStyle, 'dst_clk', 'dst_rst_n', 'dst_rst');
        return buildPromptDoc({
          moduleId: 'cdc_pulse_synchronizer',
          title: 'Toggle-Based CDC Pulse Synchronizer',
          paramLines: [`parameter SYNC_STAGES = ${ST}`],
          clockingSummary: `Dual domain: source (${srcClkEv}${srcRst.sensSuffix}) and destination (${dstClkEv}${dstRst.sensSuffix}) using ${srcRst.polarityLabel}.`,
          portLines: [
            `src_clk: 1-bit input source clock (${clockEdge})`,
            `${srcRst.portName}: 1-bit input source ${srcRst.polarityLabel}`,
            'src_pulse: 1-bit input source-domain pulse',
            `dst_clk: 1-bit input destination clock (${clockEdge})`,
            `${dstRst.portName}: 1-bit input destination ${dstRst.polarityLabel}`,
            'dst_pulse: 1-bit output reg single-cycle destination pulse'
          ],
          behaviorLines: [
            'In src_clk domain: maintain src_toggle register; whenever src_pulse == 1\'b1, toggle src_toggle <= ~src_toggle.',
            `In dst_clk domain: pass src_toggle through a ${ST}-stage flip-flop synchronizer sync_ff[SYNC_STAGES-1:0] plus 1-cycle edge register prev_sync.`,
            'Detect toggle edge in dst_clk: dst_pulse <= sync_ff[SYNC_STAGES-1] ^ prev_sync (exact single-cycle pulse regardless of clock ratio).'
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'parallel_crc_gen',
      number: 49,
      categoryId: 'clock_reset_debug',
      title: 'Parallel CRC-8 / CRC-16 Generator & Checker',
      shortDesc: 'Single-cycle parallel XOR-matrix CRC engine supporting CRC-8 (0x07), CRC-16-IBM, and CRC-16-CCITT.',
      tags: ['CRC', 'Integrity', 'Parallel XOR'],
      defaultParams: [
        { key: 'DATA_WIDTH', label: 'Data Width (DATA_WIDTH)', type: 'number', defaultValue: 8, min: 8, max: 8 },
        {
          key: 'CRC_MODE',
          label: 'CRC Standard / Polynomial',
          type: 'select',
          defaultValue: 'CRC8_07',
          options: [
            { value: 'CRC8_07', label: 'CRC8_07 (Poly 0x07)' },
            { value: 'CRC16_IBM', label: 'CRC16_IBM (Poly 0x8005)' },
            { value: 'CRC16_CCITT', label: 'CRC16_CCITT (Poly 0x1021)' }
          ]
        }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const DW = toNum(params.DATA_WIDTH, 8);
        const MODE = params.CRC_MODE || 'CRC8_07';
        const OUT_W = MODE === 'CRC8_07' ? 8 : 16;
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'parallel_crc_gen',
          title: 'Parallel CRC-8 / CRC-16 Generator & Checker',
          paramLines: [`parameter DATA_WIDTH = ${DW}`, `parameter CRC_MODE = "${MODE}"`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'init: 1-bit input synchronous CRC seed reset (loads initial CRC value)',
            'crc_en: 1-bit input advance CRC by one data byte',
            `data_in [${DW - 1}:0]: ${DW}-bit input data byte ([DATA_WIDTH-1:0])`,
            `crc_out [${OUT_W - 1}:0]: ${OUT_W}-bit output reg computed CRC remainder`
          ],
          behaviorLines: [
            `Selected standard CRC_MODE = "${MODE}" (output width ${OUT_W} bits).`,
            'Compute next_crc combinationally in always @(*) by unrolling 8 MSB-first LFSR steps across data_in[7:0] using the selected polynomial:',
            '- CRC8_07: polynomial x^8 + x^2 + x + 1 (0x07), initial seed 8\'h00.',
            '- CRC16_IBM: polynomial x^16 + x^15 + x^2 + 1 (0x8005), initial seed 16\'h0000.',
            '- CRC16_CCITT: polynomial x^16 + x^12 + x^5 + 1 (0x1021), initial seed 16\'hFFFF.',
            `On reset (${rst.ifCond}) or init == 1'b1, load crc_out <= initial seed; when crc_en == 1'b1, latch crc_out <= next_crc.`
          ],
          extraConstraint
        });
      }
    },
    {
      id: 'lfsr_prng',
      number: 50,
      categoryId: 'clock_reset_debug',
      title: 'Parameterized Galois/Fibonacci LFSR Pseudo-Random Generator',
      shortDesc: 'Maximal-length Galois or Fibonacci Linear Feedback Shift Register with non-zero seed lockup guard.',
      tags: ['LFSR', 'PRNG', 'BIST'],
      defaultParams: [
        { key: 'WIDTH', label: 'LFSR Width (WIDTH)', type: 'number', defaultValue: 16, min: 4, max: 32 },
        { key: 'SEED', label: 'Initial Seed (SEED)', type: 'number', defaultValue: 44257, min: 1, max: 2147483647 },
        {
          key: 'LFSR_TYPE',
          label: 'LFSR Architecture',
          type: 'select',
          defaultValue: 'GALOIS',
          options: [
            { value: 'GALOIS', label: 'GALOIS (Internal XOR)' },
            { value: 'FIBONACCI', label: 'FIBONACCI (External XOR)' }
          ]
        }
      ],
      buildPrompt: (params, resetStyle, clockEdge, extraConstraint) => {
        const W = toNum(params.WIDTH, 16);
        const SEED = Math.max(1, toNum(params.SEED, 44257));
        const TYPE = params.LFSR_TYPE || 'GALOIS';
        const clkEv = getClockNameEdge(clockEdge, 'clk');
        const rst = getResetMeta(resetStyle, 'clk', 'rst_n', 'rst');
        return buildPromptDoc({
          moduleId: 'lfsr_prng',
          title: 'Parameterized Galois/Fibonacci LFSR Pseudo-Random Generator',
          paramLines: [`parameter WIDTH = ${W}`, `parameter SEED = ${SEED}`, `parameter LFSR_TYPE = "${TYPE}"`],
          clockingSummary: `always @(${clkEv}${rst.sensSuffix}) with ${rst.polarityLabel} (${rst.ifCond}).`,
          portLines: [
            `clk: 1-bit input clock (${clockEdge})`,
            `${rst.portName}: 1-bit input ${rst.polarityLabel}`,
            'en: 1-bit input advance PRNG enable',
            'load_seed: 1-bit input synchronous seed reload',
            `seed_in [${W - 1}:0]: ${W}-bit input seed value ([WIDTH-1:0])`,
            `lfsr_out [${W - 1}:0]: ${W}-bit output reg PRNG sequence ([WIDTH-1:0])`
          ],
          behaviorLines: [
            `Guard against all-zero lockup: if SEED == 0 or seed_in == 0, substitute non-zero fallback ${W}'d1.`,
            `On reset (${rst.ifCond}), load lfsr_out <= (SEED[WIDTH-1:0] == 0) ? {{(WIDTH-1){1'b0}}, 1'b1} : SEED[WIDTH-1:0].`,
            'When load_seed == 1\'b1, load lfsr_out <= (seed_in == 0) ? {{(WIDTH-1){1\'b0}}, 1\'b1} : seed_in.',
            `Use maximal-length primitive polynomial taps appropriate for WIDTH = ${W} (e.g. 16-bit: x^16+x^14+x^13+x^11+1, 8-bit: x^8+x^6+x^5+x^4+1, 32-bit: x^32+x^22+x^2+x+1, or width-parameterized tap mask).`,
            TYPE === 'GALOIS'
              ? 'LFSR_TYPE == "GALOIS": shift right/left and XOR the feedback bit into each active polynomial tap register bit.'
              : 'LFSR_TYPE == "FIBONACCI": compute single-bit XOR feedback of the polynomial tap bits and shift it into the register.'
          ],
          extraConstraint
        });
      }
    }
  ];

  globalScope.RTL_CATEGORIES = RTL_CATEGORIES;
  globalScope.RTL_MODULES_CATALOG = RTL_MODULES_CATALOG;
})(typeof window !== 'undefined' ? window : globalThis);
