"""Router for the dual-RX board (system python: numpy + scipy). Board must be placed and unrouted.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/route/export_geom_tx.py RX_board/RX_board.kicad_pcb geom.json
    python tools/route/route_rxp.py geom.json routes.json
    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/route/apply_routes_rxp.py routes.json RX_board/RX_board.kicad_pcb

1. hand routes: RX-H / RX-V chains, LO chain, LO split (50 ohm GCPW 0.38 mm, 0.25 mm at the fine-pitch pins)
2. GND: QFN / LDO GND pins to the exposed pad, vias in exposed pads without thermal vias, fan-out vias
3. escape stubs on the fine-pitch signal pins (so the maze router can reach them)
4. A* routing of all other nets on F.Cu / B.Cu (In1 / In2 are solid GND)
5. GND stitching vias along the RF tracks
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
DEFAULT_W = 0.2
POWER_W = {"/+12V_IN": 0.6, "/VIN12": 0.6, "Net-(D1-A)": 0.6, "/BUCK_OUT": 0.6, "Net-(U1-SW)": 0.8,
           "/VIN_LO": 0.5, "/VIN_RXH": 0.5, "/VIN_RXV": 0.5, "/+5V_LO": 0.4, "/+5V_RXH": 0.4, "/+5V_RXV": 0.4,
           "/-4V5": 0.3, "Net-(U5-OUT)": 0.3, "/VIN_CP": 0.3}
SOFT_RF = {"/CAL_H": 0.3, "/CAL_V": 0.3, "Net-(J5-In)": 0.3, "Net-(U11-RF2)": 0.3, "Net-(PS2-S)": 0.3}
FINE = {"U2", "U3", "U4", "U6", "U7", "U8", "U9", "U11", "U13", "U16", "PS1", "PS2"}
EP_VIAS = {"U9": [(-0.6, -0.6), (0.6, -0.6), (-0.6, 0.6), (0.6, 0.6)], "U2": [(0, -0.75), (0, 0.75)],
           "U3": [(0, -0.75), (0, 0.75)], "U4": [(0, -0.75), (0, 0.75)], "PS1": [(0, 0)], "PS2": [(0, 0)]}
EP_PAD = {"U9": "25", "U2": "13", "U3": "13", "U4": "13", "U6": "21", "U11": "17", "U13": "25", "U16": "25",
          "PS1": "13", "PS2": "13"}

geom = json.load(open(sys.argv[1]))
X0, Y0, X1, Y1 = geom["board"]
NX, NY = int(round((X1 - X0) / RES)), int(round((Y1 - Y0) / RES))
LAYERS = ("F", "B")
xs = X0 + (np.arange(NX) + 0.5) * RES
ys = Y0 + (np.arange(NY) + 0.5) * RES
GX, GY = np.meshgrid(xs, ys)
# rounded board corners (R 3 mm)
cx_ = np.clip(GX, X0 + 3, X1 - 3)
cy_ = np.clip(GY, Y0 + 3, Y1 - 3)
corner = np.hypot(GX - cx_, GY - cy_)
edge_dist = np.minimum.reduce([GX - X0, X1 - GX, GY - Y0, Y1 - GY])
incorner = ((GX < X0 + 3) | (GX > X1 - 3)) & ((GY < Y0 + 3) | (GY > Y1 - 3))
edge_dist = np.where(incorner, 3 - corner, edge_dist)

nets = sorted({p["net"] for p in geom["pads"] if p["net"]})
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
clr = {L: np.zeros((NY, NX), np.float32) for L in LAYERS}
GROW = 0.07


def stamp(L, win, m, val, c=0.15):
    i0, i1, j0, j1 = win
    sub, sc = owner[L][i0:i1, j0:j1], clr[L][i0:i1, j0:j1]
    k = m & ((sub == 0) | (sub == val))
    sub[k] = val
    sc[m] = np.maximum(sc[m], c)


TRACKS, VIAS = [], []
for p in geom["pads"]:
    win, m = pad_mask(p, GROW)
    for L in p["layers"]:
        stamp(L, win, m, NID.get(p["net"], -1))

HOLE = np.zeros((NY, NX), bool)


def block_hole(x, y, drill):
    win, m = disk_mask(x, y, VIA_DRILL / 2 + drill / 2 + 0.3)
    i0, i1, j0, j1 = win
    HOLE[i0:i1, j0:j1] |= m


for p in geom["pads"]:
    if p["th"] and p.get("drill", 0) > 0:
        block_hole(p["x"], p["y"], p["drill"])


def add_track(net, L, pts, w, c=0.15):
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        if abs(xa - xb) < 1e-6 and abs(ya - yb) < 1e-6:
            continue
        TRACKS.append(dict(net=net, layer=L, x1=round(xa, 4), y1=round(ya, 4), x2=round(xb, 4), y2=round(yb, 4), w=w))
        win, m = seg_mask(xa, ya, xb, yb, w + 2 * GROW)
        stamp(L, win, m, NID[net], c)


def add_via(net, x, y):
    VIAS.append(dict(net=net, x=round(x, 4), y=round(y, 4), d=VIA_D, drill=VIA_DRILL))
    block_hole(x, y, VIA_DRILL)
    win, m = disk_mask(x, y, VIA_D / 2 + GROW)
    for L in LAYERS:
        stamp(L, win, m, NID[net])


# ---------------------------------------------------------------- 1. hand routes (RF)
def outward(ref, num):
    q = pad(ref, num)
    dx, dy = q["x"] - q["fx"], q["y"] - q["fy"]
    return (math.copysign(1, dx), 0.0) if abs(dx) >= abs(dy) else (0.0, math.copysign(1, dy))


def dogleg(a, b):
    """a -> b with one 45 degree section next to b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dx) < 1e-3 or abs(dy) < 1e-3 or abs(abs(dx) - abs(dy)) < 1e-3:
        return [a, b]
    if abs(dx) > abs(dy):
        return [a, (b[0] - math.copysign(abs(dy), dx), a[1]), b]
    return [a, (a[0], b[1] - math.copysign(abs(dx), dy)), b]


