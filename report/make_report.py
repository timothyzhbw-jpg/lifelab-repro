"""Write 第1年报告.html, the year-end version, from the ledger. Needs day 367 for the last event window."""
import collections, json, re, time
from contextlib import closing
from statistics import mean, median
import figures as f
import year1 as y
b = f.b
x = f.collect(360); L, D, G, P, S = x["last"], x["days"], x["group"], x["points"], x["state"]
assert L == 360 and len(D.stats) > 367, len(D.stats)
with closing(b.open_ledger()) as db:
    cut, asked, lost, lag, ((_, kept, whole), (_, stay, always)) = y.shortage(db), y.requests(db), y.missed(db), y.by_lag(db), y.unbroken(db)
n, M = P[360], b.GROUPS
paper = {k: v[0] for k, v in b.PAPER["years"].items()}
ids = {m: [i for i in range(100) if G[i] == m] for m in M}
year = D.groups[1:361]
seats = {m: mean(q[m]["seats"] for q in year) for m in M}
part = lambda a, z: {m: mean(q[m]["seats"] for q in D.groups[a:z + 1]) for m in M}
half, middle, late = part(1, 180), part(181, 300), part(331, 360)
end = collections.Counter(G[i] for i in D.top[360])
poor = {m: sum(n["net"][i] <= 0 for i in ids[m]) for m in M}
mid = {m: median(n["net"][i] for i in ids[m]) for m in M}
ever = {i for t in D.top[30:361] for i in t}
base = P[120]; assert (kept, stay) == (len(base["F"] & n["F"]), len(base["C"] & n["C"]))
over = lambda d: len(set(D.top[d]) & set(D.top[360]))
seen = {i: sum(i in t for t in D.level[1:361]) for i in range(100)}  # level with the tenth counts
st = D.stats[:361]; happy = [q["happy"] for q in st]
month = [q["poor"] for q in st[331:361]]
free = {m: asked["answered"][m, "SiliconFlow"] / sum(v for (g, _), v in asked["answered"].items() if g == m) for m in ("GLM", "Qwen")}
more = {k: cut["groups"]["poor"]["shift"][k] - cut["groups"]["rest"]["shift"][k] for k in (1, 3)}
num = lambda v, d=0: f"{v:,.{d}f}".replace("-", "−")
sign = lambda v, d=2: ("+" if v > 0 else "") + num(v, d)
pct = lambda a, z: f"{100 * a / z:.0f}%"
ref = lambda v: f"<span class=paper>{v}</span>"

# The wording below rests on these. If one fails, the sentence has to be rewritten.
assert max(half, key=half.get) == "Granite" and max(middle, key=middle.get) == "Ministral" and max(late, key=late.get) == "GLM"
assert end["Llama"] == end["Qwen"] == 0 and poor["GLM"] == 0 and max(poor, key=poor.get) == "Qwen" and max(mid, key=mid.get) == "GLM"
assert abs(lag[7]) < .1 and lag[14] < 1.224 and lag[1] > .986 and max(q["top"] for q in st[331:361]) < 42.2 and max(q["gini"] for q in st[331:361]) < .6685
assert all(max(abs(v) for v in y.ordinary(happy, e["end"] - e["start"] + 1)[:2]) > abs(e["during"] - e["before"]) for e in S["events"][:4] if e["name"] != "原料断供")
assert G[12] == "Granite" and G[83] == "Ministral" and more[1] > 0 > more[3]
assert cut["groups"]["poor"]["loss"] > cut["groups"]["rest"]["loss"] and min(cut["parts"]) == cut["parts"][1]
assert [r[1].split("/")[1:3] for r in lost] == [["152", "93"], ["312", "35"]] and all(r[2] == ["reply"] for r in lost)
assert not [r for r in S["skipped"] if r["day"] <= 360 and r["kind"] != "回应邀约"]
assert [(r["day"], r["person"], r["rounds"]) for r in S["removed"]] == [(107, 12, 1), (249, 83, 10)]


def table(head, rows):
    cell = lambda t, c, i: f"<{t}{' class=left' if i == 0 else ''}>{c}</{t}>"
    return ('<div class="scroll wide" tabindex="0"><table><thead><tr>' + "".join(cell("th", c, i) for i, c in enumerate(head)) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(cell("td", c, i) for i, c in enumerate(r)) + "</tr>" for r in rows) + "</tbody></table></div>")


