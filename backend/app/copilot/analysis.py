"""Static look at the candidate's code, without running it: loop nesting, recursion, sorting, data structures.

Python code is parsed with the `ast` module. JavaScript gets a lighter text-based scan. The result is an *estimate*
for the interviewer to discuss, never a score.
"""

from __future__ import annotations

import ast
import re
from dataclasses import asdict, dataclass, field


@dataclass
class CodeFacts:
    language: str
    lines: int
    max_loop_depth: int = 0
    recursion: list[str] = field(default_factory=list)
    sorts: bool = False
    hash_structures: bool = False        # dict / set / Map / Set
    linear_search_in_loop: bool = False  # `x in some_list` or .includes / .indexOf inside a loop
    slicing_in_loop: bool = False
    functions: int = 0
    parse_error: str | None = None
    estimate: str = "unknown"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class _PyVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.depth = 0
        self.max_depth = 0
        self.func_stack: list[str] = []
        self.recursion: set[str] = set()
        self.sorts = self.hash = self.lin = self.slicing = False
        self.functions = 0
        self.list_names: set[str] = set()

    @staticmethod
    def _constant_size(node) -> bool:
        """A loop over a short literal, like the 4 neighbours of a grid cell, doesn't grow with the input."""
        return isinstance(node, (ast.Tuple, ast.List, ast.Set, ast.Constant)) and (
            not hasattr(node, "elts") or len(node.elts) <= 10)

    def _body(self, nodes, counts: bool):
        if counts:
            self.depth += 1
            self.max_depth = max(self.max_depth, self.depth)
        for n in nodes:
            self.visit(n)
        if counts:
            self.depth -= 1

    def visit_For(self, node):
        self.visit(node.iter)                    # the iterable is evaluated once, outside the loop
        self._body([node.target, *node.body, *node.orelse], not self._constant_size(node.iter))

    visit_AsyncFor = visit_For

    def visit_While(self, node):
        self._body([node.test, *node.body, *node.orelse], True)

    def _comprehension(self, node, elements):
        gens = node.generators
        self.visit(gens[0].iter)                 # the first iterable is evaluated once
        loops = 0
        for i, g in enumerate(gens):
            if i:
                self.visit(g.iter)
            if not self._constant_size(g.iter):
                self.depth += 1
                loops += 1
                self.max_depth = max(self.max_depth, self.depth)
            self.visit(g.target)
            for cond in g.ifs:
                self.visit(cond)
        for e in elements:
            self.visit(e)
        self.depth -= loops

    def visit_ListComp(self, node):
        self._comprehension(node, [node.elt])

    visit_SetComp = visit_GeneratorExp = visit_ListComp

    def visit_FunctionDef(self, node):
        self.functions += 1
        self.func_stack.append(node.name)
        saved, self.depth = self.depth, 0
        self.generic_visit(node)
        self.depth = saved
        self.func_stack.pop()

    def visit_Assign(self, node):
        if isinstance(node.value, (ast.List, ast.ListComp)) or (
                isinstance(node.value, ast.Call) and getattr(node.value.func, "id", "") == "list"):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    self.list_names.add(t.id)
        self.generic_visit(node)

    def visit_Call(self, node):
        name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
        if self.func_stack and name == self.func_stack[-1]:
            self.recursion.add(name)
        if name in ("sorted", "sort"):
            self.sorts = True
        if name in ("dict", "set", "Counter", "defaultdict", "OrderedDict"):
            self.hash = True
        if name == "index" and self.depth:
            self.lin = True
        self.generic_visit(node)

    def visit_Dict(self, node):
        self.hash = True
        self.generic_visit(node)

    def visit_Set(self, node):
        self.hash = True
        self.generic_visit(node)

    def visit_DictComp(self, node):
        self.hash = True
        self._comprehension(node, [node.key, node.value])

    def visit_Compare(self, node):
        if self.depth and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
            for comp in node.comparators:
                if (isinstance(comp, ast.Name) and comp.id in self.list_names) or isinstance(comp, (ast.List, ast.Subscript)):
                    self.lin = True
        self.generic_visit(node)

    def visit_Subscript(self, node):
        if self.depth and isinstance(node.slice, ast.Slice):
            self.slicing = True
        self.generic_visit(node)


