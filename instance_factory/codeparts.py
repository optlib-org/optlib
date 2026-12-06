"""AST helpers for splitting a generator into its data recipe and its model builder."""
from __future__ import annotations

import ast


def _top_level(tree: ast.Module) -> tuple[dict[str, ast.FunctionDef], dict[str, ast.stmt]]:
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    constants = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    constants[target.id] = node
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            constants[node.target.id] = node
    return functions, constants


def closure(code: str, root: str) -> tuple[list[str], list[str]]:
    """Top-level functions and constants reachable from ``root`` by name."""
    tree = ast.parse(code)
    functions, constants = _top_level(tree)
    if root not in functions:
        raise ValueError(f"Generated module does not define {root}")
    pending, seen_functions, seen_constants = [root], [], []
    while pending:
        name = pending.pop()
        if name in seen_functions:
            continue
        seen_functions.append(name)
        for node in ast.walk(functions[name]):
            if isinstance(node, ast.Name):
                if node.id in functions and node.id not in seen_functions:
                    pending.append(node.id)
                elif node.id in constants and node.id not in seen_constants:
                    seen_constants.append(node.id)
    return seen_functions, seen_constants


def extract(code: str, root: str) -> str:
    """Source of imports, reachable constants and functions for ``root``, in module order."""
    tree = ast.parse(code)
    functions, constants = closure(code, root)
    keep = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            keep.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name in functions:
            keep.append(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(target, ast.Name) and target.id in constants for target in targets):
                keep.append(node)
    return "\n\n".join(ast.get_source_segment(code, node) for node in keep) + "\n"


def data_reference(code: str) -> str:
    """What an independent author sees of a generator: generate_data with what it uses, and DATA_FIELDS."""
    text = extract(code, "generate_data")
    tree = ast.parse(code)
    _, constants = _top_level(tree)
    node = constants.get("DATA_FIELDS")
    segment = ast.get_source_segment(code, node) if node is not None else None
    return text if segment is None or segment in text else text + "\n" + segment + "\n"


def constant(code: str, name: str) -> str | None:
    """The source of the module-level constant ``name`` (SOLUTION_FIELDS, say), or None when the module lacks it."""
    tree = ast.parse(code)
    _, constants = _top_level(tree)
    node = constants.get(name)
    return ast.get_source_segment(code, node) if node is not None else None


def restore(frozen: str, code: str, root: str = "build_model") -> str:
    """``code`` with ``root`` and everything it uses put back exactly as in ``frozen``.

    Each definition of those names in ``code`` is replaced in place by the frozen one, frozen definitions
    ``code`` lacks go at the end, and frozen imports ``code`` lacks go at the top. The rest of ``code``
    (the data recipe) stays as written.
    """
    old_tree, new_tree = ast.parse(frozen), ast.parse(code)
    old_functions, old_constants = _top_level(old_tree)
    functions, constants = closure(frozen, root)
    wanted = {**{name: old_constants[name] for name in constants}, **{name: old_functions[name] for name in functions}}
    lines, pieces, position, emitted = code.splitlines(), [], 0, set()

    def defined(node) -> list[str]:
        if isinstance(node, ast.FunctionDef):
            return [node.name]
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        return [target.id for target in targets if isinstance(target, ast.Name)]

    for node in new_tree.body:
        frozen_nodes = [wanted[name] for name in defined(node) if name in wanted]
        if not frozen_nodes:
            continue
        start = min([node.lineno] + [decorator.lineno for decorator in getattr(node, "decorator_list", [])]) - 1
        pieces.append("\n".join(lines[position:start]))
        pieces.append("\n\n".join(ast.get_source_segment(frozen, item) for item in frozen_nodes if id(item) not in emitted))
        emitted.update(id(item) for item in frozen_nodes)
        position = node.end_lineno
    pieces.append("\n".join(lines[position:]))
    pieces += ["\n\n" + ast.get_source_segment(frozen, item) for item in dict.fromkeys(wanted.values())
               if id(item) not in emitted]
    present = {ast.dump(node) for node in new_tree.body if isinstance(node, (ast.Import, ast.ImportFrom))}
    imports = [ast.get_source_segment(frozen, node) for node in old_tree.body
               if isinstance(node, (ast.Import, ast.ImportFrom)) and ast.dump(node) not in present]
    return "\n".join(imports + [piece for piece in pieces if piece]) + "\n"


def frozen_changes(before: str, after: str, root: str = "build_model") -> list[str]:
    """Names reachable from ``root`` in ``before`` whose definition differs in ``after``."""
    old_tree, new_tree = ast.parse(before), ast.parse(after)
    old_functions, old_constants = _top_level(old_tree)
    new_functions, new_constants = _top_level(new_tree)
    functions, constants = closure(before, root)
    changed = [name for name in functions
               if name not in new_functions or ast.dump(old_functions[name]) != ast.dump(new_functions[name])]
    changed += [name for name in constants
                if name not in new_constants or ast.dump(old_constants[name]) != ast.dump(new_constants[name])]
    # A new helper reached from the unchanged builder would also change the model.
    new_reach, _ = closure(after, root) if root in new_functions else ([], [])
    changed += [name for name in new_reach if name not in functions]
    return changed
