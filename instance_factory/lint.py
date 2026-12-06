"""Static checks for run-time errors that generated generators make often.

Each rule is precise on purpose: on 238 generators accepted in benchmarks, all rules together
flagged two, and both were real (code paths not reached at the default profile used an unimported
module or put tuples in the data). The checks run before any compute job; a finding goes to the
author as a static fix, which costs neither a repair attempt nor a job.
Measured on the failed attempts of the same benchmarks: undefined names caught 13 of 17
NameErrors, tuples reaching the returned data 13 of 16 plain-JSON failures, calls of ``.size()``
5 of 7 expression-size errors, and misuse of ``random.Random`` 3 of 3.
"""
from __future__ import annotations

import ast
import builtins
import random
import re
import symtable

from .parameters import reserved

RANDOM_METHODS = frozenset(name for name in dir(random.Random()) if not name.startswith("_"))
RANDOM_MODULE = frozenset(name for name in dir(random) if not name.startswith("_"))


def _function(tree: ast.Module, name: str) -> ast.FunctionDef | None:
    return next((node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name), None)


def undefined_names(code: str, tree: ast.Module) -> list[str]:
    """Names read somewhere but never imported, defined or assigned: a NameError when that line runs."""
    defined = set(dir(builtins))
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            defined.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for target in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                defined.update(item.id for item in ast.walk(target) if isinstance(item, ast.Name))
    missing: set[str] = set()

    def visit(table) -> None:
        for symbol in table.get_symbols():
            if (symbol.is_referenced() and symbol.is_global() and not symbol.is_assigned()
                    and symbol.get_name() not in defined):
                missing.add(symbol.get_name())
        for child in table.get_children():
            visit(child)

    visit(symtable.symtable(code, "generator.py", "exec"))
    return sorted(missing)


def random_misuse(tree: ast.Module) -> list[str]:
    """Attributes that ``random.Random`` instances and the ``random`` module do not have (e.g. poisson)."""
    found = []
    for function in (node for node in tree.body if isinstance(node, ast.FunctionDef)):
        generators = set()
        for node in ast.walk(function):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                call = node.value.func
                if ((isinstance(call, ast.Attribute) and call.attr == "Random" and isinstance(call.value, ast.Name)
                     and call.value.id == "random") or (isinstance(call, ast.Name) and call.id == "Random")):
                    generators.update(target.id for target in node.targets if isinstance(target, ast.Name))
        for node in ast.walk(function):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                if node.value.id in generators and node.attr not in RANDOM_METHODS:
                    found.append(f"{node.value.id}.{node.attr} (line {node.lineno})")
                elif node.value.id == "random" and node.attr not in RANDOM_MODULE and node.attr != "Random":
                    found.append(f"random.{node.attr} (line {node.lineno})")
    return found


def size_calls(tree: ast.Module) -> list[int]:
    """``x.size()``: PySCIPOpt expressions have no size(); a numpy array's size is not callable."""
    return [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "size" and not node.args and not node.keywords]


VARIABLE_SETTERS = frozenset({"setLb", "setUb", "setLB", "setUB", "setBounds", "setObj", "setVtype"})


def variable_setters(tree: ast.Module) -> list[str]:
    """``x.setLb(...)`` and similar: PySCIPOpt variables have no setters; the model changes bounds and objectives."""
    return [f"{node.func.attr} (line {node.lineno})" for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in VARIABLE_SETTERS]


def _paired(iterable) -> bool:
    return (isinstance(iterable, ast.Call) and isinstance(iterable.func, ast.Name)
            and iterable.func.id in {"zip", "enumerate"})


