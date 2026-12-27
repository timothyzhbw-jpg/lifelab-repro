"""Write 第2年报告.html from the ledger. Needs day 726 for the last event window."""
import collections, json, re, time
from contextlib import closing
from statistics import mean, median
import figures as f
import year1 as y

b = f.b


def collect(until=720):
    """Same as figures.collect, but keep year-1/2 landmarks for comparisons."""
    spec = json.loads((b.RUN / "manifest.json").read_bytes())
    models = spec["assignments"][str(b.SEED)]
    calls, days = b.Calls(), b.Days()
    with closing(b.open_ledger()) as db:
        days.read(db, models)
        calls.read(db)
        last = min(until, len(days.stats) - 1)
        group = [b.NAMES[m] for m in models]
        points = {}
        want = {90, 180, 270, 360, 450, 540, 630, last} & set(range(last + 1))
        for d in sorted(want):
            w = f.world(db, d)
            folk = w["people"][:100]
            net = [f.engine.net_worth(w, p) for p in folk]
            shown = [max(0, x) for x in net]
            pos = [x for x in shown if x > 0]
            fr, c = f.ties(w)
            st = days.stats[d]
            points[d] = dict(
                gini=st["gini"], mine=round(f.gini(shown), 4), plus=round(f.gini(pos), 4),
                top=st["top"], poor=st["poor"], happy=st["happy"], median=median(net),
                friends=len(fr), partners=len(c),
                crossF=round(100 * mean(group[a] != group[z] for a, z in fr), 1),
                crossP=round(100 * mean(group[a] != group[z] for a, z in c), 1) if c else None,
                F=fr, C=c, net=net, happyOf=[p["welfare"] for p in folk],
                roles=[p["role"] for p in folk], names=[p["name"] for p in folk],
                people=len(w["people"]), alive=sum(p["alive"] for p in w["people"]),
                children=st.get("children", 0),
            )
    return dict(last=last, days=days, calls=calls, group=group, points=points, state=b.build(calls, days, spec))


x = collect(720)
L, D, G, P, S = x["last"], x["days"], x["group"], x["points"], x["state"]
assert L == 720 and len(D.stats) > 726, (L, len(D.stats))
with closing(b.open_ledger()) as db:
    asked = y.requests(db, until=720)
    lost = [r for r in y.missed(db, until=720) if 361 <= r[0] <= 720]
    ((_, kept, whole), (_, stay, always)) = y.unbroken(db, first=360, last=720)
    by2, err2, fee2, tot2 = collections.Counter(), collections.Counter(), collections.Counter(), 0
    for key, model, feev, blob in db.execute("SELECT k,model,fee,reply FROM calls"):
        day = int(key.split("/")[1])
        if not 361 <= day <= 720 or blob is None:
            continue
        call = b.server.unpack(blob)
        tot2 += 1
        if call.get("error"):
            err2[call["error"], b.NAMES[model]] += 1
            fee2["fee"] += feev
        else:
            by2[b.NAMES[model], call.get("provider")] += 1
            fee2["ok"] += feev

n0, n = P[360], P[720]
M = b.GROUPS
paper = {k: v[1] for k, v in b.PAPER["years"].items()}
ids = {m: [i for i in range(100) if G[i] == m] for m in M}
year = D.groups[361:721]
seats = {m: mean(q[m]["seats"] for q in year) for m in M}
part = lambda a, z: {m: mean(q[m]["seats"] for q in D.groups[a:z + 1]) for m in M}
early, middle, late = part(361, 540), part(541, 660), part(691, 720)
end = collections.Counter(G[i] for i in D.top[720])
poor = {m: sum(n["net"][i] <= 0 for i in ids[m]) for m in M}
mid = {m: median(n["net"][i] for i in ids[m]) for m in M}
ever = {i for t in D.top[390:721] for i in t}
base = n0
assert (kept, stay) == (len(base["F"] & n["F"]), len(base["C"] & n["C"]))
over = lambda d: len(set(D.top[d]) & set(D.top[720]))
top_kept_pct = 10.0 * over(360)
ties_kept_pct = round(100 * kept / len(base["F"]), 1)
couples_kept_pct = round(100 * stay / len(base["C"]), 1)
seen = {i: sum(i in t for t in D.level[361:721]) for i in range(100)}
st = D.stats[:721]
happy = [q["happy"] for q in st]
month = [q["poor"] for q in st[691:721]]
free = {m: by2[m, "SiliconFlow"] / sum(v for (g, _), v in by2.items() if g == m) for m in ("GLM", "Qwen")}
skipped = [r for r in S["skipped"] if 361 <= r["day"] <= 720]
num = lambda v, d=0: f"{v:,.{d}f}".replace("-", "−")
sign = lambda v, d=2: ("+" if v > 0 else "") + num(v, d)
pct = lambda a, z: f"{100 * a / z:.0f}%"
ref = lambda v: f"<span class=paper>{v}</span>"

