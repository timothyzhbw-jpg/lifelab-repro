"""The paper's further year-1 tables, recomputed from the ledger (read-only)."""
import re
from contextlib import closing
from statistics import mean

import figures as f

b = f.b
PARTS = ["睡眠", "吃饭", "现金", "心情和朋友", "空闲时间", "技能"]


def windows(db, start, length=14):
    """Every founder's six scores, welfare and net worth on the days around an onset."""
    out = {}
    for day in range(start - length, start + 2 * length):
        w = f.world(db, day)
        folk = w["people"][:100]
        out[day] = [(p["welfare"], p["parts"], f.engine.net_worth(w, p)) for p in folk]
    return out


def shortage(db, start=254, length=14):
    """Tables 6 to 8 of the paper for one shortage."""
    data = windows(db, start, length)
    spans = [range(start + length * k, start + length * (k + 1)) for k in (-1, 0, 1)]
    poor = [x[2] <= 0 for x in data[start - 1]]
    town = [mean(x[0] for d in s for x in data[d]) for s in spans]
    part = lambda ids, s, k: mean(data[d][i][1][k] for d in s for i in ids) / 6
    everyone = range(100)
    parts = [part(everyone, spans[1], k) - part(everyone, spans[0], k) for k in range(6)]
    groups = {}
    for name, want in (("poor", True), ("rest", False)):
        ids = [i for i in everyone if poor[i] is want]
        level = [mean(data[d][i][0] for d in s for i in ids) for s in spans]
        shift = [part(ids, spans[1], k) - part(ids, spans[0], k) for k in range(6)]
        groups[name] = dict(count=len(ids), level=level, loss=level[0] - level[1], shift=shift)
    return dict(town=town, parts=parts, groups=groups, excess=groups["poor"]["loss"] - groups["rest"]["loss"])


def by_lag(db, start=254, length=14, lags=(1, 7, 14)):
    """Section 4.7.4: how much more the residents without net worth lost, by the day they are grouped on."""
    data = windows(db, start, length)
    level = lambda ids, k: mean(data[d][i][0] for d in range(start + length * k, start + length * (k + 1)) for i in ids)
    out = {}
    for lag in lags:
        poor = [i for i, x in enumerate(data[start - lag]) if x[2] <= 0]
        rest = [i for i in range(100) if i not in poor]
        out[lag] = (level(poor, -1) - level(poor, 0)) - (level(rest, -1) - level(rest, 0))
    return out


def unbroken(db, first=120, last=360):
    """Friendships and partnerships of the first day that are recorded on every day up to the last."""
    base = kept = f.ties(f.world(db, first))
    for day in range(first + 1, last + 1):
        now = f.ties(f.world(db, day))
        kept = tuple(a & b for a, b in zip(kept, now))
    return [(len(a), len(a & b), len(c)) for a, b, c in zip(base, now, kept)]


def ordinary(happy, length, until=360):
    """Changes in mean welfare between 14 ordinary days and the next days, away from the major events."""
    events = [(45, 48), (156, 168), (254, 267), (336, 353)]
    out = []
    for s in range(15, until - length + 2):
        if not any(s - 14 <= z and a <= s + length - 1 for a, z in events):
            out.append(mean(happy[s:s + length]) - mean(happy[s - 14:s]))
    return min(out), max(out), len(out)


def requests(db, until=360):
    """How the questions were asked, day 1 to until."""
    import collections
    seen, by, errors, asked = 0, collections.Counter(), collections.Counter(), collections.Counter()
    for key, model, fee, blob in db.execute("SELECT k,model,fee,reply FROM calls"):
        day = int(key.split("/")[1])
        if not 1 <= day <= until or blob is None:
            continue
        call = b.server.unpack(blob)
        seen += 1
        if call.get("error"):
            errors[call["error"], b.NAMES[model]] += 1
            asked["fee"] += fee
        else:
            by[b.NAMES[model], call.get("provider")] += 1
            asked["ok"] += fee
    return dict(total=seen, answered=by, errors=errors, fee=dict(asked))


def missed(db, until=360):
    """Choices that were not carried out for technical reasons, from the decision log."""
    from town import menu41
    rows = []
    for day, blob in db.execute("SELECT day,log FROM decisions WHERE id=1 AND day BETWEEN 1 AND ? ORDER BY day", (until,)):
        for key, row in b.server.unpack(blob).items():
            fields = menu41.missed_fields(row)
            if row.get("questionMiss"):
                fields.append(row["questionMiss"])
            if row.get("menu41", {}).get("service45", {}).get("missed"):
                fields.append("extra")
            if fields:
                rows.append((day, key, fields))
    return rows


if __name__ == "__main__":
    with closing(b.open_ledger()) as db:
        s = shortage(db)
        print("shortage town", [round(v, 2) for v in s["town"]], "parts", {k: round(v, 2) for k, v in zip(PARTS, s["parts"])}, "sum", round(sum(s["parts"]), 2))
        for k, g in s["groups"].items(): print(k, g["count"], [round(v, 2) for v in g["level"]], "loss", round(g["loss"], 2), [round(v, 2) for v in g["shift"]])
        print("excess", round(s["excess"], 3))
        r = requests(db); print(r["total"], dict(r["answered"]), dict(r["errors"]), r["fee"])
        m = missed(db); print("missed", len(m), m[:60])
        for d in (1, 107, 249, 312, 360): pass
