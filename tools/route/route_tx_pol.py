"""Router for the TX board additions (system python: numpy + scipy). Keeps the existing copper.

    python tools/route/route_tx_pol.py geom.json routes.json      (geom from export_geom_tx.py)

1. old GND vias that collide with the new parts are dropped
2. hand routes: PA out -> C49 -> FL1 -> coupler -> switch -> TX-V (F.Cu corridor) / TX-H (B.Cu),
   coupled port -> 6 dB pad -> CAL OUT; 50 ohm GCPW 0.38 mm, necked to 0.25 mm at the QFN pins
3. GND fan-out vias for the new / moved parts
4. A* routing of the remaining nets of the new / moved parts (existing copper of a net = start tree)
5. GND stitching vias along the new RF tracks
"""
import heapq
import json
import math
import sys
from collections import defaultdict

import numpy as np
from scipy.ndimage import distance_transform_edt

RES = 0.1
MARGIN = 0.08
EDGE_CLR = 0.3
VIA_D, VIA_DRILL = 0.6, 0.3
VIA_COST = 25.0
RFW, NECK = 0.38, 0.25
NEW = {"DC1", "U6", "C50", "R35", "R37", "R38", "R39", "R40", "R41", "J1", "J3", "J4", "C49", "FL1",
       "U5", "C11", "C12", "C13", "C14", "R7", "R8", "R9", "R28", "R29", "D3", "R10"}
POWER_W = {"/VIN_PA": 0.5, "/+5V_PA": 0.5}
DEFAULT_W = 0.25

geom = json.load(open(sys.argv[1]))
X0, Y0, X1, Y1 = geom["board"]
NX, NY = int(round((X1 - X0) / RES)), int(round((Y1 - Y0) / RES))
LAYERS = ("F", "B")
xs = X0 + (np.arange(NX) + 0.5) * RES
ys = Y0 + (np.arange(NY) + 0.5) * RES
GX, GY = np.meshgrid(xs, ys)
edge_dist = np.minimum.reduce([GX - X0, X1 - GX, GY - Y0, Y1 - GY])

nets = sorted({p["net"] for p in geom["pads"] if p["net"]} | {t["net"] for t in geom["tracks"] if t["net"]})
NID = {n: i + 1 for i, n in enumerate(nets)}
pads_by_ref = defaultdict(list)
for p in geom["pads"]:
    pads_by_ref[p["ref"]].append(p)
RF_NETS = set()


def pad(ref, num):
    c = [p for p in pads_by_ref[ref] if p["num"] == num]
    return max(c, key=lambda p: p["w"] * p["h"])


def P(ref, num):
    q = pad(ref, num)
    return (q["x"], q["y"])


def cell(x, y):
    return int((y - Y0) / RES), int((x - X0) / RES)


def window(x0, y0, x1, y1, pad_mm=0.0):
    i0, j0 = cell(x0 - pad_mm, y0 - pad_mm)
    i1, j1 = cell(x1 + pad_mm, y1 + pad_mm)
    return max(i0, 0), min(i1 + 2, NY), max(j0, 0), min(j1 + 2, NX)


def pad_mask(p, grow=0.0):
    a = math.radians(p["ang"])
    hw, hh = p["w"] / 2 + grow, p["h"] / 2 + grow
    r = max(hw, hh) + RES
    i0, i1, j0, j1 = window(p["x"] - r, p["y"] - r, p["x"] + r, p["y"] + r)
    dx, dy = GX[i0:i1, j0:j1] - p["x"], GY[i0:i1, j0:j1] - p["y"]
    u = dx * math.cos(a) - dy * math.sin(a)
    v = dx * math.sin(a) + dy * math.cos(a)
    if p["round"]:
        rr = min(hw, hh)
        cu = np.clip(np.abs(u), None, hw - rr) if hw > hh else np.zeros_like(u)
        cv = np.clip(np.abs(v), None, hh - rr) if hh > hw else np.zeros_like(v)
        m = (np.abs(u) - cu) ** 2 + (np.abs(v) - cv) ** 2 <= rr ** 2
    else:
        m = (np.abs(u) <= hw) & (np.abs(v) <= hh)
    return (i0, i1, j0, j1), m


