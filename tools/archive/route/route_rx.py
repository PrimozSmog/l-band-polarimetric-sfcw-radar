"""Grid router for the RX board (system python: numpy + scipy).

    python tools/route/route_rx.py geom.json routes.json

1. fixed hand routes (RF chain, LO chain, ADL5380 VCC/ADJ escapes, EP stubs)
2. fan-out vias: every GND / +5V_RF SMD pad gets a via to its plane (In1 / In2)
3. A* maze routing of all remaining nets on F.Cu / B.Cu with vias
4. GND stitching vias along the RF tracks
"""
import heapq
import json
import math
import sys
from collections import defaultdict

import numpy as np
from scipy.ndimage import distance_transform_edt

RES = 0.1
MARGIN = 0.1
EDGE_CLR = 0.3
VIA_D, VIA_DRILL = 0.6, 0.3
VIA_COST = 25.0
PLANE_NETS = {"GND": "In1", "/+5V_RF": "In2"}

POWER_W = {"/+12V_IN": 0.5, "Net-(D1-A)": 0.5, "/VIN12": 0.5, "/BUCK_SW": 0.6, "/BUCK_OUT": 0.5,
           "/VIN": 0.5, "/+5V_LDO": 0.5, "/+5V": 0.5, "/+5V_BB": 0.4, "/+5V_CP": 0.4,
           "/-5V_CP": 0.4, "/-5V": 0.4, "/+5V_RP": 0.4, "/LNA_VD": 0.4}
DEFAULT_W = 0.2


def clr_of(net):
    if net in POWER_W or net.startswith(("/RF_", "/LO_", "/LNA")) or net.startswith("Net-(") and any(
            k in net for k in ("J1-", "FL1", "FL2", "U1-RF", "T1-", "T2-", "C6-", "C7-", "C9-", "C10-")):
        return 0.2
    return 0.15


geom = json.load(open(sys.argv[1]))
X0, Y0, X1, Y1 = geom["board"]
NX, NY = int(round((X1 - X0) / RES)), int(round((Y1 - Y0) / RES))
LAYERS = ("F", "B")
xs = X0 + (np.arange(NX) + 0.5) * RES
ys = Y0 + (np.arange(NY) + 0.5) * RES
GX, GY = np.meshgrid(xs, ys)

nets = sorted({p["net"] for p in geom["pads"] if p["net"]})
NID = {n: i + 1 for i, n in enumerate(nets)}          # 0 = free, -1 = unnamed copper
IDS20 = np.array([-1] + [NID[n] for n in nets if clr_of(n) >= 0.2])
owner = {L: np.zeros((NY, NX), np.int32) for L in LAYERS}
edge_dist = np.minimum.reduce([GX - X0, X1 - GX, GY - Y0, Y1 - GY])

pads_by_ref = defaultdict(list)
for p in geom["pads"]:
    pads_by_ref[p["ref"]].append(p)


def pad(ref, num):
    c = [p for p in pads_by_ref[ref] if p["num"] == num and "F" in p["layers"]] or \
        [p for p in pads_by_ref[ref] if p["num"] == num]
    big = max(c, key=lambda p: p["w"] * p["h"])
    return big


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
    u = dx * math.cos(a) - dy * math.sin(a)     # KiCad angle CCW with y down
    v = dx * math.sin(a) + dy * math.cos(a)
    if p["round"]:
        rr = min(hw, hh)
        cu = np.clip(np.abs(u), None, hw - rr) if hw > hh else np.zeros_like(u)
        cv = np.clip(np.abs(v), None, hh - rr) if hh > hw else np.zeros_like(v)
        m = (np.abs(u) - cu) ** 2 + (np.abs(v) - cv) ** 2 <= rr ** 2
    else:
        m = (np.abs(u) <= hw) & (np.abs(v) <= hh)
    return (i0, i1, j0, j1), m