def _tuple_flow(function: ast.FunctionDef):
    """Which names hold a tuple, and which hold containers with tuple elements or tuple keys.

    Statements are read in source order, so a container rebound without tuples
    (``pairs = [list(p) for p in pairs]``) stops holding them. A comprehension's variables
    belong to that comprehension, and a name counts as a tuple only when every binding of it
    is one (``for a in arcs`` and ``for a in range(m)`` in one function leave ``a`` unknown).
    """
    tuple_bound: set[str] = set()
    plain_bound: set[str] = {argument.arg for argument in function.args.args}
    holding: set[str] = set()

    def is_tuple(node, local=None) -> bool:
        if isinstance(node, ast.Name):
            if local and node.id in local:
                return local[node.id]
            return node.id in tuple_bound and node.id not in plain_bound
        return isinstance(node, ast.Tuple) or (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                                               and node.func.id == "tuple")

    def scope(comprehension, local):
        inner = dict(local or {})
        for generator in comprehension.generators:
            names = [node.id for node in ast.walk(generator.target) if isinstance(node, ast.Name)]
            tupled = (isinstance(generator.target, ast.Name) and not _paired(generator.iter)
                      and holds(generator.iter, inner))
            inner.update({name: tupled for name in names})
        return inner

    def holds(node, local=None) -> bool:
        if isinstance(node, ast.Name):
            return not (local and node.id in local) and node.id in holding
        if isinstance(node, (ast.List, ast.Set)):
            return any(is_tuple(item, local) or holds(item, local) for item in node.elts)
        if isinstance(node, ast.Dict):
            return (any(key is not None and is_tuple(key, local) for key in node.keys)
                    or any(is_tuple(value, local) or holds(value, local) for value in node.values))
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            inner = scope(node, local)
            return is_tuple(node.elt, inner) or holds(node.elt, inner)
        if isinstance(node, ast.DictComp):
            inner = scope(node, local)
            return is_tuple(node.key, inner) or is_tuple(node.value, inner) or holds(node.value, inner)
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            return holds(node.value, local)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in {"zip", "enumerate"}:
                return True
            if node.func.id in {"list", "sorted", "set", "dict", "reversed"} and node.args:
                return holds(node.args[0], local)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "items":
                return True
            if node.func.attr in {"fromkeys", "sample", "choices"} and node.args:
                return holds(node.args[0], local)
            if node.func.attr in {"copy", "keys"}:
                return holds(node.func.value, local)
        return False

    def bind(name: str, value) -> None:
        (tuple_bound if is_tuple(value) else plain_bound).add(name)
        (holding.add if holds(value) else holding.discard)(name)

    events = sorted((node for node in ast.walk(function)
                     if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.For, ast.Call))),
                    key=lambda node: (node.lineno, node.col_offset))
    for _ in range(2):  # the second pass sees every binding of each name
        holding.clear()
        for node in events:
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                for target in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                    if isinstance(target, ast.Name):
                        bind(target.id, node.value)
                    elif isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
                        if is_tuple(target.slice) or is_tuple(node.value) or holds(node.value):
                            holding.add(target.value.id)
                    else:
                        plain_bound.update(item.id for item in ast.walk(target) if isinstance(item, ast.Name))
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                plain_bound.add(node.target.id)
                if holds(node.value):
                    holding.add(node.target.id)
            elif isinstance(node, ast.For):
                if isinstance(node.target, ast.Name) and holds(node.iter) and not _paired(node.iter):
                    tuple_bound.add(node.target.id)
                else:
                    plain_bound.update(item.id for item in ast.walk(node.target) if isinstance(item, ast.Name))
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                  and isinstance(node.func.value, ast.Name) and node.args):
                if node.func.attr in {"append", "add", "insert"} and (is_tuple(node.args[-1]) or holds(node.args[-1])):
                    holding.add(node.func.value.id)
                elif node.func.attr == "extend" and holds(node.args[0]):
                    holding.add(node.func.value.id)
    return is_tuple, holds


def _returned(function: ast.FunctionDef) -> list:
    return [node.value for node in ast.walk(function) if isinstance(node, ast.Return) and node.value is not None]


def tuple_data(tree: ast.Module) -> list[str]:
    """Data entries that generate_data returns with tuples inside (as values or dict keys)."""
    function = _function(tree, "generate_data")
    if function is None:
        return []
    is_tuple, holds = _tuple_flow(function)
    found = []
    for value in _returned(function):
        if isinstance(value, ast.Dict):
            found += [repr(key.value) if isinstance(key, ast.Constant) else "?" for key, item in zip(value.keys, value.values)
                      if is_tuple(item) or holds(item)]
        elif isinstance(value, ast.Name) and holds(value):
            found.append(value.id)
    return found


