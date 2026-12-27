"""Every comparison of the final report, computed from the panel made by panel.py. Formulas follow the paper's numbering."""
import collections, json, pickle, random, sys
from statistics import mean, median
import figures as f

M = f.b.GROUPS
EVENTS = [(a, z) for a, z, *_ in f.b.PAPER["events"]]
ENDS = (360, 720, 1080)


def spread(net):
    """Eq. 1-3: zero share, Gini among positive balances, Gini of floored wealth."""
    pos = [x for x in net if x > 0]
    q = 1 - len(pos) / len(net)
    plus = f.gini(pos)
    return q, plus, q + (1 - q) * plus


def split(a, z):
    """Eq. 4: balance status and dispersion among positive balances."""
    return (1 - (a[1] + z[1]) / 2) * (z[0] - a[0]), (1 - (a[0] + z[0]) / 2) * (z[1] - a[1])


def overlap(sets):
    kept = set(sets[0])
    for s in sets[1:]:
        kept &= s
    return kept


def visits(E, s, t, h):
    """Eq. 11: baseline ties seen at every visit."""
    return len(overlap([E[d] for d in sorted({*range(s, t + 1, h), t})]))


def rewire(edges, group, seed, rounds=50, draws=1000):
    """Section 4.4.3: cross-model count in graphs that keep every resident's degree."""
    rnd = random.Random(seed)
    edges, have = [tuple(e) for e in edges], set(edges)
    cross, out = sum(group[a] != group[z] for a, z in edges), []
    for r in range(rounds + draws):
        for _ in range(3 * len(edges)):
            i, j = rnd.randrange(len(edges)), rnd.randrange(len(edges))
            (a, c), (d, e) = edges[i], edges[j]
            if len({a, c, d, e}) < 4:
                continue
            new = [(a, d), (c, e)] if rnd.random() < .5 else [(a, e), (c, d)]
            new = [tuple(sorted(x)) for x in new]
            if new[0] in have or new[1] in have:
                continue
            have -= {edges[i], edges[j]}
            have |= set(new)
            cross += sum(group[x] != group[y] for x, y in new) - sum(group[x] != group[y] for x, y in (edges[i], edges[j]))
            edges[i], edges[j] = new
        if r >= rounds:
            out.append(cross)
    out.sort()
    k = round(.025 * draws)
    return round(mean(out), 2), out[k - 1], out[draws - k - 1]


def shortage(D, s, poor=None):
    spans = [range(s - 14, s), range(s, s + 14), range(s + 14, s + 28)]
    level = lambda ids, k: mean(D[d]["welfare"][i] for d in spans[k] for i in ids)
    shift = lambda ids, c: (mean(D[d]["parts"][i][c] for d in spans[1] for i in ids) - mean(D[d]["parts"][i][c] for d in spans[0] for i in ids)) / 6
    town = range(100)
    poor = [i for i in town if D[s - 1]["net"][i] <= 0] if poor is None else poor
    rest = [i for i in town if i not in set(poor)]
    out = dict(town=[level(town, k) for k in range(3)], parts=[shift(town, c) for c in range(6)], n=len(poor))
    if poor and rest:
        out.update(poor=[level(poor, k) for k in range(3)], rest=[level(rest, k) for k in range(3)], gap=[shift(poor, c) - shift(rest, c) for c in range(6)])
        out["excess"] = (out["poor"][0] - out["poor"][1]) - (out["rest"][0] - out["rest"][1])
        out["withoutTies"] = -sum(out["gap"][c] for c in range(6) if c != 3)
    return out


def affect(D, s):
    """Eq. 20: how much of the fourth score's change comes from the daily impulse and from the friend count."""
    F = lambda u, d: min(100, max(0, 50 + 3 * u + 3 * d)) / 6
    poor = {i for i in range(100) if D[s - 1]["net"][i] <= 0}
    got, miss = {True: [[], []], False: [[], []]}, 0
    for j in range(14):
        a, z = D[s + j - 14], D[s + j]
        for i in range(100):
            u0, d0, u1, d1 = a["impulse"][i], a["nfriends"][i], z["impulse"][i], z["nfriends"][i]
            miss += abs(F(u1, d1) * 6 - z["parts"][i][3]) > .02 or abs(F(u0, d0) * 6 - a["parts"][i][3]) > .02
            got[i in poor][0].append((F(u1, d0) - F(u0, d0) + F(u1, d1) - F(u0, d1)) / 2)
            got[i in poor][1].append((F(u0, d1) - F(u0, d0) + F(u1, d1) - F(u1, d0)) / 2)
    return dict(impulse=mean(got[True][0]) - mean(got[False][0]), friends=mean(got[True][1]) - mean(got[False][1]), unmatched=miss)