def stamp_mask(L, win, m, val):
    i0, i1, j0, j1 = win
    sub = owner[L][i0:i1, j0:j1]
    sub[m & ((sub == 0) | (sub == val))] = val


GROW = 0.07   # stamp copper slightly oversize: covers raster quantisation on diagonals
for p in geom["pads"]:
    val = NID.get(p["net"], -1)
    win, m = pad_mask(p, GROW)
    for L in p["layers"]:
        stamp_mask(L, win, m, val)


def seg_mask(x0, y0, x1, y1, w):
    r = w / 2 + RES
    i0, i1, j0, j1 = window(min(x0, x1) - r, min(y0, y1) - r, max(x0, x1) + r, max(y0, y1) + r)
    px, py = GX[i0:i1, j0:j1], GY[i0:i1, j0:j1]
    vx, vy = x1 - x0, y1 - y0
    L2 = vx * vx + vy * vy
    t = np.zeros_like(px) if L2 == 0 else np.clip(((px - x0) * vx + (py - y0) * vy) / L2, 0, 1)
    d = np.hypot(px - (x0 + t * vx), py - (y0 + t * vy))
    return (i0, i1, j0, j1), d <= w / 2


def disk_mask(x, y, r):
    i0, i1, j0, j1 = window(x - r, y - r, x + r, y + r, RES)
    return (i0, i1, j0, j1), np.hypot(GX[i0:i1, j0:j1] - x, GY[i0:i1, j0:j1] - y) <= r


TRACKS, VIAS = [], []


def add_track(net, L, pts, w):
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        TRACKS.append(dict(net=net, layer=L, x1=round(xa, 4), y1=round(ya, 4), x2=round(xb, 4), y2=round(yb, 4), w=w))
        win, m = seg_mask(xa, ya, xb, yb, w + 2 * GROW)
        stamp_mask(L, win, m, NID[net])


def add_via(net, x, y):
    VIAS.append(dict(net=net, x=round(x, 4), y=round(y, 4), d=VIA_D, drill=VIA_DRILL))
    win, m = disk_mask(x, y, VIA_D / 2 + GROW)
    for L in LAYERS:
        stamp_mask(L, win, m, NID[net])


def P(ref, num):
    q = pad(ref, num)
    return (q["x"], q["y"])


# ---------------------------------------------------------------- 1. hand routes
RFW, NARROW = 0.38, 0.25


def H(ref_a, pin_a, ref_b, pin_b, mid=(), w=RFW, net=None):
    a, b = P(ref_a, pin_a), P(ref_b, pin_b)
    add_track(net or pad(ref_a, pin_a)["net"], "F", [a, *mid, b], w)