def seg_mask(x0, y0, x1, y1, w):
    r = w / 2 + RES
    i0, i1, j0, j1 = window(min(x0, x1) - r, min(y0, y1) - r, max(x0, x1) + r, max(y0, y1) + r)
    px, py = GX[i0:i1, j0:j1], GY[i0:i1, j0:j1]
    vx, vy = x1 - x0, y1 - y0
    L2 = vx * vx + vy * vy
    t = np.zeros_like(px) if L2 == 0 else np.clip(((px - x0) * vx + (py - y0) * vy) / L2, 0, 1)
    return (i0, i1, j0, j1), np.hypot(px - (x0 + t * vx), py - (y0 + t * vy)) <= w / 2


def disk_mask(x, y, r):
    i0, i1, j0, j1 = window(x - r, y - r, x + r, y + r, RES)
    return (i0, i1, j0, j1), np.hypot(GX[i0:i1, j0:j1] - x, GY[i0:i1, j0:j1] - y) <= r


owner = {L: np.zeros((NY, NX), np.int32) for L in LAYERS}
clr = {L: np.zeros((NY, NX), np.float32) for L in LAYERS}       # clearance class of the copper there
GROW = 0.07


def stamp(L, win, m, val, c=0.15):
    i0, i1, j0, j1 = win
    sub, sc = owner[L][i0:i1, j0:j1], clr[L][i0:i1, j0:j1]
    k = m & ((sub == 0) | (sub == val))
    sub[k] = val
    sc[m] = np.maximum(sc[m], c)


# ---------------------------------------------------------------- 1. drop colliding GND vias
TRACKS, VIAS, REMOVE = [], [], []
new_pads = [p for p in geom["pads"] if p["ref"] in NEW]
ZONES = [(99.0, 119.0, 128.0, 160.0), (144.0, 134.5, 163.0, 151.5)]   # reworked areas: old GND vias go
keep_vias = []
for v in geom["vias"]:
    inz = any(x0 <= v["x"] <= x1 and y0 <= v["y"] <= y1 for x0, y0, x1, y1 in ZONES)
    near = any(p["net"] != v["net"] and math.hypot(v["x"] - p["x"], v["y"] - p["y"]) < max(p["w"], p["h"]) / 2 + v["d"] / 2 + 0.3
               for p in new_pads)
    ends = any(math.hypot(t[k + "1"] - v["x"] if False else 0, 0) for t in [] for k in "x")
    tracked = any((abs(t["x1"] - v["x"]) < 0.01 and abs(t["y1"] - v["y"]) < 0.01) or
                  (abs(t["x2"] - v["x"]) < 0.01 and abs(t["y2"] - v["y"]) < 0.01) for t in geom["tracks"])
    if (v["net"] == "GND" and (inz or near)) or (near and not tracked):
        REMOVE.append(v["id"])
    elif near:
        print("WARNING: non-GND via near a new pad", v)
        keep_vias.append(v)
    else:
        keep_vias.append(v)

for p in geom["pads"]:
    win, m = pad_mask(p, GROW)
    for L in p["layers"]:
        stamp(L, win, m, NID.get(p["net"], -1))
for t in geom["tracks"]:
    win, m = seg_mask(t["x1"], t["y1"], t["x2"], t["y2"], t["w"] + 2 * GROW)
    stamp(t["layer"], win, m, NID.get(t["net"], -1))
for v in keep_vias:
    win, m = disk_mask(v["x"], v["y"], v["d"] / 2 + GROW)
    for L in LAYERS:
        stamp(L, win, m, NID.get(v["net"], -1))


HOLE = np.zeros((NY, NX), bool)        # True = no new via centre here (drill-to-drill)


def block_hole(x, y, drill):
    win, m = disk_mask(x, y, VIA_DRILL / 2 + drill / 2 + 0.3)
    i0, i1, j0, j1 = win
    HOLE[i0:i1, j0:j1] |= m