def integer_keys(tree: ast.Module) -> list[str]:
    """Returned data entries built as {i: ... for i in range(...)}: JSON object keys become strings."""
    function = _function(tree, "generate_data")
    if function is None:
        return []

    def ranged(comprehension) -> set[str]:
        return {generator.target.id for generator in comprehension.generators
                if isinstance(generator.target, ast.Name) and isinstance(generator.iter, ast.Call)
                and isinstance(generator.iter.func, ast.Name) and generator.iter.func.id == "range"}

    def int_keyed(node) -> bool:
        return isinstance(node, ast.DictComp) and isinstance(node.key, ast.Name) and node.key.id in ranged(node)

    names = {target.id for node in ast.walk(function) if isinstance(node, ast.Assign) and int_keyed(node.value)
             for target in node.targets if isinstance(target, ast.Name)}
    found = []
    for value in _returned(function):
        if isinstance(value, ast.Dict):
            found += [repr(key.value) if isinstance(key, ast.Constant) else "?" for key, item in zip(value.keys, value.values)
                      if int_keyed(item) or (isinstance(item, ast.Name) and item.id in names)]
    return found


def tuple_indexing(tree: ast.Module) -> list[int]:
    """build_model lines that index the stored JSON data with a tuple, which it can never contain."""
    function = _function(tree, "build_model")
    if function is None or not function.args.args:
        return []
    data = function.args.args[0].arg

    def from_data(node) -> bool:
        while isinstance(node, ast.Subscript):
            node = node.value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get":
            node = node.func.value
            while isinstance(node, ast.Subscript):
                node = node.value
        return isinstance(node, ast.Name) and node.id == data

    derived, other = set(), set()
    for node in ast.walk(function):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    (derived if from_data(node.value) else other).add(target.id)
    derived -= other  # a name later rebound (for example to numpy.array(...)) is not plain JSON data
    return [node.lineno for node in ast.walk(function)
            if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Tuple)
            and not any(isinstance(item, ast.Slice) for item in node.slice.elts)
            and ((isinstance(node.value, ast.Name) and node.value.id in derived) or from_data(node.value))]


PROFILE_READERS = frozenset({"get", "pop", "setdefault"})


def _parents(function: ast.FunctionDef) -> dict:
    return {child: node for node in ast.walk(function) for child in ast.iter_child_nodes(node)}


def _direct_key(node: ast.Name, parents: dict):
    """(key expression, read node) for name[key] and name.get(key, ...); None for any other use of the name."""
    parent = parents.get(node)
    if isinstance(parent, ast.Subscript) and parent.value is node:
        return parent.slice, parent
    call = parents.get(parent)
    if (isinstance(parent, ast.Attribute) and parent.attr in PROFILE_READERS and isinstance(call, ast.Call)
            and call.func is parent and call.args):
        return call.args[0], call
    return None


def _keyed_reader(function: ast.FunctionDef, name: str, functions: dict, depth: int = 0) -> tuple[str, bool] | None:
    """(key parameter, guarded) when ``function`` uses ``name`` only as name[key] or name.get(key, ...) with one of
    its own parameters as the key, directly or through another such helper, as in get_param(profile, key, default)."""
    parameters = {arg.arg for arg in function.args.args}
    parents = _parents(function)
    keys, guarded = set(), False
    for node in ast.walk(function):
        if not (isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load)):
            continue
        parent = parents.get(node)
        if isinstance(parent, ast.Compare) and node in parent.comparators:
            key, guarded = parent.left, True
        elif _direct_key(node, parents) is not None:
            key, read = _direct_key(node, parents)
            guarded = guarded or isinstance(read, ast.Call)
        else:
            call = parent
            callee = functions.get(call.func.id) if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) else None
            if depth > 3 or callee is None or node not in call.args or call.args.index(node) >= len(callee.args.args):
                return None
            keyed = _keyed_reader(callee, callee.args.args[call.args.index(node)].arg, functions, depth + 1)
            if keyed is None:
                return None
            key, guarded = _argument(call, callee, keyed[0]), guarded or keyed[1]
        if not (isinstance(key, ast.Name) and key.id in parameters):
            return None
        keys.add(key.id)
    return (keys.pop(), guarded) if len(keys) == 1 else None


