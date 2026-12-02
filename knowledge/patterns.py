"""Hardware Design and Verification Patterns Knowledge Base."""

from typing import Dict, List


HARDWARE_PATTERNS: Dict[str, Dict[str, str]] = {
    "synchronous_counter": {
        "description": "N-bit synchronous up/down counter with load, enable, and overflow",
        "guidelines": (
            "1. Single clocked always block: @(posedge clk).\n"
            "2. Direct non-blocking assignment: count <= count + 1'b1;\n"
            "3. Do not declare intermediate count_reg or next_count unless pipelined.\n"
            "4. Overflow flag generated combinationally or synchronously at count == (2^N - 1)."
        ),
        "template": (
            "module counter #(\n"
            "  parameter WIDTH = 8\n"
            ") (\n"
            "  input wire clk,\n"
            "  input wire rst_n,\n"
            "  input wire enable,\n"
            "  output reg [WIDTH-1:0] count,\n"
            "  output reg overflow\n"
            ");\n"
            "  always @(posedge clk) begin\n"
            "    if (!rst_n) begin\n"
            "      count <= {WIDTH{1'b0}};\n"
            "      overflow <= 1'b0;\n"
            "    end else begin\n"
            "      if (enable) begin\n"
            "        count <= count + 1'b1;\n"
            "        overflow <= (count == {WIDTH{1'b1}});\n"
            "      end else begin\n"
            "        overflow <= 1'b0;\n"
            "      end\n"
            "    end\n"
            "  end\n"
            "endmodule\n"
        ),
    },
    "synchronous_fifo": {
        "description": "Circular synchronous FIFO with full/empty flags and word counter",
        "guidelines": (
            "1. Memory array: reg [DATA_WIDTH-1:0] mem [0:DEPTH-1];\n"
            "2. Pointers: wr_ptr [ADDR_WIDTH-1:0], rd_ptr [ADDR_WIDTH-1:0].\n"
            "3. Count register: [ADDR_WIDTH:0] count (1 extra bit to represent DEPTH).\n"
            "4. Continuous assign: empty = (count == 0); full = (count == DEPTH);\n"
            "5. On write: when wr_en && !full, mem[wr_ptr] <= wr_data; wr_ptr <= wr_ptr + 1;\n"
            "6. On read: when rd_en && !empty, rd_data <= mem[rd_ptr]; rd_ptr <= rd_ptr + 1;\n"
            "7. Update count based on simultaneous write and read."
        ),
    },
    "asynchronous_fifo": {
        "description": "Dual-clock Gray-code CDC asynchronous FIFO",
        "guidelines": (
            "Write <= 45 lines! NO FSM, NO Verilog functions, NO `% DEPTH`, NO comma LHS.\n"
            "1. `reg [WIDTH-1:0] mem [0:DEPTH-1]; reg [4:0] wr_bin, wr_gray, rd_bin, rd_gray, wr_gray_s1, wr_gray_s2, rd_gray_s1, rd_gray_s2;`.\n"
            "2. `always @(posedge wr_clk)`: if `!wr_rst_n` reset `wr_bin<=0; wr_gray<=0; rd_gray_s1<=0; rd_gray_s2<=0;` else begin `rd_gray_s1<=rd_gray; rd_gray_s2<=rd_gray_s1;` (ALWAYS run these 2 lines, even when `!wr_en`!) `if (wr_en && !full) begin mem[wr_bin[3:0]]<=wr_data; wr_bin<=wr_bin+1'b1; wr_gray<=((wr_bin+1'b1)^((wr_bin+1'b1)>>1)); end end`.\n"
            "3. `always @(posedge rd_clk)`: if `!rd_rst_n` reset `rd_bin<=0; rd_gray<=0; rd_data<=0; wr_gray_s1<=0; wr_gray_s2<=0;` else begin `wr_gray_s1<=wr_gray; wr_gray_s2<=wr_gray_s1;` (ALWAYS run these 2 lines, even when `!rd_en`!) `if (rd_en && !empty) begin rd_data<=mem[rd_bin[3:0]]; rd_bin<=rd_bin+1'b1; rd_gray<=((rd_bin+1'b1)^((rd_bin+1'b1)>>1)); end end`.\n"
            "4. `assign full = (wr_gray == {~rd_gray_s2[4:3], rd_gray_s2[2:0]}); assign empty = (rd_gray == wr_gray_s2);`."
        ),
    },
    "combinational_bitloop": {
        "description": "Combinational bit-scan / population count / priority encoder loop",
        "guidelines": (
            "1. Declare integer i; reg found; at module scope (NO clk/rst, NO break).\n"
            "2. At the VERY TOP inside always @(*) BEFORE any for/if, assign default values to EVERY output (e.g. lzc_count = WIDTH; all_zero = 1'b1; or count = 0; out = 0;) and found = 1'b0;\n"
            "3. Loop with `for (i = WIDTH-1; i >= 0; i = i - 1)` (or `0` to `WIDTH-1`); update outputs and set found = 1'b1 inside `if (!found && ...)`.\n"
            "4. NEVER leave any output unassigned outside `if` inside always @(*) (prevents Verilator LATCH error)."
        ),
    },
    "seq_divider": {
        "description": "Sequential restoring radix-2 divider without variable part-selects",
        "guidelines": (
            "1. Use shift registers instead of variable part-selects (NEVER write dividend[WIDTH-1:idx]).\n"
            "2. Keep bit_cnt [4:0] counting WIDTH cycles; each step shift {rem_ext[WIDTH-1:0], shift_div[WIDTH-1]} left and subtract divisor when >= divisor.\n"
            "3. Check divisor == 0 on start to assert div_by_zero and done immediately."
        ),
    },
    "cdc_pulse": {
        "description": "2-clock domain toggle pulse synchronizer",
        "guidelines": (
            "Write TWO separate `always` blocks (NEVER combine src_clk and dst_clk into one block!):\n"
            "Declare `reg src_toggle, prev_sync; reg [SYNC_STAGES-1:0] sync_ff;` and `output reg dst_pulse`.\n"
            "1. Source block: `always @(posedge src_clk) if (!src_rst_n) src_toggle <= 1'b0; else if (src_pulse) src_toggle <= ~src_toggle;`\n"
            "2. Dest block: `always @(posedge dst_clk) if (!dst_rst_n) begin sync_ff <= 0; prev_sync <= 0; dst_pulse <= 0; end else begin sync_ff <= {sync_ff[SYNC_STAGES-2:0], src_toggle}; prev_sync <= sync_ff[SYNC_STAGES-1]; dst_pulse <= sync_ff[SYNC_STAGES-1] ^ prev_sync; end`"
        ),
    },
    "axi_stream": {
        "description": "AXI-Stream filter/pipeline with valid/ready backpressure",
        "guidelines": (
            "Keep <= 32 lines! Write ONE continuous assign + ONE `always @(posedge aclk)`.\n"
            "1. Put FIRST inside module: `assign s_axis_tready = !m_axis_tvalid || m_axis_tready;` and `reg in_pkt, drop_pkt;`.\n"
            "2. Inside `always @(posedge aclk)`: `if (!aresetn)` clears `m_axis_tvalid<=0; m_axis_tdata<=0; m_axis_tlast<=0; in_pkt<=0; drop_pkt<=0;`.\n"
            "3. `else if (s_axis_tvalid && s_axis_tready)` sets `m_axis_tdata<=s_axis_tdata; m_axis_tlast<=s_axis_tlast; in_pkt<=!s_axis_tlast; drop_pkt<=(!in_pkt)?drop_enable:drop_pkt; m_axis_tvalid<=in_pkt?!drop_pkt:!drop_enable;` `else if (m_axis_tready) m_axis_tvalid<=0;`."
        ),
    },
    "axi4_lite": {
        "description": "AXI4-Lite slave with 4x 32-bit CSRs",
        "guidelines": (
            "Keep <= 50 lines! MUST include `if (!aresetn)` AND `assign reg0_out..reg3_out`!\n"
            "1. `reg [31:0] regs [0:3]; assign reg0_out=regs[0]; assign reg1_out=regs[1]; assign reg2_out=regs[2]; assign reg3_out=regs[3];`.\n"
            "2. Inside ONE `always @(posedge aclk)`: MUST start with `if (!aresetn) begin awready<=0; wready<=0; bresp<=0; bvalid<=0; arready<=0; rdata<=0; rresp<=0; rvalid<=0; regs[0]<=0; regs[1]<=0; regs[2]<=0; regs[3]<=0; end else begin`.\n"
            "3. Write (`if (awvalid && wvalid && !bvalid)`): `if (wstrb[0]) regs[awaddr[3:2]][7:0]<=wdata[7:0]; if (wstrb[1]) regs[awaddr[3:2]][15:8]<=wdata[15:8]; if (wstrb[2]) regs[awaddr[3:2]][23:16]<=wdata[23:16]; if (wstrb[3]) regs[awaddr[3:2]][31:24]<=wdata[31:24]; awready<=1; wready<=1; bresp<=(awaddr[1:0]==2'b00)?2'b00:2'b10; bvalid<=1;` else `awready<=0; wready<=0; if (bready) bvalid<=0;`.\n"
            "4. Read (`if (arvalid && !rvalid)`): `arready<=1; rdata<=regs[araddr[3:2]]; rresp<=(araddr[1:0]==2'b00)?2'b00:2'b10; rvalid<=1;` else `arready<=0; if (rready) rvalid<=0;`."
        ),
    },
    "apb_csr": {
        "description": "APB3 CSR register bank",
        "guidelines": (
            "Keep <= 40 lines! Write valid Verilog ONLY (NEVER write `8'h00..8'h0C` or `->`!). Single `always @(posedge pclk)` with `if (!presetn)`.\n"
            "1. `reg [DATA_WIDTH-1:0] irq_status;` and on `!presetn` reset `ctrl_reg0_out<=0; ctrl_reg1_out<=0; irq_status<=0; prdata<=0; pready<=1'b1; pslverr<=1'b0;`.\n"
            "2. In `else`: set `pready<=1'b1; pslverr<=1'b0; irq_status<=irq_status|hw_irq_events;`.\n"
            "3. Write `if (psel && penable && pwrite) case (paddr) 8'h00: ctrl_reg0_out<=pwdata; 8'h04: ctrl_reg1_out<=pwdata; 8'h0C: irq_status<=(irq_status&~pwdata)|hw_irq_events; default: ; endcase`.\n"
            "4. Read `else if (psel && penable && !pwrite) case (paddr) 8'h00: prdata<=ctrl_reg0_out; 8'h04: prdata<=ctrl_reg1_out; 8'h08: prdata<=hw_status_in; 8'h0C: prdata<=irq_status; default: prdata<=32'h0; endcase`."
        ),
    },
    "dma_engine": {
        "description": "Simple single-channel memory-to-memory DMA engine",
        "guidelines": (
            "1. Keep ALL 15 ports! Declare: `localparam IDLE=0, RD_REQ=1, RD_WAIT=2, WR=3; reg [1:0] state; reg [DATA_WIDTH-1:0] word_buf; reg [ADDR_WIDTH-1:0] cur_src, cur_dst, rem_cnt;`.\n"
            "2. Check `start` in `IDLE`: `if (start) begin if (transfer_len==0) done<=1; else begin cur_src<=src_addr; cur_dst<=dst_addr; rem_cnt<=transfer_len; busy<=1; state<=RD_REQ; end end`.\n"
            "3. `RD_REQ`: `mem_rd_en<=1'b1; mem_rd_addr<=cur_src; state<=RD_WAIT;`. `RD_WAIT`: on `mem_rd_valid` `mem_rd_en<=0; word_buf<=mem_rd_data; state<=WR;`.\n"
            "4. `WR`: `mem_wr_en<=1'b1; mem_wr_addr<=cur_dst; mem_wr_data<=word_buf; cur_src<=cur_src+1; cur_dst<=cur_dst+1; rem_cnt<=rem_cnt-1;` then `IDLE` (`busy<=0;done<=1;`) when `rem_cnt==1` else `RD_REQ`."
        ),
    },
    "i2c_master": {
        "description": "I2C Master controller using single clk-synchronized FSM",
        "guidelines": (
            "Keep <= 48 lines! Use ONLY ONE `always @(posedge clk)` block (drive EVERY port including `rd_data`!).\n"
            "1. `localparam IDLE=0, START=1, SHIFT=2, ACK=3, STOP=4; reg [2:0] state; reg [7:0] clk_cnt, shreg, rx_buf; reg [3:0] bit_cnt;`.\n"
            "2. On `!rst_n`: `state<=IDLE; clk_cnt<=0; bit_cnt<=0; shreg<=0; rx_buf<=0; scl<=1'b1; sda_out<=1'b1; sda_oe<=1'b0; busy<=0; done<=0; ack_err<=0; rd_data<=0;`.\n"
            "3. `IDLE` on `start`: `shreg<={slave_addr, rw}; rx_buf<=wr_data; bit_cnt<=0; busy<=1; done<=0; state<=START;` | `START`: `scl<=0; sda_out<=1'b0; sda_oe<=1'b1; state<=SHIFT;`.\n"
            "4. `SHIFT`/`ACK`: increment `clk_cnt`; on `clk_cnt==CLK_DIV-1` toggle `scl`, shift `shreg<={shreg[6:0],1'b0}; rx_buf<={rx_buf[6:0],sda_in}; bit_cnt<=bit_cnt+1;`, set `ack_err<=sda_in` in `ACK` and go `STOP`.\n"
            "5. `STOP` MUST write: `rd_data <= rw ? rx_buf : shreg; scl <= 1'b1; sda_out <= 1'b1; sda_oe <= 1'b0; done <= 1'b1; busy <= 1'b0; state <= IDLE;`."
        ),
    },
    "i2c_slave": {
        "description": "I2C Slave register target using clk-synchronized FSM",
        "guidelines": (
            "Keep <= 45 lines!\n"
            "1. `localparam IDLE=0, ADDR=1, DATA=2, ACK=3; reg [1:0] state, scl_d, sda_d; reg [7:0] shreg; reg [3:0] bit_cnt; reg is_read;`.\n"
            "2. Sync block: `always @(posedge clk) if (!rst_n) begin scl_d<=2'b11; sda_d<=2'b11; end else begin scl_d<={scl_d[0],scl}; sda_d<={sda_d[0],sda_in}; end`.\n"
            "3. FSM block `always @(posedge clk)`: on `!rst_n` clear `state<=IDLE; reg_addr<=0; wr_data<=0; wr_valid<=0; sda_out<=1'b1; sda_oe<=0; bit_cnt<=0; shreg<=0; is_read<=0;`.\n"
            "4. `IDLE`: if `scl_d==2'b11 && sda_d==2'b10` -> `state<=ADDR; bit_cnt<=0;` | `ADDR`: on `scl_d==2'b01` `shreg<={shreg[6:0],sda_d[0]}; bit_cnt<=bit_cnt+1;` if `bit_cnt==7 && shreg[7:1]==SLAVE_ADDR` -> `is_read<=shreg[0]; shreg<=rd_data; state<=DATA;` | `DATA`: `reg_addr<=shreg; wr_data<={shreg[6:0],sda_d[0]}; wr_valid<=!is_read; sda_out<=shreg[7]; sda_oe<=is_read; state<=ACK;` | `ACK`: `wr_valid<=0; sda_oe<=0; state<=IDLE;`."
        ),
    },
    "lfsr": {
        "description": "Parameterized LFSR pseudo-random generator",
        "guidelines": (
            "1. Single `always @(posedge clk)`: `if (!rst_n) lfsr_out <= (SEED == 0) ? {{(WIDTH-1){1'b0}}, 1'b1} : SEED[WIDTH-1:0];`.\n"
            "2. Else if `load_seed`: `lfsr_out <= (seed_in == 0) ? {{(WIDTH-1){1'b0}}, 1'b1} : seed_in;`.\n"
            "3. Else if `en`: shift Galois/Fibonacci feedback with 16-bit taps `(lfsr_out[15] ^ lfsr_out[13] ^ lfsr_out[12] ^ lfsr_out[10])`."
        ),
    },
    "sequence_fsm": {
        "description": "Moore/Mealy Finite State Machine sequence detector",
        "guidelines": (
            "1. Define states with localparam: localparam S_IDLE = 3'd0, S_1 = 3'd1, ...\n"
            "2. Two-always block or single-always block architecture.\n"
            "3. Initialize state <= S_IDLE and output <= 0 under reset.\n"
            "4. Default case in all case statements to prevent unintentional latches.\n"
            "5. Moore output depends only on state; Mealy output depends on state and input."
        ),
    },
    "alu": {
        "description": "Parameterized Arithmetic Logic Unit with status flags (Zero, Carry, Overflow, Negative)",
        "guidelines": (
            "1. Combinational always @(*) or clocked always @(posedge clk).\n"
            "2. Operations: ADD, SUB, AND, OR, XOR, NOT, SHL, SHR.\n"
            "3. Flags: zero = (result == 0); neg = result[WIDTH-1];\n"
            "4. Carry and overflow: extend operands by 1 bit for addition/subtraction."
        ),
    },
    "uart_transmitter": {
        "description": "UART Transmitter (8-N-1 format) with configurable baud generator",
        "guidelines": (
            "1. Baud rate divider: counts clk cycles per bit period (e.g. 50MHz / 115200 = 434 cycles).\n"
            "2. States: IDLE (tx=1), START (tx=0), DATA (8 bits LSB first), STOP (tx=1).\n"
            "3. Busy / Ready handshaking flag for the host interface."
        ),
    },
    "spi_master": {
        "description": "SPI Master controller with configurable CPOL/CPHA and chip select",
        "guidelines": (
            "Keep <= 45 lines! Drive output ports `rx_data, busy, done, sclk, mosi, cs_n` DIRECTLY (NO shadow copies!).\n"
            "1. `reg [WIDTH-1:0] tx_shift; reg [WIDTH-2:0] rx_shift; reg [7:0] div_cnt; reg [3:0] bit_cnt;` inside ONE `always @(posedge clk)`.\n"
            "2. On `!rst_n`: `cs_n<=1'b1; sclk<=CPOL[0]; mosi<=1'b0; busy<=0; done<=0; rx_data<=0; div_cnt<=0; bit_cnt<=0;`.\n"
            "3. On `start && !busy`: `tx_shift<=tx_data; cs_n<=1'b0; busy<=1'b1; done<=1'b0; div_cnt<=0; bit_cnt<=0; mosi<=tx_data[WIDTH-1];`.\n"
            "4. When `busy`: `if (div_cnt==CLK_DIV-1) begin div_cnt<=0; sclk<=~sclk; mosi<=tx_shift[WIDTH-1]; tx_shift<={tx_shift[WIDTH-2:0],1'b0}; rx_shift<={rx_shift[WIDTH-3:0],miso}; bit_cnt<=bit_cnt+1'b1; if (bit_cnt==WIDTH-1) begin rx_data<={rx_shift,miso}; cs_n<=1'b1; busy<=0; done<=1'b1; end end else div_cnt<=div_cnt+1'b1;`."
        ),
    },
    "spi_slave": {
        "description": "SPI Slave Mode-0 shift interface synchronized to system clk",
        "guidelines": (
            "Keep <= 35 lines! Use ONE `always @(posedge clk)` block + `assign miso = tx_shift[WIDTH-1];` (change `output reg miso` to `output wire miso`).\n"
            "1. Declare `reg [WIDTH-1:0] tx_shift; reg [WIDTH-2:0] rx_shift; reg [3:0] bit_cnt; reg [1:0] sclk_d; reg mosi_d, cs_d;`.\n"
            "2. Sync edges: `sclk_d <= {sclk_d[0], sclk}; mosi_d <= mosi; cs_d <= cs_n;`.\n"
            "3. When `cs_d`: `tx_shift<=tx_data; bit_cnt<=0; rx_valid<=1'b0;` else if `sclk_d==2'b01`: `rx_shift<={rx_shift[WIDTH-3:0], mosi_d}; tx_shift<={tx_shift[WIDTH-2:0], 1'b0}; bit_cnt<=bit_cnt+1'b1;` and if `bit_cnt==WIDTH-1` set `rx_data<={rx_shift, mosi_d}; rx_valid<=1'b1;`."
        ),
    },
    "gpio_ctrl": {
        "description": "Memory-mapped GPIO controller with 2-FF input sync and edge IRQ",
        "guidelines": (
            "Keep <= 35 lines! Single `always @(posedge clk)` driving ALL outputs directly (NO extra `_reg` copies).\n"
            "1. Declare `reg [NUM_PINS-1:0] sync0; reg [NUM_PINS-1:0] prev_in;`.\n"
            "2. In `always @(posedge clk)`: on `!rst_n` clear `sync0<=0; prev_in<=0; in_status<=0; int_status<=0; gpio_out<=0; gpio_oe<=0; irq<=0;`.\n"
            "3. In `else`: `sync0<=gpio_in; in_status<=sync0; prev_in<=in_status; gpio_oe<=dir_reg; gpio_out<=out_reg&dir_reg; int_status<=(int_status&~int_clr)|((in_status^prev_in)&int_en&~dir_reg); irq<=|(int_status&int_en);`."
        ),
    },
    "quadrature_enc": {
        "description": "Quadrature encoder AB counter with clear and step/dir",
        "guidelines": (
            "Keep <= 35 lines! Single `always @(posedge clk)` (NEVER use `{4'b0001,...}:` braces on case labels, NEVER put `if (clr)` outside `always`).\n"
            "1. Declare `reg [1:0] prev_ab;`.\n"
            "2. Inside `always @(posedge clk)`: `if (!rst_n)` resets `count<=0; dir<=0; step_pulse<=0; prev_ab<=0;`, `else if (clr)` clears `count<=0; dir<=0; step_pulse<=0;`, `else` checks `case ({prev_ab, quad_a, quad_b})`.\n"
            "3. Write `4'b0001, 4'b0111, 4'b1110, 4'b1000: begin count<=count+1'b1; dir<=1'b1; step_pulse<=1'b1; end` and `4'b0010, 4'b1011, 4'b1101, 4'b0100: begin count<=count-1'b1; dir<=1'b0; step_pulse<=1'b1; end default: step_pulse<=1'b0; endcase` plus `prev_ab <= {quad_a, quad_b};`."
        ),
    },
}


def get_pattern(pattern_name: str) -> Dict[str, str]:
    """Retrieves design pattern guidelines and templates."""
    return HARDWARE_PATTERNS.get(pattern_name, {})


def list_patterns() -> List[str]:
    """Returns available hardware pattern keys."""
    return list(HARDWARE_PATTERNS.keys())
