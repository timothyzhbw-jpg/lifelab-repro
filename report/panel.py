"""Read all 1,081 saved days once and keep what the full comparison needs (read-only on the ledger)."""
import json, pickle, re, sys
from contextlib import closing
from pathlib import Path
import figures as f

b = f.b
JOB = re.compile(r"毛利约(-?[\d.]+)币，基础耗能([\d.]+)，精神负荷([\d.]+)，劳动产出额外波动±([\d.]+)%，(合兴趣|普通)")


def jobs(view, mapping):
    """Self-employment options on one menu: margin (higher is better) and six costs (lower is better)."""
    out = {}
    for o in view.get("选项", []):
        kind = mapping.get(o.get("编号"), "")
        if not kind.startswith("job"):
            continue
        m = JOB.search(o["常规班估算"])
        out[kind] = (float(m[1]), float(m[2]), float(m[3]), float(m[4]), o["预计常规自营小时"], o["结算说明"]["一批投入"], 0 if m[5] == "合兴趣" else 1)
    return out


def main(out):
    spec = json.loads((b.RUN / "manifest.json").read_bytes())
    group = [b.NAMES[m] for m in spec["assignments"][str(b.SEED)]]
    days, work = [], []
    with closing(b.open_ledger()) as db:
        last = db.execute("SELECT max(day) FROM frames WHERE id=1").fetchone()[0]
        for d in range(last + 1):
            model, stats = db.execute("SELECT model,stats FROM frames WHERE id=1 AND day=?", (d,)).fetchone()
            w = b.server.unpack(model)
            fr, pa = f.ties(w)
            P = w["people"]
            days.append(dict(stats=json.loads(stats), net=[f.engine.net_worth(w, p) for p in P[:100]], welfare=[p["welfare"] for p in P], alive=[p["alive"] for p in P],
                             parts=[p["parts"] for p in P[:100]], impulse=[p["impulse"] for p in P[:100]] if "impulse" in P[0] else None, nfriends=[len(f.engine.friends(w, p)) for p in P[:100]],
                             friends=fr, partners=pa, jobs=[(p["job"], p["role"], p.get("profit")) for p in P[:100]]))
            row = db.execute("SELECT log FROM decisions WHERE id=1 AND day=?", (d,)).fetchone()
            for key, r in (b.server.unpack(row[0]) if row else {}).items():
                part = key.split("/")
                if part[-1] != "work":
                    continue
                view = json.loads(r["messages"][1]["content"])
                rc = r.get("receipt") or {}
                work.append(dict(day=d, who=int(part[2]), pick=(r.get("result") or [None])[0], extra=(r.get("result") or [None, None])[1:], kinds=sorted(set(re.sub(r"\d+", "", v) for v in r["mapping"].values())), jobs=jobs(view, r["mapping"]),
                                 status=r.get("status"), hours=rc.get("自营工时选择"), did=rc.get("实际安排"), outcome=rc.get("结果"), intent=rc.get("意向"), profit=rc.get("当日经营损益")))
            if d % 180 == 0:
                print(d, len(work), flush=True)
    pickle.dump(dict(group=group, days=days, work=work), open(out, "wb"))


if __name__ == "__main__":
    main(sys.argv[1])