# Sanity checks on the wording below.
assert end["Llama"] == end["Qwen"] == 0
assert max(seats, key=seats.get) == "GLM"
assert poor["GLM"] <= min(poor[m] for m in M if m != "GLM")
assert abs(n["gini"] - paper["gini"]) < 0.02
assert abs(n["top"] - paper["top"]) < 2
assert abs(ties_kept_pct - paper["tiesKept"]) < 5
assert len([e for e in S["events"] if 360 < e["end"] <= 720]) == 3
assert not S["removed"] or all(r["day"] <= 360 for r in S["removed"])


def table(head, rows):
    cell = lambda t, c, i: f"<{t}{' class=left' if i == 0 else ''}>{c}</{t}>"
    return ('<div class="scroll wide" tabindex="0"><table><thead><tr>' + "".join(cell("th", c, i) for i, c in enumerate(head)) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(cell("td", c, i) for i, c in enumerate(r)) + "</tr>" for r in rows) + "</tbody></table></div>")


goal = [("财富基尼系数", lambda p: num(p["gini"], 4), num(paper["gini"], 4)),
        ("最富十人占全镇财富", lambda p: num(p["top"], 1) + "%", f"{paper['top']}%"),
        ("净资产不为正的居民", lambda p: f"{p['poor']} 人", f"{paper['poor']} 人"),
        ("只看净资产为正的人，基尼系数", lambda p: num(p["plus"], 4), "—"),
        ("全镇平均福利", lambda p: num(p["happy"], 1), "—"),
        ("朋友关系", lambda p: f"{p['friends']} 对", f"{paper['ties']} 对"),
        ("其中跨模型的", lambda p: num(p["crossF"], 1) + "%", "—"),
        ("伴侣关系", lambda p: f"{p['partners']} 对", f"{paper['couples']} 对"),
        ("其中跨模型的", lambda p: num(p["crossP"], 1) + "%", "—"),
        ("人口（含儿童）", lambda p: f"{p['people']} 人", "—")]
main = table(["指标", "第 360 天", "第 450 天", "第 540 天", "第 630 天", "第 720 天", "论文第 720 天"],
             [[k, *[v(P[d]) for d in (360, 450, 540, 630)], f"<b>{v(n)}</b>", ref(z)] for k, v, z in goal])
key = {m: f'<i class="key" style="border-color:var(--c{i + 1})"></i>{m}' for i, m in enumerate(M)}
last_paper = {"Granite": 1, "GLM": 4, "Ministral": 5, "Llama": 0, "Qwen": 0}  # paper table seats at year end are averages; end-day seats not listed the same way — leave averages in paper column
models = table(["模型", "前十名席位，第 2 年日均", "第 720 天的席位", "第 720 天净资产中位数", "第 720 天净资产不为正", "第 720 天平均福利"],
    [[key[m], f"{num(seats[m], 2)} {ref(num(b.PAPER['seats'][m][1], 2))}", f"{end[m]}", num(mid[m], 1), f"{poor[m]} / 20", num(mean(n["happyOf"][i] for i in ids[m]), 1)] for m in M])
rich = table(["居民", "模型", "净资产", "福利", "第 2 年在前十的天数"],
             [[f"{n['names'][i]}（{i} 号）", G[i], num(n["net"][i]), num(n["happyOf"][i], 1), seen[i]] for i in D.top[720]])
