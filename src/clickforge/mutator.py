"""Automated Diff-Scoped Python AST Mutation Engine (Anti-Reward-Hacking Gate).

Parses a unified git diff (reference.patch), identifies the exact line numbers added
or modified in each patched Python file, walks the AST of the patched source, and
automatically synthesizes semantic mutations ONLY on touched lines:
  - Comparison operator inversions (== <-> !=, in <-> not in, is <-> is not, etc.)
  - Boolean logic flips (and <-> or)
  - Guard / branch condition bypasses (if cond: -> if False:)
  - Exception suppression (raise ... -> pass)
  - Negation stripping (not x -> x)

Works automatically on ANY task (deterministic or dynamically LLM-generated) without
requiring manually hardcoded mutant strings.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class AutoMutant:
    mutant_id: str
    category: str
    description: str
    target_file: str
    line_no: int
    mutated_source: str


def parse_diff_added_lines(patch_diff: str) -> dict[str, set[int]]:
    """Return {rel_file_path: {1-based line numbers added/modified in new file}}."""
    touched: dict[str, set[int]] = {}
    current_file: str | None = None
    new_line_no = 0

    for raw_line in patch_diff.splitlines():
        if raw_line.startswith("+++ b/"):
            current_file = raw_line[len("+++ b/") :].strip()
            touched.setdefault(current_file, set())
        elif raw_line.startswith("@@ "):
            m = re.search(r"\+(\d+)(?:,(\d+))?", raw_line)
            if m:
                new_line_no = int(m.group(1))
        elif current_file is not None:
            if raw_line.startswith("+") and not raw_line.startswith("+++"):
                touched[current_file].add(new_line_no)
                new_line_no += 1
            elif raw_line.startswith("-") and not raw_line.startswith("---"):
                continue
            else:
                new_line_no += 1

    return {k: v for k, v in touched.items() if k.endswith(".py") and v}


def _replace_span(lines: list[str], node: ast.AST, replacement: str) -> str | None:
    """Safely splice a single-line or multi-line AST node span in source text."""
    lineno = getattr(node, "lineno", None)
    end_lineno = getattr(node, "end_lineno", None)
    col_offset = getattr(node, "col_offset", None)
    end_col_offset = getattr(node, "end_col_offset", None)
    if None in (lineno, end_lineno, col_offset, end_col_offset):
        return None
    if lineno != end_lineno:
        return None

    idx = lineno - 1
    line = lines[idx]
    new_line = line[:col_offset] + replacement + line[end_col_offset:]
    if new_line == line:
        return None
    mutated_lines = list(lines)
    mutated_lines[idx] = new_line
    candidate = "".join(mutated_lines)
    try:
        ast.parse(candidate)
    except SyntaxError:
        return None
    return candidate


def generate_ast_mutants(
    worktree: Path,
    patch_diff: str,
    max_mutants: int = 8,
) -> list[AutoMutant]:
    """Automatically generate diverse, syntax-valid AST mutants on diff-touched lines."""
    touched_map = parse_diff_added_lines(patch_diff)
    mutants: list[AutoMutant] = []
    seen_sources: set[str] = set()
    counter = 0

    for rel_path, added_lines in sorted(touched_map.items()):
        full_path = worktree / rel_path
        if not full_path.exists():
            continue
        source = full_path.read_text(encoding="utf-8")
        lines = source.splitlines(keepends=True)
        try:
            tree = ast.parse(source, filename=rel_path)
        except SyntaxError:
            continue

        # Collect candidate nodes on touched lines, prioritizing diverse categories
        candidates: list[tuple[str, str, int, str]] = []

        for node in ast.walk(tree):
            ln = getattr(node, "lineno", None)
            if ln is None or ln not in added_lines:
                continue

            # 1. Suppress `raise ...` statements (validation/conflict bypass)
            if isinstance(node, ast.Raise):
                mut_src = _replace_span(lines, node, "pass")
                if mut_src:
                    candidates.append(
                        (
                            "raise_suppress",
                            f"Suppress exception raise at {rel_path}:{ln}",
                            ln,
                            mut_src,
                        )
                    )

            # 2. Invert single-line comparison operators
            elif isinstance(node, ast.Compare) and len(node.ops) == 1:
                op = node.ops[0]
                op_map = {
                    ast.Eq: ("==", "!="),
                    ast.NotEq: ("!=", "=="),
                    ast.In: (" in ", " not in "),
                    ast.NotIn: (" not in ", " in "),
                    ast.Is: (" is ", " is not "),
                    ast.IsNot: (" is not ", " is "),
                }
                pair = op_map.get(type(op))
                if pair and node.lineno == node.end_lineno:
                    seg = lines[ln - 1][node.col_offset : node.end_col_offset]
                    if pair[0] in seg:
                        flipped = seg.replace(pair[0], pair[1], 1)
                        mut_src = _replace_span(lines, node, flipped)
                        if mut_src:
                            candidates.append(
                                (
                                    "compare_flip",
                                    f"Flip comparison ({pair[0].strip()} -> {pair[1].strip()}) at {rel_path}:{ln}",
                                    ln,
                                    mut_src,
                                )
                            )

            # 3. Flip boolean operators (and <-> or)
            elif isinstance(node, ast.BoolOp) and node.lineno == node.end_lineno:
                seg = lines[ln - 1][node.col_offset : node.end_col_offset]
                if isinstance(node.op, ast.And) and " and " in seg:
                    mut_src = _replace_span(lines, node, seg.replace(" and ", " or ", 1))
                    if mut_src:
                        candidates.append(
                            (
                                "boolop_flip",
                                f"Flip boolean 'and' -> 'or' at {rel_path}:{ln}",
                                ln,
                                mut_src,
                            )
                        )
                elif isinstance(node.op, ast.Or) and " or " in seg:
                    mut_src = _replace_span(lines, node, seg.replace(" or ", " and ", 1))
                    if mut_src:
                        candidates.append(
                            (
                                "boolop_flip",
                                f"Flip boolean 'or' -> 'and' at {rel_path}:{ln}",
                                ln,
                                mut_src,
                            )
                        )

            # 4. Bypass `if` branch condition (`if cond:` -> `if False:`)
            elif isinstance(node, ast.If) and node.test.lineno == node.test.end_lineno:
                mut_src = _replace_span(lines, node.test, "False")
                if mut_src:
                    candidates.append(
                        (
                            "branch_bypass",
                            f"Bypass conditional branch (if -> False) at {rel_path}:{ln}",
                            ln,
                            mut_src,
                        )
                    )

            # 5. Strip `not` unary operator
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                if node.lineno == node.end_lineno:
                    operand_seg = lines[ln - 1][
                        node.operand.col_offset : node.operand.end_col_offset
                    ]
                    mut_src = _replace_span(lines, node, operand_seg)
                    if mut_src:
                        candidates.append(
                            (
                                "negation_drop",
                                f"Drop logical negation 'not' at {rel_path}:{ln}",
                                ln,
                                mut_src,
                            )
                        )

        # Round-robin pick across categories so every mutant tests a distinct failure mode
        by_cat: dict[str, list[tuple[str, str, int, str]]] = {}
        for item in candidates:
            by_cat.setdefault(item[0], []).append(item)

        cat_order = [
            "raise_suppress",
            "compare_flip",
            "branch_bypass",
            "boolop_flip",
            "negation_drop",
        ]
        while len(mutants) < max_mutants:
            progressed = False
            for cat in cat_order:
                bucket = by_cat.get(cat)
                if not bucket:
                    continue
                _, desc, ln, mut_src = bucket.pop(0)
                if mut_src in seen_sources:
                    continue
                seen_sources.add(mut_src)
                counter += 1
                mutants.append(
                    AutoMutant(
                        mutant_id=f"AST_{counter:02d}_{cat}",
                        category=cat,
                        description=desc,
                        target_file=rel_path,
                        line_no=ln,
                        mutated_source=mut_src,
                    )
                )
                progressed = True
                if len(mutants) >= max_mutants:
                    break
            if not progressed:
                break

    return mutants
