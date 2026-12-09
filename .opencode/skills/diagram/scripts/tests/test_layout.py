"""layout.py checks. Run every diagram test from the skill directory: python3 -I -B -m unittest discover -s scripts/tests."""

from __future__ import annotations

import ast
import contextlib
import dis
import functools
import json
import math
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from collections import Counter
from unittest import mock
from pathlib import Path
from xml.etree import ElementTree

try:
    from re import _parser as sre
except ImportError:  # Python before 3.11
    import sre_parse as sre

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import layout  # noqa: E402

LAYOUT_PY = Path(layout.check_svg.__code__.co_filename)
LAYOUT_GLOBALS = layout.check_svg.__globals__

BOXES = '<rect class="box" x="16" y="16" width="64" height="48"/><rect class="box" x="200" y="16" width="64" height="48"/>'


def layout_function(source):
    """The one function source defines, compiled as layout.py code so the step count sees its lines."""
    ns = {}
    exec(compile(source, layout.__file__, "exec"), ns)
    (fn,) = (v for v in ns.values() if isinstance(v, types.FunctionType))
    return types.FunctionType(fn.__code__, LAYOUT_GLOBALS)


def runtime_pattern_errors(source):
    """Every use of re in source that could build a pattern layout_patterns() never reads."""
    tree = ast.parse(source)
    assigned = {id(n.value) for n in tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1
                and isinstance(n.targets[0], ast.Name)}
    re_calls = {id(n.func.value): n for n in ast.walk(tree) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "re"}
    flags = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
             and n.value.id == "re" and isinstance(getattr(re, n.attr, None), re.RegexFlag)}
    errs = []
    for n in ast.walk(tree):
        where = f"line {getattr(n, 'lineno', 0)}"
        if isinstance(n, ast.ImportFrom) and n.module == "re":
            errs.append(f"{where}: import re only as re, a bare name escapes the pattern checks")
        if isinstance(n, ast.Import) and any(a.name == "re" and a.asname for a in n.names):
            errs.append(f"{where}: import re only as re, an alias escapes the pattern checks")
        if not (isinstance(n, ast.Name) and n.id == "re") or id(n) in flags:
            continue
        call = re_calls.get(id(n))
        if call is None:
            errs.append(f"{where}: use re only as re.fn(...) or a re flag, an alias escapes the pattern checks")
            continue
        literal = call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str)
        if not (literal or call.func.attr == "compile" and id(call) in assigned):
            errs.append(f"{where}: a pattern built at run time escapes layout_patterns(), compile it at module level")
    return errs