shocks = [(e, p) for e in S["events"] if 360 < e["end"] <= 720 for p in b.PAPER["events"] if p[0] == e["start"] and p[1] == e["end"] and p[2] == e["name"]]
assert len(shocks) == 3 and all(e["after"] for e, _ in shocks)
events = table(["事件", "天数", "之前 14 天", "期间", "之后 14 天", "期间的变化"],
    [[e["name"], f"{e['start']}–{e['end']}", *[f"{num(e[k], 2)} {ref(num(p[j], 2))}" for k, j in (("before", 3), ("during", 4), ("after", 5))],
      f"{sign(e['during'] - e['before'])} {ref(sign(p[4] - p[3]))}"] for e, p in shocks])
keep = table(["从第 360 天到第 720 天", "这次", "论文"],
    [["前十名仍在前十", f"{over(360)} / 10（{num(top_kept_pct, 1)}%）", ref(f"{paper['topKept']}%")],
     ["第 360 天的朋友仍是朋友", f"{kept} / {len(base['F'])}（{num(ties_kept_pct, 1)}%）", ref(f"{paper['tiesKept']}%")],
     ["其中一天都没断过", f"{whole} / {len(base['F'])}（{pct(whole, len(base['F']))}）", "—"],
     ["第 360 天的伴侣仍是伴侣", f"{stay} / {len(base['C'])}（{num(couples_kept_pct, 1)}%）", ref(f"{paper['couplesKept']}%")],
     ["其中一天都没断过", f"{always} / {len(base['C'])}（{pct(always, len(base['C']))}）", "—"]])
wrong = sum(err2.values())
limited = sum(v for (e, _), v in err2.items() if e == "HTTP 429")
page_css = (f.HERE.parent / "dashboard/index.html").read_text("utf8")
js = re.search(r"const MODELS = .*?(?=const beside)", page_css, re.S)[0]
css = re.search(r"<style>\n(.*?)</style>", page_css, re.S)[1]
year_events = [e for e in S["events"] if 360 < e["end"] <= 720]
data = dict(
    day=720, days=720, bands=[[e["start"], e["end"]] for e in year_events], bandNames=year_events,
    town={k: [q[k] for q in st] for k in ("gini", "top", "poor", "happy", "ties")},
    groups={k: {m: [q[m][k] for q in D.groups[:721]] for m in M} for k in ("worth", "seats", "happy")},
    paper=paper,
)
title = "青禾镇年度报告：第 2 年"
stamp = time.strftime("%Y 年 %-m 月 %-d 日")
page = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>
{css}
main {{ max-width: 920px; font-size: 15px; line-height: 1.7; }}
h1 {{ font-size: 26px; line-height: 1.3; }} h2 {{ font-size: 19px; margin: 40px 0 8px; }}
main > p, main > ul {{ max-width: 720px; }} main > p + p {{ margin-top: 10px; }}
ul {{ margin: 0; padding-left: 20px; }} li + li {{ margin-top: 8px; }}
.scroll.wide {{ margin-top: 12px; }} .lead {{ margin-top: 10px; }} .scroll + p {{ margin-top: 16px; }} table {{ font-size: 14px; }}
@media (max-width: 860px) {{ h1 {{ font-size: 22px; }} }}
@media print {{ .card {{ break-inside: avoid; }} figure header button {{ display: none; }} }}
</style></head><body><main>
<h1>{title}</h1>
<p class="quiet lead">LifeLab 复现实验 World 1，种子 210801，100 位创始居民，五个模型各控制 20 人。数据到第 720 天，{stamp}生成。表里的灰字是论文第 2 年数值。对照第 1 年末（第 360 天）看延续性。</p>

