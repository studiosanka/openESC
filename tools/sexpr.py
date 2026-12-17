"""Minimal KiCad s-expression reader/writer (enough to move footprints into a .kicad_pcb)."""
import re

_TOK = re.compile(r'\s*(\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+)')


class Sym(str):
    """An unquoted atom."""


def parse(text):
    stack, cur = [], []
    for m in _TOK.finditer(text):
        t = m.group(1)
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done = cur
            cur = stack.pop()
            cur.append(done)
        elif t.startswith('"'):
            cur.append(t[1:-1].replace('\\"', '"').replace("\\\\", "\\"))
        else:
            cur.append(Sym(t))
    return cur[0]


def dump(node, ind=0):
    if not isinstance(node, list):
        if isinstance(node, Sym):
            return str(node)
        return '"%s"' % str(node).replace("\\", "\\\\").replace('"', '\\"')
    if not node:
        return "()"
    head = str(node[0])
    atoms = [head if i == 0 else dump(n) for i, n in enumerate(node) if not isinstance(n, list)]
    kids = [n for n in node if isinstance(n, list)]
    if not kids:
        return "(" + " ".join(atoms) + ")"
    pad = "\t" * (ind + 1)
    return "(" + " ".join(atoms) + "".join("\n" + pad + dump(k, ind + 1) for k in kids) + "\n" + "\t" * ind + ")"


def find(node, name):
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


def first(node, name):
    r = find(node, name)
    return r[0] if r else None
