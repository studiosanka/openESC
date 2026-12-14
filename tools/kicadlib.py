"""Small helpers for emitting KiCad 10 s-expression files (symbols, footprints)."""
import uuid as _uuid

FONT = "(effects (font (size 1.27 1.27)))"


_NS = _uuid.UUID("5a11c0de-0e5c-4e5c-9e5c-0000000000b2")


def uid(*key):
    """Deterministic uuid (uuid5) so regenerating libraries gives stable diffs."""
    return str(_uuid.uuid5(_NS, "/".join(str(k) for k in key)))


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def f(v):
    s = ("%.4f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# --------------------------------------------------------------------------
# Symbols
# --------------------------------------------------------------------------
class Sym:
    """A KiCad symbol built from simple primitives. Y axis points UP (symbol space)."""

    def __init__(self, name, ref="U", value=None, footprint="", datasheet="", desc="",
                 keywords="", props=None, power=False, in_bom=True, on_board=True):
        self.name = name
        self.ref = ref
        self.value = value or name
        self.footprint = footprint
        self.datasheet = datasheet
        self.desc = desc
        self.keywords = keywords
        self.props = props or {}
        self.power = power
        self.in_bom = in_bom
        self.on_board = on_board
        self.gfx = []
        self.pins = []  # (type, number, name, x, y, angle, length, hide)

    # graphics -------------------------------------------------------------
    def rect(self, x1, y1, x2, y2, fill="background"):
        self.gfx.append("(rectangle (start %s %s) (end %s %s) (stroke (width 0.254) (type default)) (fill (type %s)))"
                        % (f(x1), f(y1), f(x2), f(y2), fill))

    def poly(self, pts, fill="none", width=0.254):
        p = " ".join("(xy %s %s)" % (f(x), f(y)) for x, y in pts)
        self.gfx.append("(polyline (pts %s) (stroke (width %s) (type default)) (fill (type %s)))" % (p, f(width), fill))

    def circle(self, x, y, r, fill="none"):
        self.gfx.append("(circle (center %s %s) (radius %s) (stroke (width 0.254) (type default)) (fill (type %s)))"
                        % (f(x), f(y), f(r), fill))

    def text(self, s, x, y, size=1.27):
        self.gfx.append("(text %s (at %s %s 0) (effects (font (size %s %s))))" % (q(s), f(x), f(y), f(size), f(size)))

    # pins -----------------------------------------------------------------
    def pin(self, typ, number, name, x, y, angle, length=2.54, hide=False):
        self.pins.append((typ, str(number), name, x, y, angle, length, hide))

    # output ---------------------------------------------------------------
    def _prop(self, key, val, x, y, hide=False, justify=None, idx=None):
        j = " (justify %s)" % justify if justify else ""
        h = " (hide yes)" if hide else ""
        return "(property %s %s (at %s %s 0)%s (effects (font (size 1.27 1.27))%s))" % (q(key), q(val), f(x), f(y), h, j)

    def render(self, prefix="", indent="\t"):
        """Return the symbol s-expression. prefix = 'Lib:' when embedding in a schematic."""
        top = max([p[4] for p in self.pins] + [3.81]) + 1.5
        bot = min([p[4] for p in self.pins] + [-3.81]) - 1.5
        L = []
        L.append("(symbol %s" % q(prefix + self.name))
        if self.power:
            L.append("(power global)")
        L.append("(pin_names (offset 0.5))" if len(self.pins) > 3 else "(pin_names (offset 0) (hide yes))" if False else "(pin_names (offset 0.5))")
        L.append("(exclude_from_sim no)")
        L.append("(in_bom %s)" % ("yes" if self.in_bom else "no"))
        L.append("(on_board %s)" % ("yes" if self.on_board else "no"))
        L.append(self._prop("Reference", self.ref, 3.0, top - 1.5, justify="left"))
        L.append(self._prop("Value", self.value, 3.0, bot + 1.5, justify="left"))
        L.append(self._prop("Footprint", self.footprint, 0, 0, hide=True))
        L.append(self._prop("Datasheet", self.datasheet, 0, 0, hide=True))
        L.append(self._prop("Description", self.desc, 0, 0, hide=True))
        if self.keywords:
            L.append(self._prop("ki_keywords", self.keywords, 0, 0, hide=True))
        for k, v in self.props.items():
            L.append(self._prop(k, v, 0, 0, hide=True))
        L.append("(symbol %s" % q(self.name + "_0_1"))
        L.extend(self.gfx)
        L.append(")")
        L.append("(symbol %s" % q(self.name + "_1_1"))
        for typ, num, name, x, y, ang, ln, hide in self.pins:
            nm = "(name %s (effects (font (size 1.27 1.27))))" % q(name)
            nu = "(number %s (effects (font (size 1.27 1.27))))" % q(num)
            hd = " (hide yes)" if hide else ""
            L.append("(pin %s line (at %s %s %s) (length %s)%s %s %s)" % (typ, f(x), f(y), f(ang), f(ln), hd, nm, nu))
        L.append(")")
        L.append("(embedded_fonts no)")
        L.append(")")
        return ("\n" + indent).join(L)


def sym_lib(syms):
    out = ['(kicad_symbol_lib', '\t(version 20251024)', '\t(generator "openesc_tools")', '\t(generator_version "1.0")']
    for s in syms:
        body = s.render(indent="\t\t")
        out.append("\t" + body)
    out.append(")")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------
# Footprints
# --------------------------------------------------------------------------
class Fp:
    def __init__(self, name, descr="", tags="", attr="through_hole"):
        self.name = name
        self.descr = descr
        self.tags = tags
        self.attr = attr
        self.items = []
        self.bbox = [1e9, 1e9, -1e9, -1e9]
        self._n = 0

    def _uid(self):
        self._n += 1
        return uid(self.name, self._n)

    def _bb(self, x, y, w=0, h=0):
        self.bbox[0] = min(self.bbox[0], x - w / 2)
        self.bbox[1] = min(self.bbox[1], y - h / 2)
        self.bbox[2] = max(self.bbox[2], x + w / 2)
        self.bbox[3] = max(self.bbox[3], y + h / 2)

    def pad(self, num, shape, x, y, w, h, drill=None, drill_oval=None, rot=0, plated=True):
        self._bb(x, y, w, h)
        if drill is None:
            kind, layers = "smd", '(layers "F.Cu" "F.Mask" "F.Paste")'
        else:
            kind = "thru_hole" if plated else "np_thru_hole"
            layers = '(layers "*.Cu" "*.Mask")' if plated else '(layers "*.Cu" "*.Mask")'
        d = ""
        if drill is not None:
            d = " (drill oval %s %s)" % (f(drill_oval[0]), f(drill_oval[1])) if drill_oval else " (drill %s)" % f(drill)
        at = "(at %s %s%s)" % (f(x), f(y), (" " + f(rot)) if rot else "")
        extra = " (remove_unused_layers no)" if False else ""
        self.items.append("(pad %s %s %s %s (size %s %s)%s %s%s (uuid %s))"
                          % (q(num), kind, shape, at, f(w), f(h), d, layers, extra, q(self._uid())))

    def line(self, x1, y1, x2, y2, layer="F.SilkS", width=0.15):
        self.items.append("(fp_line (start %s %s) (end %s %s) (stroke (width %s) (type solid)) (layer %s) (uuid %s))"
                          % (f(x1), f(y1), f(x2), f(y2), f(width), q(layer), q(self._uid())))
        if layer in ("F.SilkS", "F.Fab"):
            self._bb(x1, y1)
            self._bb(x2, y2)

    def circle(self, x, y, r, layer="F.SilkS", width=0.15, fill="none"):
        self.items.append("(fp_circle (center %s %s) (end %s %s) (stroke (width %s) (type solid)) (fill %s) (layer %s) (uuid %s))"
                          % (f(x), f(y), f(x + r), f(y), f(width), fill, q(layer), q(self._uid())))
        self._bb(x, y, 2 * r, 2 * r)

    def text(self, s, x, y, layer="F.SilkS", hide=False):
        self.items.append("(fp_text user %s (at %s %s) (layer %s) (effects (font (size 1 1) (thickness 0.15))) (uuid %s))"
                          % (q(s), f(x), f(y), q(layer), q(self._uid())))

    def render(self, tstamps=True):
        x1, y1, x2, y2 = self.bbox
        m = 0.25
        L = ["(footprint %s" % q(self.name), "\t(version 20260206)", '\t(generator "openesc_tools")',
             '\t(generator_version "1.0")', '\t(layer "F.Cu")']
        if self.descr:
            L.append("\t(descr %s)" % q(self.descr))
        if self.tags:
            L.append("\t(tags %s)" % q(self.tags))
        L.append("\t(property \"Reference\" \"REF**\" (at 0 %s 0) (layer \"F.SilkS\") (effects (font (size 1 1) (thickness 0.15))))" % f(y1 - 1.5))
        L.append("\t(property \"Value\" %s (at 0 %s 0) (layer \"F.Fab\") (effects (font (size 1 1) (thickness 0.15))))" % (q(self.name), f(y2 + 1.5)))
        L.append('\t(property "Datasheet" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27))))')
        L.append('\t(property "Description" "" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1.27 1.27))))')
        L.append("\t(attr %s)" % self.attr)
        for it in self.items:
            L.append("\t" + it)
        L.append("\t(fp_rect (start %s %s) (end %s %s) (stroke (width 0.05) (type solid)) (fill none) (layer \"F.CrtYd\") (uuid %s))"
                 % (f(x1 - m), f(y1 - m), f(x2 + m), f(y2 + m), q(self._uid())))
        L.append("\t(embedded_fonts no)")
        L.append(")")
        return "\n".join(L) + "\n"