def ordinary(D):
    """Section 4.7.3: every 28-day window that touches none of the nine disruptions."""
    rows, n = [], 0
    for s in range(15, 1080 - 13 + 1):
        if any(s - 14 <= z and a <= s + 13 for a, z in EVENTS):
            continue
        n += 1
        x = shortage_fast(D, s)
        if x[1] is not None:
            rows.append(x)
    return n, rows


def shortage_fast(D, s):
    before = [sum(D[d]["welfare"][i] for d in range(s - 14, s)) / 14 for i in range(100)]
    during = [sum(D[d]["welfare"][i] for d in range(s, s + 14)) / 14 for i in range(100)]
    loss = [a - z for a, z in zip(before, during)]
    poor = [loss[i] for i in range(100) if D[s - 1]["net"][i] <= 0]
    rest = [loss[i] for i in range(100) if D[s - 1]["net"][i] > 0]
    return mean(loss), mean(poor) - mean(rest) if poor and rest else None


def beaten(menu, kind):
    """Another job on the menu promises strictly more and is no worse on the six other points."""
    mine = menu[kind]
    return any(o[0] > mine[0] and all(x <= y for x, y in zip(o[1:], mine[1:])) for k, o in menu.items() if k != kind)


def retention(X, regular=True):
    """Table 10 and the third column of Table 12."""
    G, by = X["group"], {(w["day"], w["who"]): w for w in X["work"]}
    own = lambda w: w is not None and (w["pick"] or "").startswith("job") and len(w["jobs"]) >= 2 and (w["hours"] == "常规" or not regular)
    out = {m: dict(H=0, E=0, K=0, jobs=0, beaten=0) for m in M}
    for (d, i), w in by.items():
        if not own(w):
            continue
        t = out[G[i]]
        t["jobs"] += 1
        t["beaten"] += beaten(w["jobs"], w["pick"])
        a, z = by.get((d - 1, i)), by.get((d - 2, i))
        if not (own(a) and own(z) and a["pick"] == z["pick"] and a["profit"] < 0 and z["profit"] < 0):
            continue
        t["H"] += 1
        if a["pick"] in w["jobs"] and beaten(w["jobs"], a["pick"]):
            t["E"] += 1
            t["K"] += w["pick"] == a["pick"]
    out["All"] = {k: sum(out[m][k] for m in M) for k in ("H", "E", "K", "jobs", "beaten")}
    for t in out.values():
        t.update(joint=100 * t["K"] / t["H"], exposure=100 * t["E"] / t["H"], keep=100 * t["K"] / t["E"], dominated=100 * t["beaten"] / t["jobs"])
    return out


