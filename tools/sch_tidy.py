"""Edit an existing KiCad 10 schematic in place: move parts, replace label stubs by wires.

Symbol UUIDs are kept, so the link to the PCB survives. Used by tidy_*_schematic.py.

    s = Schem("TX_board/TX_board.kicad_sch")
    s.pins("U3")                 # {num: (x, y, (dx, dy) outward)}
    s.netmap()                   # "REF.PIN" -> label / GND / wired
    s.move("C5", dx, dy)         # part + its stubs, labels, GND symbols, no-connects
    p = s.strip("C5", "1")       # drop the label/GND at the stub end, keep the stub -> end point
    p = s.cut("C5", "1")         # drop stub + label -> pin point
    s.w(p, (x, p[1]), q)         # orthogonal wire through points
    s.label("VIN12", p, "up"); s.gnd(p)
    s.save()                     # splits T-joints, adds junctions

Check afterwards: kicad-cli sch export netlist + tools/check_netlist.py, kicad-cli sch erc.
"""
import math
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gen_rx_schematic import parse, ser, find, Sym  # noqa: E402

DIRS = {"right": (1, 0), "left": (-1, 0), "up": (0, -1), "down": (0, 1)}


def K(p):
    return (round(p[0] * 100), round(p[1] * 100))


def R2(v):
    return round(v + 0.0, 3)


def U():
    return str(uuid.uuid4())


def prop(node, name):
    for p in find(node, "property"):
        if p[1] == name:
            return p
    return None