def svg(body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 80">{body}</svg>'


def crossings(errs):
    return [e for e in errs if "crosses rect box" in e]


class ArrowParsing(unittest.TestCase):
    def test_absolute_path_crosses_both_boxes(self):
        errs = layout.check_svg(svg(BOXES + '<path class="arrow" d="M8 40 H300"/>'))
        self.assertEqual(len(crossings(errs)), 2, errs)

    def test_relative_path_crosses_both_boxes(self):
        errs = layout.check_svg(svg(BOXES + '<path class="arrow" d="M8 40 h300"/>'))
        self.assertEqual(len(crossings(errs)), 2, errs)

    def test_d_before_class_crosses_both_boxes(self):
        errs = layout.check_svg(svg(BOXES + '<path d="M8 40 H300" class="arrow"/>'))
        self.assertEqual(len(crossings(errs)), 2, errs)

    def test_arrow_class_after_another_class_crosses_both_boxes(self):
        errs = layout.check_svg(svg(BOXES + '<path class="thin arrow" d="M8 40 H300"/>'))
        self.assertEqual(len(crossings(errs)), 2, errs)

    def test_class_starting_with_an_arrow_name_is_not_an_arrow(self):
        for cls in ("flowchart-label", "pathway", "arrowhead"):
            with self.subTest(cls=cls):
                errs = layout.check_svg(svg(BOXES + f'<path class="{cls}" d="M8 40 H300"/>'))
                self.assertEqual(crossings(errs), [], errs)

    def test_relative_vertices_are_absolute(self):
        vs, err = layout._vertices("m8 40 h16 v8 l8 0 24 0")
        self.assertIsNone(err)
        self.assertEqual([(x, y) for _, x, y in vs], [(8, 40), (24, 40), (24, 48), (32, 48), (56, 48)])

    def test_unsupported_command_is_reported(self):
        for d in ("M8 40 C20 40 30 40 40 40", "M8 40 H40 Z", "M8 40 a4 4 0 0 1 8 0", "M8 40 q4 4 8 0"):
            with self.subTest(d=d):
                errs = layout.check_svg(svg(f'<path class="arrow" d="{d}"/>'))
                self.assertTrue(any("unsupported command" in e for e in errs), errs)


class RectDefaults(unittest.TestCase):
    def test_rect_without_x_y_sits_at_origin(self):
        shapes = layout.shapes('<rect class="box" width="64" height="48"/>')
        self.assertEqual(shapes[0][:4], (0, 0, 64, 48))

    def test_check_svg_does_not_crash_on_rect_without_x_y(self):
        errs = layout.check_svg(svg('<rect class="box" width="64" height="48"/><path class="arrow" d="M8 24 H300"/>'))
        self.assertEqual(len(crossings(errs)), 1, errs)

    def test_box_without_x_y_at_origin_breaks_the_margin(self):
        errs = layout.check_svg(svg('<rect class="box" width="64" height="48"/>'))
        self.assertIn("rect box at 0,0 closer than 8 to the canvas edge", errs)

    def test_bound_without_x_y_at_origin_breaks_the_margin(self):
        errs = layout.check_svg(svg('<rect class="lane" width="64" height="48"/>'))
        self.assertIn("rect lane at 0,0 closer than 8 to the canvas edge", errs)



class _CountedPattern:
    """A compiled pattern charging each call the characters from its start to where it stopped, the C work no line shows.

    A failed anchored match is charged up to the next '<': test_layout_regexes_stop_at_a_tag_or_a_quote keeps every
    unbounded repeat from reading past one, so no attempt reads further than its charge.
    """

    def __init__(self, pattern, add):
        self._p, self._add, self.pattern = pattern, add, pattern.pattern

    def __getattr__(self, name):
        return getattr(self._p, name)

    def _charge(self, s, pos, stop):
        self._add(max(stop - pos, 0) + 1)

    def search(self, s, pos=0, endpos=sys.maxsize):
        m = self._p.search(s, pos, endpos)
        self._charge(s, pos, m.end() if m else len(s))
        return m

    def match(self, s, pos=0, endpos=sys.maxsize):
        m = self._p.match(s, pos, endpos)
        nxt = s.find("<", pos + 1)
        self._charge(s, pos, m.end() if m else len(s) if nxt < 0 else nxt)
        return m

    def findall(self, s, pos=0, endpos=sys.maxsize):
        self._charge(s, pos, len(s))
        return self._p.findall(s, pos, endpos)

    def finditer(self, s, pos=0, endpos=sys.maxsize):
        self._charge(s, pos, len(s))
        return self._p.finditer(s, pos, endpos)

    def sub(self, repl, s, count=0):
        self._charge(s, 0, len(s))
        return self._p.sub(repl, s, count)


class _CountedRe:
    """The re module with every pattern it compiles charged like a module-level one."""

    def __init__(self, add):
        self._add = add

    def __getattr__(self, name):
        return getattr(re, name)

    def compile(self, pattern, flags=0):
        return _CountedPattern(re.compile(pattern, flags), self._add)

    def search(self, pattern, s, flags=0):
        return self.compile(pattern, flags).search(s)

    def match(self, pattern, s, flags=0):
        return self.compile(pattern, flags).match(s)

    def findall(self, pattern, s, flags=0):
        return self.compile(pattern, flags).findall(s)

    def finditer(self, pattern, s, flags=0):
        return self.compile(pattern, flags).finditer(s)

    def sub(self, pattern, repl, s, count=0, flags=0):
        return self.compile(pattern, flags).sub(repl, s, count)


def _charged(fn, arg, add):
    """Run fn(arg) with the C work no line shows charged: n log2 n per sorted(), the characters each find or regex reads."""
    def counted_sorted(*args, **kwargs):
        out = sorted(*args, **kwargs)
        add(int(len(out) * math.log2(len(out))) if len(out) > 1 else 0)
        return out

    def counted_find(s, sub, start):
        at = s.find(sub, start)
        add(max((at + len(sub) if at >= 0 else len(s)) - start, 0) + 1)
        return at

    saved = {k: v for k, v in vars(layout).items() if isinstance(v, re.Pattern) or k in ("re", "_find")}
    for k, v in saved.items():
        setattr(layout, k, _CountedPattern(v, add) if isinstance(v, re.Pattern) else v)
    layout.re, layout._find = _CountedRe(add), counted_find
    setattr(layout, "sorted", counted_sorted)
    try:
        fn(arg)
    finally:
        for k, v in saved.items():
            setattr(layout, k, v)
        delattr(layout, "sorted")


# Slices and membership tests whose C-level cost the line count cannot see: the deepest loop each may run in.
REVIEWED_SCANS = {
    ("slice", "_opaque", "s[9:-3]"): (0, "one CDATA section, read once"),
    ("slice", "_cut", "svg[last:start]"): (1, "the cut pieces add up to the input"),
    ("slice", "_cut", "svg[start:end]"): (1, "the cut pieces add up to the input"),
    ("slice", "_cut", "svg[last:]"): (0, "the cut pieces add up to the input"),
    ("slice", "_text_bodies", "svg[m.end():stop]"): (1, "text bodies are disjoint, so they add up to the input"),
    ("slice", "_groups", "out[::-1]"): (0, "once per scan"),
    ("slice", "exempt_groups", "svg[tags[j].end():tags[i].start()]"): (1, "outermost groups are disjoint"),
    ("slice", "_step_groups", "svg[tags[j].end():tags[i].start()]"): (1, "outermost groups are disjoint"),
    ("slice", "exempt_groups", "tags[j + 1:i]"): (1, "tags of disjoint outermost groups"),
    ("slice", "strip_exempt", "g[:2]"): (1, "fixed width"),
    ("slice", "strip_steps", "g[:2]"): (1, "fixed width"),
    ("slice", "placement_errors", "f[:4]"): (2, "fixed width"),
    ("slice", "_vertices", "toks[i:i + _ARITY[kind]]"): (1, "at most two tokens"),
    ("slice", "segments", "vs[1:]"): (1, "once per arrow"),
    ("slice", "check_svg", "ts[i + 1:]"): (1, "pairwise text checks, quadratic in texts by design"),
    ("slice", "placement_errors", "ts[i + 1:]"): (1, "pairwise text checks, quadratic in texts by design"),
    ("slice", "check_svg", "ss[i + 1:]"): (1, "pairwise shape checks, quadratic in shapes by design"),
    ("slice", "main", "sys.argv[1:]"): (0, "once per run"),
    ("in", "_closed", "missing"): (1, "a set"),
    ("in", "_font", "cls"): (0, "a set"),
    ("in", "_vertices", "_ARITY"): (1, "a dict"),
    ("in", "arrows", "a"): (1, "an attribute dict"),
    ("in", "shapes", "a"): (1, "an attribute dict"),
    ("in", "texts", "a"): (1, "an attribute dict"),
    ("in", "shapes", "cls.split()"): (2, "the classes of one tag"),
    ("in", "arrows", "ARROWS"): (2, "a fixed tuple"),
    ("in", "frames", "SHAPES + BOUNDS"): (2, "a fixed tuple"),
    ("in", "placement_errors", "SHAPES"): (2, "a fixed tuple"),
    ("in", "placement_errors", "BOUNDS"): (2, "a fixed tuple"),
    ("in", "check_svg", "SHAPES"): (2, "a fixed tuple"),
}
LOOPS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def c_scans(tree):
    """Each slice and non-literal membership test: (kind, enclosing function, loop depth, source)."""
    found = []

    def visit(node, fn, depth):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn, depth = node.name, 0
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            found.append(("slice", fn, depth, ast.unparse(node)))
        if isinstance(node, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in node.ops):
            found.extend(("in", fn, depth, ast.unparse(r)) for r in node.comparators if not isinstance(r, (ast.Constant, ast.Tuple)))
        if isinstance(node, (ast.For, ast.AsyncFor)):
            visit(node.iter, fn, depth)
            for child in [node.target, *node.body]:
                visit(child, fn, depth + 1)
            for child in node.orelse:
                visit(child, fn, depth)
        elif isinstance(node, ast.While):
            for child in [node.test, *node.body]:
                visit(child, fn, depth + 1)
            for child in node.orelse:
                visit(child, fn, depth)
        elif isinstance(node, LOOPS):
            first, *rest = node.generators
            visit(first.iter, fn, depth)
            inner = [first.target, *first.ifs, *rest] + ([node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt])
            for child in inner:
                visit(child, fn, depth + 1)
        elif isinstance(node, ast.comprehension):
            for child in [node.iter, node.target, *node.ifs]:
                visit(child, fn, depth)
        else:
            for child in ast.iter_child_nodes(node):
                visit(child, fn, depth)

    visit(tree, "<module>", 0)
    return Counter(found)



_CATEGORY = {"DIGIT": r"\d", "NOT_DIGIT": r"\D", "SPACE": r"\s", "NOT_SPACE": r"\S", "WORD": r"\w", "NOT_WORD": r"\W"}


def _in_class(members, ch):
    """Whether a parsed [...] class matches the character code ch, erring towards yes on a member it cannot read."""
    negate = members[0][0] == sre.NEGATE
    for op, av in members[negate:]:
        name = str(av)[len("CATEGORY_"):] if op == sre.CATEGORY else ""
        if op == sre.LITERAL:
            hit = av == ch
        elif op == sre.RANGE:
            hit = av[0] <= ch <= av[1]
        elif name in _CATEGORY:
            hit = bool(re.fullmatch(_CATEGORY[name], chr(ch)))
        else:
            hit = not negate
        if hit:
            return not negate
    return negate


def can_start(items, ch):
    """Whether the parsed pattern items can match the character code ch first, erring towards yes."""
    for op, av in items:
        if op == sre.LITERAL:
            return av == ch
        if op == sre.NOT_LITERAL:
            return av != ch
        if op == sre.IN:
            return _in_class(av, ch)
        if op in (sre.MAX_REPEAT, sre.MIN_REPEAT) or op is getattr(sre, "POSSESSIVE_REPEAT", None):
            if can_start(av[2], ch):
                return True
        elif op == sre.SUBPATTERN:
            if can_start(av[-1], ch):
                return True
        elif op is getattr(sre, "ATOMIC_GROUP", None):
            if can_start(av, ch):
                return True
        elif op == sre.BRANCH:
            if any(can_start(b, ch) for b in av[1]):
                return True
        elif op == sre.GROUPREF_EXISTS:
            if any(can_start(b, ch) for b in av[1:] if b):
                return True
        elif op not in (sre.AT, sre.ASSERT, sre.ASSERT_NOT):
            return True
    return False


def _fenced(items, k, rivals):
    """A run of anything but its quote, between two of that quote, that no rival alternative can start on."""
    body = list(items[k][1][2])
    if not (len(body) == 1 and 0 < k < len(items) - 1 and items[k - 1] == items[k + 1] and items[k - 1][0] == sre.LITERAL):
        return False
    quote = items[k - 1][1]
    head = items[0]
    return not can_start(body, quote) and (not rivals or head[0] == sre.LITERAL
                                           and not any(can_start(r, head[1]) for r in rivals))


def nested_repeats(items, outer=False, rivals=()):
    """Unbounded repeats inside an unbounded repeat, the shape that backtracks, except a run fenced by its own quote."""
    out, items = [], list(items)
    for k, (op, av) in enumerate(items):
        if op in (sre.MAX_REPEAT, sre.MIN_REPEAT) or op is getattr(sre, "POSSESSIVE_REPEAT", None):
            unbounded = av[1] == sre.MAXREPEAT
            if outer and unbounded and not _fenced(items, k, rivals):
                out.append(items[k])
            out += nested_repeats(av[2], outer or unbounded, () if unbounded else rivals)
        elif op == sre.SUBPATTERN:
            out += nested_repeats(av[-1], outer, rivals)
        elif op is getattr(sre, "ATOMIC_GROUP", None):
            out += nested_repeats(av, outer, rivals)
        elif op == sre.BRANCH:
            for b, branch in enumerate(av[1]):
                out += nested_repeats(branch, outer, (*rivals, *av[1][:b], *av[1][b + 1:]))
        elif op == sre.GROUPREF_EXISTS:
            out += [r for branch in av[1:] if branch for r in nested_repeats(branch, outer, rivals)]
        elif op in (sre.ASSERT, sre.ASSERT_NOT):
            out += nested_repeats(av[1], outer, rivals)
    return out


# Linear scans measure 0 on 3.9 and 3.13; a sort of m units growing with n leaves about 2m, so n / 40 units at n=500 fail.
LINEAR_SLACK = 4


# A 4x ratio misses n log n: pure, it grows 4.89x from 500 to 2000 units; diluted mutants measured 4.05x to 4.18x.
def excess_steps(fn, make, n=500, charge=True):
    """f(4n) - 3 f(2n) + 2 f(n) of the step count: 0 for linear work, about 2m for a sort of m units growing with n.

    Any count a n + b cancels, so per-call setup and per-unit lines drop out however an interpreter numbers its line events.
    """
    f1, f2, f4 = (scan_steps(fn, make(k), charge) for k in (n, 2 * n, 4 * n))
    return f4 - 3 * f2 + 2 * f1


MONITORING = getattr(sys, "monitoring", None)


class NoFreeToolId(unittest.SkipTest):
    """Every sys.monitoring tool id is held, so no count can run: the one skip a measure may raise under foreign hooks."""


def _both(first, second, get, put):
    """One global hook, installed with put, calling first, then second, each keeping its per-frame local the way CPython keeps it.

    A global returning None leaves the frame untraced; a local returning None stays in place, as CPython then keeps f_trace.
    """
    if first is None or second is None:
        return second if first is None else first

    def trace(frame, event, arg):
        live = [f(frame, event, arg) for f in (first, second)]
        if get() not in (trace, None):
            put(trace)  # coverage's CTracer reinstalls itself on every call event; a tracer cleared to None stays cleared
        if live == [None, None]:
            return None

        def local(frame, event, arg):
            for i, f in enumerate(live):
                if f is not None:
                    out = f(frame, event, arg)
                    live[i] = f if out is None else out
            return local
        return local
    return trace


HOOKS = {"trace": (sys.gettrace, sys.settrace), "profile": (sys.getprofile, sys.setprofile)}


@contextlib.contextmanager
def hooked(make, hook="trace", cleared_stays=False):
    """Install make(previous) as the trace or profile function, then put the previous one back.

    With cleared_stays, a hook something cleared to None inside the block stays None, as it would without the wrapper.
    """
    get, put = HOOKS[hook]
    previous = get()
    put(make(previous))
    try:
        yield
    finally:
        put(None if cleared_stays and get() is None else previous)


@contextlib.contextmanager
def without_monitoring():
    """Take the pre-3.12 settrace path on any Python, so tests run it everywhere."""
    global MONITORING
    saved, MONITORING = MONITORING, None
    try:
        yield
    finally:
        MONITORING = saved


@contextlib.contextmanager
def watching(name, callbacks, fallback, hook="trace"):
    """Run callbacks {event name: fn} on a free sys.monitoring tool id, or before 3.12 chain fallback in front of the active tracer or profiler."""
    mon = MONITORING
    if mon is None:
        get, put = HOOKS[hook]
        with hooked(lambda previous: _both(fallback, previous, get, put), hook, cleared_stays=True):
            yield
        return
    tool = next((i for i in range(6) if mon.get_tool(i) is None), None)
    if tool is None:
        raise NoFreeToolId("every sys.monitoring tool id is taken")
    events = {getattr(mon.events, e): fn for e, fn in callbacks.items()}
    mon.use_tool_id(tool, name)
    try:
        for event, fn in events.items():
            mon.register_callback(tool, event, fn)
        mon.set_events(tool, sum(events))
        yield
    finally:
        mon.set_events(tool, 0)
        for event in events:
            mon.register_callback(tool, event, None)
        mon.free_tool_id(tool)


def scan_steps(fn, arg, charge=True):
    """Lines layout.py executes for fn(arg), counted on a free sys.monitoring tool so coverage keeps its tracer.

    A loop that stays on one line raises no LINE event per pass, so backward jumps count too, as settrace counts them.
    charge=False counts the line events alone, without the C work _charged adds.
    """
    steps = 0

    def line(code, _):
        nonlocal steps
        steps += code.co_filename == layout.__file__

    def jump(code, at, to):
        nonlocal steps
        steps += to < at and code.co_filename == layout.__file__

    def trace(frame, event, _):
        nonlocal steps
        if frame.f_globals is not vars(layout):
            return None
        steps += event == "line"
        return trace

    def add(n):
        nonlocal steps
        steps += n * charge

    with watching("layout-scan-steps", {"LINE": line, "JUMP": jump}, trace):
        _charged(fn, arg, add)
    return steps


def watch_paths():
    """The hook paths this Python can run: sys.monitoring when present, and always the settrace fallback."""
    return ((contextlib.nullcontext,) if MONITORING else ()) + (without_monitoring,)


def under_foreign_hooks(measure, *, fn, arg):
    """measure(fn, arg) while a stand-in for coverage traces and, on 3.12+, a foreign tool disables its events: the tracer's layout frames, and the result.

    fn(arg) runs once first so the foreign DISABLE takes hold everywhere the measure goes.
    """
    seen = []

    def tracer(frame, event, _):
        seen.append(frame.f_globals is vars(layout))

    with contextlib.ExitStack() as hooks:
        if MONITORING:
            others = [f"id {i} ({name})" for i, name in enumerate(map(MONITORING.get_tool, range(6))) if name and not name.startswith("layout-")]
            if others:
                raise unittest.SkipTest(f"another sys.monitoring tool holds {', '.join(others)}: restarting events would re-arm what it disabled, so this count skips here, and CI fails on the skip through its skip guard")
            hooks.callback(MONITORING.restart_events)  # 3.12 and 3.13 keep a freed tool id's DISABLE marks, blinding the next tool on that id
        with contextlib.suppress(unittest.SkipTest):  # the foreign tool is optional; only the measure may skip
            hooks.enter_context(watching("layout-foreign-tool", dict.fromkeys(("PY_START", "LINE", "JUMP"), lambda *_: MONITORING.DISABLE), None))
        hooks.enter_context(hooked(lambda _: tracer))
        fn(arg)
        try:
            result = measure(fn, arg)
        except NoFreeToolId:
            raise
        except unittest.SkipTest as skip:
            raise AssertionError(f"the measure skipped under an active tracer: {skip}") from None
        if sys.gettrace() is not tracer:
            raise AssertionError("the measure did not restore the active tracer")
    return seen, result


COMPREHENSIONS = {"<listcomp>", "<setcomp>", "<dictcomp>", "<genexpr>"}
SCANNER, MATCH_ITERATOR = type(re.compile("").scanner("")), type(re.finditer("", ""))
WHOLE_RESULTS = (type(None), str, bytes, list, tuple, re.Match)


def _passed_on(items, kept):
    """items, each one added to kept as the caller takes it, so the log reads no further than the caller does."""
    for item in items:
        kept.append(item)
        yield item


class _Logged:
    """A pattern or the re module that logs each call's calling function, arguments and result, then passes the call on.

    A comprehension logs as its enclosing function, since 3.12 inlines list, set and dict comprehensions into it. A match
    iterator logs each match as the caller takes it, a scanner logs its own calls, and a call that raises logs its exception.
    Any other result type fails, so a new one gets handled here instead of read wrong.
    """

    def __init__(self, target, log):
        self._target, self._log = target, log

    def __getattr__(self, name):
        real = getattr(self._target, name)
        if not callable(real) or isinstance(real, type):
            return real

        def call(*args, **kwargs):
            caller = sys._getframe(1)
            while caller.f_code.co_name in COMPREHENSIONS:
                caller = caller.f_back
            given = args + tuple(kwargs.values())
            try:
                out = real(*args, **kwargs)
            except Exception as err:
                self._log.append((caller.f_code, given, err))
                raise
            if isinstance(out, (re.Pattern, SCANNER)):
                return _Logged(out, self._log)
            if isinstance(out, MATCH_ITERATOR):
                kept = []
                self._log.append((caller.f_code, given, kept))
                return _passed_on(out, kept)
            if not isinstance(out, WHOLE_RESULTS):
                raise TypeError(f"{name} returned a {type(out).__name__}, which the regex log does not know how to read")
            self._log.append((caller.f_code, given, out))
            return out
        return call


def result_texts(out):
    """Every string a logged regex call handed back, bytes decoded: whole results, list items, and a match's text and groups."""
    if isinstance(out, str):
        yield out
    elif isinstance(out, bytes):
        yield out.decode("utf-8", "replace")
    elif isinstance(out, re.Match):
        for g in (out.group(0), *out.groups()):
            if g is not None:
                yield from result_texts(g)
    elif isinstance(out, (list, tuple)):
        for o in out:
            yield from result_texts(o)


def _regex_engine(c):
    return getattr(c, "__module__", None) == "re" or re.Pattern in (type(getattr(c, "__self__", None)), getattr(c, "__objclass__", None))


def regex_calls(fn, arg):
    """fn(arg) with every layout pattern and layout.re logging calls: the result, the (calling code, args, result) log, and regex calls that skipped the log.

    A pattern the log does not wrap, such as one held in a tuple or imported from re by name, reaches the engine straight from a
    layout frame: a sys.monitoring CALL event on 3.12+, a profiler c_call or call event before that.
    """
    log, skipped = [], []

    def call(code, at, callee, _):
        if code.co_filename == layout.__file__ and _regex_engine(callee):
            skipped.append(f"{code.co_name} at offset {at}")

    def profile(frame, event, callee):
        caller = frame if event == "c_call" else frame.f_back if event == "call" and frame.f_globals is vars(re) else None
        if caller is not None and caller.f_globals is vars(layout) and (event == "call" or _regex_engine(callee)):
            skipped.append(f"{caller.f_code.co_name} line {caller.f_lineno}")

    saved = {k: v for k, v in vars(layout).items() if isinstance(v, re.Pattern) or k == "re"}
    for k, v in saved.items():
        setattr(layout, k, _Logged(v, log))
    try:
        with watching("layout-regex-calls", {"CALL": call}, profile, hook="profile"):
            result = fn(arg)
    finally:
        for k, v in saved.items():
            setattr(layout, k, v)
    return result, log, skipped


def code_starts(which, fn, arg, hooks=None):
    """Starts of code objects which(code) picks during fn(arg): a sys.monitoring PY_START callback, or sys.settrace call events before 3.12.

    A hooks list gets the event behind each start counted, so a caller can tell which path counted.
    """
    starts = 0

    def count(code, event):
        nonlocal starts
        if which(code):
            starts += 1
            if hooks is not None:
                hooks.append(event)

    def start(started, _):
        count(started, "PY_START")

    def trace(frame, event, _):
        if event == "call":
            count(frame.f_code, event)

    with watching("layout-code-starts", {"PY_START": start}, trace):
        fn(arg)
    return starts


def is_vertices(code):
    return code is layout._vertices.__code__


@functools.lru_cache(maxsize=None)
def opens_on_its_def_line(code):
    """Layout code whose body starts on its def line, such as a lambda: where 3.12 and 3.13 add a LINE event per start under an active settrace tracer."""
    if code.co_filename != layout.__file__:
        return False
    ops = list(dis.get_instructions(code))
    resume = next((i for i, op in enumerate(ops) if op.opname == "RESUME"), None)
    if resume is None:  # before 3.11 no RESUME opens the code, so its first line start is the body's
        return next(dis.findlinestarts(code))[1] == code.co_firstlineno
    body = ops[resume + 1:]
    return next((op.positions.lineno for op in body if op.positions.lineno), None) == code.co_firstlineno


SAME_LINE = layout_function("def same_line(u): return u\n")
NEXT_LINE = layout_function("def next_line(u):\n    return u\n")
CALIBRATION_CALLS = 20
SHAPE_PROBES = tuple(layout_function(source) for source in (
    "def comprehension(u):\n    return [v for v in (u, u)]\n",
    "def resumed(u):\n    def gen():\n        yield u\n        yield u\n    g = gen()\n    next(g)\n    return next(g)\n",
    "def resumed_on_its_line(u):\n    g = (v for v in (u, u))\n    next(g)\n    return next(g)\n",
))


CLOSE_SKIPS_THE_FRAME_ON = {(3, 12, 3), (3, 12, 4), (3, 14, 0), *((3, 13, patch) for patch in range(12))}
MEASURED_RELEASES = {
    (3, 8, 20), (3, 9, 6), (3, 9, 25), (3, 10, 20), (3, 11, 15), (3, 15, 2),
    *((3, 12, patch) for patch in range(17)), *((3, 13, patch) for patch in range(19)), *((3, 14, patch) for patch in range(11)),
}


def release_key(version):
    """version as the tables list it: (major, minor, micro) for a final release, all five version_info fields for a prerelease."""
    return tuple(version[:3]) if version[3] == "final" else tuple(version[:5])


RUNNING_RELEASE = release_key(sys.version_info)


def measured_answer(answer):
    """answer(RUNNING_RELEASE) when MEASURED_RELEASES lists it, else None: the probes decide, the table only cross-checks them.

    A prerelease is listed by its full version, such as (3, 15, 0, "alpha", 1), so it never takes the answer of its final release.
    The table guards only the releases it lists. CI notes any other through note_unmeasured, so a new patch gets measured and added: from
    the skill directory, DIAGRAM_TESTS_REQUIRE_MEASURED_RELEASE=1 uv run --no-project --python <release> python -I -B -m unittest discover -s scripts/tests -k probes_match
    """
    return answer(RUNNING_RELEASE) if RUNNING_RELEASE in MEASURED_RELEASES else None


def measured_close_resumes():
    return measured_answer(lambda release: int(release not in CLOSE_SKIPS_THE_FRAME_ON))


def measured_comprehension_frames():
    return measured_answer(lambda release: int(release < (3, 12)))  # PEP 709 inlines list comprehensions from 3.12


def probe_mismatch(probe, answer, measured, edit, required=False):
    """Why answer disagrees with the answer measured on this release, naming both and edit, the change that corrects the table, else None.

    With required, a release the table does not list is a mismatch too.

    Only the table test reports it, so a wrong entry fails that one test while the calibration tests keep the probe's answer.
    """
    if measured is None:
        if required:
            return f"Python {platform.python_version()} is not in MEASURED_RELEASES, so nothing checks the {probe} probe's answer of {answer}: confirm it, add {RUNNING_RELEASE!r} to MEASURED_RELEASES, and {edit}"
        return None
    if answer == measured:
        return None
    return f"the {probe} probe answered {answer} on Python {platform.python_version()}, where the table gives {measured}: if the probe is right, {edit}"


# A literal, since the report self-test reads it to prove report.py accepts every kind this file writes.
NOTE_KINDS = ("unmeasured_release",)


def note_unmeasured(message):
    """Append message to DIAGRAM_TESTS_UNMEASURED_FILE as one JSON line of kind unmeasured_release with the running release, which CI turns into a warning and its own issue, and say whether that file is set."""
    path = os.environ.get("DIAGRAM_TESTS_UNMEASURED_FILE")
    if path:
        with open(path, "a", encoding="utf-8") as notes:
            notes.write(json.dumps({"kind": NOTE_KINDS[0], "release": platform.python_version(), "message": message}) + "\n")
    return bool(path)


def paused_then_freed(u):
    """Pause a generator, then free it with this frame, the way resumed_on_its_line frees its own."""
    g = (v for v in (u, u))
    next(g)


@functools.lru_cache(maxsize=None)
def close_resumes_the_frame():
    """1 when freeing a paused generator runs its frame again, as a settrace call event; some CPython releases close it without one.

    The probe runs with the active tracer cleared, so an outer tracer cannot skew the answer the cache keeps.
    """
    with hooked(lambda _: None), without_monitoring():
        starts = code_starts(lambda code: code.co_name == "<genexpr>", paused_then_freed, 0)
    if starts not in (1, 2):
        raise AssertionError(f"the close probe saw {starts} generator frame starts, not its start plus at most one close")
    return starts - 1


def comprehension_frames(probe):
    """1 when probe's comprehension runs in a frame of its own, 0 when it is inlined."""
    return int(any(isinstance(c, types.CodeType) for c in probe.__code__.co_consts))


def predicted_starts(probe):
    """Same-line starts code_starts sees in CALIBRATION_CALLS probe calls: a settrace call event fires on every re-entry the interpreter runs, PY_START only once per frame."""
    starts, reentries = {  # per call: frame starts, then re-entries, each resume and the close when the generator is freed
        "comprehension": lambda: (comprehension_frames(probe), 0),
        "resumed": lambda: (0, 0),
        "resumed_on_its_line": lambda: (1, 1 + close_resumes_the_frame()),
    }[probe.__name__]()
    return CALIBRATION_CALLS * (starts + (0 if MONITORING else reentries))


def probe_calls(probe):
    """A driver that calls probe n times, so one measure covers many starts of it."""
    def calls(n):
        for i in range(n):
            probe(i)
    return calls


def probe_steps(probe, traced):
    """Steps scan_steps counts over CALIBRATION_CALLS calls of probe: quiet, then under traced(measure, fn, arg)."""
    calls = probe_calls(probe)
    return scan_steps(calls, CALIBRATION_CALLS), traced(scan_steps, calls, CALIBRATION_CALLS)


def calibrated_extra(fn, arg, traced):
    """Steps an active tracer adds to scan_steps(fn, arg), measured per start of layout code that opens on its def line.

    traced(measure, fn, arg) runs measure(fn, arg) under the hooks in question. Each probe runs one line per call. next_line
    must count one step per call, traced or not: hooks that add to it break the count itself, so they fail here instead of
    being calibrated away. same_line has a whole number per call, none under sys.monitoring, and whatever the hooks add per
    call counts once per start of that kind of code in fn(arg). Each SHAPE_PROBES probe must then gain exactly that much per
    same-line start it makes, so a CPython that traces comprehensions, generators or resumed frames apart fails here.
    """
    quiet, traced_steps = probe_steps(NEXT_LINE, traced)
    if quiet != CALIBRATION_CALLS or traced_steps != quiet:
        raise AssertionError(f"next_line counted {quiet} quiet and {traced_steps} traced steps for {CALIBRATION_CALLS} one-line calls, not one each")
    quiet, traced_steps = probe_steps(SAME_LINE, traced)
    added, rest = divmod(traced_steps - quiet, CALIBRATION_CALLS)
    if quiet % CALIBRATION_CALLS or added < 0 or rest:
        raise AssertionError(f"same_line counted {quiet} quiet and {traced_steps} traced steps for {CALIBRATION_CALLS} one-line calls, not a whole number each")
    for probe in SHAPE_PROBES:
        quiet, traced_steps = probe_steps(probe, traced)
        starts = code_starts(opens_on_its_def_line, probe_calls(probe), CALIBRATION_CALLS)
        if starts != predicted_starts(probe):
            raise AssertionError(f"{probe.__name__} made {starts} same-line starts in {CALIBRATION_CALLS} calls, not the {predicted_starts(probe)} the {'PY_START' if MONITORING else 'settrace call'} rule predicts")
        expected = added * starts
        if traced_steps - quiet != expected:
            raise AssertionError(f"the hooks added {traced_steps - quiet} steps to {CALIBRATION_CALLS} {probe.__name__} calls, not the {expected} its same-line starts predict")
    return added * code_starts(opens_on_its_def_line, fn, arg)


COVERAGE = "coverage==7.10.7"  # the last coverage release that still installs on Python 3.9


def coverage_counts():
    """Print per hook path the step and parse counts untraced and under coverage's C tracer as JSON; exit 3 without the C tracer."""
    import coverage
    steps_arg, drawing = '<g class="step"></g>', Assets.arrow_drawing(layout.MAX_ELEMENTS // 20)

    def counts():
        return {"steps": scan_steps(layout.strip_steps, steps_arg), "parses": code_starts(is_vertices, layout.check_svg, drawing)}
    out = {}
    for path in watch_paths():
        with path():
            quiet = counts()
            cov = coverage.Coverage(data_file=None, source=[str(LAYOUT_PY.parent)])

            def covered(measure, fn, arg):
                cov.start()
                try:
                    return measure(fn, arg)
                finally:
                    cov.stop()
            extra = calibrated_extra(layout.strip_steps, steps_arg, covered)
            cov.start()
            try:
                tracer = sys.gettrace()
                traced = counts()
                kept = sys.gettrace() is tracer
            finally:
                cov.stop()
        if type(tracer).__name__ != "CTracer":
            sys.exit(3)
        out[path.__name__] = {"quiet": quiet, "traced": traced, "extra": extra, "kept": kept}
    print(json.dumps(out))


LT = ord("<")
QUOTES = (ord('"'), ord("'"))
REPEATS = tuple(op for op in (sre.MAX_REPEAT, sre.MIN_REPEAT, getattr(sre, "POSSESSIVE_REPEAT", None)) if op is not None)


def tag_crossing_repeats(items, after=None):
    """Unbounded repeats that can read past a '<', except a run that stops at a quote it cannot match.

    The span charge counts the characters up to where a call stopped; a repeat like these reads further on a failed
    attempt, unseen by it.
    """
    out, items = [], list(items)
    for k, (op, av) in enumerate(items):
        nxt = items[k + 1] if k + 1 < len(items) else after
        if op in REPEATS:
            fenced = nxt is not None and nxt[0] == sre.LITERAL and nxt[1] in QUOTES and not can_start(av[2], nxt[1])
            if av[1] == sre.MAXREPEAT and can_start(av[2], LT) and not fenced:
                out.append(items[k])
            out += tag_crossing_repeats(av[2])
        elif op == sre.SUBPATTERN:
            out += tag_crossing_repeats(av[-1], nxt)
        elif op is getattr(sre, "ATOMIC_GROUP", None):
            out += tag_crossing_repeats(av, nxt)
        elif op == sre.BRANCH:
            out += [r for branch in av[1] for r in tag_crossing_repeats(branch, nxt)]
        elif op == sre.GROUPREF_EXISTS:
            out += [r for branch in av[1:] if branch for r in tag_crossing_repeats(branch, nxt)]
        elif op in (sre.ASSERT, sre.ASSERT_NOT):
            out += tag_crossing_repeats(av[1])
    return out


def layout_patterns():
    """Every pattern layout.py compiles at module level or hands to a re function as a literal."""
    patterns = {v.pattern for v in vars(layout).values() if isinstance(v, re.Pattern)}
    for n in ast.walk(ast.parse(LAYOUT_PY.read_text())):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and getattr(n.func.value, "id", "") == "re" \
                and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            patterns.add(n.args[0].value)
    return patterns


def unreadable_tags(s):
    """Brute force: the name of each <name whose scan meets a '<' or the end before a '>' outside quotes."""
    out = []
    for start in re.finditer(r"<(\w+)", s):
        quote, j = None, start.start() + 1
        while j < len(s) and s[j] != "<" and (quote or s[j] != ">"):
            if s[j] in "\"'":
                quote = None if quote == s[j] else quote or s[j]
            j += 1
        if j == len(s) or s[j] == "<":
            out.append(start[1])
    return out


def unreadable(tag):
    return f"<{tag}> holds a '<' or never closes, so the checks skip it: escape '<' as &lt; and close the tag"


def fresh_pairs(svg, opener, closer):
    """_closed without its memo: a fresh search for each opener's closer."""
    out, pos = [], 0
    while m := opener.search(svg, pos):
        close = closer(m)
        start = svg.find(close, m.end())
        if start < 0:
            pos = m.start() + 1
        else:
            pos = start + len(close)
            out.append((m.span(), start, pos))
    return out


def well_formed(fragment):
    try:
        ElementTree.fromstring(f"<r>{fragment}</r>")
    except ElementTree.ParseError:
        return False
    return True


def outermost_groups(svg, kind_of):
    """Brute force: each <g> closes at the first </g> that brings the depth count back to zero, outermost kept."""
    tags = list(layout._G_TAG.finditer(svg))
    pairs = []
    for j, m in enumerate(tags):
        if m[1] or m[2].endswith("/") or not kind_of(m):
            continue
        depth = 0
        for i in range(j, len(tags)):
            depth += -1 if tags[i][1] else not tags[i][2].endswith("/")
            if depth == 0:
                pairs.append((j, i, kind_of(m)))
                break
    return [p for p in pairs if not any(q[0] < p[0] and p[1] < q[1] for q in pairs)]


def flatten(errs):
    return [e for e in errs if "flatten coordinates" in e]


class Transforms(unittest.TestCase):
    def test_box_label_and_arrow_in_one_translated_group_are_reported(self):
        body = ('<g transform="translate(8 8)"><rect class="box" x="8" y="8" width="64" height="48"/>'
                '<text x="40" y="36" text-anchor="middle">api</text><path class="arrow" d="M72 32 H200"/></g>')
        self.assertEqual(flatten(layout.check_svg(svg(body))),
                         ["<g> transform 'translate(8 8)' hides its coordinates from the checks, flatten coordinates"])

    def test_box_under_a_scaled_group_is_reported(self):
        body = '<g transform="translate(16 16) scale(.5)"><rect class="box" width="64" height="48"/></g>'
        self.assertEqual(len(flatten(layout.check_svg(svg(body)))), 1)

    def test_transform_on_a_shape_text_or_arrow_is_reported(self):
        for el in ('<rect class="box" x="16" y="16" width="64" height="48" transform="rotate(4)"/>',
                   '<text x="40" y="40" transform="rotate(-90)">api</text>',
                   '<path class="arrow" d="M16 40 H200" transform="translate(0 8)"/>'):
            with self.subTest(el=el):
                self.assertEqual(len(flatten(layout.check_svg(svg(el)))), 1)

    def test_only_the_group_holding_layout_is_reported(self):
        body = ('<g class="glyph w" transform="translate(40 40)"><path d="M2 2 h12"/></g>'
                '<g class="icon" transform="translate(200 16) scale(.75)"><rect width="32" height="32"/><path d="M7 24 h18"/></g>'
                '<g transform="translate(8 8)"><text x="300" y="40">api</text></g>')
        self.assertEqual(flatten(layout.check_svg(svg(body))),
                         ["<g> transform 'translate(8 8)' hides its coordinates from the checks, flatten coordinates"])

    def test_group_without_the_icon_class_is_reported(self):
        body = '<g transform="translate(200 16) scale(.75)"><rect width="32" height="32"/><path d="M7 24 h18"/></g>'
        self.assertEqual(len(flatten(layout.check_svg(svg(body)))), 1)

    def test_icon_rect_with_explicit_x_y_and_layout_size_is_not_read(self):
        body = '<g class="icon" transform="translate(200 16) scale(.75)"><rect x="0" y="0" width="32" height="32"/></g>'
        self.assertEqual(layout.check_svg(svg(body)), [])

    def test_self_closing_or_unclosed_group_does_not_read_into_siblings(self):
        for body in ('<g transform="translate(8 8)"/><path d="M2 2 h12"/>',
                     '<g class="icon" transform="translate(8 8)"/><path d="M2 2 h12"/>',
                     '<g transform="translate(8 8)"><path d="M2 2 h12"/>'):
            with self.subTest(body=body):
                self.assertEqual(len(flatten(layout.check_svg(svg(body)))), 1)

    def test_layout_inside_a_glyph_or_icon_group_is_reported(self):
        for cls in ("glyph w", "icon"):
            for el in ('<text x="2" y="12">api</text>', '<use href="#aws-s3" width="32" height="32"/>',
                       '<rect class="box" width="64" height="48"/>'):
                with self.subTest(cls=cls, el=el):
                    errs = layout.check_svg(svg(f'<g class="{cls}" transform="translate(40 40)">{el}</g>'))
                    self.assertTrue(any("holds a text, use, group or classed element" in e for e in errs), errs)

    def test_group_nested_in_an_exempt_group_is_reported_and_its_tail_stays_exempt(self):
        head = '<g class="icon" transform="translate(200 16) scale(.75)">'
        body = f'{head}<g><path d="M2 2 h12"/></g><rect x="0" y="0" width="32" height="32"/></g>'
        self.assertEqual(layout.check_svg(svg(body)),
                         [f"icon group {head} nests the group <g>, exempt groups cannot nest groups"])

    def test_glyph_or_icon_group_without_a_transform_is_reported_and_its_body_checked(self):
        for cls in ("icon", "glyph w"):
            with self.subTest(cls=cls):
                errs = layout.check_svg(svg(f'<g class="{cls}"><rect x="2" y="2" width="36" height="36"/></g>'))
                self.assertIn(f'{cls.split()[0]} group <g class="{cls}"> has no transform, '
                              "only a transformed group is exempt from the checks", errs)
                self.assertIn("rect  at 2,2 size 36x36 is off the 8 grid", errs)
                self.assertIn("rect  at 2,2 closer than 8 to the canvas edge", errs)

    def test_icon_group_with_an_empty_transform_is_reported_and_its_body_checked(self):
        for t in ("", " "):
            with self.subTest(t=t):
                errs = layout.check_svg(svg(f'<g class="icon" transform="{t}"><rect x="2" y="2" width="36" height="36"/></g>'))
                self.assertIn(f'icon group <g class="icon" transform="{t}"> has no transform, '
                              "only a transformed group is exempt from the checks", errs)
                self.assertEqual(flatten(errs), [])
                self.assertIn("rect  at 2,2 size 36x36 is off the 8 grid", errs)

    def test_unclosed_transformed_icon_group_is_not_exempt_and_its_body_checked(self):
        errs = layout.check_svg(svg('<g class="icon" transform="translate(200 16)"><rect x="2" y="2" width="36" height="36"/>'))
        self.assertIn("rect  at 2,2 size 36x36 is off the 8 grid", errs)
        self.assertIn("<g> transform 'translate(200 16)' hides its coordinates from the checks, flatten coordinates", errs)

    def test_group_scans_grow_linearly(self):
        unclosed = '<g class="icon" transform="translate(8 8)">'
        nested = '<g class="icon" transform="translate(8 8)"><g class="step"><g></g></g></g>'
        for name, scan in (("exempt_groups", layout.exempt_groups), ("strip_steps", layout.strip_steps)):
            for unit in (unclosed, nested):
                with self.subTest(scan=name, unit=unit):
                    excess = excess_steps(scan, lambda n: unit * n)
                    self.assertLessEqual(abs(excess), LINEAR_SLACK, f"{excess} steps past linear, a sort of m units leaves about 2m")

    def test_group_pick_matches_a_depth_count_oracle_on_nested_closed_pairs(self):
        parts = ['<g class="icon" transform="translate(8 8)">', '<g class="glyph w" transform="translate(4 4)">',
                 '<g class="step">', "<g>", "</g>", "<g/>", '<path d="M2 2 h12"/>']
        step = lambda tag: bool(layout._STEP_CLASS.search(tag[2]))  # noqa: E731
        rng = random.Random(280)
        for _ in range(3000):
            body = "".join(rng.choice(parts) for _ in range(rng.randint(0, 14)))
            for kind_of in (layout._exempt_kind, step):
                self.assertEqual(layout._groups(body, kind_of)[1], outermost_groups(body, kind_of), body)

    def test_each_pass_of_a_one_line_loop_counts_one_step_on_python_3_9_and_3_13(self):
        loops = {"list comprehension": "return [1 for u in units]", "generator": "return sum(1 for u in units)",
                 "for": "for u in units: pass", "while": "i = 0\n    while i < len(units): i += 1"}
        for name, body in loops.items():
            with self.subTest(loop=name):
                probe = layout_function(f"def probe(units):\n    {body}\n")
                few, many = (scan_steps(probe, list(range(k)), charge=False) for k in (100, 300))
                self.assertEqual(many - few, 200, f"200 more passes of a one-line {name} loop counted {many - few} steps")

    def test_each_pass_of_a_multi_line_loop_counts_the_same_steps(self):
        probe = layout_function("def probe(units):\n    for u in units:\n        u += 1\n")
        f1, f2, f3 = (scan_steps(probe, list(range(k)), charge=False) for k in (100, 200, 300))
        self.assertEqual(f3 - f2, f2 - f1)
        self.assertGreaterEqual(f2 - f1, 200, "a two-line loop counted under one step per pass")

    def test_charge_off_counts_lines_only_and_charge_on_adds_the_c_work(self):
        sort = layout_function("def probe(units):\n    return sorted(units)\n")
        scan = layout_function("def probe(s):\n    return _TEXT.findall(s)\n")
        for name, probe, make, work in (("sorted", sort, lambda n: list(range(n, 0, -1)), lambda n: n * math.log2(n)),
                                        ("regex", scan, lambda n: "x" * n, lambda n: n)):
            with self.subTest(probe=name):
                off = {scan_steps(probe, make(n), charge=False) for n in (1000, 4000)}
                self.assertEqual(len(off), 1, f"charge=False counted C work in {name}: {off}")
                on = scan_steps(probe, make(4000)) - off.pop()
                self.assertGreaterEqual(on, int(work(4000)), f"charge=True added only {on} steps for {name}")

    def test_a_sort_of_one_unit_in_forty_breaks_the_slack(self):
        probe = types.FunctionType((lambda units: sorted(units[:len(units) // 40])).__code__, LAYOUT_GLOBALS)
        excess = excess_steps(probe, lambda n: list(range(n, 0, -1)))
        self.assertGreater(excess, LINEAR_SLACK, f"a sort of n / 40 units left {excess} excess steps, within the slack")

    def test_layout_orders_only_through_the_charged_sorted(self):
        tree = ast.parse(LAYOUT_PY.read_text())
        calls = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
        for n in ast.walk(tree):
            with self.subTest(line=getattr(n, "lineno", 0)):
                if isinstance(n, (ast.Import, ast.ImportFrom)):
                    names = {a.name.split(".")[0] for a in n.names} | {(getattr(n, "module", None) or "").split(".")[0]}
                    self.assertFalse(names & {"bisect", "heapq"}, "C-level ordering escapes the line count, use the charged sorted()")
                self.assertFalse(isinstance(n, ast.Attribute) and n.attr == "sort", "use sorted(), the step count charges it")
                if isinstance(n, ast.Name) and n.id == "sorted":
                    self.assertTrue(id(n) in calls, "call sorted() directly, an alias escapes the step count")

    def test_layout_c_level_scans_are_reviewed(self):
        tree = ast.parse(LAYOUT_PY.read_text())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                with self.subTest(line=n.lineno, src=ast.unparse(n)):
                    scan = n.func.attr in {"remove", "insert", "index", "count"} or n.func.attr == "pop" and n.args
                    self.assertFalse(scan, "a C-level list scan escapes the line count, use a dict, a set or a stack")
        found = c_scans(tree)
        for kind, fn, depth, src in sorted(found):
            with self.subTest(scan=(kind, fn, src)):
                self.assertIn((kind, fn, src), REVIEWED_SCANS, "a new C-level scan: check its cost, then add it")
                deepest = REVIEWED_SCANS[(kind, fn, src)][0]
                self.assertLessEqual(depth, deepest, f"runs at loop depth {depth}, deeper than the reviewed {deepest}: check its cost")
        self.assertEqual(REVIEWED_SCANS.keys() - {(k, f, s) for k, f, _, s in found}, set(), "reviewed scans gone from layout.py")

    def test_layout_regexes_hold_no_nested_unbounded_repeat(self):
        patterns = layout_patterns()
        self.assertGreater(len(patterns), 15)
        for pattern in patterns:
            with self.subTest(pattern=pattern):
                self.assertEqual(nested_repeats(sre.parse(pattern)), [],
                                 "a repeat inside a repeat can backtrack in C, unseen by the line count")

    def test_nested_repeat_check_flags_the_backtracking_shapes_only(self):
        cases = [("(a+)+", True), ("(?:x*y)*", True), ("(?:[^>]+|b)*", True), ("(a|b)*c+", False),
                 ('(?:[^"]|"[^"]*")*', False), ("(?:a*b)?", False), ('(?:a"[^"]*")*', False), ('(?:"[^"]*)*', True),
                 ('(?:"[^"]*"|[^>])*', True), ('(?:[^<>"\']|"[^<"]*"|\'[^<\']*\')*', False), ('(?:x|"[^x"]*")*', False),
                 ('(?:"[^\\s"]*"|\\s)*', False), ('(?:"[^"]*"|\\S)*', True), ('(?:a"[^"]*"|\\w)*', True),
                 ("(a)?(?(1)(?:b+)+|c)", True), ("(a)?(?(1)c|(?:b*)*)", True), ("(a)?(?(1)b+|c*)", False),
                 ('(?:"[^"]*"|[^\\d])*', True), ('(?:"[^"]*"|[\\d])*', False), ('(?:"[^"]*"|[a-z])*', False)]
        if hasattr(sre, "ATOMIC_GROUP"):
            cases += [("(?>(?:a+)+)", True), ("(?>a+)", False)]
        for pattern, nested in cases:
            with self.subTest(pattern=pattern):
                self.assertEqual(bool(nested_repeats(sre.parse(pattern))), nested)

    def test_layout_regexes_stop_at_a_tag_or_a_quote(self):
        patterns = layout_patterns()
        self.assertGreater(len(patterns), 15)
        for pattern in patterns:
            with self.subTest(pattern=pattern):
                self.assertEqual(tag_crossing_repeats(sre.parse(pattern)), [],
                                 "a repeat that reads past a '<' hides a failed attempt from the span charge")

    def test_layout_builds_no_pattern_at_run_time(self):
        """layout_patterns() reads module-level patterns and literals only, so a pattern built in a function escapes both checks."""
        self.assertEqual(runtime_pattern_errors(LAYOUT_PY.read_text()), [])

    def test_the_run_time_pattern_check_accepts_flags_and_flags_built_patterns(self):
        ok = ['X = re.compile("a", re.S)', 'X = re.compile(rf"{Y}")', 'X = re.compile("a", re.S | re.I)', 'def f(s):\n    return re.search("a", s, flags=re.M)']
        for src in ok:
            with self.subTest(src=src):
                self.assertEqual(runtime_pattern_errors(src), [])
        bad = {'def f(u, s):\n    return re.search(rf"{u}", s)': "a pattern built at run time",
               'def f(u):\n    return re.compile(u, re.S)': "a pattern built at run time",
               "R = re": "use re only as re.fn(...)",
               "def f(s):\n    return getattr(re, 'search')('a', s)": "use re only as re.fn(...)",
               "from re import search": "import re only as re",
               "import re as r": "import re only as re"}
        for src, err in bad.items():
            with self.subTest(src=src):
                errs = runtime_pattern_errors(src)
                self.assertTrue(errs and all(err in e for e in errs), errs)

    def test_tag_crossing_check_flags_runs_past_a_tag_only(self):
        cases = [(".*?", True), ("<a.*>", True), ('[^"]*', True), ('(?:[^"]*\\s)?x', True), ('[^"<]*', False),
                 ('"[^"]*"', False), ('="([^"]*)"', False), ("'[^']*'", False), ('"[^<"]*"', False), ("[^<>]+", False),
                 ('(?:[^<>"\']|"[^<"]*"|\'[^<\']*\')*', False), ('"(\\s*[^"\\s][^"]*)"', False), ("[\\d.]+px", False),
                 ('(a|[^x]*)"', True), ('[^\']*"', True)]
        for pattern, crossing in cases:
            with self.subTest(pattern=pattern):
                self.assertEqual(bool(tag_crossing_repeats(sre.parse(pattern))), crossing)

    def test_a_rescan_run_in_layout_globals_is_charged(self):
        probes = {"_find": lambda s: [layout._find(s, "</x>", i) for i in range(0, len(s), 3)],
                  "a pattern": lambda s: [layout._TEXT.search(s, i) for i in range(0, len(s), 3)],
                  "re": lambda s: [layout.re.search("</x>", s) for _ in range(0, len(s), 3)]}
        for name, probe in probes.items():
            with self.subTest(probe=name):
                excess = excess_steps(probe, lambda n: "<a>" * n)
                self.assertGreater(excess, 500, f"a rescan per unit left only {excess} excess steps, it is not charged")

    def test_layout_searches_strings_only_through_the_charged_find(self):
        tree = ast.parse(LAYOUT_PY.read_text())
        finder = next(f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "_find")
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in {"find", "rfind", "index", "rindex"}:
                with self.subTest(line=n.lineno, src=ast.unparse(n)):
                    self.assertTrue(finder.lineno <= n.lineno <= (finder.end_lineno or 0),
                                    "search strings through _find, the step count charges it")

    def test_exempt_group_nested_in_an_exempt_group_is_dropped_and_reported(self):
        inner = '<g class="glyph w" transform="translate(4 4)"><path d="M2 2 h12"/></g>'
        head = '<g class="icon" transform="translate(200 16)">'
        body = f'{head}{inner}<path d="M7 24 h18"/></g>'
        self.assertEqual([g[:3] for g in layout.exempt_groups(body)], [(0, len(body), "icon")])
        self.assertEqual(layout.check_svg(svg(body)),
                         [f'icon group {head} nests the group {inner[:inner.index(">") + 1]}, exempt groups cannot nest groups'])

    def test_sibling_exempt_groups_after_a_stray_closer_stay_exempt(self):
        icon = '<g class="icon" transform="translate(200 16)"><path d="M2 2 h12"/></g>'
        glyph = '<g class="glyph w" transform="translate(40 40)"><path d="M2 2 h12"/></g>'
        body = '</g>' + icon + glyph
        self.assertEqual([g[:3] for g in layout.exempt_groups(body)],
                         [(4, 4 + len(icon), "icon"), (4 + len(icon), len(body), "glyph")])

    def test_sibling_exempt_group_after_a_nested_exempt_pair_stays_exempt(self):
        icon = '<g class="icon" transform="translate(200 16)"><path d="M2 2 h12"/></g>'
        outer = f'<g class="icon" transform="translate(8 8)">{icon}</g>'
        body = outer + icon
        self.assertEqual([g[:3] for g in layout.exempt_groups(body)],
                         [(0, len(outer), "icon"), (len(outer), len(body), "icon")])

    def test_self_closing_transformed_icon_group_is_not_exempt_and_reported_once(self):
        el = '<g class="icon" transform="translate(8 8)"/>'
        self.assertEqual(layout.exempt_groups(el), [])
        self.assertEqual(layout.check_svg(svg(el)),
                         ["<g> transform 'translate(8 8)' hides its coordinates from the checks, flatten coordinates"])

    def test_exempt_group_inside_an_unclosed_one_stays_exempt(self):
        inner = '<g class="icon" transform="translate(8 8)"><path d="M2 2 h12"/></g>'
        groups = layout.exempt_groups('<g class="glyph w" transform="translate(40 40)">' + inner)
        self.assertEqual([(g[0], g[1]) for g in groups], [(48, 48 + len(inner))])

    def test_text_over_an_icon_group_area_is_still_checked(self):
        icon = '<g class="icon" transform="translate(200 16) scale(.75)"><g><path d="M2 2 h12"/></g><path d="M7 24 h18"/></g>'
        for body in (icon + '<text x="203" y="32">api</text>', '<text x="203" y="32">api</text>' + icon):
            with self.subTest(body=body):
                self.assertIn("text 'api' anchor x 203 is off the 4 half grid", layout.check_svg(svg(body)))

    def test_comment_holding_a_group_inside_an_exempt_group_does_not_hide_its_siblings(self):
        body = ('<g><g class="icon" transform="translate(200 16)"><!-- <g> --><path d="M2 2 h12"/></g>'
                '<text x="203" y="32">api</text></g>')
        self.assertEqual(layout.check_svg(svg(body)), ["text 'api' anchor x 203 is off the 4 half grid"])

    def test_step_group_holding_a_group_is_stripped_to_its_own_closing_tag(self):
        step = '<g class="step"><g><circle cx="203" cy="28" r="8"/></g><text x="203" y="32">1</text></g>'
        self.assertEqual(layout.check_svg(svg(step)), [])

    def test_step_group_holding_a_group_leaks_no_closer_into_an_exempt_group(self):
        step = '<g class="step"><g><circle cx="203" cy="28" r="8"/></g><text x="204" y="32">1</text></g>'
        body = f'<g class="icon" transform="translate(200 16)">{step}<path d="M2 2 h12"/></g><text x="203" y="60">api</text>'
        self.assertEqual(layout.check_svg(svg(body)), ["text 'api' anchor x 203 is off the 4 half grid"])

    def test_step_group_with_more_classes_spacing_or_attributes_is_stripped(self):
        for head in ('<g class="step hot">', '<g class="hot step">', '<g class=" step ">',
                     '<g  class="step" >', '<g id="s1" class="step">'):
            with self.subTest(head=head):
                step = f'{head}<circle cx="203" cy="28" r="8"/><text x="203" y="32">1</text></g>'
                self.assertEqual(layout.check_svg(svg(step)), [])

    def test_transform_in_or_on_a_step_group_is_reported(self):
        badge = '<circle cx="204" cy="28" r="8"/><text x="204" y="32" text-anchor="middle">1</text>'
        for step, tag in ((f'<g class="step" transform="translate(8 8)">{badge}</g>', "g"),
                          (f'<g class="step"><circle cx="204" cy="28" r="8" transform="translate(0 8)"/>{badge}</g>', "circle")):
            with self.subTest(step=step):
                errs = flatten(layout.check_svg(svg(step)))
                self.assertEqual(len(errs), 1, errs)
                self.assertTrue(errs[0].startswith(f"<{tag}> transform"), errs)

    def test_transform_on_a_step_group_with_an_exempt_class_is_reported(self):
        badge = '<circle cx="204" cy="28" r="8"/>'
        for head in ('<g class="step icon" transform="translate(8 8)">', '<g class="glyph step" transform="translate(8 8)">'):
            with self.subTest(head=head):
                errs = layout.check_svg(svg(f"{head}{badge}</g>"))
                self.assertEqual(flatten(errs), ["<g> transform 'translate(8 8)' hides its coordinates from the checks, "
                                                 "flatten coordinates"], errs)

    def test_icon_group_inside_a_step_group_is_checked(self):
        for icon, err in (('<g class="icon" transform="translate(200 16)"><text x="4" y="4">x</text></g>', "holds a text"),
                          ('<g class="icon"><path d="M2 2 h12"/></g>', "has no transform")):
            with self.subTest(icon=icon):
                errs = layout.check_svg(svg(f'<g class="step"><circle cx="204" cy="28" r="8"/>{icon}</g>'))
                self.assertEqual(len(errs), 1, errs)
                self.assertIn(err, errs[0])

    def test_glyph_group_with_a_malformed_head_inside_a_step_group_is_reported(self):
        glyph = '<g class="glyph w" transform="translate(40,40)"><path d="M2 2 h12"/></g>'
        errs = layout.check_svg(svg(f'<g class="step"><circle cx="204" cy="28" r="8"/>{glyph}</g>'))
        self.assertEqual(len(errs), 1, errs)
        self.assertIn('transform="translate(X Y)"', errs[0])

    def test_step_group_with_an_exempt_class_and_no_transform_is_a_plain_step(self):
        badge = '<circle cx="204" cy="28" r="8"/><text x="204" y="32" text-anchor="middle">1</text>'
        for head in ('<g class="step icon">', '<g class="glyph step">'):
            with self.subTest(head=head):
                self.assertEqual(layout.check_svg(svg(f"{head}{badge}</g>")), [])

    def test_check_svg_grows_linearly_with_step_groups_holding_exempt_groups(self):
        unit = ('<g class="step"><circle cx="204" cy="28" r="8"/>'
                '<g class="icon" transform="translate(200 16)"><path d="M2 2 h12"/></g>'
                '<g class="glyph w" transform="translate(40 40)"><path d="M2 2 h12"/></g></g>')
        excess = excess_steps(layout.check_svg, lambda n: svg(unit * n))
        self.assertLessEqual(abs(excess), LINEAR_SLACK, f"{excess} steps past linear, a sort of m units leaves about 2m")

    def test_single_quoted_attribute_in_a_step_group_is_reported(self):
        errs = layout.check_svg(svg("<g class=\"step\"><circle cx='204' cy=\"28\" r=\"8\"/></g>"))
        self.assertEqual(errs, ["<circle> has a single-quoted attribute, use double quotes"])

    def test_class_holding_step_inside_a_longer_name_is_not_a_step(self):
        for cls in ("steps", "stepper", "first-step"):
            with self.subTest(cls=cls):
                errs = layout.check_svg(svg(f'<g class="{cls}"><text x="203" y="32">1</text></g>'))
                self.assertEqual(errs, ["text '1' anchor x 203 is off the 4 half grid"])

    def test_glyph_in_another_form_names_the_expected_one(self):
        for t in ("translate(40,40)", "translate(-8 40)", "translate(40 40) rotate(4)"):
            with self.subTest(t=t):
                errs = layout.check_svg(svg(f'<g class="glyph w" transform="{t}"><path d="M2 2 h12"/></g>'))
                self.assertTrue(any('transform="translate(X Y)"' in e for e in errs), errs)

    def test_single_quoted_attribute_is_reported(self):
        for el in ("<g transform='translate(8 8)'><rect class=\"box\" width=\"64\" height=\"48\"/></g>",
                   "<rect class='box' x='16' y='16' width='64' height='48'/>"):
            with self.subTest(el=el):
                errs = layout.check_svg(svg(el))
                self.assertTrue(any("single-quoted attribute, use double quotes" in e for e in errs), errs)

    def test_single_quoted_attribute_after_a_value_holding_a_closing_bracket_is_reported(self):
        errs = layout.check_svg(svg('<path aria-label="a > b" fill=\'none\'/>'))
        self.assertIn("<path> has a single-quoted attribute, use double quotes", errs)

    def test_paint_transforms_and_defs_or_symbol_transforms_are_not_reported(self):
        body = ('<linearGradient id="a" gradientTransform="rotate(45)"/><pattern id="b" patternTransform="scale(2)"/>'
                '<defs><g transform="translate(8 8)"><rect class="box" width="64" height="48"/></g></defs>'
                '<symbol id="c" viewBox="0 0 10 10"><g transform="scale(2)"><text x="1" y="1">x</text></g></symbol>')
        self.assertEqual(layout.check_svg(svg(body)), [])


class QuotedBrackets(unittest.TestCase):
    def test_bracket_in_a_group_attribute_keeps_the_group_exempt(self):
        body = '<g class="icon" aria-label="a > b" transform="translate(200 16)"><rect x="0" y="0" width="32" height="32"/></g>'
        self.assertEqual(layout.check_svg(svg(body)), [])

    def test_bracket_in_a_rect_attribute_keeps_the_grid_check(self):
        errs = layout.check_svg(svg('<rect class="box" aria-label="a > b" x="2" y="16" width="36" height="48"/>'))
        self.assertIn("rect box at 2,16 size 36x48 is off the 8 grid", errs)

    def test_bracket_in_a_text_attribute_keeps_the_anchor_check(self):
        errs = layout.check_svg(svg('<text aria-label="a > b" x="203" y="32">api</text>'))
        self.assertIn("text 'api' anchor x 203 is off the 4 half grid", errs)

    def test_bracket_in_a_path_attribute_keeps_the_crossing_check(self):
        errs = layout.check_svg(svg(BOXES + '<path class="arrow" aria-label="a > b" d="M8 40 H300"/>'))
        self.assertEqual(len(crossings(errs)), 2, errs)

    def test_bracket_in_a_use_attribute_keeps_the_shape(self):
        self.assertEqual(layout.shapes('<use aria-label="a > b" href="#s3" x="16" y="16" width="32" height="32"/>'),
                         [(16, 16, 48, 48, "#s3 at 16,16")])

    def test_bracket_before_a_transform_keeps_the_transform_check(self):
        el = '<rect class="box" aria-label="a > b" x="16" y="16" width="64" height="48" transform="rotate(4)"/>'
        self.assertEqual(flatten(layout.check_svg(svg(el))),
                         ["<rect> transform 'rotate(4)' hides its coordinates from the checks, flatten coordinates"])

    def test_bracket_inside_a_quoted_value_is_reported(self):
        for el, tag in (('<rect class="box" title="a<b" x="16" y="16" width="64" height="48"/>', "rect"),
                        ('<text title="a<b" x="204" y="32">api</text>', "text"),
                        ("<path class=\"arrow\" title='a<b' d=\"M8 40 H300\"/>", "path"),
                        ('<g class="icon" title="a<b" transform="translate(200 16)"><path d="M2 2 h12"/></g>', "g")):
            with self.subTest(el=el):
                self.assertIn(unreadable(tag), layout.check_svg(svg(el)))

    def test_tag_that_never_closes_is_reported(self):
        for el, tag in (('<rect class="box" x="16" y="16" width="64" height="48"', "rect"),
                        ('<text x="204" y="32" <tspan>api</tspan></text>', "text")):
            with self.subTest(el=el):
                self.assertIn(unreadable(tag), layout.check_svg(el + svg("")))

    def test_bracket_escaped_in_a_quoted_value_is_read(self):
        errs = layout.check_svg(svg('<rect class="box" title="a&lt;b" x="2" y="16" width="36" height="48"/>'))
        self.assertIn("rect box at 2,16 size 36x48 is off the 8 grid", errs)
        self.assertEqual([e for e in errs if "never closes" in e], [])

    def test_attribute_inside_a_single_quoted_value_is_not_read(self):
        self.assertEqual(layout._attrs(""" class="box" data-n='x="3"' y="16" """), {"class": "box", "y": "16"})


class ClosedPairs(unittest.TestCase):
    def test_memo_matches_a_fresh_search_per_opener_for_any_closer_choice(self):
        opener = re.compile(r"<(a|b)>")
        closers = {"by kind": lambda m: f"</{m[1]}>", "by position": lambda m: "</a>" if m.start() % 2 else "</b>",
                   "fixed": lambda m: "</a>"}
        parts = ["<a>", "<b>", "</a>", "</b>", "x"]
        rng = random.Random(2)
        for _ in range(3000):
            body = "".join(rng.choice(parts) for _ in range(rng.randint(0, 12)))
            for name, closer in closers.items():
                with self.subTest(closer=name, body=body):
                    got = [(m.span(), start, end) for m, start, end in layout._closed(body, opener, closer)]
                    self.assertEqual(got, fresh_pairs(body, opener, closer))

    def test_an_opener_ending_before_an_earlier_one_is_refused(self):
        with self.assertRaises(ValueError):
            layout._closed("abbbc", re.compile("ab+c|b"), lambda m: "zz")


class CommentsAndCdata(unittest.TestCase):
    def test_commented_out_viewbox_before_the_root_is_not_read(self):
        self.assertEqual(layout.check_svg('<!-- viewBox="0 0 10 10" -->' + svg("")), [])

    def test_comment_opener_inside_cdata_does_not_hide_the_elements_after_it(self):
        body = ('<style><![CDATA[ .a::after { content: "<!--"; } ]]></style>'
                '<text x="203" y="32">api</text><!-- note -->')
        self.assertEqual(layout.check_svg(svg(body)), ["text 'api' anchor x 203 is off the 4 half grid"])

    def test_cdata_opener_inside_a_comment_does_not_hide_the_elements_after_it(self):
        body = '<!-- <![CDATA[ --><text x="203" y="32">api</text><style>]]></style>'
        self.assertEqual(layout.check_svg(svg(body)), ["text 'api' anchor x 203 is off the 4 half grid"])

    def test_cdata_label_inside_text_is_read(self):
        for label in ("api", "a<b> & c"):
            with self.subTest(label=label):
                errs = layout.check_svg(svg(f'<text x="203" y="32"><![CDATA[{label}]]></text>'))
                self.assertEqual(errs, [f"text '{label}' anchor x 203 is off the 4 half grid"])

    def test_cdata_inside_style_or_script_adds_no_element(self):
        markup = '<g transform="translate(8 8)"><text x="203" y="32">x</text></g>'
        for body in (f"<style><![CDATA[ .a::after {{ content: '{markup}'; }} ]]></style>",
                     f'<script><![CDATA[ if (a < b && c > d) {{ el.innerHTML = "{markup}"; }} ]]></script>'):
            with self.subTest(body=body[:8]):
                self.assertEqual(layout.check_svg(svg(body)), [])

    def test_a_bare_less_than_in_a_script_or_style_is_not_read_as_a_tag(self):
        for body in ("<script>if (a<b) { go(); }</script>", "<style>.a::after { content: '<b'; }</style>"):
            with self.subTest(body=body[:8]):
                errs = layout.check_svg(svg(body + '<text x="203" y="32">api</text>'))
                self.assertEqual(errs, ["text 'api' anchor x 203 is off the 4 half grid"])

    def test_a_self_closing_strip_tag_does_not_hide_the_markup_after_it(self):
        for tag in ("defs", "script", "style", "symbol"):
            for opener in (f"<{tag}/>", f'<{tag} id="a/b" />'):
                with self.subTest(opener=opener):
                    errs = layout.check_svg(svg(f'{opener}<text x="203" y="32">api</text></{tag}>'))
                    self.assertEqual(errs, ["text 'api' anchor x 203 is off the 4 half grid"])

    def test_cdata_label_inside_a_nested_tspan_is_read(self):
        errs = layout.check_svg(svg('<text x="203" y="32"><tspan><![CDATA[a<b]]></tspan></text>'))
        self.assertEqual(errs, ["text 'a<b' anchor x 203 is off the 4 half grid"])

    def test_unterminated_comment_or_cdata_hides_nothing(self):
        for opener in ("<!-- ", "<![CDATA[ "):
            with self.subTest(opener=opener):
                errs = layout.check_svg(svg(opener + '<text x="203" y="32">api</text>'))
                self.assertEqual(errs, ["text 'api' anchor x 203 is off the 4 half grid"])


class LinearScans(unittest.TestCase):
    UNCLOSED = ("<!--", "<![CDATA[", "<defs>", "<script>", "<style>", "<symbol>", "<text>", "<text>x<",
                "<a ", '<a "', "<a '", "<g ", "<rect ", "<use ", "<path ")

    def test_check_svg_steps_grow_linearly_on_unclosed_markup(self):
        cases = [(u, lambda n, u=u: svg(u * n)) for u in self.UNCLOSED] + [
            ("transforms in one unclosed tag", lambda n: svg("<a" + ' transform="x"' * n)),
            ("brackets in one text", lambda n: svg('<text x="8" y="8">' + "<b" * n + "</text>")),
            ("brackets in quoted values", lambda n: svg('<rect title="a<b" x="8"/>' * n)),
            ("one long attribute name", lambda n: svg("<rect " + "a" * 4 * n + "/>")),
        ]
        for name, make in cases:
            with self.subTest(unit=name):
                excess = excess_steps(layout.check_svg, make)
                self.assertLessEqual(abs(excess), LINEAR_SLACK, f"{excess} steps past linear, a sort of m units leaves about 2m")

    def test_one_pass_scans_match_the_lazy_regexes_on_well_formed_markup(self):
        old_token = r"""(?:[^>"']|"[^"]*"|'[^']*')"""
        opaque = re.compile(r"<!--.*?-->|<!\[CDATA\[.*?\]\]>", re.S)
        strip = re.compile(r"""<(defs|script|style|symbol)\b(?!(?:[^<>"']|"[^<"]*"|'[^<']*')*/>).*?</\1>""", re.S)
        attr = re.compile(r"""([\w:-]+)="([^"]*)"|'[^']*'""")
        parts = ["<!--", "-->", "<![CDATA[", "]]>", "<defs>", "</defs>", "<script>", "</script>", "<style>", "</style>",
                 "<symbol>", "</symbol>", "if (a<b)", "<defs/>", "<script />", '<style media="x"/>', '<symbol id="s"/>',
                 '<style title="a>b"/>', "<defs id='a>b'/>", '<style title="a>b">', "<symbol aria-label='x>y'>",
                 '<text x="8" y="16">', "</text>", '<tspan class="b">', "</tspan>", "a > b", "&lt;", '<rect x="1"/>',
                 '<g transform="translate(1 1)">', "</g>", '<rect transform=" " x="1"/>', "<a data-n='x=\"3\"' y=\"2\">",
                 '<path aria-label="a > b" transform="rotate(4)" d="M0 0"/>', '<use href="#s" transform="scale(2)" />']
        unreadable_parts = ['<rect title="a<b" x="1"/>', '<text x="8" title="a<b">', "<rect ", '<g transform="translate(1 1)"',
                            "<a <b>", '<text x="8"', "<a title='a<b' transform=\"scale(2)\">", '<path d="M0 0']
        rng = random.Random(16)
        clean = mixed = 0
        for _ in range(6000):
            alphabet = parts + unreadable_parts if rng.random() < 0.5 else parts
            body = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 16)))
            visible = strip.sub("", opaque.sub(lambda m: layout._opaque(m[0]), body))
            self.assertEqual(layout._visible(body), visible, body)
            bad = unreadable_tags(visible)
            self.assertEqual(layout.bracket_errors(visible), [unreadable(t) for t in bad], body)
            clean += not bad
            mixed += bool(bad)
            # The old token reads past a '<', so it is the oracle only where every tag is readable.
            for token in [layout._ATTR_TOKEN] + ([] if bad else [old_token]):
                text = re.compile(rf"<text\b({token}*)>(.*?)</text>", re.S)
                transformed = re.compile(rf'<(\w+)\b{token}*?\stransform="(\s*[^"\s][^"]*)"{token}*>')
                self.assertEqual(layout._text_bodies(visible), text.findall(visible), body)
                self.assertEqual(layout.transform_errors(visible),
                                 [f"<{m[1]}> transform '{m[2]}' hides its coordinates from the checks, flatten coordinates"
                                  for m in transformed.finditer(visible)], body)
            for _, attrs in layout._TAG.findall(visible):
                self.assertEqual(layout._attrs(attrs), {m[1]: m[2] for m in attr.finditer(attrs) if m[1]}, attrs)
        self.assertGreater(clean, 1500)
        self.assertGreater(mixed, 1500)
        inner = ["a > b", "&lt;", "x", '<tspan class="b">', '<tspan aria-label="a > b">', "</tspan>", "<tspan/>"]
        checked = 0
        for _ in range(3000):
            label = "".join(rng.choice(inner) for _ in range(rng.randint(0, 8)))
            if well_formed(label):
                checked += "<" in label
                self.assertEqual(layout.texts(svg(f'<text x="8" y="16">{label}</text>')),
                                 layout.texts(svg(f'<text x="8" y="16">{re.sub(r"<[^>]+>", "", label)}</text>')), label)
        self.assertGreater(checked, 300)


class Hooks(unittest.TestCase):
    def test_counts_under_the_coverage_c_tracer_match_the_quiet_counts(self):
        uv = shutil.which("uv")
        self.assertIsNotNone(uv, "this test installs coverage through uv: install uv")
        child = "import sys; sys.path.insert(0, sys.argv[1]); import test_layout; test_layout.coverage_counts()"
        run = subprocess.run([uv, "run", "--no-project", "--quiet", "--python", sys.executable, "--with", COVERAGE,
                              "python", "-I", "-B", "-c", child, str(Path(__file__).resolve().parent)],
                             env={**os.environ, "COVERAGE_CORE": "ctrace"}, capture_output=True, text=True, check=False, timeout=600)
        if run.returncode == 3:
            raise unittest.SkipTest(f"{COVERAGE} has no C tracer on Python {platform.python_version()}: no compiled wheel of it fits this Python")
        self.assertEqual(run.returncode, 0, run.stderr)
        counts = json.loads(run.stdout)
        self.assertEqual(list(counts), [p.__name__ for p in watch_paths()], "the coverage child left out a hook path")
        for path, c in counts.items():
            with self.subTest(path=path):
                self.assertTrue(c["kept"], f"a count replaced coverage's tracer: {c}")
                self.assertEqual(c["traced"]["steps"], c["quiet"]["steps"] + c["extra"], f"steps under coverage: {c}")
                self.assertEqual(c["traced"]["parses"], c["quiet"]["parses"], f"parses under coverage: {c}")
                self.assertEqual(c["quiet"]["parses"], layout.MAX_ELEMENTS // 20, f"one parse per arrow path: {c}")

    def test_the_interpreter_still_sends_the_events_the_counters_read(self):
        if MONITORING:
            for name in ("PY_START", "LINE", "JUMP", "CALL"):
                self.assertTrue(hasattr(MONITORING.events, name), f"sys.monitoring.events.{name} is gone, a counter registers it")
            self.assertTrue(hasattr(MONITORING, "DISABLE"), "sys.monitoring.DISABLE is gone, the foreign tool returns it")
        seen = {"trace": set(), "profile": set()}

        def tracer(frame, event, _):
            seen["trace"].add(event)
            return tracer

        def profiler(frame, event, _):
            seen["profile"].add(event)
        for hook, fn in (("trace", tracer), ("profile", profiler)):
            with hooked(lambda _: fn, hook):
                layout._vertices("M8 8 H16")
        for hook, names in (("trace", {"call", "line", "return"}), ("profile", {"call", "return", "c_call", "c_return"})):
            with self.subTest(hook=hook):
                missing = sorted(names - seen[hook])
                self.assertEqual(missing, [], f"sys.set{hook} no longer sends {missing}, the settrace or profile counter reads them")

    def test_chaining_gives_the_active_tracer_the_events_it_gets_alone(self):
        def events_seen(measure):
            events = []

            def local(frame, event, _):
                events.append(event)

            def tracer(frame, event, _):
                if frame.f_globals is vars(layout):
                    events.append(event)
                    return local
            with hooked(lambda _: tracer):
                measure()
            return events
        arg = '<g class="step"></g>'
        alone = events_seen(lambda: layout.strip_steps(arg))
        with without_monitoring():
            chained = events_seen(lambda: scan_steps(layout.strip_steps, arg))
        self.assertGreater(alone.count("line"), 1, f"the tracer alone saw {alone}, too few line events to compare")
        self.assertEqual(chained, alone, "chaining changed the events a tracer whose local returns None receives")

    def test_a_tracer_that_clears_itself_stays_cleared_under_the_chain(self):
        def cleared(measure):
            events = []

            def tracer(frame, event, _):
                if frame.f_globals is vars(layout):
                    events.append(event)
                    sys.settrace(None)
            with hooked(lambda _: tracer):
                measure()
                after = sys.gettrace()
            return events, after
        arg = '<g class="step"></g>'
        alone = cleared(lambda: layout.strip_steps(arg))
        with without_monitoring():
            chained = cleared(lambda: scan_steps(layout.strip_steps, arg))
        self.assertEqual(alone, (["call"], None), "a tracer that clears itself must see one call event and leave no tracer")
        self.assertEqual(chained, alone, "the chain put a tracer back after the tracer cleared itself")

    def test_counts_under_foreign_hooks_match_the_quiet_counts_and_keep_the_hooks(self):
        steps_arg, n = '<g class="step"></g>', layout.MAX_ELEMENTS // 20
        drawing = Assets.arrow_drawing(n)
        finished = []
        for path in watch_paths():
            with self.subTest(path=path.__name__), path():
                quiet = scan_steps(layout.strip_steps, steps_arg)
                extra = calibrated_extra(layout.strip_steps, steps_arg, lambda measure, fn, arg: under_foreign_hooks(measure, fn=fn, arg=arg)[1])
                seen, traced = under_foreign_hooks(scan_steps, fn=layout.strip_steps, arg=steps_arg)
                self.assertEqual(traced, quiet + extra, f"{traced} steps under an active tracer, not {quiet} quiet plus the {extra} the probes measured")
                self.assertIn(True, seen, "the step count never reached the tracer active before it")
                seen, parses = under_foreign_hooks(functools.partial(code_starts, is_vertices), fn=layout.check_svg, arg=drawing)
                self.assertGreaterEqual(parses, n, f"_vertices counted {parses} starts for {n} arrow paths under foreign hooks, an undercount")
                self.assertEqual(parses, n, f"_vertices ran {parses} times for {n} arrow paths under foreign hooks")
                self.assertIn(True, seen, "the parse count never reached the tracer active before it")
                finished.append(path.__name__)
        self.assertIn("without_monitoring", finished, "the settrace fallback never finished its counts")

    def test_every_count_runs_the_settrace_fallback_and_from_3_12_sys_monitoring_too(self):
        paths = (["nullcontext"] if hasattr(sys, "monitoring") else []) + ["without_monitoring"]
        self.assertEqual([p.__name__ for p in watch_paths()], paths, "a hook path this Python can run left the counts")
        events = {"nullcontext": "PY_START", "without_monitoring": "call"}
        for path in watch_paths():
            with self.subTest(path=path.__name__), path():
                hooks = []
                code_starts(lambda code: code is NEXT_LINE.__code__, NEXT_LINE, 0, hooks)
                self.assertEqual(hooks, [events[path.__name__]], f"the {path.__name__} path counted next_line through {hooks}")

    def test_a_count_after_foreign_hooks_sees_what_a_count_before_saw(self):
        calls = probe_calls(NEXT_LINE)

        def counts():
            return scan_steps(calls, CALIBRATION_CALLS), code_starts(lambda code: code is NEXT_LINE.__code__, calls, CALIBRATION_CALLS)
        before = counts()
        under_foreign_hooks(scan_steps, fn=calls, arg=CALIBRATION_CALLS)
        self.assertEqual(before, (CALIBRATION_CALLS, CALIBRATION_CALLS), f"next_line counted {before} steps and starts for {CALIBRATION_CALLS} calls")
        self.assertEqual(counts(), before, "the foreign tool's disabled events outlived it and hid steps or starts from a later count")

    def test_the_probes_match_the_answers_measured_on_this_release(self):
        required = bool(os.environ.get("DIAGRAM_TESTS_REQUIRE_MEASURED_RELEASE"))
        for probe, answer, measured, edit in (
            ("generator close", close_resumes_the_frame(), measured_close_resumes(), f"list {RUNNING_RELEASE!r} in CLOSE_SKIPS_THE_FRAME_ON exactly when the answer is 0"),
            ("comprehension frame", comprehension_frames(SHAPE_PROBES[0]), measured_comprehension_frames(), "move the release < (3, 12) cut in measured_comprehension_frames to give the probe's answer here"),
        ):
            with self.subTest(probe=probe):
                self.assertIn(answer, (0, 1))
                if measured is None:
                    note_unmeasured(probe_mismatch(probe, answer, measured, edit, required=True))
                mismatch = probe_mismatch(probe, answer, measured, edit, required)
                if mismatch:
                    self.fail(mismatch)

    def test_the_close_probe_gives_the_answer_this_ci_leg_pins(self):
        pinned = os.environ.get("DIAGRAM_TESTS_CLOSE_ANSWER")
        if not pinned:
            if os.environ.get("CI") == "true":
                self.fail("DIAGRAM_TESTS_CLOSE_ANSWER is unset or empty on CI, so this leg pins no close answer: set close-answer on its matrix entry")
            self.skipTest("DIAGRAM_TESTS_CLOSE_ANSWER is unset, so outside CI no close answer is pinned")
        answer = close_resumes_the_frame()
        wrong = f"the close probe answered {answer} on Python {platform.python_version()}, where this leg pins {pinned}"
        if answer != int(pinned) and measured_close_resumes() is None and note_unmeasured(f"{wrong}: measure the release, add {RUNNING_RELEASE!r} to MEASURED_RELEASES, then correct close-answer on the leg"):
            return
        self.assertEqual(answer, int(pinned), wrong)

    def test_a_ci_leg_without_a_pinned_close_answer_fails_and_a_local_run_skips(self):
        for ci, outcome in (("true", "failures"), ("", "skipped")):
            with self.subTest(ci=ci), mock.patch.dict(os.environ, {"CI": ci, "DIAGRAM_TESTS_CLOSE_ANSWER": ""}):
                result = unittest.TestResult()
                Hooks("test_the_close_probe_gives_the_answer_this_ci_leg_pins").run(result)
                self.assertEqual({name: len(getattr(result, name)) for name in ("failures", "errors", "skipped")}, {"failures": 0, "errors": 0, "skipped": 0, outcome: 1})

    def check_unlisted_release_paths(self, running):
        """Run the table and pin tests as if on release running, unlisted then listed, and check the failures and notes each case gives."""
        answer = close_resumes_the_frame()
        table, pin = "test_the_probes_match_the_answers_measured_on_this_release", "test_the_close_probe_gives_the_answer_this_ci_leg_pins"
        unlisted, listed = MEASURED_RELEASES - {running}, MEASURED_RELEASES | {running}
        cases = ((unlisted, "", True, (table, pin), 0, 3), (unlisted, "1", True, (table, pin), 2, 3), (unlisted, "", False, (pin,), 1, 0), (listed, "", True, (pin,), 1, 0))
        for releases, required, noted, names, failures, notes_expected in cases:
            with self.subTest(running=running, listed=releases is listed, required=required, noted=noted), tempfile.TemporaryDirectory() as tmp:
                notes = Path(tmp) / "unmeasured.txt"
                env = {"DIAGRAM_TESTS_UNMEASURED_FILE": str(notes) if noted else "", "DIAGRAM_TESTS_REQUIRE_MEASURED_RELEASE": required, "DIAGRAM_TESTS_CLOSE_ANSWER": str(1 - answer)}
                with mock.patch.dict(os.environ, env), mock.patch.dict(globals(), MEASURED_RELEASES=releases, RUNNING_RELEASE=running):
                    result = unittest.TestResult()
                    for name in names:
                        Hooks(name).run(result)
                written = [json.loads(line) for line in notes.read_text().splitlines()] if notes.exists() else []
                self.assertEqual((len(result.failures), len(result.errors)), (failures, 0), result.failures)
                self.assertEqual(len(written), notes_expected, written)
                for note in written:
                    self.assertEqual(sorted(note), ["kind", "message", "release"], note)
                    self.assertEqual(note["kind"], NOTE_KINDS[0], note)
                    self.assertEqual(note["release"], platform.python_version(), note)
                    self.assertEqual(self.key_to_add(note["message"], releases, running), running, note)

    def key_to_add(self, note, releases, running):
        """The entry note says to add to MEASURED_RELEASES, checked to be one the lookup on release running then accepts."""
        entry = re.search(r"add (\(.*?\)) to MEASURED_RELEASES", note)
        if entry is None:
            self.fail(f"the note names no entry to add to MEASURED_RELEASES: {note}")
        key = ast.literal_eval(entry[1])
        with mock.patch.dict(globals(), MEASURED_RELEASES=releases | {key}, RUNNING_RELEASE=running):
            self.assertIsNotNone(measured_close_resumes(), f"adding {key!r} from the note still leaves {running!r} unlisted: {note}")
        return key

    def test_an_unlisted_release_reaches_the_notes_file_and_fails_only_when_required(self):
        self.check_unlisted_release_paths(max(MEASURED_RELEASES))

    def test_a_prerelease_is_looked_up_by_its_full_version(self):
        final, prerelease = (3, 15, 0), (3, 15, 0, "alpha", 1)
        self.assertEqual((release_key((*final, "final", 0)), release_key(prerelease)), (final, prerelease))
        for running, releases, skips, expected in ((prerelease, {final}, set(), None), (final, {prerelease}, set(), None), (prerelease, {prerelease}, set(), 1), (prerelease, {prerelease}, {prerelease}, 0)):
            with self.subTest(running=running, releases=releases, skips=skips), mock.patch.dict(globals(), RUNNING_RELEASE=running, MEASURED_RELEASES=releases, CLOSE_SKIPS_THE_FRAME_ON=skips):
                self.assertEqual(measured_close_resumes(), expected)
        with mock.patch.dict(globals(), RUNNING_RELEASE=prerelease, MEASURED_RELEASES={prerelease}):
            self.assertEqual(measured_comprehension_frames(), 0)
        self.check_unlisted_release_paths(prerelease)

    def test_a_probe_mismatch_names_both_answers_and_the_entry_to_correct(self):
        self.assertIsNone(probe_mismatch("stand-in", 1, None, "EDIT"), "an unmeasured release must trust the probe")
        self.assertIsNone(probe_mismatch("stand-in", 0, 0, "EDIT"))
        self.assertIsNone(probe_mismatch("stand-in", 0, 0, "EDIT", required=True))
        self.assertRegex(
            str(probe_mismatch("stand-in", 1, None, "EDIT", required=True)),
            rf"^Python {re.escape(platform.python_version())} is not in MEASURED_RELEASES, so nothing checks the stand-in probe's answer of 1: .*, add {re.escape(repr(RUNNING_RELEASE))} to MEASURED_RELEASES, and EDIT$",
        )
        self.assertRegex(
            str(probe_mismatch("stand-in", 1, 0, "EDIT")),
            rf"^the stand-in probe answered 1 on Python {re.escape(platform.python_version())}, where the table gives 0: if the probe is right, EDIT$",
        )

    def test_the_close_probe_hides_its_frames_from_an_outer_tracer(self):
        seen = []

        def tracer(frame, event, _):
            seen.append(frame.f_code.co_name)
        with hooked(lambda _: tracer):
            close_resumes_the_frame.__wrapped__()
        self.assertIn("close_resumes_the_frame", seen, "the outer tracer missed the probe call itself, so it proves nothing")
        self.assertNotIn("paused_then_freed", seen, "the close probe ran under the outer tracer instead of a cleared one")

    def test_the_close_probe_ignores_an_outer_tracer_that_clears_itself(self):
        quiet = close_resumes_the_frame.__wrapped__()

        def tracer(frame, event, _):
            if frame.f_code.co_name == "<genexpr>":
                sys.settrace(None)
        with hooked(lambda _: tracer):
            traced = close_resumes_the_frame.__wrapped__()
            after = sys.gettrace()
        self.assertEqual(traced, quiet, "an outer tracer changed the close probe's answer")
        self.assertIs(after, tracer, "the close probe did not put the outer tracer back")

    def test_calibration_fails_on_hooks_that_add_steps_to_one_code_shape(self):
        self.assertEqual([p.__name__ for p in SHAPE_PROBES], ["comprehension", "resumed", "resumed_on_its_line"])
        for probe in SHAPE_PROBES:
            with self.subTest(probe=probe.__name__):
                def traced(measure, fn, arg, probe=probe):
                    return measure(fn, arg) + code_starts(lambda code: code is probe.__code__, fn, arg)
                with self.assertRaisesRegex(AssertionError, f"steps to {CALIBRATION_CALLS} {probe.__name__} calls"):
                    calibrated_extra(layout.strip_steps, '<g class="step"></g>', traced)

    def test_foreign_hooks_skip_on_a_full_set_of_tool_ids_or_beside_another_tool(self):
        def raised(exc):
            def measure(fn, arg):
                raise exc
            try:
                under_foreign_hooks(measure, fn=len, arg="")
            except Exception as err:
                return type(err)
        self.assertIs(raised(NoFreeToolId("all taken")), NoFreeToolId, "a full set of tool ids must stay a skip")
        self.assertIs(raised(unittest.SkipTest("a tracer is active")), AssertionError, "any other skip must fail")
        if MONITORING:
            held = [i for i in range(6) if MONITORING.get_tool(i) is None]
            for i in held:
                MONITORING.use_tool_id(i, "layout-crowd")
            try:
                with self.assertRaisesRegex(NoFreeToolId, "every sys.monitoring tool id is taken"):
                    under_foreign_hooks(scan_steps, fn=layout.strip_steps, arg="")
            finally:
                for i in held:
                    MONITORING.free_tool_id(i)
            MONITORING.use_tool_id(held[0], "coverage.py")
            try:
                with self.assertRaisesRegex(unittest.SkipTest, rf"tool holds id {held[0]} \(coverage\.py\): restarting events .*, and CI fails on the skip"):
                    under_foreign_hooks(scan_steps, fn=layout.strip_steps, arg="")
            finally:
                MONITORING.free_tool_id(held[0])


class Assets(unittest.TestCase):
    def test_a_fresh_templates_run_reproduces_every_shipped_template(self):
        scripts = Path(__file__).resolve().parents[1]
        shipped = sorted((scripts.parent / "assets" / "templates").glob("*.svg"))
        self.assertGreater(len(shipped), 10)
        with tempfile.TemporaryDirectory() as out:
            run = subprocess.run([sys.executable, "-I", "-B", str(scripts / "templates.py"), out],
                                 capture_output=True, text=True, check=False)
            self.assertEqual(run.returncode, 0, run.stderr)
            fresh = sorted(Path(out).glob("*.svg"))
            self.assertEqual([p.name for p in fresh], [p.name for p in shipped])
            for new, old in zip(fresh, shipped):
                with self.subTest(svg=new.name):
                    self.assertEqual(new.read_bytes(), old.read_bytes(), "rerun scripts/templates.py assets/templates")
                    self.assertEqual(layout.check_svg(new.read_text()), [])

    def test_an_svg_over_the_size_cap_is_refused_unread(self):
        big = svg("<!--" + " " * layout.MAX_CHARS + "-->")
        self.assertGreater(len(big), layout.MAX_CHARS)
        self.assertLessEqual(scan_steps(layout.check_svg, big), 3, "an over-cap svg must be refused before any scan")
        self.assertEqual(layout.check_svg(big),
                         [f"svg is {len(big)} characters, over the {layout.MAX_CHARS} the checks read: split the drawing"])
        self.assertEqual(layout.check_svg(svg("").ljust(layout.MAX_CHARS)), [])

    DENSE_PAIR = '<rect class="box" x="16" y="16" width="64" height="48"/><text x="20" y="40">api</text>'

    def test_a_dense_svg_at_the_element_limit_runs_within_the_step_budget(self):
        pairs = layout.MAX_ELEMENTS // 2
        dense = svg(self.DENSE_PAIR * pairs)
        budget = 10 * layout.MAX_ELEMENTS ** 2
        steps = scan_steps(layout.check_svg, dense)
        self.assertLessEqual(steps, budget, f"{pairs} overlapping rect and text pairs took {steps} steps")
        errs = layout.check_svg(dense)
        self.assertEqual(len(errs), layout.MAX_ERRORS + 1)
        self.assertRegex(errs[-1], r"^\d+ more errors not shown$")

    def test_stacked_labels_crossed_by_arrows_at_the_element_limit_run_within_the_step_budget(self):
        stacked = layout.MAX_ELEMENTS * 2 // 3
        labels = "".join(f'<text x="200" y="{30 + i * 0.01:.2f}" text-anchor="middle" style="font-size:0.001px">a</text>'
                         for i in range(stacked))
        arrows = '<path class="arrow" d="M8 64 H392"/>' * (layout.MAX_ELEMENTS - stacked)
        dense = svg(labels + arrows)
        pairs, segs = stacked * (stacked - 1) // 2, layout.MAX_ELEMENTS - stacked
        steps = scan_steps(layout.check_svg, dense)
        self.assertGreaterEqual(steps, pairs * segs, "every stacked pair must try every arrow, or the cubic loop went untested")
        self.assertLessEqual(steps, 4 * pairs * segs, f"{pairs} stacked pairs by {segs} arrows took {steps} steps, over 4 each")
        self.assertFalse([e for e in layout.check_svg(dense) if "splits the label" in e])

    def test_a_dense_svg_past_the_element_limit_is_refused_before_the_pairwise_checks(self):
        pairs = layout.MAX_ELEMENTS // 2 + 1
        dense = svg(self.DENSE_PAIR * pairs)
        self.assertEqual(layout.check_svg(dense),
                         [f"svg has {2 * pairs} texts, shapes, frames, glyphs and arrow segments, "
                          f"over the {layout.MAX_ELEMENTS} the checks compare pairwise: split the drawing"])
        excess = excess_steps(layout.check_svg, lambda n: svg(self.DENSE_PAIR * n), n=pairs)
        self.assertLessEqual(abs(excess), LINEAR_SLACK, f"{excess} steps past linear on refused svgs, the pairwise checks ran")

    def test_a_dense_svg_past_the_element_limit_still_reports_its_linear_errors(self):
        broken = ('<g title="a<b"></g><rect class=\'box\' width="1"/>'
                  '<rect transform="translate(1 1)" width="1" height="1"/><path class="arrow" d="M8 8 C1 1"/>'
                  '<rect class="band" x="4" y="16" width="100" height="40"/><path class="arrow" d="M13.3 40 H40"/>'
                  '<text x="2" y="40">edge</text>')
        pairs = layout.MAX_ELEMENTS // 2
        drawing = f'<svg viewBox="0 0 1001 600">{self.DENSE_PAIR * pairs + broken}</svg>'
        self.assertEqual(layout.check_svg(drawing), [
            f"svg has {2 * pairs + 3} texts, shapes, frames, glyphs and arrow segments, "
            f"over the {layout.MAX_ELEMENTS} the checks compare pairwise: split the drawing",
            "<g> holds a '<' or never closes, so the checks skip it: escape '<' as &lt; and close the tag",
            "<b> holds a '<' or never closes, so the checks skip it: escape '<' as &lt; and close the tag",
            "<rect> has a single-quoted attribute, use double quotes",
            "<rect> transform 'translate(1 1)' hides its coordinates from the checks, flatten coordinates",
            f"canvas 1001x600 is not a multiple of {layout.GRID}",
            f"rect band at 4,16 size 100x40 is off the {layout.GRID} grid",
            f"rect band at 4,16 closer than {layout.MARGIN} to the canvas edge",
            f"arrow 'M13.3 40 H40' vertex 13.3,40 is off the {layout.HALF} half grid",
            f"text 'edge' anchor x 2 is off the {layout.HALF} half grid",
            "arrow 'M8 8 C1 1' unsupported command 'C', use M, H, V or L",
            f"text 'edge' closer than {layout.GRID} to the canvas edge",
        ])

    def test_errors_come_in_the_documented_order(self):
        body = ('<text x="4" y="40">edge</text><text x="4" y="52">two</text>'
                '<rect class="box" x="200" y="16" width="64" height="48"/><text x="204" y="40">api</text>'
                '<path class="arrow" d="M8 8 C1 1"/><path class="arrow" d="M13.3 76 H40"/><rect class=\'box\' width="1"/>')
        self.assertEqual(layout.check_svg(svg(body)), [
            "<rect> has a single-quoted attribute, use double quotes",
            "arrow 'M13.3 76 H40' vertex 13.3,76 is off the 4 half grid",
            "arrow 'M8 8 C1 1' unsupported command 'C', use M, H, V or L",
            "text 'edge' closer than 8 to the canvas edge",
            "text 'two' closer than 8 to the canvas edge",
            "rect box at 200,16 inner padding 4 under 8",
            "rect box at 200,16 text block off center vertically (top 14, bottom 21)",
            "text 'edge' within 8 of text 'two'",
        ])

    @staticmethod
    def box_grid(cols, rows):
        """Boxes with two centered labels each and a short arrow below, clean on the grid."""
        parts = []
        for r in range(rows):
            for c in range(cols):
                x0, y0 = 16 + 128 * c, 16 + 96 * r
                cx, y = x0 + 48, y0 + 26.75
                parts.append(f'<rect class="box" x="{x0}" y="{y0}" width="96" height="64"/>'
                             f'<text x="{cx}" y="{y:g}" text-anchor="middle">api</text>'
                             f'<text x="{cx}" y="{y + 17:g}" text-anchor="middle">v2</text>'
                             f'<path class="arrow" d="M{cx} {y0 + 64} V{y0 + 80}"/>')
        return f'<svg viewBox="0 0 {16 + 128 * cols} {16 + 96 * rows}">{"".join(parts)}</svg>'

    def test_a_box_grid_counts_each_box_once_against_the_element_limit(self):
        boxes = layout.MAX_ELEMENTS // 4
        self.assertEqual(layout.check_svg(self.box_grid(10, boxes // 10)), [])

    def test_the_skill_states_the_element_limit(self):
        skill = (Path(__file__).resolve().parents[2] / "SKILL.md").read_text()
        self.assertIn(f"caps a drawing at {layout.MAX_ELEMENTS} elements", skill)

    def test_a_label_split_by_two_arrows_is_reported_once(self):
        labels = '<text x="200" y="30" text-anchor="middle">api</text><text x="200" y="50" text-anchor="middle">v2</text>'
        arrows = '<path class="arrow" d="M100 36 H300"/><path class="arrow" d="M300 36 H100"/>'
        splits = [e for e in layout.check_svg(svg(labels + arrows)) if "splits the label" in e]
        self.assertEqual(splits, ["arrow 'M100 36 H300' splits the label 'api' from 'v2'"])

    def test_the_error_list_keeps_the_first_errors_and_counts_the_rest(self):
        errs = layout._Errors()
        for i in range(layout.MAX_ERRORS + 6):
            errs.add(str(i))
        self.assertEqual(errs.report(), [str(i) for i in range(layout.MAX_ERRORS)] + ["6 more errors not shown"])
        self.assertEqual(layout._Errors().report(), [])

    @staticmethod
    def arrow_marker(i):
        return f"{16 + 8 * i:05d}"

    @staticmethod
    def arrow_drawing(n):
        """n arrow paths of 10 segments; path i alone holds arrow_marker(i), its zero-padded y."""
        return svg("".join(f'<path class="arrow" d="M8 {Assets.arrow_marker(i)} ' + " ".join(f"H{16 + 8 * k}" for k in range(10)) + '"/>'
                           for i in range(n)))

    def test_check_svg_parses_each_arrow_path_once(self):
        drawing = self.arrow_drawing
        under, over = layout.MAX_ELEMENTS // 20, layout.MAX_ELEMENTS // 10 + 1
        self.assertGreaterEqual(under, 2, f"MAX_ELEMENTS {layout.MAX_ELEMENTS} leaves room for {under} arrows, too few to count")
        for n, refused in ((under, False), (over, True)):
            with self.subTest(arrows=n):
                errs = layout.check_svg(drawing(n))
                self.assertEqual(bool(errs) and errs[0].startswith("svg has "), refused,
                                 f"{n} arrows of 10 segments must {'cross' if refused else 'stay under'} the element limit")
                parses = code_starts(is_vertices, layout.check_svg, drawing(n))
                self.assertGreaterEqual(parses, n, f"_vertices counted {parses} starts for {n} arrow paths, an undercount from lost events")
                self.assertEqual(parses, n, f"_vertices ran {parses} times for {n} arrow paths, once per path expected")

    # These read each tag's text whole for attributes, quotes or a transform; a call holding every marker reads the whole drawing.
    TAG_TEXT_READERS = ("_attrs", "quote_errors", "transform_errors")

    def test_path_data_reaches_a_regex_only_inside_vertices(self):
        n = layout.MAX_ELEMENTS // 20
        drawing = self.arrow_drawing(n)
        markers = [self.arrow_marker(i) for i in range(n)]
        datas = re.findall(r' d="([^"]*)"', drawing)
        self.assertEqual([sum(m in d for m in markers) for d in datas], [1] * n)
        whole_attrs = [f'class="arrow" d="{d}"' for d in datas]
        for path in watch_paths():
            with self.subTest(path=path.__name__):
                with path():
                    result, log, skipped = regex_calls(layout.check_svg, drawing)
                self.assertEqual(result, layout.check_svg(drawing), "logging the regex calls changed what check_svg reports")
                self.assertEqual(skipped, [], "layout reached the regex engine past the logged patterns, where the path check is blind")
                readers, cut = Counter(), []
                for code, args, out in log:
                    held = sum(any(isinstance(a, str) and m in a for a in args) for m in markers)
                    if 0 < held < n:
                        readers[code.co_name] += held
                    elif held == n:
                        cut += [f"{code.co_name}: {text[:40]!r}" for text in result_texts(out)
                                for m, attrs in zip(markers, whole_attrs) if m in text and attrs not in text]
                self.assertEqual(cut, [], "a regex over the whole drawing cut path data out of its tag, a second path parse")
                self.assertEqual(readers, Counter(dict.fromkeys(("_vertices", *self.TAG_TEXT_READERS), n)),
                                 "a path's data reached a regex outside _vertices and the whole-tag readers, a second path parse")

    def test_the_regex_log_passes_results_on_as_the_engine_returns_them(self):
        log = []
        rx = _Logged(re, log)
        matches = rx.finditer("a", "aaa")
        self.assertEqual(log[-1][2], [], "the log read the match iterator before the caller did")
        self.assertEqual(next(matches).span(), (0, 1))
        self.assertEqual([m.group(0) for m in log[-1][2]], ["a"], "the log holds more or fewer matches than the caller took")
        self.assertEqual([m.span() for m in matches], [(1, 2), (2, 3)])
        scanner = rx.compile("a").scanner("ab")
        self.assertEqual([scanner.match().group(0), scanner.match()], ["a", None])
        self.assertEqual([out.group(0) if out else out for _, _, out in log[-2:]], ["a", None], "the scanner's calls skipped the log")
        self.assertEqual(rx.sub(b"a", b"\xc3\xa9", b"xa"), b"x\xc3\xa9")
        self.assertEqual(log[-1][2], b"x\xc3\xa9", "a bytes result reached the log as something else")
        self.assertEqual(list(result_texts(rx.compile(b"(x)a").search(b"xa"))), ["xa", "x"])
        with self.assertRaises(re.error):
            rx.compile("a").sub(r"\9", "a")
        code, args, out = log[-1]
        self.assertEqual((code, args, type(out)), (sys._getframe().f_code, (r"\9", "a"), re.error), "a regex call that raised left no log entry")
        with self.assertRaisesRegex(TypeError, "returned a int, which the regex log does not know how to read"):
            _Logged(types.SimpleNamespace(count=lambda: 3), log).count()

    def test_only_vertices_reads_the_path_tokens(self):
        primitives = {"_PATH_TOKEN", "_ARITY"}
        tree = ast.parse(LAYOUT_PY.read_text())
        inside = {id(n) for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "_vertices" for n in ast.walk(f)}
        outside = [f"{n.id} on line {n.lineno}" for n in ast.walk(tree)
                   if isinstance(n, ast.Name) and n.id in primitives and isinstance(n.ctx, ast.Load) and id(n) not in inside]
        self.assertEqual(outside, [], "the path tokens are read outside _vertices, a second path parse the parse count cannot see")
        copies = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value == layout._PATH_TOKEN.pattern]
        self.assertEqual(len(copies), 1, f"the path token pattern appears on lines {copies}, a copy parses paths outside _vertices")

    def test_check_svg_never_reports_more_than_the_error_cap(self):
        offgrid = "<rect class='box' width=\"1\"/>" + '<path class="arrow" d="M13.3 76 H40"/>'
        refusal = r"^svg has \d+ texts, shapes, frames, glyphs and arrow segments, over the "
        cases = ((self.DENSE_PAIR * (layout.MAX_ELEMENTS // 2), False), (offgrid * (layout.MAX_ELEMENTS * 5), True))
        for body, over in cases:
            with self.subTest(over=over):
                errs = layout.check_svg(svg(body))
                self.assertEqual(len(errs), layout.MAX_ERRORS + 1)
                self.assertGreater(int(errs[-1].split()[0]), layout.MAX_ERRORS * 5)
                self.assertRegex(errs[-1], r"^\d+ more errors not shown$")
                if over:
                    self.assertRegex(errs[0], refusal)
                else:
                    self.assertFalse([e for e in errs if re.match(refusal, e)])

    def test_every_skill_svg_passes(self):
        svgs = sorted(Path(__file__).resolve().parents[2].rglob("*.svg"))
        self.assertGreater(len(svgs), 10)
        largest = max(len(p.read_text()) for p in svgs)
        self.assertLess(largest * 20, layout.MAX_CHARS, f"the largest skill svg holds {largest} characters, within 20x of the cap")
        bodies = [layout.strip_exempt(layout.strip_steps(layout._visible(p.read_text()))) for p in svgs]
        most = max(sum(len(f(b)) for f in (layout.texts, layout.shapes, lambda b: layout.segments(layout.arrows(b)), layout.glyphs, layout.frames))
                   - sum(1 for f in layout.frames(b) if set(f[5]) & set(layout.SHAPES)) for b in bodies)
        self.assertLess(most * 3, layout.MAX_ELEMENTS, f"the largest skill svg draws {most} elements, within 3x of the limit")
        for p in svgs:
            with self.subTest(svg=p.name):
                self.assertEqual(layout.check_svg(p.read_text()), [])


if __name__ == "__main__":
    unittest.main()