def link(ra, na, rb, nb, w=RFW, neck_a=0.0, neck_b=0.0):
    """RF link pad -> pad. neck_x > 0: leave that pin straight out for neck_x mm at NECK width."""
    net = pad(ra, na)["net"]
    assert net == pad(rb, nb)["net"], (ra, na, rb, nb)
    RF_NETS.add(net)
    a, b = P(ra, na), P(rb, nb)
    if neck_a:
        o = outward(ra, na)
        a2 = (a[0] + o[0] * neck_a, a[1] + o[1] * neck_a)
        add_track(net, "F", [a, a2], NECK, 0.25)
        a = a2
    if neck_b:
        o = outward(rb, nb)
        b2 = (b[0] + o[0] * neck_b, b[1] + o[1] * neck_b)
        add_track(net, "F", [b2, b], NECK, 0.25)
        b = b2
    add_track(net, "F", dogleg(a, b), w, 0.25)


def stub(ref, num, w=0.3):
    """Shunt pad -> nearest point of the RF track of its net."""
    net = pad(ref, num)["net"]
    q = P(ref, num)
    best = None
    for t in TRACKS:
        if t["net"] != net:
            continue
        vx, vy = t["x2"] - t["x1"], t["y2"] - t["y1"]
        L2 = vx * vx + vy * vy or 1e-9
        s = max(0, min(1, ((q[0] - t["x1"]) * vx + (q[1] - t["y1"]) * vy) / L2))
        pt = (t["x1"] + s * vx, t["y1"] + s * vy)
        d = math.hypot(pt[0] - q[0], pt[1] - q[1])
        if best is None or d < best[0]:
            best = (d, pt)
    add_track(net, "F", [q, best[1]], w, 0.25)


CH = {"H": dict(J="J6", Ci="C50", Fa="FL1", Fb="FL2", Cl="C51", U="U12", Co="C52", Rs="R48", T="T3", Cp="C55",
                Cn="C56", D="U13", Rt="R45", Lb="L4", Sh2="R49", Sh1="R50"),
      "V": dict(J="J11", Ci="C71", Fa="FL3", Fb="FL4", Cl="C72", U="U15", Co="C73", Rs="R63", T="T4", Cp="C76",
                Cn="C77", D="U16", Rt="R60", Lb="L7", Sh2="R64", Sh1="R65")}