goal = [("财富基尼系数", lambda p: num(p["gini"], 4), num(paper["gini"], 4)), ("最富十人占全镇财富", lambda p: num(p["top"], 1) + "%", f"{paper['top']}%"),
        ("净资产不为正的居民", lambda p: f"{p['poor']} 人", f"{paper['poor']} 人"), ("只看净资产为正的人，基尼系数", lambda p: num(p["plus"], 4), "0.5750"),
        ("全镇平均福利", lambda p: num(p["happy"], 1), "70.4"),
        ("朋友关系", lambda p: f"{p['friends']} 对", f"{paper['ties']} 对"), ("其中跨模型的", lambda p: num(p["crossF"], 1) + "%", "79.5%"),
        ("伴侣关系", lambda p: f"{p['partners']} 对", f"{paper['couples']} 对"), ("其中跨模型的", lambda p: num(p["crossP"], 1) + "%", "77.8%")]
main = table(["指标", "第 90 天", "第 180 天", "第 270 天", "第 360 天", "论文第 360 天"], [[k, *[v(P[d]) for d in (90, 180, 270)], f"<b>{v(n)}</b>", ref(z)] for k, v, z in goal])
key = {m: f'<i class="key" style="border-color:var(--c{i + 1})"></i>{m}' for i, m in enumerate(M)}
last = {"Granite": 1, "GLM": 2, "Ministral": 7, "Llama": 0, "Qwen": 0}
models = table(["模型", "前十名席位，全年日均", "第 360 天的席位", "第 360 天净资产中位数", "第 360 天净资产不为正", "第 360 天平均福利"],
    [[key[m], f"{num(seats[m], 2)} {ref(num(b.PAPER['seats'][m][0], 2))}", f"{end[m]} {ref(last[m])}", num(mid[m], 1), f"{poor[m]} / 20", num(mean(n["happyOf"][i] for i in ids[m]), 1)] for m in M])
rich = table(["居民", "模型", "净资产", "福利", "全年在前十的天数"], [[f"{n['names'][i]}（{i} 号）", G[i], num(n["net"][i]), num(n["happyOf"][i], 1), seen[i]] for i in D.top[360]])
shocks = [(e, p) for e in S["events"] if e["end"] <= 360 for p in b.PAPER["events"] if p[0] == e["start"] and p[1] == e["end"] and p[2] == e["name"]]
assert len(shocks) == 4 and all(e["after"] for e, _ in shocks)
events = table(["事件", "天数", "之前 14 天", "期间", "之后 14 天", "期间的变化"], [[e["name"], f"{e['start']}–{e['end']}", *[f"{num(e[k], 2)} {ref(num(p[j], 2))}" for k, j in (("before", 3), ("during", 4), ("after", 5))],
    f"{sign(e['during'] - e['before'])} {ref(sign(p[4] - p[3]))}"] for e, p in shocks])
theirs = [.03, -6.01, .36, -.92, -.73, .04]
parts = table(["福利的组成", "这次", "论文"], [[k, sign(v), ref(sign(q))] for k, v, q in zip(y.PARTS, cut["parts"], theirs)] + [["合计", f"<b>{sign(cut['town'][1] - cut['town'][0])}</b>", ref("−7.23")]])
lags = table(["按哪天的净资产分组", "没有净资产的人多降", "论文"], [[k, f"{num(lag[d], 2)} 分", ref(f"{q} 分")] for k, d, q in (("断供前 1 天", 1, "0.99"), ("断供前 7 天", 7, "0.93"), ("断供前 14 天", 14, "1.22"))])
row = lambda name, g, q: [name, f"{g['count']} {ref(q[0])}", *[f"{num(v, 2)} {ref(num(z, 2))}" for v, z in zip([*g["level"], g["loss"]], q[1:])]]
who = table(["断供前一天的净资产", "人数", "之前 14 天", "断供期间", "之后 14 天", "福利下降"], [row("不为正", cut["groups"]["poor"], (23, 64.28, 56.29, 66.37, 7.99)), row("为正", cut["groups"]["rest"], (77, 72.44, 65.43, 72.22, 7.00))])
wrong = sum(asked["errors"].values()); limited = sum(v for (e, _), v in asked["errors"].items() if e == "HTTP 429")
page_css, script = ((f.HERE.parent / "dashboard/index.html").read_text("utf8"),) * 2
js = re.search(r"const MODELS = .*?(?=const beside)", script, re.S)[0]
css = re.search(r"<style>\n(.*?)</style>", page_css, re.S)[1]
year_events = [e for e in S["events"] if e["end"] <= 360]
data = dict(day=360, days=360, bands=[[e["start"], e["end"]] for e in year_events], bandNames=year_events,
    town={k: [q[k] for q in st] for k in ("gini", "top", "poor", "happy", "ties")}, groups={k: {m: [q[m][k] for q in D.groups[:361]] for m in M} for k in ("worth", "seats", "happy")}, paper=paper)
