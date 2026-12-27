"""Year-1 figures for the report, read from the ledger (read-only)."""
import json, sys
from contextlib import closing
from pathlib import Path
from statistics import mean, median
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "dashboard"))
import board as b
from town import engine, server


def world(db, day):
    return server.unpack(db.execute("SELECT model FROM frames WHERE id=1 AND day=?", (day,)).fetchone()[0])


def ties(w):
    folk = [p for p in w["people"] if p["alive"]]
    return ({tuple(sorted((p["id"], q))) for p in folk for q in engine.friends(w, p)},
            {tuple(sorted((p["id"], p["partner"]))) for p in folk if p["partner"] is not None})


def gini(x):
    x = sorted(x); n, s = len(x), sum(x)
    return sum((2 * i - n + 1) * v for i, v in enumerate(x)) / (n * s) if s else 0


def collect(until=360):
    spec = json.loads((b.RUN / "manifest.json").read_bytes()); models = spec["assignments"][str(b.SEED)]
    calls, days = b.Calls(), b.Days()
    with closing(b.open_ledger()) as db:
        days.read(db, models); calls.read(db)
        last = min(until, len(days.stats) - 1); group = [b.NAMES[m] for m in models]; points = {}
        for d in sorted({30, 90, 120, 180, 270, last} & set(range(last + 1))):
            w = world(db, d); folk = w["people"][:100]; net = [engine.net_worth(w, p) for p in folk]; shown = [max(0, x) for x in net]; pos = [x for x in shown if x > 0]
            f, c = ties(w); st = days.stats[d]
            points[d] = dict(gini=st["gini"], mine=round(gini(shown), 4), plus=round(gini(pos), 4), top=st["top"], poor=st["poor"], happy=st["happy"], median=median(net), friends=len(f), partners=len(c),
                crossF=round(100 * mean(group[a] != group[z] for a, z in f), 1), crossP=round(100 * mean(group[a] != group[z] for a, z in c), 1) if c else None, F=f, C=c,
                net=net, happyOf=[p["welfare"] for p in folk], roles=[p["role"] for p in folk], names=[p["name"] for p in folk], people=len(w["people"]), alive=sum(p["alive"] for p in w["people"]), homes=sum(bool(p.get("home")) for p in folk))
    return dict(last=last, days=days, calls=calls, group=group, points=points, state=b.build(calls, days, spec))


if __name__ == "__main__":
    x = collect(); L = x["last"]; D = x["days"]; g = x["group"]; P = x["points"]; n = P[L]
    for d, p in P.items(): print(d, {k: v for k, v in p.items() if k not in ("F", "C", "net", "happyOf", "roles", "names")})
    e = P[120]; print("friends day120 kept", len(e["F"]), len(e["F"] & n["F"]), "partners", len(e["C"]), len(e["C"] & n["C"]))
    print("top-ten overlap 120->last", len(set(D.top[120]) & set(D.top[L])), "180->last", len(set(D.top[180]) & set(D.top[L])))
    ever = {i for t in D.top[30:L + 1] for i in t}; print("ever in top ten since day 30", len(ever), {m: sum(g[i] == m for i in ever) for m in b.GROUPS})
    run = {i: sum(i in t for t in D.top[1:L + 1]) for i in range(100)}; print("days in top ten", sorted(((v, n["names"][i], i, g[i]) for i, v in run.items() if v), reverse=True)[:14])
    print("mean seats", {m: round(mean(q[m]["seats"] for q in D.groups[1:L + 1]), 3) for m in b.GROUPS})
    print("mean welfare over year", {m: round(mean(q[m]["happy"] for q in D.groups[1:L + 1]), 2) for m in b.GROUPS}, "town", round(mean(s["happy"] for s in D.stats[1:L + 1]), 2))
    import collections
    for m in b.GROUPS:
        ids = [i for i in range(100) if g[i] == m]; print(m, "roles", dict(collections.Counter(n["roles"][i] for i in ids)), "net median", median(n["net"][i] for i in ids), "sum shown", round(sum(max(0, n["net"][i]) for i in ids)), "min", min(n["net"][i] for i in ids), "max", max(n["net"][i] for i in ids))
    s = D.stats; gi = [q["gini"] for q in s[:L + 1]]; hp = [q["happy"] for q in s[:L + 1]]; tie = [q["ties"] for q in s[:L + 1]]
    print("gini max", max(gi), gi.index(max(gi)), "happy min", min(hp), hp.index(min(hp)), "max", max(hp[10:]), hp.index(max(hp[10:])), "ties max", max(tie), tie.index(max(tie)))
    print("poor max", max(q["poor"] for q in s[:L + 1]), "missed meals mean last30", round(mean(q["missedMeals"] for q in s[L - 29:L + 1]), 1), "shocks", sorted({(q["shock"], q["shockStart"], q["shockEnd"]) for q in s if q["shock"]}, key=lambda z: z[1]))
    print("welfare spread", max(n["happyOf"]), min(n["happyOf"]))