j1, c11 = P("J1", "1"), P("C1", "1")
H("J1", "1", "C1", "1")
H("C1", "2", "FL1", "1")
H("FL1", "3", "FL2", "1")
H("FL2", "3", "C2", "1")
H("C2", "2", "U1", "3")
u1o, l1t = P("U1", "1"), P("L1", "2")
node = (l1t[0], u1o[1])
add_track(pad("U1", "1")["net"], "F", [u1o, node], RFW)
add_track(pad("U1", "1")["net"], "F", [node, P("C3", "1")], RFW)
add_track(pad("U1", "1")["net"], "F", [node, l1t], 0.3)
add_track(pad("L1", "1")["net"], "F", [P("L1", "1"), P("L2", "1")], 0.3)
H("C3", "2", "T1", "3")
H("T1", "4", "C7", "1")
H("T1", "6", "C6", "1")
c7, c6, rfn, rfp = P("C7", "2"), P("C6", "2"), P("U2", "21"), P("U2", "22")
add_track(pad("U2", "21")["net"], "F", [c7, (c7[0] + (rfn[1] - c7[1]), rfn[1]), rfn], NARROW)
add_track(pad("U2", "22")["net"], "F", [c6, (c6[0] + (c6[1] - rfp[1]), rfp[1]), rfp], NARROW)
lon, lop, c9, c10 = P("U2", "10"), P("U2", "9"), P("C9", "2"), P("C10", "2")
add_track(pad("U2", "10")["net"], "F", [lon, (c9[0] - abs(c9[1] - lon[1]), lon[1]), c9], NARROW)
add_track(pad("U2", "9")["net"], "F", [lop, (c10[0] - abs(c10[1] - lop[1]), lop[1]), c10], NARROW)
H("C9", "1", "T2", "6")
H("C10", "1", "T2", "4")
j2, r3a, r2a = P("J2", "1"), P("R3", "1"), P("R2", "1")
tap1 = (j2[0], r2a[1])
add_track(pad("J2", "1")["net"], "F", [j2, tap1], RFW)
add_track(pad("J2", "1")["net"], "F", [tap1, r3a], RFW)
add_track(pad("J2", "1")["net"], "F", [tap1, r2a], 0.3)
r3b, r4a, c8a = P("R3", "2"), P("R4", "1"), P("C8", "1")
tap2 = (r3b[0], r4a[1])
add_track(pad("R3", "2")["net"], "F", [r3b, tap2], RFW)
add_track(pad("R3", "2")["net"], "F", [tap2, c8a], RFW)
add_track(pad("R3", "2")["net"], "F", [tap2, r4a], 0.3)
c8b, t2p = P("C8", "2"), P("T2", "3")
add_track(pad("C8", "2")["net"], "F", [c8b, (c8b[0], t2p[1] + 1.23), (c8b[0] - 1.23, t2p[1]), t2p], RFW)

# ADL5380 supply / ADJ escapes (+5V_RF and ADL_ADJ)
p24, p13, p6, p19 = P("U2", "24"), P("U2", "13"), P("U2", "6"), P("U2", "19")
c15, c13, c11, r5b = P("C15", "1"), P("C13", "1"), P("C11", "1"), P("R5", "2")
add_track("/+5V_RF", "F", [p24, (c15[0], p24[1]), c15], NARROW)
add_track("/+5V_RF", "F", [p13, (p13[0], c13[1]), c13], NARROW)
add_track("/+5V_RF", "F", [p6, (p6[0], c11[1]), c11], NARROW)
add_track("/ADL_ADJ", "F", [p19, (r5b[0], p19[1]), r5b], NARROW)
# the second cap of each pair, stacked next to the first
add_track("/+5V_RF", "F", [c13, P("C14", "1")], NARROW)
add_track("/+5V_RF", "F", [c11, P("C12", "1")], NARROW)

# exposed-pad stubs (GND pins -> EP)
def ep_stubs(ref, ep_num, pins, inset=0.15):
    ep = max([p for p in pads_by_ref[ref] if p["num"] == ep_num and "F" in p["layers"]], key=lambda p: p["w"] * p["h"])
    a = math.radians(ep["ang"])
    hw, hh = (ep["w"], ep["h"]) if abs(math.sin(a)) < 0.5 else (ep["h"], ep["w"])
    for n in pins:
        x, y = P(ref, n)
        cx = min(max(x, ep["x"] - hw / 2 + inset), ep["x"] + hw / 2 - inset)
        cy = min(max(y, ep["y"] - hh / 2 + inset), ep["y"] + hh / 2 - inset)
        add_track("GND", "F", [(x, y), (cx, cy)], 0.25)
    return ep


ep_stubs("U2", "25", ["1", "2", "5", "7", "8", "11", "14", "17", "18", "20", "23"])
ep_stubs("U7", "9", ["1"])
u5ep = ep_stubs("U5", "13", ["6", "9"])
add_via("GND", u5ep["x"], u5ep["y"] - 0.7)
add_via("GND", u5ep["x"], u5ep["y"] + 0.7)