def _argument(call: ast.Call, function: ast.FunctionDef, parameter: str):
    """The expression ``call`` passes for ``parameter`` of ``function``."""
    index = [arg.arg for arg in function.args.args].index(parameter)
    if index < len(call.args):
        return call.args[index]
    return next((keyword.value for keyword in call.keywords if keyword.arg == parameter), None)


def profile_reads(tree: ast.Module) -> tuple[list[tuple[str, int, bool, bool]], bool]:
    """Constant-key reads of generate_data's profile argument: (key, line, used, guarded), and whether the profile
    escapes. A guarded read cannot fail on a missing key: profile.get(...) or a 'key' in profile test.

    The profile is followed through plain aliases and into module functions it is passed to; a call of a helper that
    reads the key it is given counts as a read of that key. A read is unused when
    it only feeds an assignment to a local name that its function never reads. Any other use of the profile
    (iteration, copying, a variable key, an unknown callee) makes it escape: which keys are read is then unknown.
    """
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    start = functions.get("generate_data")
    if start is None or len(start.args.args) < 2:
        return [], True
    reads, escaped, seen = [], False, set()
    pending = [(start, start.args.args[1].arg)]
    while pending:
        function, name = pending.pop()
        if (function.name, name) in seen:
            continue
        seen.add((function.name, name))
        parents = _parents(function)
        names = {name}
        for _ in range(3):
            names |= {target.id for node in ast.walk(function) if isinstance(node, ast.Assign)
                      and isinstance(node.value, ast.Name) and node.value.id in names
                      for target in node.targets if isinstance(target, ast.Name)}
        loaded = {node.id for node in ast.walk(function) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)}

        def used(node) -> bool:
            """False when the value only reaches a local name that this function never reads."""
            while node in parents and not isinstance(parents[node], ast.stmt):
                node = parents[node]
            statement = parents.get(node)
            if isinstance(statement, (ast.Assign, ast.AnnAssign)) and statement.value is node:
                targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                return not all(isinstance(target, ast.Name) and target.id not in loaded for target in targets)
            return True

        for node in ast.walk(function):
            if not (isinstance(node, ast.Name) and node.id in names and isinstance(node.ctx, ast.Load)):
                continue
            parent = parents.get(node)
            key = read = None
            if isinstance(parent, ast.Compare) and node in parent.comparators:
                if isinstance(parent.left, ast.Constant) and isinstance(parent.left.value, str):
                    reads.append((parent.left.value, node.lineno, False, True))  # 'name' in profile guards a read
                continue
            if isinstance(parent, ast.Assign) and parent.value is node and all(
                    isinstance(target, ast.Name) for target in parent.targets):
                continue  # alias, followed above
            direct = _direct_key(node, parents)
            if direct is not None:
                key, read = direct
                guarded = isinstance(read, ast.Call)
            elif isinstance(parent, (ast.Call, ast.keyword)):
                call = parents.get(parent) if isinstance(parent, ast.keyword) else parent
                callee = functions.get(call.func.id) if isinstance(call.func, ast.Name) else None
                parameter = None
                if callee is not None and isinstance(parent, ast.keyword):
                    parameter = parent.arg if parent.arg in [arg.arg for arg in callee.args.args] else None
                elif callee is not None and node in call.args and call.args.index(node) < len(callee.args.args):
                    parameter = callee.args.args[call.args.index(node)].arg
                if parameter is not None:
                    keyed = _keyed_reader(callee, parameter, functions)
                    if keyed is None:
                        pending.append((callee, parameter))
                        continue
                    key, read, guarded = _argument(call, callee, keyed[0]), call, keyed[1]
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                reads.append((key.value, node.lineno, used(read), guarded))
            else:
                escaped = True
    return reads, escaped


SEED_LIKE = re.compile(r"(^|_)seeds?($|_)")


SIZE_ROOM = 4  # a size parameter's maximum is at least this many times its default


