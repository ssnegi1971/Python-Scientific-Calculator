#!/usr/bin/env python3
"""
scientific_calculator.py - a scientific calculator with a Tkinter interface.

    python scientific_calculator.py                 # open the calculator
    python scientific_calculator.py --eval "2+3*4"  # one-shot, prints the answer
    python scientific_calculator.py --eval "sin(30)" --degrees

Features
    * + - * / // mod, powers (^ or **), parentheses, unary minus
    * sin cos tan and their inverses, sinh cosh tanh, log10, ln, exp,
      sqrt, cbrt, absolute, factorial (!), squares
    * pi, e, tau, Ans (last result) and a memory register (MC MR M+ M-)
    * degree / radian toggle
    * history list - click an entry to load it back
    * keyboard entry as well as buttons; Enter evaluates, Esc clears

Safety
    Expressions are parsed with ast and evaluated by walking a whitelist of
    node types. Nothing is passed to eval(), so a pasted expression cannot
    import modules, touch the filesystem or reach into objects.

Standard library only: tkinter. No third-party packages.
"""

from __future__ import annotations

import argparse
import ast
import math
import re
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

APP_NAME = "Scientific Calculator"
MAX_FACTORIAL = 1000
MAX_INT_BITS = 20000          # refuse absurdly large integers (10**100000 etc.)
HISTORY_LIMIT = 30

# Characters a user may type, mapped to plain Python operators.
NORMALISE = {
    "^": "**",
    "\u00d7": "*",            # ×
    "\u00f7": "/",            # ÷
    "\u2212": "-",            # −
    "\u03c0": "pi",           # π
    "\u221a": "sqrt",         # √
    "\u2026": "",
    ",": ",",
}

CONSTANTS = ("pi", "e", "tau", "ans", "mem")
FUNCTION_NAMES = ("sin", "cos", "tan", "asin", "acos", "atan",
                  "sinh", "cosh", "tanh", "log", "ln", "exp",
                  "sqrt", "cbrt", "abs", "fact")
ALL_NAMES = sorted(set(CONSTANTS) | set(FUNCTION_NAMES), key=len, reverse=True)


class CalcError(Exception):
    """Anything the user should see as a message rather than a traceback."""


# --------------------------------------------------------------------------- #
# Expression engine (pure - no Tk, so it can be tested directly)
# --------------------------------------------------------------------------- #
def factorial(value) -> int:
    if value != int(value):
        raise CalcError("Factorial needs a whole number.")
    n = int(value)
    if n < 0:
        raise CalcError("Factorial needs a number of 0 or more.")
    if n > MAX_FACTORIAL:
        raise CalcError(f"Factorial is limited to {MAX_FACTORIAL}.")
    return math.factorial(n)


def _cbrt(value: float) -> float:
    return math.copysign(abs(value) ** (1.0 / 3.0), value)


def build_environment(degrees: bool, ans: float, memory: float) -> dict:
    """Functions and constants available to an expression."""
    to_rad = math.radians if degrees else (lambda x: x)
    from_rad = math.degrees if degrees else (lambda x: x)
    return {
        "sin": lambda x: math.sin(to_rad(x)),
        "cos": lambda x: math.cos(to_rad(x)),
        "tan": lambda x: math.tan(to_rad(x)),
        "asin": lambda x: from_rad(math.asin(x)),
        "acos": lambda x: from_rad(math.acos(x)),
        "atan": lambda x: from_rad(math.atan(x)),
        "sinh": math.sinh,
        "cosh": math.cosh,
        "tanh": math.tanh,
        "log": math.log10,
        "ln": math.log,
        "exp": math.exp,
        "sqrt": math.sqrt,
        "cbrt": _cbrt,
        "abs": abs,
        "fact": factorial,
        "pi": math.pi,
        "e": math.e,
        "tau": math.tau,
        "ans": ans,
        "mem": memory,
    }


def _expand_factorials(text: str) -> str:
    """Turn '5!' and '(2+3)!' into fact(5) / fact(2+3)."""
    while True:
        index = text.find("!")
        if index == -1:
            return text
        end = index
        j = index - 1
        while j >= 0 and text[j] == " ":
            j -= 1
        if j < 0:
            raise CalcError("'!' needs a number or bracket before it.")
        if text[j] == ")":
            depth = 0
            start = None
            for k in range(j, -1, -1):
                if text[k] == ")":
                    depth += 1
                elif text[k] == "(":
                    depth -= 1
                    if depth == 0:
                        start = k
                        break
            if start is None:
                raise CalcError("Unbalanced brackets.")
            # sqrt(4)! must become fact(sqrt(4)), not sqrtfact((4))
            while start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
                start -= 1
        else:
            start = j
            while start >= 0 and (text[start].isdigit() or text[start] == "."):
                start -= 1
            start += 1
            if start > j:
                raise CalcError("'!' needs a number or bracket before it.")
        operand = text[start:j + 1]
        text = text[:start] + f"fact({operand})" + text[end + 1:]


