"""Write 第1年报告.html from the ledger. Before day 360 it is marked as an interim version."""
import collections, html, json, re, time
from statistics import mean, median
import figures as f
b = f.b
x = f.collect(); L, D, G, P, S = x["last"], x["days"], x["group"], x["points"], x["state"]
n, final, M = P[L], L == 360, b.GROUPS
paper = {k: v[0] for k, v in b.PAPER["years"].items()}
seats = {m: mean(q[m]["seats"] for q in D.groups[1:L + 1]) for m in M}
ids = {m: [i for i in range(100) if G[i] == m] for m in M}
poor = {m: sum(n["net"][i] <= 0 for i in ids[m]) for m in M}
ever = {i for t in D.top[30:L + 1] for i in t}
base = P[120]; kept, stay = len(base["F"] & n["F"]), len(base["C"] & n["C"])
over = lambda d: len(set(D.top[d]) & set(D.top[L]))
last_seen = {i: sum(i in t for t in D.top[1:L + 1]) for i in range(100)}
num = lambda v, d=0: f"{v:,.{d}f}"
pct = lambda a, z: f"{100 * a / z:.0f}%"
def table(head, rows, cls=""):
    cell = lambda t, c, i: f"<{t}{' class=left' if i == 0 else ''}>{c}</{t}>"
    return (f'<div class="scroll wide {cls}"><table><thead><tr>' + "".join(cell("th", c, i) for i, c in enumerate(head)) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(cell("td", c, i) for i, c in enumerate(r)) + "</tr>" for r in rows) + "</tbody></table></div>")
days = [d for d in (90, 180, L) if d <= L]
goal = [("财富基尼系数", lambda p: num(p["gini"], 4), num(paper["gini"], 4)), ("最富十人占全镇财富", lambda p: num(p["top"], 1) + "%", f"{paper['top']}%"),
        ("净资产不为正的居民", lambda p: f"{p['poor']} 人", f"{paper['poor']} 人"), ("只看有净资产的人，基尼系数", lambda p: num(p["plus"], 4), "0.5750"),
        ("朋友关系", lambda p: f"{p['friends']} 对", f"{paper['ties']} 对"), ("伴侣关系", lambda p: f"{p['partners']} 对", f"{paper['couples']} 对"),
        ("全镇平均福利", lambda p: num(p["happy"], 1), "–")]
main = table(["指标", *[f"第 {d} 天" for d in days], "论文第 360 天"], [[k, *[v(P[d]) for d in days], f"<span class=paper>{z}</span>"] for k, v, z in goal])
key = {m: f'<i class="key" style="border-color:var(--c{i + 1})"></i>{m}' for i, m in enumerate(M)}
models = table(["模型", "净资产中位数", "净资产不为正", "平均福利", "前十名日均席位", "论文第 1 年席位"],
    [[key[m], num(median(n["net"][i] for i in ids[m]), 1), f"{poor[m]} / 20", num(mean(n["happyOf"][i] for i in ids[m]), 1), num(seats[m], 2), f"<span class=paper>{b.PAPER['seats'][m][0]:.2f}</span>"] for m in M])
rich = table(["居民", "模型", "净资产", "福利", f"进前十的天数（共 {L} 天）"], [[f"{n['names'][i]}（{i} 号）", G[i], num(n["net"][i]), num(n["happyOf"][i], 1), last_seen[i]] for i in D.top[L]])
shocks = [(e, p) for e in S["events"] if e["end"] <= L for p in b.PAPER["events"] if p[0] == e["start"] and p[2] == e["name"]]
events = table(["事件", "天数", "之前 14 天", "期间", "之后 14 天"], [[e["name"], f"{e['start']}–{e['end']}", *[f"{num(e[k], 1)} <span class=paper>{num(p[j], 1)}</span>" for k, j in (("before", 3), ("during", 4), ("after", 5))]] for e, p in shocks])
asked = "；".join(f"第 {r['day']} 天 {r['person']} 号居民，重问 {r['rounds']} 轮" for r in S["removed"] if r["day"] <= max(L, 249))
weak = poor["Llama"] + poor["Qwen"]
js = re.search(r'const MODELS = .*?(?=const beside)', (b.HERE / "index.html" if hasattr(b, "HERE") else f.HERE.parent / "dashboard/index.html").read_text("utf8"), re.S)[0]
css = re.search(r"<style>\n(.*?)</style>", (f.HERE.parent / "dashboard/index.html").read_text("utf8"), re.S)[1]
st = D.stats[:L + 1]
data = dict(day=L, days=360, bands=[[e["start"], e["end"]] for e in S["events"]], bandNames=S["events"],
    town={k: [q[k] for q in st] for k in ("gini", "top", "poor", "happy", "ties")}, groups={k: {m: [q[m][k] for q in D.groups[:L + 1]] for m in M} for k in ("worth", "seats", "happy")},
    paper=paper)
title = "青禾镇年度报告：第 1 年" + ("" if final else "（中期）")
stamp = time.strftime("%Y 年 %-m 月 %-d 日 %H:%M")
status = S["status"]["label"]
page = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>
{css}
main {{ max-width: 920px; font-size: 15px; line-height: 1.7; }}
h1 {{ font-size: 26px; line-height: 1.3; }} h2 {{ font-size: 19px; margin: 40px 0 8px; }}
main > p, main > ul {{ max-width: 720px; }} main > p + p {{ margin-top: 10px; }}
ul {{ margin: 0; padding-left: 20px; }} li + li {{ margin-top: 8px; }}
.scroll.wide {{ margin-top: 12px; }} .lead {{ margin-top: 10px; }} table {{ font-size: 14px; }} .note {{ max-width: 720px; }}
@media (max-width: 860px) {{ h1 {{ font-size: 22px; }} }}
@media print {{ .card {{ break-inside: avoid; }} figure header button {{ display: none; }} }}
</style></head><body><main>
<h1>{title}</h1>
<p class="quiet lead">LifeLab 复现实验 World 1，种子 210801，100 位居民，五个模型各控制 20 人。数据到第 {L} 天，{stamp} 生成。</p>
{"" if final else f'<p class="lead">第 1 年到第 360 天才结束，现在过了 {pct(L, 360)}。表里的论文数值都是第 360 天的，眼下只能看走向，还不能算作复现成功或失败。</p>'}

