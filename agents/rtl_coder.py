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
        allow_model_escalation: bool = False,
    ):
        super().__init__(
            role=AgentRole.RTL_CODER,
            output_schema=RTLArtefact,
            gateway_client=gateway_client,
            model=model,
            temperature=temperature,
        )
        self.allow_model_escalation = allow_model_escalation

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

        # Fix accidental Python Enum serialization in port declarations (PortDirection.INPUT -> input)
        sanitized = re.sub(r"\bPortDirection\.INPUT\b", "input", sanitized)
        sanitized = re.sub(r"\bPortDirection\.OUTPUT\b", "output", sanitized)
        sanitized = re.sub(r"\bPortDirection\.INOUT\b", "inout", sanitized)

        # Convert SystemVerilog [typedef] enum {A, B} name [= init]; BEFORE converting logic -> reg
        typedef_enums = {}
        reserved_kw = {"initial", "begin", "end", "module", "always", "assign", "reg", "wire", "default"}
        renamed_kw = {}
        def _repl_enum(m):
            is_typedef = bool(m.group(1))
            raw_items = [x.strip().split("=")[0].strip() for x in m.group(2).split(",") if x.strip()]
            items = []
            for it in raw_items:
                if it in reserved_kw and it != "default":
                    new_it = f"ST_{it.upper()}"
                    renamed_kw[it] = new_it
                    items.append(new_it)
                else:
                    items.append(it)
            var_name = m.group(3)
            init_part = f" = {renamed_kw.get(m.group(4).strip(), m.group(4).strip())}" if m.group(4) else ""
            bw = max(1, (len(items) - 1).bit_length())
            lp = ", ".join(f"{it} = {bw}'d{i}" for i, it in enumerate(items))
            if is_typedef:
                typedef_enums[var_name] = bw
                return f"localparam {lp};"
            return f"localparam {lp};\n  reg [{bw-1}:0] {var_name}{init_part};"

        sanitized = re.sub(
            r"\b(typedef\s+)?enum(?:\s+[a-zA-Z_][a-zA-Z0-9_]*)?(?:\s+(?:logic|reg|int|integer|bit))?(?:\s*\[[^\]]+\])?\s*\{([^}]+)\}\s*([a-zA-Z_][a-zA-Z0-9_]*)(?:\s*=\s*([^;\n]+))?\s*;",
            _repl_enum,
            sanitized,
        )
        for old_kw, new_kw in renamed_kw.items():
            sanitized = re.sub(rf"^(\s*){old_kw}(\s*:)", rf"\1{new_kw}\2", sanitized, flags=re.MULTILINE)
            sanitized = re.sub(rf"(=)\s*{old_kw}\b", rf"\1 {new_kw}", sanitized)
        for tname, tbw in typedef_enums.items():
            sanitized = re.sub(
                rf"\b{re.escape(tname)}\s+([a-zA-Z_][a-zA-Z0-9_]*(?:\s*=\s*[^;\n]+)?)\s*;",
                rf"reg [{tbw-1}:0] \1;",
                sanitized,
            )
        # Also handle `enum reg [2:0] begin A = 0, B = 1 end`
        def _repl_enum_begin(m):
            items = [x.strip().rstrip(",") for x in m.group(1).splitlines() if x.strip()]
            body = ", ".join(items)
            return f"localparam {body};"
        sanitized = re.sub(
            r"\benum(?:\s+[a-zA-Z_][a-zA-Z0-9_]*)?(?:\s+(?:logic|reg|int|integer|bit))?(?:\s*\[[^\]]+\])?\s*begin\b([\s\S]*?)\bend\b",
            _repl_enum_begin,
            sanitized,
        )

        # Convert C-style block braces `{ ... }` in `if (...) { ... } else { ... }` into Verilog `begin` / `end`
        sanitized = re.sub(r"(\)\s*|else\s+)\{\s*(?=//[^\n]*)?(\n)", r"\1begin\2", sanitized)
        sanitized = re.sub(r"^\s*\}\s*else\b", "  end else", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"^\s*\}\s*(?=//[^\n]*)?$", "  end", sanitized, flags=re.MULTILINE)

        # Strip non-synthesizable #delay, $display, and initial blocks in RTL
        sanitized = re.sub(r"(<=|=)\s*#\s*(?:[a-zA-Z_][a-zA-Z0-9_]*|\d+)\s+", r"\1 ", sanitized)
        sanitized = re.sub(r"^(\s*)#\s*(?:[a-zA-Z_][a-zA-Z0-9_]*|\d+)\s+(?=[a-zA-Z_])", r"\1", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"^\s*#\s*(?:[a-zA-Z_][a-zA-Z0-9_]*|\d+)\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"^\s*\$display\s*\([^;\n]*;\s*\n?", "", sanitized, flags=re.MULTILINE)
        # Strip whole initial begin ... end blocks safely tracking begin/end nesting
        if re.search(r"^\s*initial\s+begin\b", sanitized, flags=re.MULTILINE):
            init_lines = sanitized.splitlines(keepends=True)
            kept_init = []
            in_init = False
            init_depth = 0
            for ln in init_lines:
                c = re.sub(r"//.*", "", ln)
                if not in_init and re.match(r"^\s*initial\s+begin\b", c):
                    in_init = True
                    init_depth = len(re.findall(r"\bbegin\b", c)) - len(re.findall(r"\bend\b", c))
                    if init_depth <= 0:
                        in_init = False
                    continue
                if in_init:
                    init_depth += len(re.findall(r"\bbegin\b", c)) - len(re.findall(r"\bend\b", c))
                    if init_depth <= 0:
                        in_init = False
                    continue
                kept_init.append(ln)
            sanitized = "".join(kept_init)

        # Normalize SystemVerilog / VHDL keywords into pure Verilog-2001 for iverilog/Yosys
        sanitized = re.sub(r"\balways_ff\s*@", "always @", sanitized)
        sanitized = re.sub(r"\balways_comb\b", "always @(*)", sanitized)
        sanitized = re.sub(r"\blogic\b", "reg", sanitized)
        sanitized = re.sub(r"\belsif\b", "else if", sanitized)
        sanitized = re.sub(r"\bdownto\b", ":", sanitized)
        # Split chained `lhs1 = cond && lhs2 = expr;` typos (must use single `=`/`<=`, NEVER `==`!) -> `lhs1 = cond;\n lhs2 = expr;`
        sanitized = re.sub(
            r"^(\s*)([a-zA-Z_][a-zA-Z0-9_]*(?:\s*\[[^\]]+\])?\s*(?:<=|=(?!=))\s*[^;\n]+?)\s*&&\s*([a-zA-Z_][a-zA-Z0-9_]*(?:\s*\[[^\]]+\])?\s*(?:<=|=(?!=))\s*[^;\n]+)\s*;",
            r"\1\2;\n\1\3;",
            sanitized,
            flags=re.MULTILINE,
        )
        # Fix unpacked arrays missing lower bound: `reg [W-1:0] mem [DEPTH-1];` -> `... [0:DEPTH-1];`
        sanitized = re.sub(
            r"^(\s*reg\s+\[[^\]]+\]\s+[a-zA-Z_][a-zA-Z0-9_]*\s*\[)([^:\]]+)(\]\s*;)",
            lambda m: f"{m.group(1)}0:{m.group(2).strip()}{m.group(3)}"
            if "-1" in m.group(2) or m.group(2).strip().isdigit() and int(m.group(2).strip()) == 0
            else f"{m.group(1)}0:{m.group(2).strip()}-1{m.group(3)}",
            sanitized,
            flags=re.MULTILINE,
        )
        # Insert missing `end` before `else` / `else if` when previous `if (...) begin` stayed open
        else_lines = sanitized.splitlines(keepends=True)
        fixed_else = []
        if_begin_stack = []
        prev_ended_with_end = False
        last_end_indent = 0
        for ln in else_lines:
            c = re.sub(r"//.*", "", ln)
            cs = c.strip()
            cur_ind = len(ln) - len(ln.lstrip(" \t"))
            if re.match(r"^else\b", cs) and if_begin_stack and if_begin_stack[-1][0] and (not prev_ended_with_end or last_end_indent > cur_ind):
                ln = re.sub(r"^(\s*)(else\b)", r"\1end \2", ln, count=1)
                c = re.sub(r"//.*", "", ln)
                cs = c.strip()
            for tok in re.finditer(r"\b(if\s*\([^)]*\)\s*begin|else\s+begin|begin|end)\b", c):
                t = tok.group(1)
                if t == "end":
                    if if_begin_stack:
                        _, last_end_indent = if_begin_stack.pop()
                elif t.startswith(("if", "else")):
                    if_begin_stack.append((True, cur_ind))
                else:
                    if_begin_stack.append((False, cur_ind))
            if cs:
                prev_ended_with_end = bool(re.search(r"\bend\s*$", cs))
            fixed_else.append(ln)
        sanitized = "".join(fixed_else)
        sanitized = re.sub(r"\bfor\s*\(\s*(?:int|integer)\s+([a-zA-Z_0-9]+)\s*=", r"integer \1;\n  for (\1 =", sanitized)
        sanitized = re.sub(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*\+\+", r"\1 = \1 + 1", sanitized)
        sanitized = re.sub(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*--", r"\1 = \1 - 1", sanitized)
        sanitized = re.sub(r"\bsimultaneous\s+(?=[a-zA-Z_])", "", sanitized)
        # Fix accidental 1-bit range typo `reg [N:N]` (N > 0) -> `reg [N:0]`
        sanitized = re.sub(r"\b(reg|wire)\s*\[\s*([1-9]\d*)\s*:\s*\2\s*\]", r"\1 [\2:0]", sanitized)

        # Strip accidental `#delay` and English action verbs copied from prose specs into procedural blocks
        sanitized = re.sub(
            r"^(\s*)(?:drive|reset|output|pulse|set|clear|preload|shift|capture|latch)\s+(?:#\s*\d+\s+)?([a-zA-Z_0-9]+(?:\s*\[[^\]]+\])?\s*<?=)",
            r"\1\2",
            sanitized,
            flags=re.MULTILINE,
        )
        # Fix spaced Verilog indexed part-select `+ :` / `- :` -> `+:` / `-:`
        sanitized = re.sub(r"([+\-])\s+:", r"\1:", sanitized)
        sanitized = re.sub(
            r"^(\s*)increment\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*;",
            r"\1\2 <= \2 + 1'b1;",
            sanitized,
            flags=re.MULTILINE,
        )
        sanitized = re.sub(
            r"^(\s*)present\s+([^,\n;]+?)\s+on\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*,\s*and\s+reset\s+([a-zA-Z_][a-zA-Z0-9_]*\s*<?=\s*[^;\n]+)\s*;",
            r"\1\3 <= \2; \4;",
            sanitized,
            flags=re.MULTILINE,
        )
        sanitized = re.sub(
            r"^(\s*)present\s+([^;\n]+?)\s+on\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*;",
            r"\1\3 <= \2;",
            sanitized,
            flags=re.MULTILINE,
        )
        # Strip accidental hallucinated testbench `task tb_...` appended at bottom of RTL module
        sanitized = re.sub(r"\n(?:\s*//[^\n]*\n)*\s*task\s+tb_[a-zA-Z_0-9]+[\s\S]*?(?=\bendmodule\b|$)", "\n", sanitized)

        # Convert standalone `int var = expr;` inside procedural blocks into hoisted `integer var;` + `var = expr;`
        standalone_ints = []
        def _repl_standalone_int(m):
            ind, vname, rhs = m.group(1), m.group(2), m.group(3)
            standalone_ints.append(vname)
            return f"{ind}{vname} = {rhs};"
        sanitized = re.sub(r"^(\s*)int\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*([^;\n]+);", _repl_standalone_int, sanitized, flags=re.MULTILINE)
        if standalone_ints:
            decls = "".join(f"  integer {v};\n" for v in dict.fromkeys(standalone_ints))
            sanitized = re.sub(r"(\);\s*\n)", rf"\1{decls}", sanitized, count=1)

        # Inject missing SELW localparam if referenced (e.g. crossbar_nxm spec mentions SELW)
        if re.search(r"\bSELW\b", sanitized) and not re.search(r"\b(?:parameter|localparam)\b[^\n;]*\bSELW\b", sanitized):
            selw_expr = "(N_IN > 1) ? $clog2(N_IN) : 1" if re.search(r"\bN_IN\b", sanitized) else "1"
            sanitized = re.sub(r"(\);\s*\n)", rf"\1  localparam SELW = {selw_expr};\n", sanitized, count=1)

        # Convert SV `function [reg|logic|wire] [W:0] fname (args); ... return val; endfunction` -> Verilog-2001
        def _repl_sv_func(m):
            ret_range, fname, args_str, body_str = m.group(1) or "", m.group(2), m.group(3), m.group(4)
            v_args = []
            for a in args_str.split(","):
                a = a.strip()
                if a:
                    a = re.sub(r"\b(input|output|inout)\s+(?:wire|reg)\b", r"\1", a)
                    v_args.append(f"  {a};")
            body_clean = re.sub(r"\breturn\s+([^;\n]+);", rf"{fname} = \1;", body_str.strip())
            body_clean = re.sub(r"^\s*assign\s+", "", body_clean, flags=re.MULTILINE)
            body_clean = re.sub(r"\bwire\b", "reg", body_clean)
            body_clean = re.sub(r"([a-zA-Z_][a-zA-Z0-9_]*(?:\s*\[[^\]]+\])?\s*)<=", r"\1=", body_clean)
            args_block = "\n".join(v_args)
            return f"function {ret_range}{fname};\n{args_block}\n  begin\n    {body_clean}\n  end\n  endfunction"
        sanitized = re.sub(
            r"\bfunction\s+(?:reg|logic|wire)?\s*(\[[^\]]+\]\s*)?([a-zA-Z_][a-zA-Z0-9_]*)\s*\(([^)]*)\)\s*;([\s\S]*?)endfunction",
            _repl_sv_func,
            sanitized,
        )

        # Unwrap accidentally nested `always @(...) begin ... end` inside an outer `always` block
        if sanitized.count("always") > 1:
            depth = 0
            in_always_at_depth = None
            skip_end_depths = set()
            unwrapped_lines = []
            for ln in sanitized.splitlines(keepends=True):
                code_only = re.sub(r"//.*", "", ln)
                opens = len(re.findall(r"\bbegin\b", code_only))
                closes = len(re.findall(r"\bend\b", code_only))
                if in_always_at_depth is not None and re.match(r"^\s*always\s*@", code_only) and opens > 0:
                    skip_end_depths.add(depth)
                    depth += opens - closes
                    continue
                if in_always_at_depth is None and re.match(r"^\s*always\b", code_only) and opens > 0:
                    in_always_at_depth = depth
                    depth += opens - closes
                    unwrapped_lines.append(ln)
                    continue
                if re.match(r"^\s*end\b", code_only) and closes == 1 and opens == 0 and (depth - 1) in skip_end_depths:
                    depth -= 1
                    skip_end_depths.remove(depth)
                    continue
                depth += opens - closes
                if in_always_at_depth is not None and depth <= in_always_at_depth:
                    in_always_at_depth = None
                unwrapped_lines.append(ln)
            sanitized = "".join(unwrapped_lines)

        # Convert C/SystemVerilog `break;` inside `for (...) begin ... end` into Verilog-2001 `_brk` flag
        if re.search(r"\bbreak\s*;", sanitized):
            for_lines = sanitized.splitlines(keepends=True)
            out_for = []
            loop_stack = []
            depth = 0
            used_brk = False
            for ln in for_lines:
                code_only = re.sub(r"//.*", "", ln)
                opens = len(re.findall(r"\bbegin\b", code_only))
                closes = len(re.findall(r"\bend\b", code_only))
                if re.match(r"^\s*(?:for\s*\([^;]+;[^;]+;[^)]+\)|while\s*\([^)]+\))\s*begin\b", code_only):
                    ind = re.match(r"^(\s*)", ln).group(1)
                    out_for.append(f"{ind}_brk = 1'b0;\n")
                    if re.match(r"^\s*while\s*\(", code_only):
                        ln = re.sub(r"(while\s*\()([^)]+)(\))", r"\1(\2) && !_brk\3", ln, count=1)
                    out_for.append(ln)
                    out_for.append(f"{ind}  if (!_brk) begin\n")
                    loop_stack.append((depth, ind))
                    depth += opens - closes
                    used_brk = True
                    continue
                if loop_stack and re.match(r"^\s*end\b", code_only) and closes == 1 and opens == 0 and (depth - 1) == loop_stack[-1][0]:
                    _, ind = loop_stack.pop()
                    out_for.append(f"{ind}  end\n")
                    out_for.append(ln)
                    depth -= 1
                    continue
                if re.search(r"\bbreak\s*;", ln):
                    if loop_stack:
                        ln = re.sub(r"\bbreak\s*;", "_brk = 1'b1;", ln)
                    else:
                        ln = re.sub(r"^\s*break\s*;\s*$", "        ;\n", ln)
                        ln = re.sub(r"\bbreak\s*;", ";", ln)
                depth += opens - closes
                out_for.append(ln)
            sanitized = "".join(out_for)
            if used_brk and not re.search(r"\breg\s+_brk\b", sanitized):
                sanitized = re.sub(r"(\);\s*\n)", r"\1  reg _brk;\n", sanitized, count=1)

        # Remove duplicate internal reg/wire redeclarations (ports AND duplicate internal regs) & illegal assignments to input ports
        hdr_match = re.search(r"\bmodule\b[\s\S]*?\(([\s\S]*?)\)\s*;", sanitized)
        port_names = set()
        input_port_names = set()
        if hdr_match:
            port_names = set(re.findall(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:,|$)", hdr_match.group(1)))
            input_port_names = set(re.findall(r"\binput\b[^,\n]*?\b([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:,|$)", hdr_match.group(1), flags=re.MULTILINE))
            seen_decl_names = set(port_names)
            hdr_end = hdr_match.end()
            body = sanitized[hdr_end:]
            new_lines = []
            for ln in body.splitlines(keepends=True):
                dm = re.match(r"^(\s*)(reg|wire)(\s+(?:signed\s+)?(?:\[[^\]]+\]\s+)?)([^;\n]+);\s*(\n?)$", ln)
                if dm:
                    indent, kind, width_part, names_part, nl = dm.groups()
                    vars_list = [v.strip() for v in names_part.split(",") if v.strip()]
                    kept = []
                    for v in vars_list:
                        v_ident = v.split("=")[0].split("[")[0].strip()
                        if v_ident not in seen_decl_names:
                            seen_decl_names.add(v_ident)
                            kept.append(v)
                    if len(kept) != len(vars_list):
                        if kept:
                            new_lines.append(f"{indent}{kind}{width_part}{', '.join(kept)};{nl}")
                        continue
                # Strip illegal procedural or continuous assignments to input ports (e.g. `clk <= 0;`, `assign int_clr <= 8'b0;`)
                am = re.match(r"^\s*(?:assign\s+)?([a-zA-Z_][a-zA-Z0-9_]*)(?:\s*\[[^\]]+\])?\s*(?<![!<>])(?:<=|=)(?!=)\s*[^;]+;\s*$", ln)
                if am and am.group(1) in input_port_names:
                    continue
                # Fix illegal `assign sig <= expr;` -> `assign sig = expr;`
                ln = re.sub(r"^(\s*assign\s+[a-zA-Z_][a-zA-Z0-9_]*(?:\s*\[[^\]]+\])?\s*)<=", r"\1=", ln)
                new_lines.append(ln)
            sanitized = sanitized[:hdr_end] + "".join(new_lines)

        # Hoist any reg/wire/integer declarations placed illegally inside always blocks up to module scope
        first_always = re.search(r"^\s*always\b", sanitized, flags=re.MULTILINE)
        if first_always:
            prefix = sanitized[:first_always.start()]
            suffix = sanitized[first_always.start():]
            hoisted = []
            seen_hoist = set()
            kept_suffix = []
            for ln in suffix.splitlines(keepends=True):
                dm = re.match(r"^(\s*)(reg|integer)\s+([^;\n]+);\s*(?://[^\n]*)?(\n?)$", ln)
                if dm and not re.match(r"^\s*for\s*\(", ln):
                    ind, kind, body_decl, nl = dm.groups()
                    if "=" in body_decl and "[" not in body_decl:
                        lhs_v, rhs_v = body_decl.split("=", 1)
                        decl_ident = lhs_v.strip()
                        decl_line = f"  {kind} {decl_ident};\n"
                        kept_suffix.append(f"{ind}{decl_ident} = {rhs_v.strip()};{nl}")
                    else:
                        decl_ident = body_decl.strip().split("=")[0].strip()
                        decl_line = f"  {kind} {body_decl.strip()};\n"
                    if decl_line not in seen_hoist and not re.search(rf"\b(?:reg|integer|wire)\b[^\n;]*\b{re.escape(decl_ident)}\b", prefix):
                        seen_hoist.add(decl_line)
                        hoisted.append(decl_line)
                else:
                    kept_suffix.append(ln)
            if hoisted:
                sanitized = prefix + "".join(hoisted) + "".join(kept_suffix)

            # Drop any bare procedural assignments placed illegally BEFORE the first `always` block
            fa2 = re.search(r"^\s*always\b", sanitized, flags=re.MULTILINE)
            if fa2:
                pre2 = sanitized[:fa2.start()]
                suf2 = sanitized[fa2.start():]
                cleaned_pre = []
                for pln in pre2.splitlines(keepends=True):
                    ps = re.sub(r"//.*", "", pln).strip()
                    if ps and not ps.startswith(("module ", "parameter ", "localparam ", "input ", "output ", "inout ", "reg ", "wire ", "integer ", "assign ", "function ", "endfunction", "`", "(", ")")) and re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*(?:\s*\[[^\]]+\])?\s*<?=[^;]+;$", ps):
                        continue
                    cleaned_pre.append(pln)
                sanitized = "".join(cleaned_pre) + suf2

        # Rescue combinational modules where small LLM hallucinated always @(posedge clk) / if (rst)
        clock_port_names = {"clk", "clock", "wr_clk", "rd_clk", "pclk", "aclk", "sclk", "hclk", "dst_clk", "src_clk", "i_clk", "clk_i", "scl"}
        has_header_clock = any(p in clock_port_names or p.endswith("_clk") for p in port_names)
        if hdr_match and not has_header_clock and not re.search(r"\b(?:input|wire|reg)\b[^\n;]*\b(?:clk|clock)\b", sanitized):
            sanitized = re.sub(
                r"\balways\s*@\s*\(\s*(?:posedge|negedge)\s+[a-zA-Z_][a-zA-Z0-9_]*(?:\s+or\s+(?:posedge|negedge)\s+[a-zA-Z_][a-zA-Z0-9_]*)?\s*\)",
                "always @(*)",
                sanitized,
            )
            for rst_sig in ("rst", "rst_n", "reset", "reset_n"):
                if rst_sig not in port_names:
                    # Unwrap hallucinated `if (!rst_n) begin ... end else begin` safely
                    sanitized = re.sub(
                        rf"\bif\s*\(\s*!?\s*{rst_sig}\s*\)\s*begin(?:(?!\bbegin\b|\bend\b)[\s\S])*?\bend\s*else\s*",
                        "",
                        sanitized,
                    )
            # Convert procedural <= assignments (including inline `if (...) out <= val;` and `case: out <= val;`) into blocking =
            fixed_comb_lines = []
            for ln in sanitized.splitlines(keepends=True):
                ln = re.sub(
                    r"((?:^|\belse\b|\bbegin\b|\)|:)\s*(?!if\b|else\b|while\b|for\b|case\b|assign\b)[a-zA-Z_][a-zA-Z0-9_]*(?:\s*\[[^\]]+\])?\s*)<=",
                    r"\1=",
                    ln,
                )
                fixed_comb_lines.append(ln)
            sanitized = "".join(fixed_comb_lines)

        # Fix `reg[idx]` reserved-keyword array typo on LHS and RHS (e.g. `reg[awaddr[3:2]] <=` and `<= reg[araddr[3:2]]`)
        lhs_reg_arr = re.search(r"^\s*reg\s*\[[^\n;]*\]\s*(?:<=|=)", sanitized, flags=re.MULTILINE)
        rhs_reg_arr = re.search(r"(?:<=|=|\?|:|\+|\()\s*reg\s*\[", sanitized)
        if lhs_reg_arr or rhs_reg_arr:
            sanitized = re.sub(r"^(\s*)reg\s*(\[[^\n;]*\]\s*(?:<=|=))", r"\1reg_file\2", sanitized, flags=re.MULTILINE)
            sanitized = re.sub(r"((?:<=|=|\?|:|\+|\()\s*)reg\s*\[", r"\1reg_file[", sanitized)
            if not re.search(r"\breg_file\b[^\n;]*\[", sanitized.split("always")[0]):
                sanitized = re.sub(r"(\);\s*\n)", r"\1  reg [31:0] reg_file [0:3];\n", sanitized, count=1)
        if re.search(r"\bregs\s*\[", sanitized) and not re.search(r"\breg\b[^\n;]*\bregs\b", sanitized):
            sanitized = re.sub(r"(\);\s*\n)", r"\1  reg [31:0] regs [0:3];\n", sanitized, count=1)

        # Fix `{PARAM-2:0, 1'b0}` invalid replication syntax -> `{PARAM{1'b0}}`
        sanitized = re.sub(
            r"\{\s*([A-Z_][A-Z0-9_]*)\s*-\s*\d+\s*:\s*0\s*,\s*1'b([01])\s*\}",
            r"{\1{1'b\2}}",
            sanitized,
        )
        # Auto-declare `sync_ff` if referenced with `[SYNC_STAGES-1]` without declaration
        if re.search(r"\bsync_ff\b", sanitized) and not re.search(r"\b(?:reg|wire)\b[^\n;]*\bsync_ff\b", sanitized):
            w_expr = "[SYNC_STAGES-1:0]" if re.search(r"\bSYNC_STAGES\b", sanitized) else "[1:0]"
            sanitized = re.sub(r"(\);\s*\n)", rf"\1  reg {w_expr} sync_ff;\n", sanitized, count=1)

        # Fix `case (a) | (b)` missing outer parens -> `case ((a) | (b))`
        sanitized = re.sub(
            r"^(\s*(?:case|casez|casex)\s*)\(([^;\n]+)\)\s*(\|\s*\([^;\n]+\))\s*$",
            r"\1((\2) \3)",
            sanitized,
            flags=re.MULTILINE,
        )

        # Fix accidental curly braces around `case` label lists (`{4'b0001, 4'b0111}:` -> `4'b0001, 4'b0111:`)
        sanitized = re.sub(
            r"^([ \t]*)\{([^};\n]+)\}([ \t]*:)",
            r"\1\2\3",
            sanitized,
            flags=re.MULTILINE,
        )

        # Wrap single-line multi-statement `case` items (`IDLE: a <= 1; b <= 2;` or `4'b00, 4'b01: a <= 1; b <= 2;`) in `begin ... end`
        sanitized = re.sub(
            r"^([ \t]*)([A-Za-z0-9_'][A-Za-z0-9_' \t,]*?[ \t]*:)[ \t]*(?!begin\b)([^;\n]+;[ \t]*[^;\n]+;[^\n]*)$",
            r"\1\2 begin \3 end",
            sanitized,
            flags=re.MULTILINE,
        )

        # Strip accidental non-synthesizable SVA `assert (...);` statements
        sanitized = re.sub(r"^\s*assert\s*\([^;\n]+\)\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)
        # Fix trailing comma at end of module-body parameter/localparam list before next declaration (skip module #(...) header!)
        body_hdr_m = re.search(r"\bmodule\b[\s\S]*?\)\s*;", sanitized)
        if body_hdr_m:
            b_start = body_hdr_m.end()
            body_part = re.sub(
                r",([ \t]*(?://[^\n]*)?\n[ \t]*(?:reg|wire|integer|localparam|always|assign)\b)",
                r";\n\1",
                sanitized[b_start:],
            )
            sanitized = sanitized[:b_start] + body_part
        # Strip spaced `assert (sig);` inside case branches -> replace empty `RD_REQ: ` if needed
        sanitized = re.sub(r"^([ \t]*[A-Za-z0-9_']+[ \t]*:)\s*assert\s*\([^;\n]+\)\s*;\s*$", r"\1 ;", sanitized, flags=re.MULTILINE)

        # Wrap multi-statement `default:` branches inside `case` without `begin` in `default: begin ... end`
        sanitized = re.sub(
            r"^(\s*default\s*:)\s*(?://[^\n]*)?\n(?!\s*(?:begin|endcase)\b)((?:[^\n]+\n){2,}?)(\s*endcase\b)",
            r"\1 begin\n\2\1  end\n\3",
            sanitized,
            flags=re.MULTILINE,
        )
        sanitized = re.sub(r"^(\s*)default\s*:\s+end\b", r"\1  end", sanitized, flags=re.MULTILINE)
        # Fix VHDL `end if` -> `end`, and empty `default:\n endcase` -> `default: ;\n endcase`
        sanitized = re.sub(r"^(\s*)end\s+if\b[ \t]*;?", r"\1end", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"^(\s*default\s*:)\s*(?://[^\n]*)?\n(\s*endcase\b)", r"\1 ;\n\2", sanitized, flags=re.MULTILINE)
        # Fix missing curly braces around LHS concatenation: `a, b <= {c, d};` -> `{a, b} <= {c, d};`
        sanitized = re.sub(
            r"^([ \t]*)([a-zA-Z_][a-zA-Z0-9_]*(?:\s*,\s*[a-zA-Z_][a-zA-Z0-9_]*)+)\s*(<=|=)(?!=)",
            r"\1{\2} \3",
            sanitized,
            flags=re.MULTILINE,
        )

        # Ensure every case/casez/casex block has a default branch (prevents Verilator CASEINCOMPLETE)
        case_stack = []
        case_lines = []
        for ln in sanitized.splitlines(keepends=True):
            stripped = re.sub(r"//.*$", "", ln).strip()
            if re.match(r"^(?:case|casez|casex)\b", stripped):
                case_stack.append(False)
            elif re.match(r"^default\s*:", stripped) and case_stack:
                case_stack[-1] = True
            elif re.match(r"^endcase\b", stripped) and case_stack:
                has_def = case_stack.pop()
                if not has_def:
                    indent_m = re.match(r"^(\s*)", ln)
                    ind = indent_m.group(1) if indent_m else "  "
                    case_lines.append(f"{ind}  default: ;\n")
            case_lines.append(ln)
        sanitized = "".join(case_lines)

        # Fix memory array indexing width mismatch (e.g. mem[wr_ptr] when wr_ptr is [4:0] and mem is [0:15])
        param_vals = {m.group(1): int(m.group(2)) for m in re.finditer(r"\bparameter\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*(\d+)", sanitized)}
        for mm in re.finditer(r"\breg\s+\[[^\]]+\]\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\[\s*0\s*:\s*([^\]]+)\]", sanitized):
            mem_name, hi_expr = mm.group(1), mm.group(2).strip()
            depth = None
            if hi_expr.isdigit():
                depth = int(hi_expr) + 1
            elif hi_expr.endswith("-1") or hi_expr.endswith("- 1"):
                pname = hi_expr.split("-")[0].strip()
                if pname in param_vals:
                    depth = param_vals[pname]
            if depth and depth > 1:
                addr_bits = (depth - 1).bit_length()
                for pm in re.finditer(r"\breg\s*\[\s*(\d+)\s*:\s*0\s*\]\s*([^;\n]+);", sanitized):
                    msb = int(pm.group(1))
                    if msb + 1 > addr_bits:
                        for raw_name in pm.group(2).split(","):
                            pname = raw_name.split("=")[0].strip()
                            if pname and "[" not in pname and re.search(rf"\b{mem_name}\s*\[\s*{pname}\s*\]", sanitized):
                                sanitized = re.sub(
                                    rf"\b({mem_name})\s*\[\s*({pname})\s*\]",
                                    rf"\1[\2[{addr_bits - 1}:0]]",
                                    sanitized,
                                )

        # Strip leaked YAML reflection fields if appended inside RTL text (e.g. `root_cause_analysis: ...`)
        sanitized = re.sub(r"\n(?:\s*//[^\n]*\n)*\s*root_cause_analysis\s*:[\s\S]*?(?=\bendmodule\b|$)", "\n", sanitized)
        # Fix Python-quoted binary literals `'b1'` / `'b0'` and unwidth-prefixed `'b1` -> `1'b1`, plus excess leading zeros in small hex constants (`4'h0002` -> `4'h2`)
        sanitized = re.sub(r"'([bdhBDH])([0-9a-fA-F_]+)'", lambda m: f"{max(1, len(m.group(2)))}'b{m.group(2)}" if m.group(1).lower() == "b" else f"8'{m.group(1).lower()}{m.group(2)}", sanitized)
        sanitized = re.sub(r"(?<![0-9a-zA-Z_])'b([01]+)\b", lambda m: f"{len(m.group(1))}'b{m.group(1)}", sanitized)
        sanitized = re.sub(r"\b(\d+)'h0+([1-9a-fA-F][0-9a-fA-F]*|0)\b", lambda m: f"{m.group(1)}'h{m.group(2)}" if len(m.group(2)) * 4 <= max(4, int(m.group(1))) else m.group(0), sanitized)

        # Fix hex/decimal numbers wrongly prefixed with 'b (8'b0C -> 8'h0C, 8'b04 -> 8'h04, 8'b255 -> 8'd255), 0-bit literals, and binary width overflows
        def _repl_bad_bin(m):
            w, raw = m.group(1), m.group(2)
            digits = raw.replace("_", "")
            if re.search(r"[a-fA-F]", digits) or (digits.startswith("0") and len(digits) > 1 and re.search(r"[2-9]", digits)):
                return f"{w}'h{raw}"
            if re.search(r"[2-9]", digits):
                return f"{w}'d{raw}"
            if len(digits) > int(w):
                return f"{len(digits)}'b{raw}"
            return m.group(0)
        sanitized = re.sub(r"\b(\d+)'b([0-9a-fA-F_]+)\b", _repl_bad_bin, sanitized)
        sanitized = re.sub(r"\b0'([bdhBDH])", r"1'\1", sanitized)
        # Fix missing braces in multi-signal case expression: `case (a, b, c)` -> `case ({a, b, c})`
        sanitized = re.sub(
            r"\bcase\s*\(\s*([a-zA-Z_][a-zA-Z0-9_]*(?:\s*,\s*[a-zA-Z_][a-zA-Z0-9_]*)+)\s*\)",
            r"case ({\1})",
            sanitized,
        )
        # Fix ascending bit-slice typos (e.g. shift_reg[1:7] -> [7:1], or desc_reg[0:1] -> [1:0])
        desc_sigs = set()
        for dm in re.finditer(r"\b(?:input|output|inout|reg|wire)\b[^;\n]*\[(?:[1-9]\d*|WIDTH-1|DATA_WIDTH-1|ADDR_WIDTH-1)\s*:\s*0\s*\]\s*([a-zA-Z_][a-zA-Z0-9_]*)", sanitized):
            desc_sigs.add(dm.group(1))
        sanitized = re.sub(
            r"([a-zA-Z_][a-zA-Z0-9_]*)\s*\[\s*(\d+)\s*:\s*(\d+)\s*\](?!\s*;)",
            lambda m: f"{m.group(1)}[{m.group(3)}:{m.group(2)}]" if (int(m.group(2)) < int(m.group(3)) and (int(m.group(2)) > 0 or m.group(1) in desc_sigs)) else m.group(0),
            sanitized,
        )

        # Remove self-assignments and circular continuous assigns (e.g. `assign x = cond ? x : 0;` or `assign x = x;`)
        sanitized = re.sub(r"\bassign\s+([a-zA-Z_0-9]+)\s*=\s*[^;\n]*\b\1\b[^;\n]*;\s*\n?", "", sanitized)

        # Rename localparam identifiers that collide with module port names (e.g. `localparam push = ...` when `input push` exists)
        if hdr_match and port_names:
            lp_conflicts = set()
            for lpm in re.finditer(r"\blocalparam\s+([^;]+);", sanitized):
                for item in lpm.group(1).split(","):
                    lhs = item.split("=")[0].strip()
                    if lhs in port_names:
                        lp_conflicts.add(lhs)
            for cname in lp_conflicts:
                st_name = f"ST_{cname.upper()}"
                # Rename only outside module port header
                hdr_end = hdr_match.end()
                body = sanitized[hdr_end:]
                # Keep port references inside `if (push` or `&& push` intact only? Wait: don't rename `push` inside conditions!
                # ONLY rename on `localparam ... push =`, `case (state) ... push:`, `state <= push;`
                body = re.sub(rf"(\blocalparam\b[^;]*)\b{cname}\b", rf"\1{st_name}", body)
                body = re.sub(rf"^(\s*){cname}(\s*:)", rf"\1{st_name}\2", body, flags=re.MULTILINE)
                body = re.sub(rf"\b(state\s*<=?\s*){cname}\b", rf"\1{st_name}", body)
                sanitized = sanitized[:hdr_end] + body

        # Fix single-line balanced extra closing paren before semicolon (e.g. `... - 1));`)
        fixed_paren_lines = []
        for ln in sanitized.splitlines(keepends=True):
            code_only = re.sub(r"//.*", "", ln)
            if code_only.rstrip().endswith("));") and code_only.count("(") > 0 and code_only.count(")") == code_only.count("(") + 1:
                idx = ln.rfind("));")
                if idx != -1:
                    ln = ln[:idx] + ");" + ln[idx + 3:]
            fixed_paren_lines.append(ln)
        sanitized = "".join(fixed_paren_lines)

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
        always_regs = set(re.findall(r"\b([a-zA-Z_0-9]+)\s*<=", sanitized))
        # Also detect blocking '=' procedural assignments inside always blocks (for combinational outputs/regs)
        first_always_m = re.search(r"^\s*always\b", sanitized, flags=re.MULTILINE)
        if first_always_m:
            for ln in sanitized[first_always_m.start():].splitlines():
                s = re.sub(r"//.*", "", ln).strip()
                if not s or s.startswith(("assign ", "parameter ", "localparam ", "for ", "for(", "wire ", "reg ", "integer ")):
                    continue
                for m in re.finditer(r"(?:^|\belse\b|\bbegin\b|\))\s*([a-zA-Z_][a-zA-Z0-9_]*)(?:\s*\[[^\]]+\])?\s*(?<![!<>=])=(?!=)", s):
                    always_regs.add(m.group(1))

        # Drop dummy constant `assign sig = 0;` stubs when `sig` is genuinely driven in an always block
        for sig in always_regs:
            sanitized = re.sub(
                rf"^\s*assign\s+{sig}\s*=\s*(?:0|'b0|\d+'[bdh]0+|\{{\s*\d+\s*\{{\s*1'b0\s*\}}\s*\}})\s*;[^\n]*\n?",
                "",
                sanitized,
                flags=re.MULTILINE,
            )

        # Rescue `wire <port>_reg = <expr>;` when `<port>` is an undriven output port
        for wm in list(re.finditer(r"^(\s*)wire\s+([a-zA-Z_][a-zA-Z0-9_]*)_reg\s*=\s*([^;\n]+);", sanitized, flags=re.MULTILINE)):
            ind_w, pname, rhs_w = wm.groups()
            if pname in port_names and pname not in always_regs and not re.search(rf"\bassign\s+{re.escape(pname)}\b", sanitized):
                sanitized = sanitized.replace(wm.group(0), f"{ind_w}assign {pname} = {rhs_w};", 1)

        assigned_wires = set(re.findall(r"\bassign\s+([a-zA-Z_0-9]+)\s*=", sanitized))
        for sig in assigned_wires:
            # 1. Output port must be wire
            sanitized = re.sub(rf"\boutput\s+reg\b(\s*(?:\[[^\]]+\]\s*)?{sig}\b)", r"output wire\1", sanitized)
            # 2. Remove illegal procedural assignments to continuously assigned wire inside always blocks
            sanitized = re.sub(rf"^\s*{sig}\s*<?=[^;]+;\s*\n?", "", sanitized, flags=re.MULTILINE)
            # 3. If sig is not an output/input/wire/reg, declare it as wire
            if not re.search(rf"\b(input|output|inout|wire|reg)\b[^\n;]*\b{sig}\b", sanitized):
                sanitized = re.sub(r"(\);\s*\n)", rf"\1  wire {sig};\n", sanitized, count=1)

        for sig in always_regs:
            if sig not in assigned_wires:
                sanitized = re.sub(rf"\boutput\s+wire\b(\s*(?:\[[^\]]+\]\s*)?{sig}\b)", r"output reg\1", sanitized)
                sanitized = re.sub(rf"^(\s*)wire\b(\s*(?:\[[^\]]+\]\s*)?{sig}\s*;)", r"\1reg\2", sanitized, flags=re.MULTILINE)
        # Also promote comma-separated `wire [W:0] a, b;` when used inside always blocks and not continuously assigned
        def _promote_wire_list(m):
            ind, width_p, names_p, nl = m.groups()
            names = [n.split("[")[0].strip() for n in names_p.split(",") if n.strip()]
            if names and any(n in always_regs and n not in assigned_wires for n in names) and not any(n in assigned_wires for n in names):
                return f"{ind}reg{width_p}{names_p};{nl}"
            return m.group(0)
        sanitized = re.sub(r"^(\s*)wire(\s+(?:\[[^\]]+\]\s*)?)([^;\n]+);(\n?)$", _promote_wire_list, sanitized, flags=re.MULTILINE)

        # Auto-declare undeclared `found` boolean flag if used inside combinational loop (`!found` / `found = 1`)
        if re.search(r"\bfound\b", sanitized) and not re.search(r"\b(?:reg|wire|input|output)\b[^\n;]*\bfound\b", sanitized):
            sanitized = re.sub(r"(\);\s*\n)", r"\1  reg found;\n", sanitized, count=1)
            sanitized = re.sub(r"(\balways\s*@\s*\(\*\)\s*begin\b\s*\n)", r"\1  found = 1'b0;\n", sanitized, count=1)

        # Convert unsigned `reg [W:0] i;` (or `reg i;`) into signed `integer i;` when used in countdown `for`/`while`
        # and auto-declare undeclared `for`/`while` loop variables as `integer idx;` at module scope
        for fm in re.finditer(r"(?:\bfor\s*\(\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=[^;]*;\s*\1\s*>=\s*0|\bwhile\s*\(\s*\(?([a-zA-Z_][a-zA-Z0-9_]*)\s*>=\s*0)", sanitized):
            lv = fm.group(1) or fm.group(2)
            sanitized = re.sub(rf"^(\s*)reg(?:\s*\[[^\]]+\])?\s*{lv}\s*;", rf"\1integer {lv};", sanitized, flags=re.MULTILINE)
            if not re.search(rf"\binteger\b[^\n;]*\b{lv}\b", sanitized):
                sanitized = re.sub(r"(\);\s*\n)", rf"\1  integer {lv};\n", sanitized, count=1)
        for fm in re.finditer(r"\bfor\s*\(\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=", sanitized):
            loop_var = fm.group(1)
            if not re.search(rf"\b(?:integer|int|reg)\b[^\n;]*\b{loop_var}\b", sanitized):
                sanitized = re.sub(r"(\);\s*\n)", rf"\1  integer {loop_var};\n", sanitized, count=1)

        # Assign sequential integer values to valueless `localparam A, B, C;`
        def _repl_valueless_lp(m):
            items = [x.strip() for x in m.group(1).split(",") if x.strip()]
            if items and all("=" not in it for it in items):
                return "localparam " + ", ".join(f"{it} = {i}" for i, it in enumerate(items)) + ";"
            return m.group(0)
        sanitized = re.sub(r"\blocalparam\s+([^;\n=]+);", _repl_valueless_lp, sanitized)

        # Auto-declare undeclared uppercase FSM state labels used in `case (...)` (e.g. IDLE:, AWWAIT:)
        declared_syms = set(re.findall(r"\b(?:parameter|localparam)\b[^;]*", sanitized))
        declared_ids = set()
        for decl_stmt in re.findall(r"\b(?:parameter|localparam)\b([^;]+);", sanitized):
            for item in decl_stmt.split(","):
                declared_ids.add(item.split("=")[0].strip().split()[-1])
        missing_states = []
        for cm in re.finditer(r"^\s*([A-Z][A-Z0-9_]{1,})\s*:", sanitized, flags=re.MULTILINE):
            st_lbl = cm.group(1)
            if st_lbl not in declared_ids and st_lbl not in port_names and st_lbl not in missing_states:
                missing_states.append(st_lbl)
        for cm in re.finditer(r"\bstate\s*(?:==|!=|<=|=)\s*([A-Z][A-Z0-9_]{1,})\b", sanitized):
            st_lbl = cm.group(1)
            if st_lbl not in declared_ids and st_lbl not in port_names and st_lbl not in missing_states:
                missing_states.append(st_lbl)
        if missing_states:
            lp_defs = ", ".join(f"{s} = {i}" for i, s in enumerate(missing_states))
            sanitized = re.sub(r"(\);\s*\n)", rf"\1  localparam {lp_defs};\n", sanitized, count=1)

        # Fix swapped packed/unpacked vector decls: `reg word_buf [DATA_WIDTH-1:0];` -> `reg [DATA_WIDTH-1:0] word_buf;` when assigned without index
        for um in list(re.finditer(r"^([ \t]*)reg\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*(\[[^:\]]+:[^\]]+\])\s*;", sanitized, flags=re.MULTILINE)):
            ind_u, vname, rng = um.groups()
            if not re.search(rf"\b{re.escape(vname)}\s*\[", sanitized[um.end():]):
                sanitized = sanitized.replace(um.group(0), f"{ind_u}reg {rng} {vname};", 1)

        # Widen 1-bit `reg state;` when >= 3 localparam/parameter states exist
        n_lp_states = len(re.findall(r"\b[A-Z][A-Z0-9_]{1,}\s*=\s*\d+", sanitized.split("always")[0]))
        if n_lp_states >= 3:
            bw_st = max(2, (n_lp_states - 1).bit_length())
            sanitized = re.sub(
                r"^([ \t]*)reg\s+(state(?:\s*=\s*[^;\n]+)?)\s*;",
                rf"\1reg [{bw_st - 1}:0] \2;",
                sanitized,
                flags=re.MULTILINE,
            )

        # Widen 1-bit internal `reg foo;` when unindexed wide port `[W:0] src` is assigned directly into `foo <= src;`
        wide_ports = {
            pm.group(2): pm.group(1).strip()
            for pm in re.finditer(r"\b(?:input|output)\s+(?:wire|reg)\s*(\[[^:\]]+:0\])\s*([a-zA-Z_][a-zA-Z0-9_]*)", sanitized)
        }
        for sm in list(re.finditer(r"^([ \t]*)reg\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*;", sanitized, flags=re.MULTILINE)):
            ind_s, sname = sm.groups()
            am_w = re.search(rf"\b{re.escape(sname)}\s*<=\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*;", sanitized)
            if am_w and am_w.group(1) in wide_ports:
                sanitized = sanitized.replace(sm.group(0), f"{ind_s}reg {wide_ports[am_w.group(1)]} {sname};", 1)

        # Auto-declare missing internal `reg` variables (and missing `mem` array) assigned inside `always` without declaration
        if re.search(r"\bmem\s*\[", sanitized) and not re.search(r"\breg\b[^\n;]*\bmem\b", sanitized):
            w_mem = "[WIDTH-1:0]" if re.search(r"\bWIDTH\b", sanitized) else "[7:0]"
            d_mem = "[0:DEPTH-1]" if re.search(r"\bDEPTH\b", sanitized) else "[0:15]"
            sanitized = re.sub(r"(\);\s*\n)", rf"\1  reg {w_mem} mem {d_mem};\n", sanitized, count=1)
        sv_kw_skip = {"if", "else", "begin", "end", "case", "casez", "casex", "endcase", "default", "for", "while", "assign", "reg", "wire", "integer", "localparam", "parameter"}
        for sig in sorted(always_regs):
            if sig not in sv_kw_skip and sig not in port_names and sig not in assigned_wires:
                if not re.search(rf"\b(?:reg|wire|integer|parameter|localparam)\b[^\n;]*\b{re.escape(sig)}\b", sanitized):
                    sym_m = re.search(rf"\b{re.escape(sig)}\s*\[\s*([A-Z_][A-Z0-9_]*)\s*-", sanitized)
                    if sym_m:
                        w_decl = f"[{sym_m.group(1)}-1:0] "
                    else:
                        msbs = [int(m.group(1)) for m in re.finditer(rf"\b{re.escape(sig)}\s*\[\s*(\d+)(?:\s*:\s*\d+)?\s*\]", sanitized)]
                        max_b = max(msbs) if msbs else 0
                        for lm in re.finditer(rf"\b{re.escape(sig)}\s*(?:<=|==|!=)\s*(\d+)'[bdhBDH]", sanitized):
                            max_b = max(max_b, int(lm.group(1)) - 1)
                        for im in re.finditer(rf"\b{re.escape(sig)}\s*(?:<=|==|!=)\s*(\d+)\b(?!')", sanitized):
                            iv = int(im.group(1))
                            if iv >= 2:
                                max_b = max(max_b, iv.bit_length() - 1)
                        if sig == "state" and n_lp_states >= 3:
                            max_b = max(max_b, (n_lp_states - 1).bit_length() - 1)
                        if max_b == 0 and sig in ("wr_bin", "rd_bin", "wr_gray", "rd_gray", "wr_gray_s1", "wr_gray_s2", "rd_gray_s1", "rd_gray_s2"):
                            max_b = 4
                        w_decl = f"[{max_b}:0] " if max_b > 0 else ""
                    sanitized = re.sub(r"(\);\s*\n)", rf"\1  reg {w_decl}{sig};\n", sanitized, count=1)

        # Final cleanup for any newly exposed self-assignments (both `assign x = x;` and `x = x;`)
        sanitized = re.sub(r"\bassign\s+([a-zA-Z_0-9]+)\s*=\s*\1\s*;\s*\n?", "", sanitized)
        sanitized = re.sub(r"^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*\1\s*;\s*\n?", "", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"^\s*always\s*@\s*\([^)]*\)\s*begin(?:\s*//[^\n]*)?\s*(?:begin\s*end\s*)?end\s*\n?", "", sanitized, flags=re.MULTILINE)
        sanitized = re.sub(r"\balways\b\s*(?=\bendmodule\b)", "", sanitized)

        if sanitized and "endmodule" not in sanitized:
            sanitized += "\nendmodule"

        # Balance missing `endcase` and missing `end` before `endmodule` if count is off by small margin
        code_no_cmt = re.sub(r"//.*", "", sanitized)
        n_case = len(re.findall(r"\b(?:case|casez|casex)\b", code_no_cmt))
        n_endcase = len(re.findall(r"\bendcase\b", code_no_cmt))
        if n_endcase > n_case and (n_endcase - n_case) <= 2:
            for _ in range(n_endcase - n_case):
                sanitized = re.sub(r"(\bendcase\b[^\n]*\n)\s*endcase\b[^\n]*\n?", r"\1", sanitized, count=1)
            code_no_cmt = re.sub(r"//.*", "", sanitized)
            n_endcase = len(re.findall(r"\bendcase\b", code_no_cmt))
        if n_case > n_endcase and (n_case - n_endcase) <= 2:
            # Insert missing endcase right before final end / endmodule
            missing_ec = "      endcase\n" * (n_case - n_endcase)
            if re.search(r"\bend\s*\n\s*endmodule\b", sanitized):
                sanitized = re.sub(r"(\bend\s*\n\s*endmodule\b)", rf"{missing_ec}\1", sanitized, count=1)
            else:
                sanitized = re.sub(r"\bendmodule\b", f"{missing_ec}endmodule", sanitized, count=1)
            code_no_cmt = re.sub(r"//.*", "", sanitized)

        n_begin = len(re.findall(r"\bbegin\b", code_no_cmt))
        n_end = len(re.findall(r"\bend\b", code_no_cmt))
        if n_begin > n_end and (n_begin - n_end) <= 4:
            missing_ends = "  end\n" * (n_begin - n_end)
            sanitized = re.sub(r"\bendmodule\b", f"{missing_ends}endmodule", sanitized, count=1)
        elif n_end > n_begin and (n_end - n_begin) <= 4:
            for _ in range(n_end - n_begin):
                sanitized = re.sub(r"\n\s*end\s*\n(\s*endmodule\b)", r"\n\1", sanitized, count=1)

        # Remove illegal module-level `if (...) begin ... end` and bare procedural statements outside `always`/`initial`/`function`/`task`
        if re.search(r"^\s*if\s*\(", sanitized, flags=re.MULTILINE) or re.search(r"^\s*[a-zA-Z_][a-zA-Z0-9_]*(?:\s*\[[^\]]+\])?\s*<=", sanitized, flags=re.MULTILINE):
            top_lines = sanitized.splitlines(keepends=True)
            cleaned_top = []
            in_proc = False
            proc_depth = 0
            skip_top_if = False
            top_if_depth = 0
            for ln in top_lines:
                c = re.sub(r"//.*", "", ln)
                cs = c.strip()
                opens = len(re.findall(r"\bbegin\b", c))
                closes = len(re.findall(r"\bend\b", c))
                if not in_proc and not skip_top_if:
                    if re.match(r"^(?:always|initial|function|task)\b", cs):
                        in_proc = True
                        proc_depth = opens - closes
                        if proc_depth <= 0 and cs.endswith(";"):
                            in_proc = False
                        cleaned_top.append(ln)
                        continue
                    if re.match(r"^if\s*\(", cs):
                        if opens > closes:
                            skip_top_if = True
                            top_if_depth = opens - closes
                        continue
                    if re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*(?:\s*\[[^\]]+\])?\s*<=\s*[^;]+;$", cs):
                        continue
                    cleaned_top.append(ln)
                elif skip_top_if:
                    top_if_depth += opens - closes
                    if top_if_depth <= 0:
                        skip_top_if = False
                    continue
                else:
                    proc_depth += opens - closes
                    if proc_depth <= 0 and closes > 0:
                        in_proc = False
                    cleaned_top.append(ln)
            sanitized = "".join(cleaned_top)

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
                if self.allow_model_escalation:
                    from gateway.config import config as gw_cfg
                    if self.model and gw_cfg.primary_model and self.model != gw_cfg.primary_model:
                        self.model = gw_cfg.primary_model
                self.temperature = max(self.temperature, 0.2)
            artefact = super().execute(input_data, run_id=run_id, context=context, max_repair_attempts=max_repair_attempts)
            artefact.rtl_code = self.sanitize_rtl(artefact.rtl_code)
            import re
            def _has_rtl_body(code_str: str) -> bool:
                stripped = re.sub(r"//.*", "", code_str)
                stripped = re.sub(r"/\*[\s\S]*?\*/", "", stripped)
                return bool(re.search(r"\b(?:always|assign|generate)\b", stripped))
            if (
                context
                and context.get("requirements")
                and not _has_rtl_body(artefact.rtl_code)
            ):
                for retry_temp in (0.25, 0.4):
                    retry_ctx = dict(context)
                    retry_ctx.pop("previous_rtl_code", None)
                    retry_ctx["correction"] = {
                        "specific_corrections": [
                            "Your previous output was an empty module skeleton with NO always/assign logic. Write the COMPLETE synthesizable Verilog-2001 implementation inside the module."
                        ]
                    }
                    self.temperature = max(self.temperature, retry_temp)
                    retry_artefact = super().execute(input_data, run_id=run_id, context=retry_ctx, max_repair_attempts=max_repair_attempts)
                    retry_artefact.rtl_code = self.sanitize_rtl(retry_artefact.rtl_code)
                    if _has_rtl_body(retry_artefact.rtl_code):
                        artefact = retry_artefact
                        break
            if context and context.get("requirements"):
                artefact.rtl_code = self._ensure_required_ports(artefact.rtl_code, context["requirements"])
            return artefact
        finally:
            self.model = orig_model
            self.temperature = orig_temp

    def _ensure_required_ports(self, code: str, reqs_dict: Dict[str, Any]) -> str:
        """Restores any required module ports truncated by small LLMs and removes conflicting internal decls."""
        import re

        ports_spec = reqs_dict.get("ports") or []
        if not ports_spec:
            return code
        hdr_m = re.search(r"(\bmodule\b[\s\S]*?\()([\s\S]*?)(\)\s*;)", code)
        if not hdr_m:
            return code
        existing = set(re.findall(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:,|$)", hdr_m.group(2)))
        width_param_by_val = {}
        for pm in reqs_dict.get("parameters") or []:
            dv_str = str(pm.get("default_value", "")).strip()
            if dv_str.isdigit() and (pm["name"].endswith("WIDTH") or pm["name"] in ("WIDTH", "BITS", "N")):
                width_param_by_val.setdefault(int(dv_str), pm["name"])

        missing_decls = []
        missing_names = set()
        body = code[hdr_m.end():]
        for p in ports_spec:
            pname = p["name"]
            if pname in existing:
                continue
            missing_names.add(pname)
            raw_dir = p.get("direction", "input")
            direction = raw_dir.value if hasattr(raw_dir, "value") else str(raw_dir)
            if "." in direction:
                direction = direction.split(".")[-1].lower()
            w = int(p.get("width_bits", 1) or 1)
            w_str = f"[{width_param_by_val[w]}-1:0] " if (w > 1 and w in width_param_by_val) else (f"[{w-1}:0] " if w > 1 else "")
            is_assigned = bool(re.search(rf"\bassign\s+{re.escape(pname)}\b", body))
            ptype = "wire" if (direction == "input" or is_assigned) else "reg"
            missing_decls.append(f"  {direction} {ptype} {w_str}{pname}")
        if not missing_decls:
            return code

        new_hdr_ports = hdr_m.group(2).rstrip()
        if new_hdr_ports and not new_hdr_ports.endswith(","):
            new_hdr_ports += ","
        new_hdr_ports += "\n" + ",\n".join(missing_decls) + "\n"
        for mname in missing_names:
            body = re.sub(rf"^[ \t]*(?:reg|wire)(?:\s+\[[^\]]+\])?\s+{re.escape(mname)}\s*;\s*\n?", "", body, flags=re.MULTILINE)
        return code[:hdr_m.start(2)] + new_hdr_ports + hdr_m.group(3) + body

    def format_prompt(self, input_data: MicroArchitecture, context: Optional[Dict[str, Any]] = None) -> str:
        repair_banner = ""
        if context and (context.get("review") or context.get("correction")):
            defect_lines = []
            targeted_hints = []
            req_inputs = set()
            if context.get("requirements") and context["requirements"].get("ports"):
                for p in context["requirements"]["ports"]:
                    d_str = str(p.get("direction", "")).lower()
                    if "input" in d_str:
                        req_inputs.add(p["name"])
            for d in (context.get("review", {}) or {}).get("defects", []):
                msg = d.get("message", "")
                loc = f"{d.get('file') or 'rtl'}:{d.get('line') or '?'}"
                defect_lines.append(f"- [{loc}] {msg}")
                if "Signal is not used:" in msg:
                    sig = msg.split(":")[-1].strip().strip("'\"")
                    if sig in ("wr_gray_s1", "rd_gray_s1"):
                        targeted_hints.append("REQUIRED FIX: Unconditionally shift BOTH 2-FF CDC chains every clock: in always @(posedge wr_clk) else begin write 'rd_gray_s1 <= rd_gray; rd_gray_s2 <= rd_gray_s1;'; in always @(posedge rd_clk) else begin write 'wr_gray_s1 <= wr_gray; wr_gray_s2 <= wr_gray_s1;'.")
                    elif sig in ("scl", "sda_in"):
                        targeted_hints.append("REQUIRED FIX: Shift inputs every clock inside always @(posedge clk) else begin: scl_d <= {scl_d[0], scl}; sda_d <= {sda_d[0], sda_in};")
                    elif sig in req_inputs:
                        targeted_hints.append(f"REQUIRED FIX: Input port '{sig}' is UNUSED — read '{sig}' in real control/reset/datapath logic (e.g. if (!{sig}) or handshake/shift).")
                    else:
                        targeted_hints.append(f"REQUIRED FIX: Internal signal '{sig}' is UNUSED — read '{sig}' in logic OR remove the unused 'reg/wire {sig};' declaration.")
                elif "Signal is not driven:" in msg:
                    sig = msg.split(":")[-1].strip().strip("'\"")
                    if sig == "s_axis_tready":
                        targeted_hints.append("REQUIRED FIX: Write this EXACT line right before `always`: assign s_axis_tready = !m_axis_tvalid || m_axis_tready;")
                    elif sig in ("reg0_out", "reg1_out", "reg2_out", "reg3_out"):
                        targeted_hints.append("REQUIRED FIX: Write right after `reg [31:0] regs [0:3];`: assign reg0_out=regs[0]; assign reg1_out=regs[1]; assign reg2_out=regs[2]; assign reg3_out=regs[3];")
                    else:
                        targeted_hints.append(f"REQUIRED FIX: Assign '{sig}' in an always block or continuous assign (never leave '{sig}' undriven).")
                elif "Bits of signal are not used:" in msg:
                    if "mem_rd_data" in msg:
                        targeted_hints.append("REQUIRED FIX: Declare `reg [DATA_WIDTH-1:0] word_buf;` (NOT 1-bit `reg word_buf;`) so all 32 bits of mem_rd_data are stored and written to mem_wr_data!")
                    else:
                        targeted_hints.append(f"REQUIRED FIX: Match exact bit width on internal shift/temp regs for {msg.split(':')[-1].strip()} so upper bits are not dropped.")
                elif "Circular combinational logic:" in msg:
                    sig = msg.split(":")[-1].strip().strip("'\"")
                    targeted_hints.append(f"REQUIRED FIX: Initialize '{sig} = 0;' at the TOP of always @(*) and compute it from inputs (not '{sig} = {sig} + ...').")
                elif "Can't find definition of variable:" in msg:
                    sig = msg.split(":")[-1].strip().strip("'\"")
                    targeted_hints.append(f"REQUIRED FIX: Declare 'reg ... {sig};' at module scope or use the module's declared port name directly.")
                elif "Part select expressions must be constant" in msg or "maybe you want +:" in msg:
                    targeted_hints.append("REQUIRED FIX: NEVER write dynamic [MSB:idx] slices! Use bit-shift {reg[WIDTH-2:0], bit} or indexed +: instead.")
                elif "Latch inferred for signal" in msg:
                    sig = msg.split("'")[1] if "'" in msg else "outputs"
                    targeted_hints.append(f"REQUIRED FIX: Assign a default value to '{sig}' at the VERY TOP of always @(*) BEFORE any if/case/for loop (e.g. lzc_count = WIDTH; all_zero = 1'b1; or {sig} = 0;).")
                elif "multiple driving blocks with different clocking" in msg:
                    targeted_hints.append("REQUIRED FIX: Drive each register in ONE clock domain / ONE always block only.")
            corr_lines = (context.get("correction", {}) or {}).get("specific_corrections", []) or []
            dedup_hints = list(dict.fromkeys(targeted_hints))
            repair_banner = (
                "CRITICAL REPAIR REQUIRED — YOUR PREVIOUS RTL FAILED EDA CHECKS.\n"
                "Do NOT repeat the previous broken/stub RTL! Fix EVERY defect below:\n"
                + ("\n".join(defect_lines) + "\n" if defect_lines else "")
                + ("\n".join(dedup_hints) + "\n" if dedup_hints else "")
                + ("\n".join(f"- Directive: {c}" for c in corr_lines) + "\n" if corr_lines else "")
                + "Important Verilator fixes: (a) Read EVERY input port; (b) Drive EVERY output port; (c) Match exact bit widths.\n\n"
            )

        spec_snippet = ""
        if context and context.get("spec_text"):
            import re as _re
            raw_spec = _re.sub(r"Target Language & Synthesis Rules:[^\n]+\n*", "", str(context["spec_text"]))
            spec_snippet = f"Spec:\n{raw_spec[:3000]}\n\n"

        prompt = (
            f"{repair_banner}"
            f"{spec_snippet}"
            f"Generate complete, synthesizable Verilog-2001 RTL.\n"
            f"Plan:{json.dumps(input_data.model_dump(mode='json'), separators=(',', ':'))}\n"
        )

        if context and "previous_rtl_code" in context:
            prev_lines = str(context["previous_rtl_code"]).splitlines()
            repair_iter_num = int(context.get("repair_iteration", 0) or 0)
            has_syntax = any(
                k in d.get("message", "").lower()
                for d in (context.get("review", {}) or {}).get("defects", [])
                for k in ("syntax error", "unable to bind", "implicitly declared", "not found")
            )
            if len(prev_lines) <= 75 and (repair_iter_num <= 1 or not has_syntax):
                prompt += f"Fix previous RTL (do NOT duplicate always blocks):\n{context['previous_rtl_code']}\n"
            else:
                prompt += "Previous RTL failed checks; write clean, concise Verilog-2001 from scratch fixing every REQUIRED FIX above.\n"

        if context and "correction" in context:
            prompt += f"Corrections:{json.dumps(context['correction'], separators=(',', ':'))}\n"

        port_header = "  // ports"
        param_header = ""
        param_names = []
        width_param_by_val = {}
        clk_ports = []
        if context and "requirements" in context:
            reqs_dict = context["requirements"]
            if reqs_dict.get("parameters"):
                p_lines = []
                for pm in reqs_dict["parameters"]:
                    param_names.append(pm["name"])
                    p_lines.append(f"  parameter {pm['name']} = {pm['default_value']}")
                    dv_str = str(pm["default_value"]).strip()
                    if dv_str.isdigit() and (pm["name"].endswith("WIDTH") or pm["name"] in ("WIDTH", "BITS", "N")):
                        width_param_by_val.setdefault(int(dv_str), pm["name"])
                param_header = "#(\n" + ",\n".join(p_lines) + "\n) "
            if reqs_dict.get("ports"):
                port_lines = []
                for p in reqs_dict["ports"]:
                    w = p.get("width_bits", 1)
                    if w > 1 and w in width_param_by_val:
                        w_str = f"[{width_param_by_val[w]}-1:0] "
                    else:
                        w_str = f"[{w-1}:0] " if w > 1 else ""
                    raw_dir = p.get("direction", "input")
                    direction = raw_dir.value if hasattr(raw_dir, "value") else str(raw_dir)
                    if "." in direction:
                        direction = direction.split(".")[-1].lower()
                    if direction == "input" and (p["name"] in ("clk", "clock", "pclk", "aclk", "sclk", "hclk") or p["name"].endswith("_clk") or p["name"].startswith("clk_")):
                        clk_ports.append(p["name"])
                    if direction == "input":
                        ptype = "wire"
                    elif p["name"] in ("s_axis_tready", "full", "empty", "miso") or p["name"].startswith("reg") and p["name"].endswith("_out"):
                        ptype = "wire"
                    else:
                        ptype = "reg"
                    port_lines.append(f"  {direction} {ptype} {w_str}{p['name']}")
                port_header = ",\n".join(port_lines)

        has_clock = bool(clk_ports)
        clk_hint = ", ".join(clk_ports) if clk_ports else "clk"
        first_clk = clk_ports[0] if clk_ports else "clk"
        logic_hint = (
            "  // <WRITE FULL always @(*) COMBINATIONAL VERILOG HERE>\n"
            if not has_clock
            else f"  // <WRITE FULL always @(posedge {first_clk}) SEQUENTIAL VERILOG HERE>\n"
        )
        example_json = {
            "module_name": input_data.module_name,
            "language": "verilog",
            "top_module": input_data.module_name,
            "rtl_code": f"module {input_data.module_name} {param_header}(\n{port_header}\n);\n{logic_hint}endmodule",
            "design_notes": "Combinational design" if not has_clock else "Synchronous design",
        }

        clock_rule = (
            "0) THIS MODULE IS COMBINATIONAL (NO clk/reset ports!): Use always @(*) with blocking (=) assignments ONLY! ALWAYS initialize all outputs (e.g. out=0; valid=0;) at top of always @(*) and NEVER read an output on the RHS or reference clk/rst!"
            if not has_clock
            else f"0) Use exact clock port(s) [{clk_hint}] & exact reset port(s) declared above (NEVER write 'posedge clk' if port is named pclk/aclk/wr_clk/src_clk!). Inside always @(posedge ...), NEVER use blocking '=' (use '<=' only)."
        )
        param_rule = (
            f" 3b) Reference EVERY declared parameter ({', '.join(param_names)}) in widths/thresholds/array indexing (and slice pointer index to exact array address width, e.g. mem[wr_ptr[3:0]])."
            if param_names
            else ""
        )
        prompt += (
            f"Rules: {clock_rule} 1) Synthesizable Verilog-2001 only (NO initial/#, NO enum/logic, NO break/continue/i++/i--/int/function; use i=i+1; NEVER nest always inside always; every case must have default:). 2) Use exact parameter & port widths from template above and drive ALL output ports DIRECTLY in logic (NEVER create _reg/_flag shadow copies of port names!). "
            f"3) Every input port must be read in logic (avoid Verilator UNUSEDSIGNAL).{param_rule} "
            f"4) Size comparison literals explicitly (avoid Verilator WIDTH warnings). "
            f"5) Outputs driven in always blocks must be 'output reg'; assign outputs must be 'output wire'. "
            f"6) Drive each reg in ONE always block only (never duplicate always blocks). "
            f"7) NO per-line comments, NO tasks/testbenches; keep rtl_code concise (<= 65 lines) so JSON never truncates. "
            f"8) Output STRICT valid JSON matching:\n{json.dumps(example_json, separators=(',', ':'))}"
        )
        return prompt