def _insert_implicit_products(text: str) -> str:
    """Allow '2pi', '3(4+1)' and ')(' the way a calculator would."""
    names = "|".join(ALL_NAMES)
    text = text.replace(")(", ")*(")
    text = text.replace(") (", ")*(")
    out = []
    i = 0
    while i < len(text):
        out.append(text[i])
        i += 1
    text = "".join(out)
    # digit or ')' followed by a known name  ->  insert '*'
    text = re.sub(rf"(?<=[0-9)])\s*({names})\b", r"*\1", text)
    # digit followed by a bracket: 3(4+1) -> 3*(4+1)
    text = re.sub(r"(?<=[0-9])\s*\((?![0-9]*\))", " *(", text)
    return text


def normalise(expression: str) -> str:
    text = expression.strip()
    if not text:
        raise CalcError("Nothing to calculate.")
    for symbol, replacement in NORMALISE.items():
        text = text.replace(symbol, replacement)
    text = re.sub(r"\bmod\b", "%", text)        # 'mod' is friendlier than '%'
    text = _expand_factorials(text)
    text = _insert_implicit_products(text)
    return text


ALLOWED_BINARY = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv,
                  ast.Mod, ast.Pow)
ALLOWED_UNARY = (ast.UAdd, ast.USub)


def _apply_binary(op, left, right):
    if isinstance(op, ast.Div) or isinstance(op, ast.FloorDiv):
        if right == 0:
            raise CalcError("Cannot divide by zero.")
    if isinstance(op, ast.Mod):
        if right == 0:
            raise CalcError("Cannot take a remainder of zero.")
    if isinstance(op, ast.Pow):
        if isinstance(right, (int, float)) and abs(right) > 10000:
            raise CalcError("That exponent is too large.")
        if left == 0 and right < 0:
            raise CalcError("Cannot raise zero to a negative power.")
    result = {
        ast.Add: lambda: left + right,
        ast.Sub: lambda: left - right,
        ast.Mult: lambda: left * right,
        ast.Div: lambda: left / right,
        ast.FloorDiv: lambda: left // right,
        ast.Mod: lambda: left % right,
        ast.Pow: lambda: left ** right,
    }[type(op)]()
    if isinstance(result, int) and result.bit_length() > MAX_INT_BITS:
        raise CalcError("That number is too large to handle.")
    if isinstance(result, float) and (math.isinf(result) or math.isnan(result)):
        raise CalcError("Result is out of range.")
    return result


def _eval_node(node, env):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, env)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise CalcError("Only numbers are allowed.")
        return node.value
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        raise CalcError(f"Unknown name: {node.id}")
    if isinstance(node, ast.BinOp):
        if not isinstance(node.op, ALLOWED_BINARY):
            raise CalcError("That operator isn't supported.")
        return _apply_binary(node.op, _eval_node(node.left, env),
                             _eval_node(node.right, env))
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, ALLOWED_UNARY):
            raise CalcError("That operator isn't supported.")
        value = _eval_node(node.operand, env)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise CalcError("Only the built-in functions can be called.")
        name = node.func.id
        if name not in FUNCTION_NAMES:
            raise CalcError(f"Unknown function: {name}")
        if node.keywords:
            raise CalcError("Functions take plain arguments only.")
        args = [_eval_node(arg, env) for arg in node.args]
        if len(args) != 1:
            raise CalcError(f"{name}() takes exactly one argument.")
        try:
            return env[name](args[0])
        except CalcError:
            raise
        except (ValueError, OverflowError) as exc:
            raise CalcError(f"{name}() cannot do that: {exc}") from None
        except ZeroDivisionError:
            raise CalcError("Cannot divide by zero.") from None
    raise CalcError("That expression isn't allowed.")


def evaluate(expression: str, degrees: bool = False, ans: float = 0.0,
             memory: float = 0.0) -> float:
    """Evaluate a calculator expression and return a number."""
    text = normalise(expression)
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as exc:
        raise CalcError(f"Can't read that expression ({exc.msg}).") from None
    env = build_environment(degrees, ans, memory)
    try:
        result = _eval_node(tree, env)
    except CalcError:
        raise
    except ZeroDivisionError:
        raise CalcError("Cannot divide by zero.") from None
    except OverflowError:
        raise CalcError("Result is out of range.") from None
    except (ValueError, TypeError) as exc:
        raise CalcError(f"Can't calculate that: {exc}") from None
    if isinstance(result, float) and (math.isinf(result) or math.isnan(result)):
        raise CalcError("Result is out of range.")
    return result


