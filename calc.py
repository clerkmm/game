"""Safe calculator: 40+30, (10+5)*3, 200*10%, 2^8, 100/4, 5x6 ... no eval()."""
import ast
import operator
import re
from decimal import Decimal, DivisionByZero, InvalidOperation, getcontext

getcontext().prec = 40
MAX = Decimal("1e30")

BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Pow: operator.pow}
ALLOWED = re.compile(r"[\d\s+\-*/().]+")
DATE_LIKE = re.compile(r"^\d{1,4}\s*[/-]\s*\d{1,2}\s*[/-]\s*\d{1,4}$")


class CalcError(Exception):
    pass


def normalize(text):
    t = text.strip()
    t = t.replace("×", "*").replace("÷", "/").replace("−", "-").replace("–", "-").replace("^", "**")
    t = re.sub(r"(?<=[\d)])\s*[xX]\s*(?=[\d(])", "*", t)          # 5x6 -> 5*6
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)                      # 1,500 -> 1500
    t = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", t)             # 10% -> (10/100)
    return t


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return Decimal(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _eval(node.operand)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and type(node.op) in BIN:
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow):
            if b != b.to_integral_value() or abs(b) > 100 or abs(a) > MAX:
                raise CalcError("Number too big")
        r = BIN[type(node.op)](a, b)
        if abs(r) > MAX:
            raise CalcError("Number too big")
        return r
    raise ValueError("not math")


def try_calc(text):
    """Return (clean expression, Decimal result) if text is a calculation.
    Return None if it is not (normal chat). Raise CalcError for real problems."""
    if not text or len(text) > 200:
        return None
    t = normalize(text)
    if not ALLOWED.fullmatch(t) or not re.search(r"\d", t) or DATE_LIKE.match(text.strip()):
        return None
    try:
        tree = ast.parse(t, mode="eval")
    except (SyntaxError, ValueError, RecursionError):
        return None
    if not any(isinstance(n, ast.BinOp) for n in ast.walk(tree)):
        return None                                                # just a number like "80" or "-5"
    try:
        value = _eval(tree)
    except (DivisionByZero, ZeroDivisionError):
        raise CalcError("Cannot divide by zero")
    except InvalidOperation:
        raise CalcError("Cannot calculate that")
    except ValueError:
        return None
    except RecursionError:
        return None
    shown = re.sub(r"\s+", "", text.strip().replace("**", "^"))
    return shown, value


def fmt(d):
    d = d.quantize(Decimal("1e-8")) if d != d.to_integral_value() else d
    s = f"{d:f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s
