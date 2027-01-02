"""Answers to sums and unit conversions typed into the search field. No GTK."""

from __future__ import annotations

import ast
import math
import operator
import re

_MAX_LENGTH = 120
_MAX_POWER = 1000
_MAX_MAGNITUDE = 1e300

_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCTIONS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "ln": math.log,
    "log": math.log10,
    "exp": math.exp,
}
_CONSTANTS = {"pi": math.pi, "e": math.e}

_PERCENT_OF = re.compile(r"(\d+(?:\.\d+)?)\s*%\s*of\b", re.IGNORECASE)
# A percent sign that is not followed by an operand is "per cent", not modulo.
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%(?!\s*[\w(.])")
# "80 + 15%" adds 15 per cent of 80, as on a pocket calculator.
_PERCENT_CHANGE = re.compile(r"^(.+?)([+-])\s*(\d+(?:\.\d+)?)\s*%\s*$")
_CONVERSION = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*°?\s*([a-z/]+)\s+(?:in|to|as)\s+°?\s*([a-z/]+)\s*$", re.IGNORECASE
)

# Unit: (kind, factor to the kind's base unit).
_UNITS: dict[str, tuple[str, float]] = {}
for _kind, _table in {
    "length": {
        "mm": 0.001, "cm": 0.01, "m": 1, "km": 1000,
        "in": 0.0254, "inch": 0.0254, "inches": 0.0254,
        "ft": 0.3048, "feet": 0.3048, "foot": 0.3048,
        "yd": 0.9144, "yards": 0.9144, "mi": 1609.344, "mile": 1609.344, "miles": 1609.344,
    },
    "mass": {
        "mg": 0.001, "g": 1, "kg": 1000, "t": 1e6,
        "oz": 28.349523125, "lb": 453.59237, "lbs": 453.59237, "pounds": 453.59237,
    },
    "volume": {
        "ml": 0.001, "cl": 0.01, "l": 1, "liters": 1, "litres": 1,
        "gal": 3.785411784, "gallons": 3.785411784, "cup": 0.2365882365, "cups": 0.2365882365,
    },
    "time": {
        "s": 1, "sec": 1, "seconds": 1, "min": 60, "minutes": 60,
        "h": 3600, "hours": 3600, "days": 86400, "weeks": 604800,
    },
    "speed": {"m/s": 1, "km/h": 1 / 3.6, "kmh": 1 / 3.6, "kph": 1 / 3.6, "mph": 0.44704},
    "data": {
        "b": 1, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12,
        "kib": 2**10, "mib": 2**20, "gib": 2**30, "tib": 2**40,
    },
}.items():
    for _name, _factor in _table.items():
        _UNITS[_name] = (_kind, _factor)

_TO_CELSIUS = {
    "c": lambda v: v, "celsius": lambda v: v,
    "f": lambda v: (v - 32) / 1.8, "fahrenheit": lambda v: (v - 32) / 1.8,
    "k": lambda v: v - 273.15, "kelvin": lambda v: v - 273.15,
}
_FROM_CELSIUS = {
    "c": lambda v: v, "celsius": lambda v: v,
    "f": lambda v: v * 1.8 + 32, "fahrenheit": lambda v: v * 1.8 + 32,
    "k": lambda v: v + 273.15, "kelvin": lambda v: v + 273.15,
}


def _evaluate(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = node.value
    elif isinstance(node, ast.Name) and node.id.lower() in _CONSTANTS:
        value = _CONSTANTS[node.id.lower()]
    elif isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        value = _UNARY[type(node.op)](_evaluate(node.operand))
    elif isinstance(node, ast.BinOp):
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > _MAX_POWER:
                raise ValueError("exponent too large")
            value = float(left) ** right  # float, so that it cannot grow without bound
        elif type(node.op) in _BINARY:
            value = _BINARY[type(node.op)](left, right)
        else:
            raise ValueError("unsupported operator")
    elif (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id.lower() in _FUNCTIONS
        and len(node.args) == 1
        and not node.keywords
    ):
        value = _FUNCTIONS[node.func.id.lower()](_evaluate(node.args[0]))
    else:
        raise ValueError("unsupported expression")
    if isinstance(value, complex) or not abs(value) < _MAX_MAGNITUDE:
        raise ValueError("no usable result")
    return value


def format_number(value: float) -> str:
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.10g}"


def calculate(text: str) -> str | None:
    """The result of an arithmetic expression, or None if it is not one."""
    if len(text) > _MAX_LENGTH or not any(c.isdigit() for c in text):
        return None
    source = text.strip().rstrip("=").replace("×", "*").replace("÷", "/").replace("−", "-")
    source = _PERCENT_CHANGE.sub(r"(\1)*(1\2\3/100)", source)
    source = _PERCENT_OF.sub(r"(\1/100)*", source.replace("^", "**"))
    source = _PERCENT.sub(r"(\1/100)", source)
    try:
        tree = ast.parse(source.strip(), mode="eval").body
        if not isinstance(tree, (ast.BinOp, ast.Call)):
            return None  # a bare number is a search, not a sum
        return format_number(_evaluate(tree))
    except (ValueError, SyntaxError, ArithmeticError, TypeError, RecursionError, MemoryError):
        return None


def convert(text: str) -> str | None:
    """The result of a conversion such as ``10 km in mi``, or None."""
    match = _CONVERSION.match(text)
    if match is None:
        return None
    value, source, target = float(match[1]), match[2].lower(), match[3].lower()
    if source in _TO_CELSIUS and target in _FROM_CELSIUS:
        result = _FROM_CELSIUS[target](_TO_CELSIUS[source](value))
        symbol = target[0].upper()
        return f"{format_number(round(result, 2))} {'' if symbol == 'K' else '°'}{symbol}"
    if source not in _UNITS or target not in _UNITS or _UNITS[source][0] != _UNITS[target][0]:
        return None
    result = value * _UNITS[source][1] / _UNITS[target][1]
    return f"{result:.6g} {match[3]}" if abs(result) < 1e6 else f"{format_number(result)} {match[3]}"


def answer(text: str) -> str | None:
    return convert(text) or calculate(text)