for c in CH.values():
    link(c["J"], "1", c["Ci"], "1")
    link(c["Ci"], "2", c["Fa"], "1")
    link(c["Fa"], "3", c["Fb"], "1")
    link(c["Fb"], "3", c["Cl"], "1")
    link(c["Cl"], "2", c["U"], "3")
    link(c["U"], "1", c["Co"], "1")
    link(c["Co"], "2", c["Rs"], "1")
    link(c["Rs"], "2", c["T"], "3")
    link(c["T"], "6", c["Cp"], "1")
    link(c["Cp"], "2", c["D"], "22", NECK, neck_b=0.6)
    link(c["T"], "4", c["Cn"], "1")
    link(c["Cn"], "2", c["D"], "21", NECK, neck_b=0.6)
    stub(c["Rt"], "2"); stub(c["Lb"], "2"); stub(c["Sh2"], "1"); stub(c["Sh1"], "1")
# LO split: equal lines PS1 -> C43 / C46 -> T1 / T2, balun -> ADL5380 LO pins
link("PS1", "9", "C43", "1", neck_a=0.6)
link("PS1", "7", "C46", "1", neck_a=0.6)
for c_, t_ in (("C43", "T1"), ("C46", "T2")):      # straight up / down, then straight into the primary pin
    a_, b_ = P(c_, "2"), P(t_, "3")
    RF_NETS.add(pad(t_, "3")["net"])
    add_track(pad(t_, "3")["net"], "F", [a_, (a_[0], b_[1]), b_], RFW, 0.25)
for t, cp, cn, d in (("T1", "C45", "C44", "U13"), ("T2", "C48", "C47", "U16")):
    link(t, "4", cp, "1")
    link(cp, "2", d, "9", NECK, neck_b=0.6)
    link(t, "6", cn, "1")
    link(cn, "2", d, "10", NECK, neck_b=0.6)
# LO chain: LO IN -> pad -> TRF LO; TRF out -> pad -> LO amp -> 3 dB pad -> PS1
link("J4", "1", "R32", "1"); stub("R33", "1")
link("R32", "2", "C36", "1"); stub("R34", "1")
link("C36", "2", "U9", "3", neck_b=1.3)
link("U9", "4", "C37", "1", NECK, neck_a=0.4)
link("C37", "2", "R35", "1", NECK)
link("U9", "16", "C38", "1", NECK)
link("C38", "2", "R36", "1"); stub("R37", "1")
link("R36", "2", "C39", "1"); stub("R38", "1")
link("C39", "2", "U10", "3")
link("U10", "1", "C40", "1"); stub("L2", "2")
link("C40", "2", "R40", "1"); stub("R41", "1")
link("R40", "2", "PS1", "2", neck_b=0.6); stub("R42", "1")
# ADL5380 ADJ (corner pin beside RFIN): fixed path around the RF input cap
for d, rr in (("U13", "R51"), ("U16", "R66")):
    a, bb = P(d, "19"), P(rr, "2")
    nadj = pad(d, "19")["net"]
    add_track(nadj, "F", [a, (a[0] + 0.56, a[1]), (bb[0], a[1] + bb[0] - a[0] - 0.56), bb], 0.2)
    RF_NETS.add(nadj)
# RX-H summing node N: short and straight (the maze router looped it past the E2 / SPI pins)
nN = pad("U14", "8")["net"]
pN, r53, c66, r55 = P("U14", "8"), P("R53", "2"), P("C66", "2"), P("R55", "1")
add_track(nN, "F", [(r55[0], r55[1]), (r55[0], pN[1]), pN], 0.2)
add_track(nN, "F", [r53, (r53[0], pN[1])], 0.2)
add_track(nN, "F", [c66, (c66[0], pN[1])], 0.2)
HAND_NETS = set(RF_NETS) | {nN}
RF_NETS -= {pad("U13", "19")["net"], pad("U16", "19")["net"]}
RF_NETS |= set(SOFT_RF)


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


