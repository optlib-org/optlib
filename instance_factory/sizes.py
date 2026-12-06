"""Size formulas of library entries: the variables, constraints and nonzeros build_model creates, as functions of the
parameters.

``python -m instance_factory library sizes ENTRY... | --all --run-dir DIR`` gives the agent the accepted generator,
its parameters and the sizes the scale ladder built (``scale.json``), and asks for expressions over the parameter
names: the number of variables, of constraints and of nonzero coefficients in the constraint matrix build_model creates,
their expected values where the data are random. An expression is Python arithmetic restricted to numbers, strings, parameter names, ``+ - * / // %
**``, ``min max ceil floor round abs sqrt log``, comparisons, ``and or not`` and ``a if c else b``. It is parsed into a
tree that the website evaluates with the same rules (``web/lib/library.ts``, evaluateSize), so no code runs. Each
expression must give the built sizes of every scale step within MAX_ERROR (relative; NONZERO_ERROR for the nonzeros,
which the ladder counts on one seed and, for a large model, on a sample of its rows) or within SMALL_SLACK, and a finite
count at the largest scale; an answer that misses goes back with the steps it misses. The result is ``formula`` in ``scale.json``: the
expressions, their trees and their largest relative errors on the steps.
"""
from __future__ import annotations

import ast
import datetime as dt
import json
import math
from pathlib import Path

from . import generic_prompts, scale
from .llm import TruncatedOutput

ATTEMPTS = 3
MAX_ERROR = 0.10
NONZERO_ERROR = 0.15
SMALL_SLACK = 100  # a difference this small passes at any size: small steps carry the edge effects of tiny instances
KEYS = ("variables", "constraints", "nonzeros")
MAX_TOKENS = 8000
BINARY = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**"}
COMPARE = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
CALLS = {"min", "max", "ceil", "floor", "round", "abs", "sqrt", "log"}


def compile_expression(text: str, names: set[str]) -> dict:
    """The tree of a size expression; ValueError names what the restricted language does not allow."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("an expression must be nonempty text")
    try:
        root = ast.parse(text.strip(), mode="eval").body
    except SyntaxError as error:
        raise ValueError(f"{text[:80]!r} is not an expression: {error.msg}") from None

    def tree(node) -> dict:
        if isinstance(node, ast.Constant) and isinstance(node.value, bool):
            return {"num": float(node.value)}
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return {"num": float(node.value)}
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return {"str": node.value}
        if isinstance(node, ast.Name):
            if node.id not in names:
                raise ValueError(f"{node.id} is not a parameter; the parameters are {', '.join(sorted(names))}")
            return {"var": node.id}
        if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
            return {"op": BINARY[type(node.op)], "args": [tree(node.left), tree(node.right)]}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd, ast.Not)):
            return {"op": {ast.USub: "neg", ast.UAdd: "pos", ast.Not: "not"}[type(node.op)], "args": [tree(node.operand)]}
        if isinstance(node, ast.BoolOp):
            return {"op": "and" if isinstance(node.op, ast.And) else "or", "args": [tree(value) for value in node.values]}
        if isinstance(node, ast.Compare):
            parts, left = [], node.left
            for operator, right in zip(node.ops, node.comparators):
                if type(operator) not in COMPARE:
                    raise ValueError(f"the comparison {type(operator).__name__} is not allowed")
                parts.append({"op": COMPARE[type(operator)], "args": [tree(left), tree(right)]})
                left = right
            return parts[0] if len(parts) == 1 else {"op": "and", "args": parts}
        if isinstance(node, ast.IfExp):
            return {"if": [tree(node.test), tree(node.body), tree(node.orelse)]}
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in CALLS and not node.keywords:
            if not node.args:
                raise ValueError(f"{node.func.id} needs arguments")
            return {"call": node.func.id, "args": [tree(argument) for argument in node.args]}
        raise ValueError(f"{ast.unparse(node)[:60]!r} uses {type(node).__name__}, which a size expression does not allow; "
                         "use arithmetic, " + ", ".join(sorted(CALLS)) + ", comparisons, and/or/not and a if c else b")

    return tree(root)


def _round(value: float) -> float:
    return float(round(value))  # Python's half-to-even rounding; the website's evaluateSize rounds the same way


def evaluate(node: dict, values: dict):
    """A tree's value at the parameter values: numbers as floats (booleans as 1 and 0), strings for comparisons."""
    if "num" in node:
        return node["num"]
    if "str" in node:
        return node["str"]
    if "var" in node:
        value = values[node["var"]]
        return float(value) if isinstance(value, (bool, int, float)) else value
    if "if" in node:
        test, body, other = node["if"]
        return evaluate(body, values) if _truthy(evaluate(test, values)) else evaluate(other, values)
    args = [evaluate(argument, values) for argument in node["args"]]
    if "call" in node:
        name = node["call"]
        if name in ("min", "max"):
            return float((min if name == "min" else max)(args))
        if name == "log":
            return math.log(args[0]) / (math.log(args[1]) if len(args) > 1 else 1.0)
        return float({"ceil": math.ceil, "floor": math.floor, "round": _round, "abs": abs, "sqrt": math.sqrt}[name](args[0]))
    op = node["op"]
    if op in ("==", "!="):
        return float((args[0] == args[1]) == (op == "=="))
    if op in ("<", "<=", ">", ">="):
        return float({"<": args[0] < args[1], "<=": args[0] <= args[1], ">": args[0] > args[1], ">=": args[0] >= args[1]}[op])
    if op == "and":
        return float(all(_truthy(value) for value in args))
    if op == "or":
        return float(any(_truthy(value) for value in args))
    if op == "not":
        return float(not _truthy(args[0]))
    if op == "neg":
        return -args[0]
    if op == "pos":
        return args[0]
    left, right = args
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if op == "/":
        return left / right
    if op == "//":
        return float(math.floor(left / right))
    if op == "%":
        return left - right * math.floor(left / right)
    return float(left ** right)