def parameter_findings(tree: ast.Module, schema: list[dict]) -> list[str]:
    """Declared parameters that generate_data never reads or never uses, and undeclared keys it reads with no default.

    Seed-like, solver-setting and string parameters are exempt: the harness supplies seeds and solver limits, and a
    string parameter is fixed.
    """
    reads, escaped = profile_reads(tree)
    declared = [entry["name"] for entry in schema]
    problems = []
    guarded = {key for key, _, _, safe in reads if safe}
    missing = sorted({(key, line) for key, line, _, _ in reads if key not in declared and key not in guarded},
                     key=lambda item: item[1])
    if missing:
        problems.append("generate_data reads profile keys that parameter_schema does not declare, with no default: "
                        + ", ".join(f"{key!r} (line {line})" for key, line in missing[:6]) + ". The profile is a flat "
                        "object holding exactly the declared parameters (" + ", ".join(declared[:15]) + "), so the "
                        "read fails. Read the declared names.")
    checked = [entry["name"] for entry in schema if entry.get("type") != "string" and not SEED_LIKE.search(entry["name"])
               and not reserved(entry["name"])]
    keys = {key for key, _, _, _ in reads}
    unread = [] if escaped else [name for name in checked if name not in keys]
    dead = [name for name in checked if name in keys and not any(key == name and live for key, _, live, _ in reads)]
    if unread or dead:
        parts = ([f"never reads {', '.join(unread[:8])} from its profile"] if unread else []) + (
            [f"reads {', '.join(dead[:8])} but never uses the value (the local name it is assigned to is not read "
             "again)"] if dead else [])
        undeclared = sorted({key for key in keys if key not in declared})
        problems.append("generate_data " + " and ".join(parts) + ", so changing these declared parameters changes "
                        "nothing." + (f" It reads undeclared profile keys instead ({', '.join(map(repr, undeclared[:8]))}); "
                                      "the profile is a flat object holding exactly the declared parameters."
                                      if undeclared else "")
                        + f" Read each one (profile['{(unread or dead)[0]}']) and use it for what it declares: "
                        + "; ".join(f"{entry['name']}: {entry.get('description') or entry.get('role', '')}"[:160]
                                    for entry in schema if entry["name"] in [*unread[:8], *dead[:8]]) + ".")
    # The scale multiplies every size parameter together, past their maxima: a "size" that cannot grow is a shape.
    cramped = [entry for entry in schema if entry.get("role") == "size" and isinstance(entry.get("default"), (int, float))
               and isinstance(entry.get("maximum"), (int, float)) and entry["default"] > 0
               and entry["maximum"] < SIZE_ROOM * entry["default"]]
    if cramped:
        problems.append("parameter_schema marks " + ", ".join(
            f"{entry['name']} (default {entry['default']}, maximum {entry['maximum']})" for entry in cramped[:6])
            + f" as role size with a maximum below {SIZE_ROOM} times the default. The scale multiplies every size "
            "parameter together and grows them past their maxima. A number of entities (jobs, machines, items, nodes, "
            "periods) keeps role size with a maximum at least about eight times its default; a parameter that shapes "
            "each entity (the paths or operations of one job, a degree, a density, the alternatives of one item) "
            "takes role difficulty or other with its source's range.")
    return problems