# ---------------------------------------------------------------- 2. GND
for ref, ep_num in EP_PAD.items():
    ep = pad(ref, ep_num)
    for q in pads_by_ref[ref]:
        if q["net"] != "GND" or q["num"] == ep_num or q["th"]:
            continue
        dx, dy = ep["x"] - q["x"], ep["y"] - q["y"]
        if abs(dx) > abs(dy):
            end = (ep["x"] - math.copysign(ep["w"] / 2 - 0.1, dx), q["y"])
        else:
            end = (q["x"], ep["y"] - math.copysign(ep["h"] / 2 - 0.1, dy))
        add_track("GND", "F", [(q["x"], q["y"]), end], 0.2)
    for ox, oy in EP_VIAS.get(ref, []):
        add_via("GND", ep["x"] + ox, ep["y"] + oy)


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
for p in sorted(geom["pads"], key=lambda q: (q["ref"], q["num"])):
    if p["net"] != "GND" or p["th"] or "F" not in p["layers"] or p["ref"].startswith(("J", "H")):
        continue
    if p["ref"] in EP_PAD or p["ref"] in ("U1", "U14", "U17"):
        continue
    k = (p["ref"], p["num"], round(p["x"], 2), round(p["y"], 2))
    if k in seen:
        continue
    seen.add(k)
    if fanout(p, vf):
        vf = via_free("GND")
for ref, nums in (("U1", ("1",)), ("U14", ("4",)), ("U17", ("4",))):
    for n in nums:
        fanout(pad(ref, n), vf)
        vf = via_free("GND")

# ---------------------------------------------------------------- 3. escape stubs on fine-pitch signal pins
#    only on the 0.5 / 0.65 mm pitch QFNs: between GND neighbours the router cannot leave the pad itself
ESC = {}
for ref in ("U9", "U11", "U13", "U16", "PS1", "PS2", "U6"):
    ep_num = EP_PAD.get(ref)
    for q in pads_by_ref[ref]:
        if q["num"] == ep_num or not q["net"] or q["net"] == "GND" or q["net"].startswith("unconnected"):
            continue
        if q["net"] in HAND_NETS:
            continue
        o = outward(ref, q["num"])
        L = max(q["w"], q["h"]) / 2 + 0.35
        e = (q["x"] + o[0] * L, q["y"] + o[1] * L)
        add_track(q["net"], "F", [(q["x"], q["y"]), e], 0.2)
        ESC[(ref, q["num"])] = dict(q, x=e[0], y=e[1], ang=0.0, w=0.3, h=0.3, round=True, layers=["F"])
LOCAL_IC = FINE | {"U1", "U5", "U14", "U17", "U10", "U12", "U15"}
NARROW = 0.2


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
    n = 0
    while h:
        f, gc, s = heapq.heappop(h)
        if gc > g.get(s, 1e18):
            continue
        if s in tgt:
            path = [s]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            return path[::-1]
        n += 1
        if n > 1_500_000:
            return None
        L, i, jj = s
        for di, dj, c in NB:
            ni, nj = i + di, jj + dj
            if not (i0 <= ni < i1 and j0 <= nj < j1) or not free[L][ni, nj]:
                continue
            ns, ng = (L, ni, nj), gc + c * (1.0 if L == "F" else 1.3)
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
        for L in p["layers"]:
            free[L][i, jj] = True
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
        if len(runs[k][1]) == 1:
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


def net_span(net):
    q = [p for p in geom["pads"] if p["net"] == net]
    return (max(p["x"] for p in q) - min(p["x"] for p in q)) + (max(p["y"] for p in q) - min(p["y"] for p in q))


route_nets = sorted({p["net"] for p in geom["pads"] if p["net"] and p["net"] != "GND"
                     and not p["net"].startswith("unconnected")} - HAND_NETS)
route_nets = [n for n in route_nets if len({(p["ref"], p["num"]) for p in geom["pads"] if p["net"] == n}) > 1]
order = sorted(route_nets, key=lambda n: (n in POWER_W, net_span(n)))
failed = []
# pads of a net that are already joined by copper share a group; each group keeps its cells
GROUP, GCELLS = {}, {}


def key(p):
    return (p["ref"], p["num"])


def join(net, ka, kb, cells):
    ga, gb = GROUP[(net, ka)], GROUP[(net, kb)]
    if ga != gb:
        for k, g in list(GROUP.items()):
            if g == gb:
                GROUP[k] = ga
        GCELLS[ga] = GCELLS[ga] + GCELLS.pop(gb)
    GCELLS[ga] += cells


