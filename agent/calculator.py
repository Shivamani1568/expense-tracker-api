"""Safe calculator tool: does maths so the AI never guesses numbers.

Only numbers, + - * / % ** and brackets are allowed.
Anything else (names, functions, imports) is rejected.
"""
import ast
import operator

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub,
    ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}
MAX_EXPRESSION_LENGTH = 200


def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
            and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 10:
            raise ValueError("Power is too large.")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("Only numbers and + - * / % ** ( ) are allowed.")


def calculate(expression):
    """Return {"ok": True, "result": number} or {"ok": False, "error": reason}."""
    if not isinstance(expression, str) or not expression.strip():
        return {"ok": False, "error": "Expression is empty."}
    if len(expression) > MAX_EXPRESSION_LENGTH:
        return {"ok": False, "error": "Expression is too long."}
    try:
        tree = ast.parse(expression.replace("₹", "").replace(",", ""), mode="eval")
        value = _eval(tree.body)
    except ZeroDivisionError:
        return {"ok": False, "error": "Cannot divide by zero."}
    except (SyntaxError, ValueError, TypeError) as e:
        return {"ok": False, "error": str(e) or "Could not read the expression."}
    return {"ok": True, "result": round(value, 2)}
