#!/usr/bin/env python3
"""
Deterministic SymPy math verification helper for checking derivations,
symbolic identities, Wuolah solutions, and robotics matrices/Jacobians.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from pathlib import Path

import sympy as sp


def check_equation(lhs_str: str, rhs_str: str) -> dict[str, object]:
    """Symbolically test whether simplify(lhs - rhs) == 0."""
    lhs = sp.sympify(lhs_str)
    rhs = sp.sympify(rhs_str)
    diff = sp.simplify(sp.trigsimp(lhs - rhs))
    equal = diff == 0
    return {
        "equal": bool(equal),
        "lhs": str(lhs),
        "rhs": str(rhs),
        "simplified_difference": str(diff),
    }


def run_verification_file(script_path: Path) -> dict[str, object]:
    """Execute a self-contained SymPy verification Python script and capture output."""
    if not script_path.exists():
        return {"ok": False, "error": f"Verification script not found: {script_path}"}

    code = script_path.read_text(encoding="utf-8")
    stdout_buf = io.StringIO()
    namespace: dict[str, object] = {"sp": sp, "sympy": sp, "__name__": "__main__"}
    try:
        with contextlib.redirect_stdout(stdout_buf):
            exec(compile(code, str(script_path), "exec"), namespace)
        return {"ok": True, "stdout": stdout_buf.getvalue()}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "stdout": stdout_buf.getvalue()}


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Verify symbolic math or run a SymPy verification script.")
    parser.add_argument("--check-eq", nargs=2, metavar=("LHS", "RHS"), help="Check symbolic equality LHS == RHS")
    parser.add_argument("--run-file", type=Path, help="Run a SymPy verification Python script")
    args = parser.parse_args()

    if args.check_eq:
        res = check_equation(args.check_eq[0], args.check_eq[1])
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["equal"] else 1

    if args.run_file:
        res = run_verification_file(args.run_file.resolve())
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["ok"] else 1

    parser.error("Provide either --check-eq LHS RHS or --run-file path.py")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