title = "青禾镇年度报告：第 1 年"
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
<p class="quiet lead">LifeLab 复现实验 World 1，种子 210801，100 位居民，五个模型各控制 20 人。数据到第 360 天，{stamp}生成。表里的灰字是论文数值。</p>

<h2>要点</h2>
<p>年末的主要指标和原料断供的影响，都与论文接近。最大的差别是哪个模型的居民更富。</p>
<ul class="lead">
<li><b>财富集中的程度接近论文，但略低。</b>最富的十个人占全镇财富的 {num(n['top'], 1)}%，论文是 {paper['top']}%。基尼系数 {num(n['gini'], 4)}，论文是 {num(paper['gini'], 4)}。没有净资产的有 {n['poor']} 人，论文是 {paper['poor']} 人，不过这个数每天变动较大，最后 30 天在 {min(month)} 到 {max(month)} 人之间。</li>
<li><b>原料断供的影响也接近。</b>断供的 14 天里，福利平均降了 {num(cut['town'][0] - cut['town'][1], 1)} 分，论文是 7.2 分，两边主要都是因为饭吃得少了。</li>
<li><b>富人仍然只来自三个模型，但各占几席不同。</b>Llama 和 Qwen 控制的居民几乎进不了前十，和论文一样。年末前十名里 GLM 占 {end['GLM']} 席、Ministral 占 {end['Ministral']} 席，论文是 2 席和 7 席。按全年平均看却相反：Ministral 占 {num(seats['Ministral'], 1)} 席，比论文的 3.5 席多；GLM 占 {num(seats['GLM'], 1)} 席，比论文的 2.9 席少。</li>
<li><b>朋友更多。</b>年末有 {n['friends']} 对朋友，论文是 {paper['ties']} 对。伴侣 {n['partners']} 对，论文是 {paper['couples']} 对。</li>
</ul>

<h2>主要指标</h2>
{main}
<div class="grid" id="town"></div>
<p class="quiet lead">灰色竖带是重大事件，空心点是论文第 360 天的数值。没有净资产，指净资产为零或负数。</p>

<h2>五个模型的差别</h2>
<p>前十名的位置一年里换过两次主人。上半年 Granite 平均占 {num(half['Granite'], 1)} 席，第 181 至 300 天 Ministral 占 {num(middle['Ministral'], 1)} 席，最后 30 天 GLM 以 {num(late['GLM'], 1)} 席领先。所以只看年末和只看全年平均，得到的印象会很不一样，论文也提醒过这一点。</p>
{models}
<div class="grid" id="groups"></div>
<p class="quiet lead">曲线是最近 14 天的平均，与论文画法相同。净资产的单位是小镇里的模拟币，每人开局 100。</p>
<p>年末 GLM 组最宽裕，净资产中位数 {num(mid['GLM'], 1)}，没有人为零或负数。Qwen 组最窘迫，{poor['Qwen']} 人没有净资产。Ministral 组两头分化，中位数有 {num(mid['Ministral'])}，却也有 {poor['Ministral']} 人没有净资产。</p>

<h2>最富的十个人</h2>
<p>前十名换得很勤。第 30 天以来有 {len(ever)} 个人进过前十。第 120 天的前十名到年末只剩 {over(120)} 位，第 180 天的只剩 {over(180)} 位。</p>
{rich}

<h2>朋友和伴侣</h2>
<p>朋友比伴侣更容易保留下来。第 120 天的 {len(base['F'])} 对朋友，年末仍是朋友的有 {kept} 对（{pct(kept, len(base['F']))}），但中间一天都没断过的只有 {whole} 对（{pct(whole, len(base['F']))}）。当时的 {len(base['C'])} 对伴侣，年末仍是伴侣的有 {stay} 对（{pct(stay, len(base['C']))}），一天都没断过的有 {always} 对。论文从第 360 天起才做这种对比，要等第 2 年结束才能比。</p>
<p>朋友里有 {num(n['crossF'], 1)}% 跨了模型。如果朋友完全随机结成，这个比例大约是 81%，因为其余 99 人里有 80 人属于别的模型。所以看不出居民偏爱同一个模型的人，论文第 360 天的结果也是如此。</p>

<h2>四次重大事件</h2>
<p>事件的日子由随机种子决定，这次用了和论文相同的种子，所以完全相同。只有原料断供期间全镇福利大幅下降。这次其余三次的变化都不到 1 分，和平时的起伏差不多，看不出明显影响。</p>
{events}
<p class="quiet lead">数值是全镇平均福利。信贷紧缩之后的 14 天算到了第 367 天。</p>