def connect(net, src_pads, tree, w, free, vfree):
    """A* from the cells of src_pads to `tree` (cells); adds copper, returns the path or None."""
    tgt = [c for p in src_pads for c in pad_cells(p, free)]
    allc = tree[::max(1, len(tree) // 400)] + tgt
    ii = [c[1] for c in allc]; jj = [c[2] for c in allc]
    mrg = int(12 / RES)
    box = (max(min(ii) - mrg, 0), min(max(ii) + mrg, NY), max(min(jj) - mrg, 0), min(max(jj) + mrg, NX))
    path = astar(tgt, set(tree), free, vfree, box)
    if path is None:
        return None
    runs, vs = compress(path)
    for L, pts in runs:
        if len(pts) >= 2:
            add_track(net, L, pts, w, 0.25 if net in RF_NETS else 0.15)
    for v in vs:
        add_via(net, *v)
    return list(path) + tgt


NETPADS = {}
for net in route_nets:
    d = {}
    for p in geom["pads"]:
        if p["net"] == net:
            d.setdefault(key(p), ESC.get(key(p), p))
    NETPADS[net] = d
    for k in d:
        GROUP[(net, k)] = (net, k)
        GCELLS[(net, k)] = []

# 4a. local pass: every fine-pitch IC pin -> nearest same-net pad of another part (decoupling, feedback),
#     narrow track, before anything else blocks the pins
for net in order:
    d = NETPADS[net]
    for k, p in sorted(d.items()):
        if p["ref"] not in LOCAL_IC:
            continue
        others = [q for kq, q in d.items() if q["ref"] != p["ref"] and GROUP[(net, kq)] != GROUP[(net, k)]]
        if not others:
            continue
        q = min(others, key=lambda q: math.hypot(q["x"] - p["x"], q["y"] - p["y"]))
        if math.hypot(q["x"] - p["x"], q["y"] - p["y"]) > 5.0:
            continue
        w = min(NARROW if net not in RF_NETS else 0.25, POWER_W.get(net, SOFT_RF.get(net, DEFAULT_W)))
        free, vfree = free_for(net, w), via_free(net)
        tree = pad_cells(q, free) + GCELLS[GROUP[(net, key(q))]]
        cells = connect(net, [p], tree, w, free, vfree)
        if cells is not None:
            join(net, key(q), k, cells)
print("local pass done", flush=True)

# 4b. join the groups of every net (power nets last, at full width)
for net in order:
    w = POWER_W.get(net, SOFT_RF.get(net, DEFAULT_W))
    d = NETPADS[net]
    while True:
        groups = {}
        for k in d:
            groups.setdefault(GROUP[(net, k)], []).append(k)
        if len(groups) <= 1:
            break
        free, vfree = free_for(net, w), via_free(net)
        gl = sorted(groups.values(), key=len, reverse=True)
        main = gl[0]
        tree = [c for k in main for c in pad_cells(d[k], free)] + GCELLS[GROUP[(net, main[0])]]
        tx = np.array([c[2] for c in tree]); ty = np.array([c[1] for c in tree])

        def dist(g):
            return min(np.min(np.abs(tx - cell(d[k]["x"], d[k]["y"])[1]) + np.abs(ty - cell(d[k]["x"], d[k]["y"])[0]))
                       for k in g)
        g = min(gl[1:], key=dist)
        src = [d[k] for k in g]
        cells = connect(net, src, tree, w, free, vfree)
        if cells is None and w > NARROW:           # retry narrow (pins of fine-pitch parts)
            w2 = NARROW
            free, vfree = free_for(net, w2), via_free(net)
            cells = connect(net, src, tree, w2, free, vfree)
        if cells is None:
            failed.append((net, d[g[0]]["ref"], d[g[0]]["num"]))
            for k in g:                              # give up on this group, keep going with the rest
                d = {kk: vv for kk, vv in d.items() if kk != k}
            continue
        join(net, main[0], g[0], cells)
    print(f"routed {net:30s} w={w}", flush=True)

# ---------------------------------------------------------------- 5. stitching vias along the RF tracks
vf = via_free("GND", 0.05)
n_st = 0
for t in [t for t in TRACKS if t["net"] in RF_NETS and t["w"] >= NECK - 1e-6]:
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
print("stitching vias:", n_st)
print("FAILED:", failed)
RF_LIST = sorted((RF_NETS | HAND_NETS) - {"GND", nN})
json.dump(dict(tracks=TRACKS, vias=VIAS, failed=failed, rf_nets=RF_LIST), open(sys.argv[2], "w"), indent=0)
print(len(TRACKS), "tracks", len(VIAS), "vias")