def format_number(value) -> str:
    """Readable output: 12 rather than 12.0, but keep small numbers precise."""
    if isinstance(value, int):
        return str(value)
    if value == 0:
        return "0"
    if abs(value) >= 1e16 or (abs(value) < 1e-10):
        return f"{value:.10g}"
    if float(value).is_integer() and abs(value) < 1e16:
        return str(int(value))
    text = f"{value:.12g}"
    return text


# --------------------------------------------------------------------------- #
# Interface
# --------------------------------------------------------------------------- #
class Calculator(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.minsize(430, 520)
        self.resizable(True, True)

        self.degrees = True
        self.ans = 0.0
        self.memory = 0.0
        self.history: list[str] = []
        self._fresh = True           # next digit starts a new expression

        base = tkfont.nametofont("TkFixedFont").actual()
        self.display_font = tkfont.Font(family=base["family"], size=20)
        self.small_font = tkfont.Font(family=base["family"], size=11)

        self._build()
        self._bind_keys()
        self.update_idletasks()

    # -- layout ------------------------------------------------------------ #
    def _build(self) -> None:
        outer = ttk.Frame(self, padding=10)
        outer.pack(fill="both", expand=True)

        # display
        display = ttk.Frame(outer)
        display.pack(fill="x")
        self.expression = tk.StringVar(value="")
        self.entry = ttk.Entry(display, textvariable=self.expression,
                               font=self.display_font, justify="right")
        self.entry.pack(fill="x", ipady=8)
        self.result_var = tk.StringVar(value="0")
        ttk.Label(display, textvariable=self.result_var, anchor="e",
                  font=self.small_font, foreground="#0b6b2f").pack(fill="x", pady=(4, 0))
        self.status_var = tk.StringVar(value="degrees")
        ttk.Label(display, textvariable=self.status_var, anchor="w",
                  foreground="#6b7280", font=self.small_font).pack(fill="x")

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True, pady=(8, 0))

        keypad = ttk.Frame(body)
        keypad.pack(side="left", fill="both", expand=True)

        side = ttk.Frame(body)
        side.pack(side="right", fill="y", padx=(8, 0))
        ttk.Label(side, text="History", foreground="#6b7280",
                  font=self.small_font).pack(anchor="w")
        self.history_box = tk.Listbox(side, width=22, height=14, activestyle="none",
                                      exportselection=False, borderwidth=1,
                                      relief="solid", highlightthickness=0)
        self.history_box.pack(fill="both", expand=True)
        self.history_box.bind("<Double-Button-1>", self.on_history_pick)
        ttk.Button(side, text="Clear history",
                   command=self.clear_history).pack(fill="x", pady=(4, 0))

        # 6 columns of keys
        for col in range(6):
            keypad.columnconfigure(col, weight=1, uniform="key")
        layout = [
            [("DEG", self.toggle_degrees), ("C", self.clear_all),
             ("CE", self.clear_entry), ("\u232b", self.backspace),
             ("(", lambda: self.insert("(")), (")", lambda: self.insert(")"))],
            [("sin", lambda: self.insert("sin(")), ("cos", lambda: self.insert("cos(")),
             ("tan", lambda: self.insert("tan(")), ("\u03c0", lambda: self.insert("pi")),
             ("e", lambda: self.insert("e")), ("\u00f7", lambda: self.insert("/"))],
            [("log", lambda: self.insert("log(")), ("ln", lambda: self.insert("ln(")),
             ("exp", lambda: self.insert("exp(")), ("\u221a", lambda: self.insert("sqrt(")),
             ("!", lambda: self.insert("!")), ("\u00d7", lambda: self.insert("*"))],
            [("x\u00b2", lambda: self.insert("^2")), ("x^y", lambda: self.insert("^")),
             ("mod", lambda: self.insert(" mod ")), ("Ans", self.insert_ans),
             ("\u00b1", self.negate), ("\u2212", lambda: self.insert("-"))],
            [("7", lambda: self.insert("7")), ("8", lambda: self.insert("8")),
             ("9", lambda: self.insert("9")), ("MC", self.memory_clear),
             ("MR", self.memory_recall), ("+", lambda: self.insert("+"))],
            [("4", lambda: self.insert("4")), ("5", lambda: self.insert("5")),
             ("6", lambda: self.insert("6")), ("M+", self.memory_add),
             ("M\u2212", self.memory_sub), ("=", self.equals)],
            [("1", lambda: self.insert("1")), ("2", lambda: self.insert("2")),
             ("3", lambda: self.insert("3")), ("0", lambda: self.insert("0")),
             (".", lambda: self.insert(".")), ("Copy", self.copy_result)],
        ]
        for r, row in enumerate(layout):
            for c, (label, command) in enumerate(row):
                if command is None:
                    continue
                button = ttk.Button(keypad, text=label, command=command)
                button.grid(row=r, column=c, sticky="nsew", padx=2, pady=2, ipady=6)
    def _bind_keys(self) -> None:
        self.entry.bind("<Return>", lambda e: self.equals())
        self.entry.bind("<KP_Enter>", lambda e: self.equals())
        self.entry.bind("<Escape>", lambda e: self.clear_all())
        self.bind("<Escape>", lambda e: self.clear_all())

    # -- entry helpers ------------------------------------------------------ #
    def insert(self, text: str) -> None:
        if self._fresh and (text[:1].isdigit() or text == "."):
            self.expression.set("")
        self._fresh = False
        self.expression.set(self.expression.get() + text)
        self.entry.icursor("end")
        self.entry.focus_set()

    def insert_ans(self) -> None:
        self.insert(format_number(self.ans))

    def negate(self) -> None:
        current = self.expression.get().strip()
        if current.startswith("-"):
            self.expression.set(current[1:])
        elif current:
            self.expression.set("-" + current)
        self._fresh = False

    def backspace(self) -> None:
        self.expression.set(self.expression.get()[:-1])

    def clear_entry(self) -> None:
        self.expression.set("")
        self.result_var.set("0")
        self._fresh = True

    def clear_all(self) -> None:
        self.clear_entry()
        self.status_var.set("degrees" if self.degrees else "radians")

    def toggle_degrees(self) -> None:
        self.degrees = not self.degrees
        self.status_var.set("degrees" if self.degrees else "radians")
        if self.expression.get().strip():
            self.equals()

    # -- memory ------------------------------------------------------------- #
    def memory_clear(self) -> None:
        self.memory = 0.0
        self.result_var.set("memory cleared")

    def memory_recall(self) -> None:
        self.insert(format_number(self.memory))

    def memory_add(self) -> None:
        self.memory += self._current_value()
        self.result_var.set(f"memory = {format_number(self.memory)}")

    def memory_sub(self) -> None:
        self.memory -= self._current_value()
        self.result_var.set(f"memory = {format_number(self.memory)}")

    def _current_value(self) -> float:
        text = self.expression.get().strip()
        if not text:
            return self.ans
        try:
            return float(evaluate(text, self.degrees, self.ans, self.memory))
        except CalcError:
            return self.ans

    # -- evaluation --------------------------------------------------------- #
    def equals(self) -> None:
        text = self.expression.get().strip()
        if not text:
            return
        try:
            value = evaluate(text, self.degrees, self.ans, self.memory)
        except CalcError as exc:
            self.result_var.set(str(exc))
            return
        shown = format_number(value)
        self.ans = float(value) if isinstance(value, (int, float)) else self.ans
        self.result_var.set(f"= {shown}")
        self.history.append(f"{text} = {shown}")
        self.history_box.insert("end", self.history[-1])
        self.history_box.see("end")
        if len(self.history) > HISTORY_LIMIT:
            self.history.pop(0)
            self.history_box.delete(0)
        self.expression.set(shown)
        self._fresh = True
        self.entry.icursor("end")

    def copy_result(self) -> None:
        """Put the current value on the clipboard."""
        value = self.expression.get().strip() or self.result_var.get().lstrip("= ")
        self.clipboard_clear()
        self.clipboard_append(value)
        self.result_var.set(f"copied {value}")

    # -- history ------------------------------------------------------------ #
    def on_history_pick(self, event=None) -> None:
        selection = self.history_box.curselection()
        if not selection:
            return
        entry = self.history_box.get(selection[0])
        expression = entry.split(" = ")[0]
        self.expression.set(expression)
        self._fresh = False
        self.entry.icursor("end")

    def clear_history(self) -> None:
        self.history.clear()
        self.history_box.delete(0, "end")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scientific calculator")
    parser.add_argument("--eval", metavar="EXPRESSION",
                        help="evaluate an expression and print the answer")
    parser.add_argument("--degrees", action="store_true",
                        help="use degrees for trigonometry (default for --eval: radians)")
    parser.add_argument("--radians", action="store_true", help="use radians")
    args = parser.parse_args(argv)

    if args.eval:
        degrees = args.degrees and not args.radians
        try:
            value = evaluate(args.eval, degrees=degrees)
        except CalcError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(format_number(value))
        return 0

    app = Calculator()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