def _name_head(node) -> str | None:
    """The literal start of a name expression (a complete string, or the text before its first placeholder)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        head = ""
        for part in node.values:
            if not (isinstance(part, ast.Constant) and isinstance(part.value, str)):
                break
            head += part.value
        return head or None
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        head = _name_head(node.left)
        return head.split("%")[0] or None if head is not None and isinstance(node.op, ast.Mod) else head
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format"
            and isinstance(node.func.value, ast.Constant) and isinstance(node.func.value.value, str)):
        return node.func.value.value.split("{")[0] or None
    return None


def created_names(tree: ast.Module) -> dict[str, list[str] | None]:
    """Literal starts of the variable and row names a module creates; None for a kind with any name not readable."""
    heads = {"variables": [], "rows": []}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("addVar", "addCons")):
            continue
        kind, position = ("variables", 0) if node.func.attr == "addVar" else ("rows", 1)
        named = next((keyword.value for keyword in node.keywords if keyword.arg == "name"), None)
        if named is None and len(node.args) > position:
            named = node.args[position]
        head = _name_head(named) if named is not None else None
        if heads[kind] is not None:
            heads[kind] = None if head is None else [*heads[kind], head]
    return {kind: found or None for kind, found in heads.items()}


def family_findings(tree: ast.Module, declared: dict) -> list[str]:
    """Declared families that no created name can belong to, read from literal name starts.

    Only conclusive when every name of a kind has a readable literal start; a name start may belong to a family
    when one is a prefix of the other at a separator.
    """
    from .families import SEPARATORS

    def possible(head: str, family: str) -> bool:
        return family.startswith(head) or (head.startswith(family) and (
            len(head) == len(family) or head[len(family)] in SEPARATORS or head[len(family)].isdigit()))

    heads = created_names(tree)
    missing = {}
    for kind, key, families in (("variables", "variable", declared["variables"]),
                                ("rows", "constraint", [f for f in declared["constraints"] if not f["optional"]])):
        if heads[kind]:
            missing[key] = [f["name"] for f in families if not any(possible(head, f["name"]) for head in heads[kind])]
    if not any(missing.values()):
        return []
    shown = lambda kind: ", ".join(sorted({head for head in heads[kind] or []}, key=str.lower)[:12])
    return ["build_model creates no name of the declared "
            + " and no name of the declared ".join(f"{key} families {', '.join(names[:10])}"
                                                    for key, names in missing.items() if names)
            + f". Its variable names start with: {shown('variables') or 'unknown'}; its row names start with: "
            f"{shown('rows') or 'unknown'}. Name each variable and row by its specification family: the family name, "
            "then its indices joined by underscores; variables always carry their own family name. When one constraint "
            "family is built as several kinds of rows, its rows keep the family name as their common prefix "
            "(initial_conditions_s_0, initial_conditions_r_0). Implement a family that is missing."]


def findings(code: str, tree: ast.Module) -> list[str]:
    """Actionable messages for the author; empty when no rule fires."""
    problems = []
    missing = undefined_names(code, tree)
    if missing:
        problems.append(f"Names used but never imported or defined (a NameError when reached): {', '.join(missing)}. "
                        "Import the module at the top or define the name.")
    misused = random_misuse(tree)
    if misused:
        problems.append(f"random.Random has no such method: {', '.join(misused[:5])}. Use its methods (randint, uniform, "
                        "random, choice, choices, sample, shuffle, gauss, expovariate, betavariate, ...), or "
                        "numpy.random.default_rng(seed) for poisson and other distributions it lacks.")
    lines = size_calls(tree)
    if lines:
        problems.append(f"Line(s) {', '.join(map(str, lines[:5]))} call .size(): PySCIPOpt expressions have no size() or len(), "
                        "and a numpy array's size is an attribute. Collect terms in a list and test the list (if terms: ...).")
    setters = variable_setters(tree)
    if setters:
        problems.append(f"PySCIPOpt variables have no setter methods: {', '.join(setters[:5])}. Pass lb, ub, obj and vtype "
                        "to model.addVar, or call model.chgVarLb(x, value), model.chgVarUb(x, value) or "
                        "model.chgVarType(x, vtype).")
    entries = tuple_data(tree)
    if entries:
        problems.append(f"generate_data returns tuples in data entries {', '.join(entries[:5])} (tuple values or tuple dict "
                        "keys). Stored data must be plain JSON, which has neither: use nested lists (cost[i][j]), lists of "
                        "[i, j, value] records, or string keys such as f'{i},{j}', and index them the same way in build_model.")
    keyed = integer_keys(tree)
    if keyed:
        problems.append(f"generate_data returns dicts with integer keys in data entries {', '.join(keyed[:5])}; JSON object "
                        "keys are strings. Use a list indexed by position, or str(i) keys indexed as data[...][str(i)].")
    indexed = tuple_indexing(tree)
    if indexed:
        problems.append(f"build_model line(s) {', '.join(map(str, indexed[:5]))} index the stored JSON data with a tuple; "
                        "it has only string keys and lists. Index nested lists as x[i][j] or use the string keys you stored.")
    return problems