class Schem:
    def __init__(self, path):
        self.path = Path(path)
        self.tree = parse(self.path.read_text(encoding="utf-8"))
        self.root_uuid = find(self.tree, "uuid")[0][1]
        self.libsyms = {s[1]: s for s in find(find(self.tree, "lib_symbols")[0], "symbol")}
        self._pinlib = {}
        inst = None
        for s in find(self.tree, "symbol"):
            inst = find(s, "instances")
            if inst:
                break
        self.project = inst[0][1][1]
        self.reindex()

    # ---------------------------------------------------------------- index
    def reindex(self):
        self.syms = {}
        self.power = []
        for s in find(self.tree, "symbol"):
            lid = find(s, "lib_id")[0][1]
            ref = prop(s, "Reference")[2]
            if lid.startswith("power:"):
                self.power.append(s)
            else:
                self.syms[ref] = s

    def items(self, kind):
        return find(self.tree, kind)

    def lib_pins(self, lib_id):
        if lib_id not in self._pinlib:
            pins = {}
            for sub in find(self.libsyms[lib_id], "symbol"):
                for p in find(sub, "pin"):
                    at = find(p, "at")[0]
                    pins[find(p, "number")[0][1]] = (float(at[1]), float(at[2]), float(at[3]))
            self._pinlib[lib_id] = pins
        return self._pinlib[lib_id]

    @staticmethod
    def _at(s):
        a = find(s, "at")[0]
        return float(a[1]), float(a[2]), float(a[3]) if len(a) > 3 else 0.0

    def sym_pins(self, s):
        x, y, rot = self._at(s)
        out = {}
        r = math.radians(rot)
        mir = bool(find(s, "mirror"))
        for num, (px, py, pa) in self.lib_pins(find(s, "lib_id")[0][1]).items():
            if mir:                                   # (mirror y): horizontal flip, rot 0 only
                assert rot == 0
                px, pa = -px, 180 - pa
            rx = px * math.cos(r) - py * math.sin(r)
            ry = px * math.sin(r) + py * math.cos(r)
            o = math.radians(pa + 180 + rot)
            out[num] = (R2(x + rx), R2(y - ry), (round(math.cos(o)), -round(math.sin(o))))
        return out

    def pins(self, ref):
        return self.sym_pins(self.syms[ref])

    def pin(self, ref, num):
        x, y, _ = self.pins(ref)[num]
        return (x, y)

    def wires(self):
        out = []
        for w in self.items("wire"):
            pts = find(w, "pts")[0]
            a, b = find(pts, "xy")
            out.append((w, (float(a[1]), float(a[2])), (float(b[1]), float(b[2]))))
        return out

    def at_point(self, p):
        """Things anchored exactly at p: wires (with other end), labels, power symbols."""
        k = K(p)
        res = {"wires": [], "labels": [], "power": []}
        for w, a, b in self.wires():
            if K(a) == k:
                res["wires"].append((w, b))
            elif K(b) == k:
                res["wires"].append((w, a))
        for l in self.items("label") + self.items("global_label"):
            a = find(l, "at")[0]
            if K((float(a[1]), float(a[2]))) == k:
                res["labels"].append(l)
        for s in self.power:
            x, y, _ = self._at(s)
            if K((x, y)) == k:
                res["power"].append(s)
        return res

    def stub(self, ref, num):
        """(wire, end point, end things) of the label stub on a pin, or None."""
        p = self.pin(ref, num)
        here = self.at_point(p)
        for w, other in here["wires"]:
            there = self.at_point(other)
            if there["labels"] or there["power"]:
                return w, other, there
        return None

    def netmap(self, refs=None):
        out = {}
        for ref in sorted(refs or self.syms):
            for num in self.pins(ref):
                st = self.stub(ref, num)
                if st is None:
                    nc = any(K(self._xy(n)) == K(self.pin(ref, num)) for n in self.items("no_connect"))
                    out[f"{ref}.{num}"] = "NC" if nc else "-"
                else:
                    th = st[2]
                    out[f"{ref}.{num}"] = (th["labels"][0][1] if th["labels"]
                                           else prop(th["power"][0], "Value")[2])
        return out

    @staticmethod
    def _xy(node):
        a = find(node, "at")[0]
        return float(a[1]), float(a[2])

    # ---------------------------------------------------------------- edits
    def _remove(self, node):
        for i, e in enumerate(self.tree):
            if e is node:
                del self.tree[i]
                return
        raise KeyError("node not found")

    @staticmethod
    def _shift_at(node, dx, dy):
        for a in find(node, "at"):
            a[1] = R2(float(a[1]) + dx)
            a[2] = R2(float(a[2]) + dy)

    def _shift_sym(self, s, dx, dy):
        self._shift_at(s, dx, dy)
        for p in find(s, "property"):
            self._shift_at(p, dx, dy)

    def move(self, ref, dx, dy, rot=None):
        """Move a part with its stubs, labels, GND symbols and no-connect flags."""
        s = self.syms[ref]
        for num, (x, y, _) in self.pins(ref).items():
            k = K((x, y))
            for n in self.items("no_connect"):
                if K(self._xy(n)) == k:
                    self._shift_at(n, dx, dy)
            st = self.stub(ref, num)
            if st:
                w, end, th = st
                for xy in find(find(w, "pts")[0], "xy"):
                    xy[1] = R2(float(xy[1]) + dx); xy[2] = R2(float(xy[2]) + dy)
                for l in th["labels"]:
                    self._shift_at(l, dx, dy)
                for ps in th["power"]:
                    self._shift_sym(ps, dx, dy)
        self._shift_sym(s, dx, dy)

    def move_to(self, ref, x, y):
        x0, y0, _ = self._at(self.syms[ref])
        self.move(ref, x - x0, y - y0)

    def text(self, s, x, y, size=2.0):
        self.tree.append([Sym("text"), s, [Sym("exclude_from_sim"), Sym("no")], [Sym("at"), x, y, 0],
                          [Sym("effects"), [Sym("font"), [Sym("size"), size, size]],
                           [Sym("justify"), Sym("left"), Sym("bottom")]], [Sym("uuid"), U()]])

    def set_text(self, startswith, new=None, x=None, y=None, size=None):
        for t in self.items("text"):
            if t[1].startswith(startswith):
                if new is not None:
                    t[1] = new
                if size is not None:
                    f = find(find(t, "effects")[0], "font")[0]
                    find(f, "size")[0][1:] = [size, size]
                a = find(t, "at")[0]
                if x is not None:
                    a[1], a[2] = R2(x), R2(y)
                return
        raise KeyError(startswith)

    def shift_power_group(self, p, dx, dy):
        """Move a power symbol at p with its stub wire and the power symbol at the stub end."""
        k = K(p)
        for ps in list(self.power):
            if K(self._at(ps)[:2]) == k:
                for w, o in self.at_point(p)["wires"]:
                    for q in self.at_point(o)["power"]:
                        self._shift_sym(q, dx, dy)
                    for xy in find(find(w, "pts")[0], "xy"):
                        xy[1] = R2(float(xy[1]) + dx); xy[2] = R2(float(xy[2]) + dy)
                self._shift_sym(ps, dx, dy)
                return
        raise KeyError(p)

    def place(self, ref, x, y, rot, mirror=False):
        """Re-place a part with a new rotation: drops its stubs (re-wire it yourself)."""
        for num in self.pins(ref):
            st = self.stub(ref, num)
            if st:
                self.cut(ref, num)
        s = self.syms[ref]
        ncs = []
        for num, (qx, qy, _) in self.pins(ref).items():
            for n in self.items("no_connect"):
                if K(self._xy(n)) == K((qx, qy)):
                    self._remove(n)
                    ncs.append(num)
        x0, y0, r0 = self._at(s)
        a = find(s, "at")[0]
        a[1], a[2] = R2(x), R2(y)
        if len(a) > 3:
            a[3] = rot
        else:
            a.append(rot)
        for m in find(s, "mirror"):
            s.remove(m)
        if mirror:
            s.insert(s.index(a) + 1, [Sym("mirror"), Sym("y")])
        for p in find(s, "property"):
            pa = find(p, "at")[0]
            px, py = float(pa[1]) - x0, float(pa[2]) - y0
            if (rot - r0) % 180:
                px, py = py, px
            pa[1], pa[2] = R2(x + px), R2(y + py)
            if len(pa) > 3:
                pa[3] = 0
        for num in sorted(set(ncs)):
            self.nc(ref, num)
        if len(self.pins(ref)) == 2:
            self.fields(ref)

    def fields(self, ref, side="right", off=None):
        """Readable Reference/Value placement for two-pin parts: beside a vertical part, above/below a
        horizontal one. side = right | left (vertical parts)."""
        s = self.syms[ref]
        x, y, rot = self._at(s)
        rot = int(rot) % 360
        lid = find(s, "lib_id")[0][1]
        pins = list(self.pins(ref).values())
        horiz = pins[0][1] == pins[1][1]
        if off is None:
            off = 3.81 if lid.split(":")[1].startswith("C") and horiz else                 3.175 if lid.split(":")[1].startswith("C") else 2.54
        ref_p, val_p = prop(s, "Reference"), prop(s, "Value")
        shown = [p for p in (ref_p, val_p) if not find(p, "hide")]
        ang = 0 if rot in (0, 180) else 90
        if horiz:
            spots = [(x, y - off), (x, y + off)]
            just = None
        else:
            sg = 1 if side == "right" else -1
            spots = [(x + sg * off, y - 1.27), (x + sg * off, y + 1.27)] if len(shown) == 2                 else [(x + sg * off, y)]
            disp_left = side == "right"
            just = ("left" if disp_left else "right") if rot in (0, 270) else ("right" if disp_left else "left")
        for p, (px, py) in zip(shown, spots):
            a = find(p, "at")[0]
            a[1], a[2] = R2(px), R2(py)
            if len(a) > 3:
                a[3] = ang
            else:
                a.append(ang)
            e = find(p, "effects")[0]
            for j in find(e, "justify"):
                e.remove(j)
            if just:
                e.append([Sym("justify"), Sym(just)])

    def set_field(self, ref, name, x, y, ang=0, just=None, hide=None):
        p = prop(self.syms[ref], name)
        a = find(p, "at")[0]
        a[1], a[2] = R2(x), R2(y)
        if len(a) > 3:
            a[3] = ang
        e = find(p, "effects")[0]
        for j in find(e, "justify"):
            e.remove(j)
        if just:
            e.append([Sym("justify"), Sym(just)])
        if hide is not None:
            for h in find(p, "hide"):
                p.remove(h)
            if hide:
                p.insert(3, [Sym("hide"), Sym("yes")])

    def flag(self, net, p):
        """Move the PWR_FLAG that sits on label `net` onto point p (on a wire), pointing up."""
        for f in self.power:
            if "FLAG" not in find(f, "lib_id")[0][1]:
                continue
            fx, fy, _ = self._at(f)
            for w, o in self.at_point((fx, fy))["wires"]:
                th = self.at_point(o)
                names = [l[1] for l in th["labels"]] + [prop(q, "Value")[2] for q in th["power"]]
                if net in names:
                    for l in th["labels"]:
                        self._remove(l)
                    for q in th["power"]:
                        self._remove(q)
                    self._remove(w)
                    self._shift_sym(f, p[0] - fx, p[1] - fy)
                    self.reindex()
                    return
        raise KeyError(f"no PWR_FLAG on {net}")

    def ripup(self, refs):
        """Delete every wire group (with its labels / GND symbols) that only touches pins of `refs`."""
        refs = set(refs)
        owner = {}
        for ref, sym in self.syms.items():
            for _, (x, y, _) in self.sym_pins(sym).items():
                owner.setdefault(K((x, y)), set()).add(ref)
        flags = {K(self._at(p)[:2]) for p in self.power if "FLAG" in find(p, "lib_id")[0][1]}
        segs = self.wires()
        adj = {}
        for i, (_, a, b) in enumerate(segs):
            adj.setdefault(K(a), []).append(i)
            adj.setdefault(K(b), []).append(i)
        done = set()
        for i in range(len(segs)):
            if i in done:
                continue
            comp, pts, todo = set(), set(), [i]
            while todo:
                j = todo.pop()
                if j in comp:
                    continue
                comp.add(j)
                for e in (K(segs[j][1]), K(segs[j][2])):
                    pts.add(e)
                    todo += adj[e]
            done |= comp
            touched = set().union(*(owner.get(p, set()) for p in pts))
            if not touched or not touched <= refs or pts & flags:
                continue
            for j in comp:
                self._remove(segs[j][0])
            for l in list(self.items("label")):
                if K(self._xy(l)) in pts:
                    self._remove(l)
            for ps in list(self.power):
                if K(self._at(ps)[:2]) in pts and "FLAG" not in find(ps, "lib_id")[0][1]:
                    self._remove(ps)
            for j in list(self.items("junction")):
                if K(self._xy(j)) in pts:
                    self._remove(j)
        self.reindex()

    def drop_label_stub(self, net):
        """Remove every label `net` together with the wire stub that ends at it."""
        for l in [l for l in self.items("label") if l[1] == net]:
            p = self._xy(l)
            self._remove(l)
            for w, o in self.at_point(p)["wires"]:
                self._remove(w)

    def strip(self, ref, num):
        """Remove the label / GND symbol at the stub end; keep the stub. Returns the end point."""
        st = self.stub(ref, num)
        if st is None:
            raise ValueError(f"{ref}.{num}: no label stub")
        _, end, th = st
        for l in th["labels"]:
            self._remove(l)
        for ps in th["power"]:
            self._remove(ps)
        self.reindex()
        return end

    def cut(self, ref, num):
        """Remove stub wire and label / GND symbol. Returns the pin point."""
        st = self.stub(ref, num)
        if st is None:
            raise ValueError(f"{ref}.{num}: no label stub")
        w, _, _ = st
        self.strip(ref, num)
        self._remove(w)
        return self.pin(ref, num)

    def unwire(self, p, q):
        """Remove the wire segment p-q."""
        for w, a, b in self.wires():
            if {K(a), K(b)} == {K(p), K(q)}:
                self._remove(w)
                return
        raise KeyError(f"no wire {p}-{q}")

    def remove_label(self, net, near=None):
        for l in self.items("label"):
            if l[1] == net and (near is None or K(self._xy(l)) == K(near)):
                self._remove(l)
                return

    def remove_text(self, startswith):
        for t in self.items("text"):
            if t[1].startswith(startswith):
                self._remove(t)
                return
        raise KeyError(startswith)

    def move_text(self, startswith, x, y):
        for t in self.items("text"):
            if t[1].startswith(startswith):
                a = find(t, "at")[0]
                a[1], a[2] = R2(x), R2(y)
                return
        raise KeyError(startswith)

    def w(self, *pts):
        pts = [(R2(p[0]), R2(p[1])) for p in pts]
        for a, b in zip(pts, pts[1:]):
            if K(a) == K(b):
                continue
            if a[0] != b[0] and a[1] != b[1]:
                raise ValueError(f"diagonal wire {a}-{b}")
            self.tree.append([Sym("wire"), [Sym("pts"), [Sym("xy"), a[0], a[1]], [Sym("xy"), b[0], b[1]]],
                              [Sym("stroke"), [Sym("width"), 0], [Sym("type"), Sym("default")]],
                              [Sym("uuid"), U()]])

    def label(self, net, p, d="right"):
        d = DIRS[d] if isinstance(d, str) else d
        ang, just = {(1, 0): (0, "left"), (-1, 0): (180, "right"),
                     (0, -1): (90, "left"), (0, 1): (270, "right")}[d]
        self.tree.append([Sym("label"), net, [Sym("at"), R2(p[0]), R2(p[1]), ang],
                          [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]],
                           [Sym("justify"), Sym(just), Sym("bottom")]],
                          [Sym("uuid"), U()]])

    def gnd(self, p, d="down"):
        """GND power symbol at p, its bar pointing in direction d."""
        rot = {"down": 0, "up": 180, "right": 90, "left": 270}[d]
        n = 1 + max([int(prop(s, "Reference")[2][4:]) for s in self.power
                     if prop(s, "Reference")[2].startswith("#PWR")] or [0])
        ref = f"#PWR{n:03d}"
        x, y = R2(p[0]), R2(p[1])
        r = math.radians(rot)

        def fp(px, py):
            return R2(x + px * math.cos(r) - py * math.sin(r)), R2(y - (px * math.sin(r) + py * math.cos(r)))
        node = [Sym("symbol"), [Sym("lib_id"), "power:GND"], [Sym("at"), x, y, rot],
                [Sym("unit"), 1], [Sym("body_style"), 1], [Sym("exclude_from_sim"), Sym("no")],
                [Sym("in_bom"), Sym("yes")], [Sym("on_board"), Sym("yes")],
                [Sym("in_pos_files"), Sym("yes")], [Sym("dnp"), Sym("no")], [Sym("uuid"), U()]]
        for name, val, off, hide in (("Reference", ref, (0, -6.35), True), ("Value", "GND", (0, -3.81), False),
                                     ("Footprint", "", (0, 0), True), ("Datasheet", "", (0, 0), True),
                                     ("Description", 'Power symbol creates a global label with name "GND" , ground', (0, 0), True)):
            ax, ay = fp(*off)
            pr = [Sym("property"), name, val, [Sym("at"), ax, ay, 0]]
            if hide:
                pr.append([Sym("hide"), Sym("yes")])
            pr += [[Sym("show_name"), Sym("no")], [Sym("do_not_autoplace"), Sym("no")],
                   [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]]]]
            node.append(pr)
        node += [[Sym("pin"), "1", [Sym("uuid"), U()]],
                 [Sym("instances"), [Sym("project"), self.project,
                                     [Sym("path"), "/" + self.root_uuid, [Sym("reference"), ref], [Sym("unit"), 1]]]]]
        self.tree.append(node)
        self.reindex()

    def nc(self, ref, num):
        x, y = self.pin(ref, num)
        self.tree.append([Sym("no_connect"), [Sym("at"), x, y], [Sym("uuid"), U()]])

    # ---------------------------------------------------------------- finish
    def _all_pin_points(self):
        pts = []
        for s in list(self.syms.values()) + self.power:
            for num, (x, y, _) in self.sym_pins(s).items():
                pts.append((x, y))
        return pts

    def normalize(self):
        """Split wires at T-joints, merge nothing, add junctions where >= 3 ends meet."""
        changed = True
        while changed:
            changed = False
            ends = set()
            for _, a, b in self.wires():
                ends.add(K(a)); ends.add(K(b))
            for q in self._all_pin_points():            # parts / flags placed onto a wire
                ends.add(K(q))
            for w, a, b in self.wires():
                ka, kb = K(a), K(b)
                for e in ends:
                    if e in (ka, kb):
                        continue
                    if (ka[0] == kb[0] == e[0] and min(ka[1], kb[1]) < e[1] < max(ka[1], kb[1])) or \
                       (ka[1] == kb[1] == e[1] and min(ka[0], kb[0]) < e[0] < max(ka[0], kb[0])):
                        m = (e[0] / 100, e[1] / 100)
                        self._remove(w)
                        self.w(a, m); self.w(m, b)
                        changed = True
                        break
                if changed:
                    break
        for j in self.items("junction"):
            self._remove(j)
        deg = {}
        for _, a, b in self.wires():
            deg[K(a)] = deg.get(K(a), 0) + 1
            deg[K(b)] = deg.get(K(b), 0) + 1
        for k in {K(p) for p in self._all_pin_points()}:
            if k in deg:
                deg[k] += 1
        for k, n in deg.items():
            if n >= 3:
                self.tree.append([Sym("junction"), [Sym("at"), k[0] / 100, k[1] / 100], [Sym("diameter"), 0],
                                  [Sym("color"), 0, 0, 0, 0], [Sym("uuid"), U()]])

    def lint(self):
        """Pins lying in the middle of a wire (KiCad connects them - usually a mistake)."""
        msgs = []
        segs = [(K(a), K(b)) for _, a, b in self.wires()]
        for ref, s in list(self.syms.items()):
            for num, (x, y, _) in self.sym_pins(s).items():
                k = K((x, y))
                for a, b in segs:
                    if k in (a, b):
                        continue
                    if (a[0] == b[0] == k[0] and min(a[1], b[1]) < k[1] < max(a[1], b[1])) or \
                       (a[1] == b[1] == k[1] and min(a[0], b[0]) < k[0] < max(a[0], b[0])):
                        msgs.append(f"pin {ref}.{num} at {x},{y} on wire {a}-{b}")
        return msgs

    def net_segments(self, start):
        """Wire segments electrically connected to point `start` (endpoint connectivity)."""
        segs = [(a, b) for _, a, b in self.wires()]
        seen, todo, out = {K(start)}, [K(start)], []
        used = set()
        while todo:
            k = todo.pop()
            for i, (a, b) in enumerate(segs):
                if i in used or k not in (K(a), K(b)):
                    continue
                used.add(i)
                out.append((a, b))
                for e in (K(a), K(b)):
                    if e not in seen:
                        seen.add(e); todo.append(e)
        return out

    def dump(self, refs):
        nm = self.netmap(refs)
        for ref in refs:
            s = self.syms[ref]
            x, y, r = self._at(s)
            print(f"{ref:6s} {prop(s, 'Value')[2]:22s} at {x},{y} r{r:g}")
            for num, (px, py, d) in sorted(self.pins(ref).items(), key=lambda t: (len(t[0]), t[0])):
                print(f"    {num:>3s} ({px},{py}) {d} {nm[f'{ref}.{num}']}")

    def save(self, path=None):
        self.normalize()
        # keep sheet_instances / embedded_fonts last
        tail = [e for e in self.tree if isinstance(e, list) and e and e[0] in ("sheet_instances", "embedded_fonts")]
        for e in tail:
            self._remove(e)
        self.tree.extend(tail)
        Path(path or self.path).write_text(ser(self.tree) + "\n", encoding="utf-8")
        for m in self.lint():
            print("LINT", m)