def main(src, dst):
    X = pickle.load(open(src, "rb"))
    D, G = X["days"], X["group"]
    S = [spread(d["net"]) for d in D]
    R = {}
    R["years"] = {t: dict(q=S[t][0], positive=round(100 * (1 - S[t][0])), plus=S[t][1], gini=S[t][2], stored=D[t]["stats"]["gini"], top=D[t]["stats"]["top"], poor=sum(x <= 0 for x in D[t]["net"]), median=median(D[t]["net"]),
                          friends=len(D[t]["friends"]), partners=len(D[t]["partners"]), happy=mean(D[t]["welfare"]), people=len(D[t]["welfare"]), dead=sum(not a for a in D[t]["alive"])) for t in ENDS}
    R["split"] = {t: split(S[t - 360], S[t]) for t in ENDS[1:]}
    R["windows"] = {t: {h: [mean(split(S[t - u - 360], S[t - u])[k] for u in range(h)) for k in (0, 1)] for h in (1, 14, 30, 60, 90)} for t in ENDS[1:]}
    g, top = [d["stats"]["gini"] for d in D], [d["stats"]["top"] for d in D]
    R["peaks"] = dict(gini=(max(g), g.index(max(g))), top=(max(top), top.index(max(top))), friends=max((len(d["friends"]), -t) for t, d in enumerate(D)), partners=max((len(d["partners"]), -t) for t, d in enumerate(D)),
                      birth=next(t for t, d in enumerate(D) if len(d["welfare"]) > 100))
    # Tables 3: positions, ties at the tenth place split equally
    seat, best = [], []
    for d in D:
        x = [max(0, v) for v in d["net"]]
        c = sorted(x, reverse=True)[9]
        above, tied = sum(v > c for v in x), sum(v == c for v in x)
        seat.append({m: sum(1 if x[i] > c else (10 - above) / tied if x[i] == c else 0 for i in range(100) if G[i] == m) for m in M})
        best.append(sorted(range(100), key=lambda i: (-x[i], i))[:10])
        if len(seat) - 1 in ENDS:
            assert tied == 1, "a tie at the tenth place on a year-end"
    R["seats"] = {m: [mean(seat[d][m] for d in range(360 * y + 1, 360 * y + 361)) for y in range(3)] for m in M}
    R["endSeats"] = {m: [sum(G[i] == m for i in best[t]) for t in ENDS] for m in M}
    R["seatDays"] = {m: [sum(seat[d][m] > 0 for d in range(360 * y + 1, 360 * y + 361)) for y in range(3)] for m in M}
    T = [set(best[t]) for t in ENDS]
    R["topKept"] = [len(T[0] & T[1]), len(T[1] & T[2]), len(T[0] & T[2]), len(T[0] & T[1] & T[2])]
    R["best"] = {t: best[t] for t in ENDS}
    # Tables 4, 5
    for name in ("friends", "partners"):
        E = [d[name] for d in D]
        R[name] = {t: dict(earlier=len(E[t - 360]), shared=len(E[t - 360] & E[t]), later=len(E[t]), overlap=100 * len(E[t - 360] & E[t]) / len(E[t - 360]), visits={h: visits(E, t - 360, t, h) for h in (1, 7, 30, 90, 180, 360)}) for t in ENDS[1:]}
        R[name + "Cross"] = {t: (sum(G[a] != G[z] for a, z in E[t]) if max((max(e) for e in E[t]), default=0) < 100 else None, *rewire(sorted(E[t]), G, 210801 + t + (name == "partners"))) for t in ENDS}
    # Table 16
    R["welfare"] = {t: dict(children=len(D[t]["welfare"]) - 100, total=len(D[t]["welfare"]), founders=mean(D[t]["welfare"][:100]), kids=mean(D[t]["welfare"][100:]) if len(D[t]["welfare"]) > 100 else None, town=mean(D[t]["welfare"])) for t in ENDS}
    # Table 1
    happy = [d["stats"]["happy"] for d in D]
    R["events"] = [(a, z, n, mean(happy[max(1, a - 14):a]), mean(happy[a:z + 1]), mean(happy[z + 1:z + 15])) for a, z, n, *_ in f.b.PAPER["events"]]
    # Tables 6-8 and sections 4.7.2-4.7.4
    R["shortage"] = {}
    for s in (254, 1026):
        x = shortage(D, s)
        x["lags"] = {k: shortage(D, s, [i for i in range(100) if D[s - k]["net"][i] <= 0])["excess"] for k in (1, 7, 14)}
        x["affect"] = affect(D, s)
        R["shortage"][s] = x
    n, rows = ordinary(D)
    R["ordinary"] = dict(eligible=n, used=len(rows), biggest=max(r[0] for r in rows), atLeast={s: (sum(r[0] >= shortage_fast(D, s)[0] for r in rows), sum(r[1] >= R["shortage"][s]["excess"] for r in rows)) for s in (254, 1026)})
    R["jobs"], R["jobsAnyHours"] = retention(X), retention(X, False)
    R["groups"] = {m: dict(gini=f.gini([max(0, D[1080]["net"][i]) for i in range(100) if G[i] == m]), welfare=mean(D[1080]["welfare"][i] for i in range(100) if G[i] == m), median=median(D[1080]["net"][i] for i in range(100) if G[i] == m),
                           poor=sum(D[1080]["net"][i] <= 0 for i in range(100) if G[i] == m), friends=sum(m in (G[a], G[z]) for a, z in D[1080]["friends"]), partners=sum(m in (G[a], G[z]) for a, z in D[1080]["partners"])) for m in M}
    json.dump(R, open(dst, "w"), ensure_ascii=False, indent=1)
    return R


if __name__ == "__main__":
    R = main(*sys.argv[1:3])
    for k, v in R.items():
        print(k, json.dumps(v, ensure_ascii=False, default=str))