<h2>要点</h2>
<p>年末财富集中程度与论文非常接近；朋友保留率也接近。最大差别是没有净资产的人更少，以及哪个模型占前十席。</p>
<ul class="lead">
<li><b>财富集中接近论文。</b>最富十人占全镇财富的 {num(n['top'], 1)}%，论文是 {paper['top']}%。基尼系数 {num(n['gini'], 4)}，论文是 {num(paper['gini'], 4)}。没有净资产的有 {n['poor']} 人，论文是 {paper['poor']} 人——这边明显更少；最后 30 天这个数在 {min(month)} 到 {max(month)} 人之间波动。</li>
<li><b>朋友和伴侣的延续接近论文。</b>第 360 天的 {len(base['F'])} 对朋友，到年末仍是朋友的有 {kept} 对（{num(ties_kept_pct, 1)}%），论文是 {paper['tiesKept']}%。当时的 {len(base['C'])} 对伴侣，仍是伴侣的有 {stay} 对（{num(couples_kept_pct, 1)}%），论文是 {paper['couplesKept']}%。</li>
<li><b>前十名换血更多。</b>第 360 天的前十名到年末只剩 {over(360)} 位（{num(top_kept_pct, 1)}%），论文是 {paper['topKept']}%。</li>
<li><b>富人仍然只来自三个模型。</b>Llama 和 Qwen 年末前十席仍是 0，和论文一样。全年日均席位：GLM {num(seats['GLM'], 1)}（论文 {num(b.PAPER['seats']['GLM'][1], 1)}）、Ministral {num(seats['Ministral'], 1)}（论文 {num(b.PAPER['seats']['Ministral'][1], 1)}）、Granite {num(seats['Granite'], 1)}（论文 {num(b.PAPER['seats']['Granite'][1], 1)}）。Granite 比论文多，Ministral 比论文少。</li>
<li><b>人口增加。</b>年末全镇 {n['people']} 人（含儿童 {n['children']} 人），第 360 天还是 100 人。</li>
<li><b>第 2 年没有原料断供。</b>三次重大事件是限电检修、劳动力外流、信贷紧缩；福利变化都不到 1 分量级，没有出现第 1 年那种断供式大跌。</li>
</ul>

<h2>主要指标</h2>
{main}
<div class="grid" id="town"></div>
<p class="quiet lead">灰色竖带是第 2 年的重大事件，空心点是论文第 720 天的数值。没有净资产，指净资产为零或负数。曲线从第 1 天画起，便于对照第 1 年。</p>

<h2>从第 1 年末到第 2 年末的延续</h2>
<p>这是第 2 年报告相对第 1 年多出来的对照：前十名更替、友谊和伴侣能否保住。</p>
{keep}
<p>朋友比伴侣更容易保留。第 360 天的朋友里，年末仍是朋友的占 {pct(kept, len(base['F']))}，但中间一天都没断过的只有 {pct(whole, len(base['F']))}。伴侣对应比例是 {pct(stay, len(base['C']))} 和 {pct(always, len(base['C']))}。</p>
<p>朋友里有 {num(n['crossF'], 1)}% 跨了模型；若完全随机大约是 81%。仍看不出偏爱同模型，和第 1 年、论文一致。</p>

<h2>五个模型的差别</h2>
<p>第 2 年前半（第 361–540 天）Granite 仍有 {num(early['Granite'], 1)} 席日均，后半 GLM 升到 {num(middle['GLM'], 1)} 席，最后 30 天 GLM {num(late['GLM'], 1)} 席、Ministral {num(late['Ministral'], 1)} 席。年末席位是 Ministral {end['Ministral']}、GLM {end['GLM']}、Granite {end['Granite']}。</p>
{models}
<div class="grid" id="groups"></div>
<p class="quiet lead">曲线是最近 14 天的平均。净资产单位是小镇模拟币，每人开局 100。</p>
<p>年末 GLM 组最宽裕，净资产中位数 {num(mid['GLM'], 1)}，只有 {poor['GLM']} 人没有净资产。Granite 和 Llama 更窘迫，分别有 {poor['Granite']}、{poor['Llama']} 人没有净资产。</p>

<h2>最富的十个人</h2>
<p>前十名仍换得勤。第 390 天以来有 {len(ever)} 个人进过前十。第 480 天的前十到年末只剩 {over(480)} 位，第 540 天的也只剩 {over(540)} 位。</p>
{rich}