def _python(code: str) -> CodeFacts:
    facts = CodeFacts("python", code.count("\n") + 1)
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        facts.parse_error = f"line {e.lineno}: {e.msg}"
        return facts
    v = _PyVisitor()
    v.visit(tree)
    facts.max_loop_depth, facts.recursion, facts.sorts = v.max_depth, sorted(v.recursion), v.sorts
    facts.hash_structures, facts.linear_search_in_loop, facts.slicing_in_loop = v.hash, v.lin, v.slicing
    facts.functions = v.functions
    return facts


_JS_LOOP = re.compile(r"\b(for|while)\s*\(|\.(forEach|map|filter|reduce|some|every|find)\s*\(")
_JS_FUNC = re.compile(r"function\s+([A-Za-z_$][\w$]*)\s*\(|(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>")


def _javascript(code: str) -> CodeFacts:
    facts = CodeFacts("javascript", code.count("\n") + 1)
    # loop depth and loop-body ranges: track braces opened by loop headers
    depth = max_depth = 0
    stack: list[tuple[bool, int]] = []
    bodies: list[tuple[int, int]] = []
    pending_loop = False
    for token in re.finditer(r"\b(?:for|while)\s*\(|\.(?:forEach|map|filter|reduce|some|every|find)\s*\(|[{}]", code):
        t = token.group()
        if t == "{":
            stack.append((pending_loop, token.start()))
            if pending_loop:
                depth += 1
                max_depth = max(max_depth, depth)
            pending_loop = False
        elif t == "}":
            if stack:
                was_loop, start = stack.pop()
                if was_loop:
                    depth -= 1
                    bodies.append((start, token.start()))
        else:
            pending_loop = True
    in_loop = lambda pos: any(a < pos < b for a, b in bodies)  # noqa: E731
    facts.max_loop_depth = max_depth
    names = {a or b for a, b in _JS_FUNC.findall(code)}
    facts.functions = len(names)
    for n in names:
        body_calls = len(re.findall(rf"\b{re.escape(n)}\s*\(", code))
        if body_calls >= 3 or (body_calls >= 2 and f"function {n}" not in code):
            facts.recursion.append(n)
    facts.sorts = ".sort(" in code
    facts.hash_structures = bool(re.search(r"new\s+(Map|Set)\b|Object\.create", code))
    searches = [m.start() for m in re.finditer(r"(?<![\"'`])\.(includes|indexOf)\s*\(", code)
                if not re.search(r"[\"'`][^\"'`]{0,12}[\"'`]$", code[max(0, m.start() - 16):m.start()])]
    facts.linear_search_in_loop = any(in_loop(p) for p in searches)
    facts.slicing_in_loop = any(in_loop(m.start()) for m in re.finditer(r"\.slice\s*\(", code))
    return facts


def analyze(code: str, language: str) -> CodeFacts:
    facts = _python(code) if language == "python" else _javascript(code)
    if facts.parse_error:
        facts.notes.append(f"The code doesn't parse yet ({facts.parse_error}).")
        return facts
    nested = facts.max_loop_depth + (1 if facts.linear_search_in_loop or facts.slicing_in_loop else 0)
    if nested >= 2:
        facts.estimate = f"O(n^{nested}) if each loop goes over the whole input"
    elif facts.sorts:
        facts.estimate = "likely O(n log n)"
    elif facts.max_loop_depth == 1:
        facts.estimate = "likely O(n)"
    elif facts.recursion:
        facts.estimate = "depends on the recursion"
    else:
        facts.estimate = "no loops found yet"
    if facts.max_loop_depth >= 2:
        facts.notes.append(f"Loops are nested {facts.max_loop_depth} deep.")
    if facts.linear_search_in_loop:
        facts.notes.append("Searches a list inside a loop (each search is O(n)).")
    if facts.slicing_in_loop:
        facts.notes.append("Slices inside a loop (each slice copies data).")
    if facts.recursion:
        facts.notes.append(f"Uses recursion ({', '.join(facts.recursion)}); deep inputs can hit the recursion limit.")
    if facts.hash_structures:
        facts.notes.append("Uses a hash map or set for fast lookups.")
    if facts.sorts:
        facts.notes.append("Sorts the data.")
    return facts