KICAD_CLI = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"


def kicad_nets(sch_path):
    """{net name: set of 'REF.PIN'} from kicad-cli's netlist export."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "n.net"
        subprocess.run([KICAD_CLI, "sch", "export", "netlist", str(sch_path), "-o", str(out)],
                       check=True, capture_output=True)
        tree = parse(out.read_text(encoding="utf-8"))
    nets = {}
    for net in find(find(tree, "nets")[0], "net"):
        nets[find(net, "name")[0][1]] = {f"{find(n, 'ref')[0][1]}.{find(n, 'pin')[0][1]}" for n in find(net, "node")}
    return nets


def keep_net_names(path, expected_json):
    """Wired nets lost their label -> KiCad auto-names them and the PCB nets no longer match.
    Put one label (the old name) on the longest wire segment of each such net."""
    import json
    expected = json.loads(Path(expected_json).read_text(encoding="utf-8"))
    knets = kicad_nets(path)
    pin2k = {p: n for n, ps in knets.items() for p in ps}
    s = Schem(path)
    added = 0
    for g in expected:
        if not g["names"]:
            continue
        kname = pin2k.get(g["pins"][0])
        if kname is None or kname.lstrip("/") in g["names"]:
            continue
        name = g["names"][0]
        ref, num = g["pins"][0].split(".")
        segs = s.net_segments(s.pin(ref, num))
        if not segs:
            print("no wire for", name)
            continue
        hs = [(abs(b[0] - a[0]), a, b) for a, b in segs if a[1] == b[1]]
        vs = [(abs(b[1] - a[1]), a, b) for a, b in segs if a[0] == b[0]]
        if hs and max(hs)[0] >= 2.5:
            _, a, b = max(hs)
            s.label(name, min(a, b), "right")
        else:
            _, a, b = max(vs)
            s.label(name, max(a, b, key=lambda p: p[1]), "up")
        added += 1
    s.save()
    return added


def expected_from(sch_path, out_json):
    """Write an expected_nets-style file from an existing schematic's KiCad netlist."""
    import json
    groups = []
    for name, pins in kicad_nets(sch_path).items():
        n = name.lstrip("/")
        auto = name.startswith(("Net-(", "unconnected-"))
        groups.append({"names": [] if auto else [n], "pins": sorted(pins)})
    Path(out_json).write_text(json.dumps(groups, indent=1), encoding="utf-8")
    return out_json


def compare(sch_a, sch_b):
    """Same connectivity and net names? Returns list of differences."""
    a, b = kicad_nets(sch_a), kicad_nets(sch_b)
    ga = {frozenset(p): n for n, p in a.items() if len(p) > 1}
    gb = {frozenset(p): n for n, p in b.items() if len(p) > 1}
    diff = [f"only in A: {ga[g]} {sorted(g)[:6]}" for g in ga if g not in gb]
    diff += [f"only in B: {gb[g]} {sorted(g)[:6]}" for g in gb if g not in ga]
    diff += [f"name {ga[g]} -> {gb[g]}" for g in ga if g in gb and ga[g] != gb[g]]
    return diff