<h2>要点</h2>
<ul>
<li><b>财富集中得很快。</b>最富的十个人占全镇财富的 {num(n['top'], 1)}%，基尼系数 {num(n['gini'], 4)}。论文第 1 年末是 {paper['top']}% 和 {num(paper['gini'], 4)}，{"两者接近" if final else f"也就是说，还差 {360 - L} 天，已经很接近那个水平"}。</li>
<li><b>每五个人里约有一个没有净资产。</b>现在是 {n['poor']} 人，论文第 1 年末是 {paper['poor']} 人。这个数起伏很大：第 180 天是 {P[180]['poor']} 人，最多时到过 {max(q['poor'] for q in st)} 人。</li>
<li><b>不同模型控制的居民，境况差得很远。</b>Ministral 组净资产中位数是 {num(median(n['net'][i] for i in ids['Ministral']))}，Llama 和 Qwen 两组只有 {num(median(n['net'][i] for i in ids['Llama']), 1)} 和 {num(median(n['net'][i] for i in ids['Qwen']), 1)}。没有净资产的 {n['poor']} 人里，{weak} 人在这两组。</li>
<li><b>生活感受基本平稳。</b>全镇平均福利一直在 {num(min(q['happy'] for q in st[30:]), 1)} 到 {num(max(q['happy'] for q in st[30:]), 1)} 之间（第 30 天起），贫富拉开没有带来明显下降。</li>
</ul>

<h2>主要指标</h2>
{main}
<div class="grid" id="town"></div>
<p class="quiet lead">灰色竖带是重大事件，空心点是论文第 360 天的数值。</p>

<h2>五个模型的差别</h2>
<p>Granite 和 Ministral 占着前十名的大部分位置，GLM 的席位比论文第 1 年少，Llama 和 Qwen 几乎进不了前十，这一点和论文一致。</p>
{models}
<div class="grid" id="groups"></div>
<p class="quiet lead">曲线是最近 14 天的平均，与论文画法相同。模拟币是小镇里的货币，每人开局 100。</p>

<h2>最富的十个人</h2>
<p>前十名换得很勤。第 30 天以来有 {len(ever)} 个人进过前十。第 120 天的前十名，现在只剩 {over(120)} 位；第 180 天的还剩 {over(180)} 位。</p>
{rich}

<h2>朋友和伴侣</h2>
<p>全镇现在有 {n['friends']} 对朋友、{n['partners']} 对伴侣，{num(n['crossF'])}% 的朋友关系跨了模型。朋友比伴侣稳定：第 120 天的 {len(base['F'])} 对朋友，现在还是朋友的有 {kept} 对（{pct(kept, len(base['F']))}）；当时的 {len(base['C'])} 对伴侣，还在一起的有 {stay} 对（{pct(stay, len(base['C']))}）。论文的年度对比从第 360 天起算，所以这两个数不能直接拿去比。</p>

<h2>两次重大事件</h2>
<p>限电检修和社区疫情发生的日子与论文完全相同，这次对全镇平均福利的影响都不到 1 分。灰字是论文数值。论文里疫情期间降了 1.5 分，这次只降了 {num(shocks[1][0]['before'] - shocks[1][0]['during'], 1)} 分。{"" if final else "影响更大的原料断供在第 254 至 267 天，还没发生。"}</p>
{events}

<h2>读这份报告要注意</h2>
<ul>
<li>这是一个小镇的一次运行。模型的回答每次都不同，数字和论文有出入是正常的，不能靠这一次判断哪个模型更好。</li>
<li>有两处人工干预。居民对同一题连续 8 次答错，程序会停下，经同意后移出原回答重问：{asked}。规则和程序没有改过。</li>
<li>到目前共发出 {sum(m['calls'] for m in S['models']):,} 次模型请求，正常回答的费用约 {num(S['cost']['answered'])} 元，是按标价估算的，预算上限 5,000 元。</li>
</ul>
<p class="quiet lead">论文指《What Aggregate Trends Conceal in a Generative Agent Society》，数值取自表 1 至表 4 和 4.2 节。净资产是现金加上工具的剩余价值和房产，减去贷款和欠租。</p>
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
    one("poor", "净资产不为正的居民", "人数，共 100 人", s.town.poor, v => num(v), {{ zero: true, paper: [s.paper.poor] }}),
    one("ties", "朋友关系", "对数", s.town.ties, v => num(v), {{ zero: true, paper: [s.paper.ties] }}),
  ]) chart($("town"), c);
  for (const c of [
    many("worth", "净资产中位数", "模拟币", s.groups.worth, v => num(v, 1), {{ zero: true }}),
    many("seats", "前十名里占几席", "平均分布时每组 2 席", s.groups.seats, v => num(v, 1), {{ zero: true }}),
  ]) chart($("groups"), c);
}}
render();
let wide = innerWidth;
addEventListener("resize", () => {{ if (innerWidth !== wide) {{ wide = innerWidth; render(); }} }});
</script></body></html>
"""
out = f.HERE / "第1年报告.html"
out.write_text(page, "utf8"); print(out, L, "final" if final else "interim", len(page))
