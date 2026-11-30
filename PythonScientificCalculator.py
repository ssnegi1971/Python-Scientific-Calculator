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
import base64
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

# The window icon (a 64x64 PNG), so the titlebar and taskbar show a calculator
# even when this runs as a frozen .exe. --icon only sets the file icon.
ICON_PNG_B64 = (
    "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"
)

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
        self._apply_window_icon()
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

    def _apply_window_icon(self) -> None:
        """Titlebar / taskbar icon, embedded so a frozen exe keeps it too."""
        try:
            raw = base64.b64decode(ICON_PNG_B64)
            self._icon_photo = tk.PhotoImage(data=raw)
            self.iconphoto(True, self._icon_photo)
        except Exception:
            pass        # an old Tk without PNG support keeps the default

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