for v in keep_vias:
    block_hole(v["x"], v["y"], v.get("drill", 0.3))
for p in geom["pads"]:
    if p["th"] and p.get("drill", 0) > 0:
        block_hole(p["x"], p["y"], p["drill"])


def add_track(net, L, pts, w, c=0.15):
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        TRACKS.append(dict(net=net, layer=L, x1=round(xa, 4), y1=round(ya, 4), x2=round(xb, 4), y2=round(yb, 4), w=w))
        win, m = seg_mask(xa, ya, xb, yb, w + 2 * GROW)
        stamp(L, win, m, NID[net], c)


def add_via(net, x, y):
    VIAS.append(dict(net=net, x=round(x, 4), y=round(y, 4), d=VIA_D, drill=VIA_DRILL))
    block_hole(x, y, VIA_DRILL)
    win, m = disk_mask(x, y, VIA_D / 2 + GROW)
    for L in LAYERS:
        stamp(L, win, m, NID[net])


# ---------------------------------------------------------------- 2. hand routes (RF)
def rf(net, L, pts, w=RFW):
    RF_NETS.add(net)
    add_track(net, L, pts, w, 0.25)


u2o, l4, c49a = P("U2", "3"), P("L4", "2"), P("C49", "1")
net = pad("U2", "3")["net"]
j = (l4[0], u2o[1])
rf(net, "F", [u2o, j])
add_track(net, "F", [j, l4], 0.3)
rf(net, "F", [j, (l4[0], c49a[1] - (c49a[0] - l4[0])), c49a])
rf(pad("C49", "2")["net"], "F", [P("C49", "2"), P("FL1", "1")])
rf(pad("FL1", "3")["net"], "F", [P("FL1", "3"), P("DC1", "1")])
dco, rfc = P("DC1", "6"), P("U6", "7")
rf(pad("DC1", "6")["net"], "F", [dco, (rfc[0], rfc[1] - 0.75)])
rf(pad("DC1", "6")["net"], "F", [(rfc[0], rfc[1] - 0.75), rfc], NECK)
# TX-V: RF2 (left) -> corridor beside the coupler -> J3 (y 137)
rf2, j3 = P("U6", "11"), P("J3", "1")
cx = 105.6
n2 = pad("U6", "11")["net"]
rf(n2, "F", [rf2, (rf2[0] - 0.7, rf2[1])], NECK)
rf(n2, "F", [(rf2[0] - 0.7, rf2[1]), (cx, rf2[1]), (cx, j3[1] + 0.0), j3])
# TX-H: RF1 (right) -> via -> B.Cu under the chain -> via -> J1 (y 152)
rf1, j1 = P("U6", "2"), P("J1", "1")
n1 = pad("U6", "2")["net"]
va, vb = (rf1[0] + 1.25, rf1[1] - 0.25), (104.9, 153.9)
rf(n1, "F", [rf1, (rf1[0] + 0.6, rf1[1])], NECK)
rf(n1, "F", [(rf1[0] + 0.6, rf1[1]), va])
add_via(n1, *va)
rf(n1, "B", [va, (va[0] - (vb[1] - va[1]), vb[1]), vb])
add_via(n1, *vb)
rf(n1, "F", [vb, (vb[0] - (vb[1] - j1[1]), j1[1]), j1])
# coupled port -> pad -> CAL OUT
cpl, r38a, r38b, j4 = P("DC1", "3"), P("R38", "1"), P("R38", "2"), P("J4", "1")
nc = pad("DC1", "3")["net"]
rf(nc, "F", [cpl, r38a])
add_track(nc, "F", [(cpl[0], P("R37", "1")[1]), P("R37", "1")], 0.3, 0.25)
n4 = pad("R38", "2")["net"]
rf(n4, "F", [r38b, (r38b[0], j4[1]), j4])
add_track(n4, "F", [(r38b[0], P("R39", "1")[1]), P("R39", "1")], 0.3, 0.25)
HAND_NETS = set(RF_NETS)
# TX_POL escape: the CTRL pin sits between two GND pins -> straight down to a via
ctl = P("U6", "14")
esc = (ctl[0], ctl[1] + 1.65)
add_track("/TX_POL", "F", [ctl, esc], 0.2)
add_via("/TX_POL", *esc)
ESC = {("U6", "14"): dict(pad("U6", "14"), x=esc[0], y=esc[1], ang=0.0, w=0.3, h=0.3, round=True, layers=["B"])}