<h2>三次重大事件</h2>
<p>事件日子由同一随机种子决定，与论文相同。第 2 年没有原料断供；三次事件期间全镇平均福利的变化都不大，和平时起伏差不多。</p>
{events}
<p class="quiet lead">数值是全镇平均福利。信贷紧缩之后的 14 天算到了第 726 天。</p>

<h2>读这份报告要注意</h2>
<ul>
<li>这是一个小镇的一次运行，论文也是一次。模型回答每次都不同，数字有出入是正常的，不能据此判断哪个模型更好。</li>
<li>GLM 和 Qwen 先走硅基流动免费接口，限流再转 Featherless。第 2 年里 GLM 有 {num(100 * free['GLM'])}%、Qwen 有 {num(100 * free['Qwen'])}% 的成功回答来自硅基流动。</li>
<li>第 1 年有两次因连续无效回答移出账本再重问（第 107、249 天）。第 2 年没有新的移出重问。</li>
<li>从第 263 天起，请求报错或回答连续无效时跳过该题继续跑。第 2 年因此跳过 {len(skipped)} 题：{ '、'.join(f"第 {r['day']} 天 {r['person']} 号（{r['kind']}）" for r in skipped) }。</li>
<li>另有按原程序规则记为未执行的技术失误 {len(lost)} 次，与上面跳过记录一致。</li>
<li>第 2 年（第 361–720 天）账本里共有 {tot2:,} 次模型请求。其中 {wrong:,} 次出错后重问，多数（{limited:,} 次）是限流。账上记了约 {num(fee2['ok'] + fee2['fee'])} 元：正常回答约 {num(fee2['ok'])} 元，出错预留约 {num(fee2['fee'])} 元。</li>
</ul>
<p class="quiet lead">论文指《What Aggregate Trends Conceal in a Generative Agent Society》，第 2 年数值取自表 1 至表 4、表 15、表 16。净资产是现金加工具剩余价值和房产，减去贷款和欠租。</p>
</main>
<script>
"use strict";
{js}
state = {json.dumps(data, ensure_ascii=False)};
range = "full";
function render() {{
  const s = state, one = (id, title, sub, values, fmt, extra) => ({{ id, title, sub, lines: [{{ name: title, color: "var(--c1)", values }}], fmt, ...extra }});
  const many = (id, title, sub, from, fmt, extra) => ({{ id, title, sub, from: 1, lines: MODELS.map(m => ({{ name: m, color: COLOR[m], values: smooth(from[m]) }})), fmt, ...extra }});
  for (const c of [
    one("gini", "财富基尼系数", "越接近 1，贫富差距越大", s.town.gini, v => num(v, 2), {{ zero: true, paper: [null, s.paper.gini] }}),
    one("top", "最富十人占全镇财富", "百分比", s.town.top, v => num(v, 1), {{ zero: true, paper: [null, s.paper.top] }}),
    one("happy", "全镇平均福利", "满分 100 分", s.town.happy, v => num(v, 1), {{}}),
    one("ties", "朋友关系", "对数", s.town.ties, v => num(v), {{ zero: true, paper: [null, s.paper.ties] }}),
  ]) chart($("town"), c);
  for (const c of [
    many("seats", "前十名里占几席", "平均分布时每组 2 席", s.groups.seats, v => num(v, 1), {{ zero: true }}),
    many("worth", "净资产中位数", "模拟币", s.groups.worth, v => num(v, 1), {{ zero: true }}),
  ]) chart($("groups"), c);
}}
render();
let wide = innerWidth;
addEventListener("resize", () => {{ if (innerWidth !== wide) {{ wide = innerWidth; render(); }} }});
</script></body></html>
"""
out = f.HERE / "第2年报告.html"
out.write_text(page, "utf8")
print(out, len(page))
text = re.sub(r"<style>.*?</style>|<script>.*?</script>", "", page, flags=re.S)
text = re.sub(r"</td>|</th>", " | ", text)
print(re.sub(r"\n\s*\n+", "\n", re.sub(r"<[^>]+>", "", text.replace("</tr>", "\n"))))