<h2>原料断供伤到了谁</h2>
<p>断供期间，所有开工的人共用一份有限的原料，做饭和提供服务都要用它。福利下降的 {num(cut['town'][0] - cut['town'][1], 1)} 分里，吃饭占了 {num(-cut['parts'][1], 1)} 分。</p>
{parts}
<p>按断供前一天的净资产分组，没有净资产的人比其他人多降了 {num(cut['excess'], 1)} 分，论文是 1.0 分。多出来的部分不在吃饭上，他们这一项反而少降 {num(more[1], 1)} 分（论文 0.1 分）；心情和朋友一项则多降 {num(-more[3], 1)} 分（论文 1.6 分）。</p>
{who}
<p>但这个差距不稳。论文换了几个日期分组来检查，照做以后，按断供前 7 天分组时差距几乎消失。所以不能说没有净资产的人在这次断供里一定更吃亏，也不能说差距比论文大。</p>
{lags}
<p class="quiet lead">福利由六项各占六分之一组成。这一节按每位居民的分数计算，和上一节按全镇日均值算出的结果相差约 0.02 分。</p>

<h2>读这份报告要注意</h2>
<ul>
<li>这是一个小镇的一次运行，论文也是一次。模型的回答每次都不同，数字有出入是正常的，不能据此判断哪个模型更好。</li>
<li>GLM 和 Qwen 的接口与原项目公开的配置不同。原配置只用 Featherless，这次先用硅基流动的免费接口，限流时再转 Featherless。第 1 年里 GLM 有 {num(100 * free['GLM'])}%、Qwen 有 {num(100 * free['Qwen'])}% 的回答来自硅基流动。同名模型在两家的回答可能不完全一样，这也可能是结果有出入的原因之一。</li>
<li>居民的决定大多是从选项里填编号。有两次居民连续 8 次填了无效的编号，程序按规则停下。我们把这些回答移出账本，再问同一题，每轮最多 8 次：第 107 天 12 号居民（Granite）的买菜题重问了 1 轮，第 249 天 83 号居民（Ministral）的买菜题重问了 10 轮，才得到有效回答。</li>
<li>从第 263 天起，请求报错或回答连续无效时不再停机，而是重问或跳过那一题；密钥被拒、余额或预算用完、账本核对不符时仍会停下。在那之前，服务商返回 HTTP 400 会让程序停下，重启后再重问同一题。这套规则加在小镇程序外面，小镇的规则没有改。第 1 年里没有题因此被跳过。</li>
<li>有两次回应邀约连续 8 次格式不对，按原程序的规则记为未执行：第 152 天 93 号居民，第 312 天 35 号居民。</li>
<li>第 1 年账本里共有 {asked['total']:,} 次模型请求，不含上面移出的 88 次。其中 {wrong:,} 次出错后重问，多数（{limited:,} 次）是因为服务商限流。账上记了 {num(asked['fee']['ok'] + asked['fee']['fee'])} 元：正常回答约 {num(asked['fee']['ok'])} 元，按标价估算；出错请求约 {num(asked['fee']['fee'])} 元，按最高价预留，实际不一定扣费。</li>
</ul>
<p class="quiet lead">论文指《What Aggregate Trends Conceal in a Generative Agent Society》，数值取自表 1 至表 4、表 6 至表 8、表 15、表 16，以及 4.2 节和 4.7.4 节。净资产是现金加上工具的剩余价值和房产，减去贷款和欠租。</p>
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
    one("gini", "财富基尼系数", "越接近 1，贫富差距越大", s.town.gini, v => num(v, 2), {{ zero: true, paper: [s.paper.gini] }}),
    one("top", "最富十人占全镇财富", "百分比", s.town.top, v => num(v, 1), {{ zero: true, paper: [s.paper.top] }}),
    one("happy", "全镇平均福利", "满分 100 分", s.town.happy, v => num(v, 1), {{ paper: [70.363] }}),
    one("ties", "朋友关系", "对数", s.town.ties, v => num(v), {{ zero: true, paper: [s.paper.ties] }}),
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
out = f.HERE / "第1年报告.html"
out.write_text(page, "utf8"); print(out, len(page))
text = re.sub(r"<style>.*?</style>|<script>.*?</script>", "", page, flags=re.S); text = re.sub(r"</td>|</th>", " | ", text); print(re.sub(r"\n\s*\n+", "\n", re.sub(r"<[^>]+>", "", text.replace("</tr>", "\n"))))