# ---------------------------------------------------------------- rasters
def free_for(net, w, layers=LAYERS):
    nid = NID[net]
    c_own = 0.25 if net in RF_NETS else 0.15
    free = {}
    for L in layers:
        o = owner[L]
        other = (o != 0) & (o != nid)
        ok = edge_dist >= EDGE_CLR + w / 2
        for c_obs in (0.15, 0.2, 0.25):
            msk = other & (np.abs(clr[L] - c_obs) < 1e-3) if c_obs > 0.15 else other & (clr[L] <= 0.151)
            if msk.any():
                ok &= distance_transform_edt(~msk) * RES >= max(c_own, c_obs) + w / 2 + MARGIN
        free[L] = ok
    return free


def via_free(net, extra=0.0):
    f = free_for(net, VIA_D + 2 * extra)
    return f["F"] & f["B"] & (edge_dist >= EDGE_CLR + VIA_D / 2 + 0.2 + extra) & ~HOLE


# ---------------------------------------------------------------- 3. GND fan-out
def fanout(p, vf):
    x, y = p["x"], p["y"]
    out = math.atan2(y - p["fy"], x - p["fx"]) if (abs(y - p["fy"]) + abs(x - p["fx"])) > 0.05 else 0.0
    for dist in np.arange(0.15, 2.6, 0.1):
        for k in range(24):
            for sgn in (1, -1):
                ang = out + sgn * k * math.pi / 12
                vx, vy = x + math.cos(ang) * (dist + VIA_D / 2), y + math.sin(ang) * (dist + VIA_D / 2)
                i, jj = cell(vx, vy)
                if not (0 <= i < NY and 0 <= jj < NX and vf[i, jj]):
                    continue
                win, m = seg_mask(x, y, vx, vy, 0.3)
                i0, i1, j0, j1 = win
                sub = owner["F"][i0:i1, j0:j1]
                if np.any(m & (sub != 0) & (sub != NID["GND"])):
                    continue
                add_track("GND", "F", [(x, y), (vx, vy)], 0.3)
                add_via("GND", vx, vy)
                return True
    print("  no fan-out spot for", p["ref"], p["num"])
    return False


vf = via_free("GND")
seen = set()
for p in sorted(new_pads, key=lambda q: (q["ref"], q["num"])):
    if p["net"] != "GND" or p["th"] or "F" not in p["layers"] or p["ref"].startswith("J"):
        continue
    if p["ref"] == "U6" or (p["ref"] == "U5" and p["num"] in ("6", "9", "13")):
        continue
    k = (p["ref"], p["num"], round(p["x"], 2), round(p["y"], 2))
    if k in seen:
        continue
    seen.add(k)
    if fanout(p, vf):
        vf = via_free("GND")
# QFN GND pins to the exposed pad, LDO EP vias
ep = pad("U6", "17")
for n in ("13", "15", "1", "3", "4", "5", "6", "8", "9", "10", "12"):
    q = pad("U6", n)
    if q["net"] != "GND":
        continue
    dx, dy = ep["x"] - q["x"], ep["y"] - q["y"]
    if abs(dx) > abs(dy):
        end = (ep["x"] - math.copysign(ep["w"] / 2 - 0.1, dx), q["y"])
    else:
        end = (q["x"], ep["y"] - math.copysign(ep["h"] / 2 - 0.1, dy))
    add_track("GND", "F", [(q["x"], q["y"]), end], 0.2)