def _truthy(value) -> bool:
    return value != 0 if isinstance(value, float) else bool(value)


def count(node: dict, values: dict) -> int:
    """The size a tree gives at the values: its value rounded, half to even."""
    value = evaluate(node, values)
    if not isinstance(value, float) or not math.isfinite(value):
        raise ValueError(f"the expression gives {value!r}")
    return int(_round(value))


def problems(answer: dict, schema: list[dict], steps: list[dict],
             keys: tuple[str, ...] = ("variables", "constraints")) -> tuple[list[str], dict, dict]:
    """What keeps an answer from giving the built sizes of ``keys``; the trees and the largest relative errors. A step
    without a count of a key (an older ladder's nonzeros) is not checked for it."""
    make = scale.make_module()
    names = {item["name"] for item in schema}
    defaults = {item["name"]: item.get("default") for item in schema}
    found, trees, worst = [], {}, {}
    for key in keys:
        limit = NONZERO_ERROR if key == "nonzeros" else MAX_ERROR
        try:
            trees[key] = compile_expression(answer.get(key), names)
        except ValueError as error:
            found.append(f"{key}: {error}")
            continue
        misses, worst[key] = [], 0.0
        for step in [step for step in steps if step.get(key) is not None]:
            try:
                predicted = count(trees[key], {**defaults, **step["set"]})
            except (ValueError, ZeroDivisionError, OverflowError, TypeError) as error:
                misses.append(f"factor {step['factor']:g}: {error}")
                continue
            error = abs(predicted - step[key]) / max(step[key], 1)
            worst[key] = max(worst[key], error)
            if abs(predicted - step[key]) > max(limit * step[key], SMALL_SLACK):
                misses.append(f"factor {step['factor']:g} ({json.dumps(step['set'])}) gives {predicted:,}, built {step[key]:,}")
        if misses:
            found.append(f"{key} misses the built sizes by more than {limit:.0%} (and more than {SMALL_SLACK}): "
                         + "; ".join(misses[:6]))
        try:  # the largest scale the website offers
            largest = count(trees[key], {**defaults, **{item["name"]: make.scaled(item, max(make.SCALES))
                                                        for item in make.size_parameters(schema)}})
            if largest < 0:
                raise ValueError(f"it is negative ({largest:,})")
        except (ValueError, ZeroDivisionError, OverflowError, TypeError) as error:
            found.append(f"{key} has no finite count at --scale {max(make.SCALES)}: {error}")
    return found, trees, worst


def write_formula(entry: Path, client, *, attempts: int = ATTEMPTS) -> dict:
    """Ask the agent for the entry's size formula, check it against the built steps and keep it in scale.json."""
    ladder = scale.current(entry)
    if ladder is None or not ladder.get("steps"):
        raise ValueError(f"{entry} has no scale ladder of its generator; run library scale first")
    schema = json.loads((entry / "parameter_schema.json").read_text())
    keys = KEYS if any(step.get("nonzeros") is not None for step in ladder["steps"]) else KEYS[:2]
    prompt = generic_prompts.size_prompt((entry / "generator.py").read_text(), schema, ladder["steps"])
    stage = "sizes_" + entry.parent.name[:80]
    thinking = getattr(client, "supports_thinking", False)
    feedback, found = "", []
    for attempt in range(attempts):
        try:
            answer = client.call(f"{stage}_{attempt}", generic_prompts.SYSTEM, prompt + feedback,
                                 max_tokens=None if thinking else MAX_TOKENS, thinking=thinking)
        except TruncatedOutput:
            feedback = generic_prompts.COMPACT_RETRY
            continue
        found, trees, worst = problems(answer, schema, ladder["steps"], keys)
        if not found:
            ladder["formula"] = {**{key: answer[key].strip() for key in keys}, "trees": trees, "max_error": {key: round(value, 4) for key, value in worst.items()},
                                 "model": getattr(client, "model", None),
                                 "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
            (entry / scale.FILE).write_text(json.dumps(ladder, indent=2) + "\n")
            return ladder["formula"]
        feedback = generic_prompts.MISMATCH.format(problems="; ".join(found)[:4000])
    raise ValueError(f"{entry.parent.name}: no size formula matched the built sizes after {attempts} answers"
                     + (": " + "; ".join(found)[:600] if found else " (output cut off)"))
