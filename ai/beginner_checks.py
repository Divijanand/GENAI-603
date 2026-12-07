"""A few runtime mistakes beginners make that Ruff does not report.

Each check is deliberately narrow: it only speaks when the mistake is visible in
the code itself, because a wrong warning confuses a beginner more than silence.
"""
import ast

from database.taxonomy import categorize


def _issue(rule, node, message):
    return {"source": "AST", "type": rule, "category": categorize(rule),
            "line": node.lineno, "message": message}


def _names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _endless_loop(loop):
    """A while loop with no way out and nothing that changes its condition."""
    inside = [n for statement in loop.body for n in ast.walk(statement)]
    if any(isinstance(n, (ast.Break, ast.Return, ast.Raise, ast.Yield, ast.YieldFrom,
                          ast.Await)) for n in inside):
        return False
    calls = [n for n in inside if isinstance(n, ast.Call)]
    if any(isinstance(c.func, ast.Name) and c.func.id in ("exit", "quit") or
           isinstance(c.func, ast.Attribute) and c.func.attr in ("exit", "_exit")
           for c in calls):
        return False
    if isinstance(loop.test, ast.Constant):
        return bool(loop.test.value)
    # Only plain comparisons of names and numbers; a call or attribute may change.
    if any(isinstance(n, (ast.Call, ast.Attribute, ast.Subscript)) for n in ast.walk(loop.test)):
        return False
    watched = _names(loop.test)
    if any(isinstance(n, (ast.Global, ast.Nonlocal)) for n in inside):
        return False
    for node in inside:
        if isinstance(node, ast.Name) and node.id in watched and not isinstance(node.ctx, ast.Load):
            return False
        # a list or set in the condition can be changed by a method or passed to a function
        if isinstance(node, ast.Call):
            used = _names(node.func) if isinstance(node.func, ast.Attribute) else set()
            for argument in node.args:
                used |= _names(argument) if not _is_print(node) else set()
            if used & watched:
                return False
        if isinstance(node, (ast.Subscript, ast.Attribute)) and \
                not isinstance(node.ctx, ast.Load) and _names(node) & watched:
            return False
    # A function called in the loop might change a global.
    return bool(watched) and all(_is_print(c) for c in calls)


def _is_print(call):
    return isinstance(call.func, ast.Name) and call.func.id == "print"


def _past_the_end(loop):
    """for i in range(len(x) + 1): ... x[i]"""
    call = loop.iter
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
            and call.func.id == "range" and call.args and isinstance(loop.target, ast.Name)):
        return None
    stop = call.args[1] if len(call.args) > 1 else call.args[0]
    if not (isinstance(stop, ast.BinOp) and isinstance(stop.op, ast.Add)
            and isinstance(stop.right, ast.Constant) and stop.right.value == 1
            and isinstance(stop.left, ast.Call) and isinstance(stop.left.func, ast.Name)
            and stop.left.func.id == "len" and stop.left.args
            and isinstance(stop.left.args[0], ast.Name)):
        return None
    name = stop.left.args[0].id
    for node in (n for statement in loop.body for n in ast.walk(statement)):
        if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)
                and node.value.id == name and isinstance(node.slice, ast.Name)
                and node.slice.id == loop.target.id):
            return name
    return None


def _kind(value):
    if isinstance(value, ast.JoinedStr):
        return "text"
    if isinstance(value, ast.Constant):
        if isinstance(value.value, str):
            return "text"
        if type(value.value) in (int, float):
            return "number"
    return None


def _known_kinds(tree):
    """Names that are only ever assigned one kind of literal, anywhere."""
    kinds, spoiled, literal_targets = {}, set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _kind(node.value):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    literal_targets.add(id(target))
                    kinds.setdefault(target.id, set()).add(_kind(node.value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load) \
                and id(node) not in literal_targets:
            spoiled.add(node.id)
        if isinstance(node, ast.arg):
            spoiled.add(node.arg)
    return {k: next(iter(v)) for k, v in kinds.items() if len(v) == 1 and k not in spoiled}


def beginner_checks(code):
    """Findings in the same shape as the other analyzers. Empty if code will not parse."""
    try:
        tree = ast.parse(code)
        nodes = list(ast.walk(tree))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    known = _known_kinds(tree)

    def kind(node):
        return known.get(node.id) if isinstance(node, ast.Name) else _kind(node)

    issues = []
    for node in nodes:
        if isinstance(node, ast.While) and _endless_loop(node):
            issues.append(_issue("CM001", node, "this `while` loop never ends"))
        elif isinstance(node, ast.For) and (name := _past_the_end(node)):
            issues.append(_issue("CM002", node,
                                 f"loop goes past the last item of `{name}`"))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) \
                and {kind(node.left), kind(node.right)} == {"text", "number"}:
            issues.append(_issue("CM003", node, "cannot add text and a number"))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) \
                and kind(node.left) != "text" and isinstance(node.right, ast.Constant) \
                and node.right.value == 0:
            issues.append(_issue("CM004", node, "division by zero"))
    return issues + _thrown_away(nodes)


def _thrown_away(nodes):
    """A line like `a + b` that works something out and does nothing with it."""
    return [_issue("CM005", node, "this line calculates a value and then throws it away")
            for node in nodes
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.BinOp)]