# fine-pitch escapes for the I/Q outputs (router continues from the stub ends)
ESC = {}
for n, pts in (("3", [(0, 0.56), (-0.5, 1.06)]), ("4", [(0, 0.56), (0.25, 1.16)]),
               ("16", [(0, -0.56), (-0.5, -1.06)]), ("15", [(0, -0.56), (0.25, -0.81)])):
    x, y = P("U2", n)
    poly = [(x, y)] + [(x + dx, y + dy) for dx, dy in pts]
    add_track(pad("U2", n)["net"], "F", poly, 0.2)
    q = dict(pad("U2", n)); q.update(num=n + "esc", x=poly[-1][0], y=poly[-1][1], ang=0.0, w=0.2, h=0.2,
                                    round=True, layers=["F"], th=False)
    ESC[("U2", n)] = q

HAND_NETS = {t["net"] for t in TRACKS} - {"GND", "/+5V_RF"} - {q["net"] for q in ESC.values()}
STUBBED = {("U2", n) for n in ("1", "2", "5", "7", "8", "11", "14", "17", "18", "20", "23", "6", "13", "24", "25")} | \
          {("U7", "1"), ("U7", "9"), ("U5", "6"), ("U5", "9"), ("U5", "13"), ("C13", "1"), ("C11", "1")}


# ---------------------------------------------------------------- rasters
def blocked_for(net, w, layers=LAYERS):
    """free-cell map for routing `net` with width w (True = usable)."""
    nid = NID[net]
    c_own = clr_of(net)
    free = {}
    for L in layers:
        o = owner[L]
        other = (o != 0) & (o != nid)
        hi = other & np.isin(o, IDS20)
        lo = other & ~hi
        ok = edge_dist >= EDGE_CLR + w / 2
        for msk, c_obs in ((hi, 0.2), (lo, 0.15)):
            if msk.any():
                ok &= distance_transform_edt(~msk) * RES >= max(c_own, c_obs) + w / 2 + MARGIN
        free[L] = ok
    return free


def via_free(net, extra=0.0):
    nid = NID[net]
    ok = edge_dist >= EDGE_CLR + VIA_D / 2 + 0.2
    for L in LAYERS:
        o = owner[L]
        other = (o != 0) & (o != nid)
        hi = other & np.isin(o, IDS20)
        lo = other & ~hi
        for msk, c_obs in ((hi, 0.2), (lo, 0.15)):
            if msk.any():
                ok &= distance_transform_edt(~msk) * RES >= VIA_D / 2 + max(clr_of(net), c_obs) + MARGIN + extra
    return ok


# ---------------------------------------------------------------- 2. fan-out vias
def fanout(net, refs_pins):
    vf = via_free(net)
    for p in refs_pins:
        x, y = p["x"], p["y"]
        ext = max(p["w"], p["h"]) / 2
        out = math.atan2(y - p["fy"], x - p["fx"]) if (abs(y - p["fy"]) + abs(x - p["fx"])) > 0.05 else 0.0
        best = None
        for dist in np.arange(0.2, 2.6, 0.1):
            for k in range(24):
                for sgn in (1, -1):
                    ang = out + sgn * k * math.pi / 12
                    vx = x + math.cos(ang) * (dist + VIA_D / 2)
                    vy = y + math.sin(ang) * (dist + VIA_D / 2)
                    i, j = cell(vx, vy)
                    if 0 <= i < NY and 0 <= j < NX and vf[i, j]:
                        # stub must be clear too (same net free map, width 0.3)
                        win, m = seg_mask(x, y, vx, vy, 0.3)
                        i0, i1, j0, j1 = win
                        sub = owner["F"][i0:i1, j0:j1]
                        if np.any(m & (sub != 0) & (sub != NID[net])):
                            continue
                        best = (vx, vy)
                        break
                if best:
                    break
            if best:
                break
        if best is None:
            print("  no fan-out spot for", p["ref"], p["num"], net)
            continue
        add_track(net, "F", [(x, y), best], 0.3)
        add_via(net, *best)
        win, m = disk_mask(best[0], best[1], VIA_D / 2 + 0.25)
        i0, i1, j0, j1 = win
        vf[i0:i1, j0:j1] &= ~m