ep5 = pad("U5", "13")
for n in ("6", "9"):
    q = pad("U5", n)
    add_track("GND", "F", [(q["x"], q["y"]), (min(max(q["x"], ep5["x"] - 0.6), ep5["x"] + 0.6), q["y"])], 0.25)
add_via("GND", ep5["x"], ep5["y"] - 0.7)
add_via("GND", ep5["x"], ep5["y"] + 0.7)


# ---------------------------------------------------------------- 4. maze routing
def octile(a, b):
    dy, dx = abs(a[0] - b[0]), abs(a[1] - b[1])
    return max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)


NB = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
      (-1, -1, 1.4142), (-1, 1, 1.4142), (1, -1, 1.4142), (1, 1, 1.4142)]


def astar(src, tgt_cells, free, vfree, box):
    i0, i1, j0, j1 = box
    tgt = set(tgt_cells)
    tc = list({(i, j) for (_, i, j) in tgt_cells})[::max(1, len(tgt_cells) // 40)]
    g, prev, h = {}, {}, []
    for s in src:
        g[s] = 0.0
        heapq.heappush(h, (min(octile(s[1:], t) for t in tc), 0.0, s))
    while h:
        f, gc, s = heapq.heappop(h)
        if gc > g.get(s, 1e18):
            continue
        if s in tgt:
            path = [s]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            return path[::-1]
        L, i, jj = s
        for di, dj, c in NB:
            ni, nj = i + di, jj + dj
            if not (i0 <= ni < i1 and j0 <= nj < j1) or not free[L][ni, nj]:
                continue
            ns, ng = (L, ni, nj), gc + c
            if ng < g.get(ns, 1e18):
                g[ns] = ng; prev[ns] = s
                heapq.heappush(h, (ng + min(octile((ni, nj), t) for t in tc), ng, ns))
        if vfree[i, jj]:
            oL = "B" if L == "F" else "F"
            ns = (oL, i, jj)
            if free[oL][i, jj]:
                ng = gc + VIA_COST
                if ng < g.get(ns, 1e18):
                    g[ns] = ng; prev[ns] = s
                    heapq.heappush(h, (ng + min(octile((i, jj), t) for t in tc), ng, ns))
    return None


def pad_cells(p, free):
    win, m = pad_mask(p, -0.02)
    i0, i1, j0, j1 = win
    out = []
    for L in p["layers"]:
        ii, jj = np.nonzero(m & free[L][i0:i1, j0:j1])
        out += [(L, i0 + a, j0 + b) for a, b in zip(ii, jj)]
    if not out:
        i, jj = cell(p["x"], p["y"])
        out = [(L, i, jj) for L in p["layers"]]
    return out


def compress(path):
    runs, vias = [], []
    cur, pts = path[0][0], [path[0]]
    for s in path[1:]:
        if s[0] != cur:
            runs.append((cur, pts)); vias.append(s)
            cur, pts = s[0], [s]
        else:
            pts.append(s)
    runs.append((cur, pts))
    k = 1
    while k < len(runs) - 1:
        if len(runs[k][1]) == 1:                    # in and straight out again at the same cell
            runs[k - 1] = (runs[k - 1][0], runs[k - 1][1] + runs[k + 1][1])
            del runs[k:k + 2]; del vias[k - 1:k + 1]
        else:
            k += 1
    out = []
    for L, ps in runs:
        keep = [ps[0]]
        for a, b, c in zip(ps, ps[1:], ps[2:]):
            if (b[1] - a[1], b[2] - a[2]) != (c[1] - b[1], c[2] - b[2]):
                keep.append(b)
        if len(ps) > 1:
            keep.append(ps[-1])
        out.append((L, [(X0 + (jj + 0.5) * RES, Y0 + (i + 0.5) * RES) for _, i, jj in keep]))
    return out, [(X0 + (jj + 0.5) * RES, Y0 + (i + 0.5) * RES) for _, i, jj in vias]


def existing_cells(net):
    """Cells of the old tracks / vias of `net` (pads not included)."""
    out = []
    for t in geom["tracks"]:
        if t["net"] == net:
            win, m = seg_mask(t["x1"], t["y1"], t["x2"], t["y2"], max(t["w"] - 0.1, 0.1))
            i0, i1, j0, j1 = win
            ii, jj = np.nonzero(m)
            out += [(t["layer"], i0 + a, j0 + b) for a, b in zip(ii[::2], jj[::2])]
    for v in keep_vias:
        if v["net"] == net:
            win, m = disk_mask(v["x"], v["y"], 0.2)
            i0, i1, j0, j1 = win
            ii, jj = np.nonzero(m)
            out += [(L, i0 + a, j0 + b) for a, b in zip(ii, jj) for L in LAYERS]
    return out


DELN = {"/+5V_PA", "/VIN_PA", "/PA_EN", "/PA_EN_RP", "/SET_PA", "/PGFB_PA", "/LED_TX"}


route_nets = sorted({p["net"] for p in new_pads if p["net"] and p["net"] != "GND"
                     and not p["net"].startswith("unconnected")} - HAND_NETS)
failed = []
for net in sorted(route_nets, key=lambda n: (1 if n in POWER_W else 0, n)):
    w = POWER_W.get(net, DEFAULT_W)
    targets = {}
    for p in geom["pads"]:
        if p["net"] == net and (net in DELN or p["ref"] in NEW or not existing_cells(net)):
            targets.setdefault((p["ref"], p["num"]), ESC.get((p["ref"], p["num"]), p))
    old = existing_cells(net)
    tg = list(targets.values())
    if not tg:
        continue
    free, vfree = free_for(net, w), via_free(net)
    if old:
        tree = old
    else:
        tree = pad_cells(tg[0], free); tg = tg[1:]
    for p in sorted(tg, key=lambda q: q["x"]):
        tgt = pad_cells(p, free)
        allc = tree[::max(1, len(tree) // 400)] + tgt
        ii = [c[1] for c in allc]; jj = [c[2] for c in allc]
        mrg = int(15 / RES)
        box = (max(min(ii) - mrg, 0), min(max(ii) + mrg, NY), max(min(jj) - mrg, 0), min(max(jj) + mrg, NX))
        path = astar(tgt, set(tree), free, vfree, box)
        if path is None:
            failed.append((net, p["ref"], p["num"])); continue
        runs, vs = compress(path)
        for L, pts in runs:
            if len(pts) >= 2:
                add_track(net, L, pts, w)
        for v in vs:
            add_via(net, *v)
        free, vfree = free_for(net, w), via_free(net)
        tree = tree + list(path) + tgt
    print(f"routed {net:28s} w={w}")

# ---------------------------------------------------------------- 5. stitching vias along the new RF tracks
vf = via_free("GND", 0.05)
n_st = 0
for t in [t for t in TRACKS if t["net"] in HAND_NETS and t["w"] >= RFW - 1e-6]:
    L = math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])
    if L < 0.8:
        continue
    ux, uy = (t["x2"] - t["x1"]) / L, (t["y2"] - t["y1"]) / L
    for s in np.arange(0.5, L - 0.3, 1.5):
        for side in (1, -1):
            off = t["w"] / 2 + 0.25 + VIA_D / 2 + 0.25
            vx, vy = t["x1"] + ux * s - uy * off * side, t["y1"] + uy * s + ux * off * side
            i, jj = cell(vx, vy)
            if 0 <= i < NY and 0 <= jj < NX and vf[i, jj]:
                add_via("GND", vx, vy); n_st += 1
                win, m = disk_mask(vx, vy, VIA_D / 2 + 0.3)
                i0, i1, j0, j1 = win
                vf[i0:i1, j0:j1] &= ~m
print("stitching vias:", n_st, " removed old vias:", len(REMOVE))
print("FAILED:", failed)
json.dump(dict(tracks=TRACKS, vias=VIAS, remove_vias=REMOVE, failed=failed), open(sys.argv[2], "w"), indent=0)
print(len(TRACKS), "tracks", len(VIAS), "vias")