for net in PLANE_NETS:
    plist = [p for p in geom["pads"] if p["net"] == net and not p["th"] and "F" in p["layers"]
             and (p["ref"], p["num"]) not in STUBBED and not p["ref"].startswith(("FL",))]
    # one via per physical pad (dedupe stacked pads)
    seen, uniq = set(), []
    for p in plist:
        k = (p["ref"], p["num"], round(p["x"], 2), round(p["y"], 2))
        if k not in seen:
            seen.add(k); uniq.append(p)
    print(f"fan-out {net}: {len(uniq)} pads")
    fanout(net, uniq)


# ---------------------------------------------------------------- 3. maze routing
def octile(a, b):
    dy, dx = abs(a[0] - b[0]), abs(a[1] - b[1])
    return max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)


NB = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
      (-1, -1, 1.4142), (-1, 1, 1.4142), (1, -1, 1.4142), (1, 1, 1.4142)]


def astar(src_cells, tgt_cells, free, vfree, box):
    i0, i1, j0, j1 = box
    tgt = set(tgt_cells)
    tcent = list({(i, j) for (_, i, j) in tgt_cells})[::max(1, len(tgt_cells) // 40)]
    g = {}
    prev = {}
    h = []
    for s in src_cells:
        g[s] = 0.0
        heapq.heappush(h, (min(octile(s[1:], t) for t in tcent), 0.0, s))
    Lidx = {"F": 0, "B": 1}
    while h:
        f, gc, s = heapq.heappop(h)
        if gc > g.get(s, 1e18):
            continue
        if s in tgt:
            path = [s]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            return path[::-1]
        L, i, j = s
        for di, dj, c in NB:
            ni, nj = i + di, j + dj
            if not (i0 <= ni < i1 and j0 <= nj < j1) or not free[L][ni, nj]:
                continue
            ns = (L, ni, nj)
            ng = gc + c
            if ng < g.get(ns, 1e18):
                g[ns] = ng; prev[ns] = s
                heapq.heappush(h, (ng + min(octile((ni, nj), t) for t in tcent), ng, ns))
        if vfree[i, j]:
            oL = "B" if L == "F" else "F"
            ns = (oL, i, j)
            if free[oL][i, j]:
                ng = gc + VIA_COST
                if ng < g.get(ns, 1e18):
                    g[ns] = ng; prev[ns] = s
                    heapq.heappush(h, (ng + min(octile((i, j), t) for t in tcent), ng, ns))
    return None


def pad_cells(p, free):
    win, m = pad_mask(p, -0.02)
    i0, i1, j0, j1 = win
    out = []
    for L in p["layers"]:
        ii, jj = np.nonzero(m & free[L][i0:i1, j0:j1])
        out += [(L, i0 + a, j0 + b) for a, b in zip(ii, jj)]
    if not out:  # pad smaller than clearance halo: use its centre cell anyway
        i, j = cell(p["x"], p["y"])
        out = [(L, i, j) for L in p["layers"]]
    return out


def compress(path):
    """grid path -> list of (layer, [points]) runs and via points."""
    runs, vias = [], []
    cur_L, pts = path[0][0], [path[0]]
    for s in path[1:]:
        if s[0] != cur_L:
            runs.append((cur_L, pts)); vias.append(s)
            cur_L, pts = s[0], [s]
        else:
            pts.append(s)
    runs.append((cur_L, pts))
    out = []
    for L, ps in runs:
        keep = [ps[0]]
        for a, b, c in zip(ps, ps[1:], ps[2:]):
            if (b[1] - a[1], b[2] - a[2]) != (c[1] - b[1], c[2] - b[2]):
                keep.append(b)
        if len(ps) > 1:
            keep.append(ps[-1])
        out.append((L, [(X0 + (j + 0.5) * RES, Y0 + (i + 0.5) * RES) for _, i, j in keep]))
    return out, [(X0 + (j + 0.5) * RES, Y0 + (i + 0.5) * RES) for _, i, j in vias]


route_nets = []
for net in nets:
    if net in PLANE_NETS or net in HAND_NETS or net.startswith("unconnected"):
        continue
    ps = [p for p in geom["pads"] if p["net"] == net]
    uniq = {}
    for p in ps:
        uniq.setdefault((p["ref"], p["num"]), ESC.get((p["ref"], p["num"]), p))
    if len(uniq) < 2:
        continue
    route_nets.append((net, list(uniq.values())))


def span(ps):
    return (max(p["x"] for p in ps) - min(p["x"] for p in ps)) + (max(p["y"] for p in ps) - min(p["y"] for p in ps))


route_nets.sort(key=lambda t: (0 if t[0] in POWER_W else 1, span(t[1])))
failed = []
for net, ps in route_nets:
    w = POWER_W.get(net, DEFAULT_W)
    free = blocked_for(net, w)
    vfree = via_free(net)
    # pick the pad nearest the centroid as the seed
    cxm, cym = np.mean([p["x"] for p in ps]), np.mean([p["y"] for p in ps])
    ps = sorted(ps, key=lambda p: (p["x"] - cxm) ** 2 + (p["y"] - cym) ** 2)
    tree = pad_cells(ps[0], free)
    todo = ps[1:]
    while todo:
        todo.sort(key=lambda p: min(abs(p["x"] - (X0 + (j + .5) * RES)) + abs(p["y"] - (Y0 + (i + .5) * RES))
                                    for _, i, j in tree[::max(1, len(tree) // 50)]))
        p = todo.pop(0)
        tgt = pad_cells(p, free)
        allc = tree + tgt
        ii = [c[1] for c in allc]; jj = [c[2] for c in allc]
        mrg = int(12 / RES)
        box = (max(min(ii) - mrg, 0), min(max(ii) + mrg, NY), max(min(jj) - mrg, 0), min(max(jj) + mrg, NX))
        path = astar(tree, tgt, free, vfree, box)
        if path is None:
            failed.append((net, p["ref"], p["num"]))
            continue
        runs, vias = compress(path)
        for L, pts in runs:
            if len(pts) >= 2:
                add_track(net, L, pts, w)
        for v in vias:
            add_via(net, *v)
        free = blocked_for(net, w)
        vfree = via_free(net)
        tree = tree + list(path) + tgt
    print(f"routed {net:22s} w={w}")

# ---------------------------------------------------------------- 4. RF stitching vias
vf = via_free("GND")
n_st = 0
for t in [t for t in TRACKS if t["w"] >= RFW - 1e-6 and t["net"] in HAND_NETS]:
    L = math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])
    if L < 0.8:
        continue
    ux, uy = (t["x2"] - t["x1"]) / L, (t["y2"] - t["y1"]) / L
    for s in np.arange(0.4, L - 0.2, 1.2):
        for side in (1, -1):
            off = t["w"] / 2 + 0.25 + VIA_D / 2 + 0.3
            vx, vy = t["x1"] + ux * s - uy * off * side, t["y1"] + uy * s + ux * off * side
            i, j = cell(vx, vy)
            if 0 <= i < NY and 0 <= j < NX and vf[i, j]:
                add_via("GND", vx, vy); n_st += 1
                win, m = disk_mask(vx, vy, VIA_D / 2 + 0.25)
                i0, i1, j0, j1 = win
                vf[i0:i1, j0:j1] &= ~m
print("stitching vias:", n_st)
print("FAILED:", failed)
json.dump(dict(tracks=TRACKS, vias=VIAS, failed=failed), open(sys.argv[2], "w"), indent=0)
print(len(TRACKS), "tracks", len(VIAS), "vias")
