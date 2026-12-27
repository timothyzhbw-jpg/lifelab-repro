"""Write 全程对照报告.html. Run panel.py, then full.py, then this: make_report_full.py <panel.pkl>."""
import json, pickle, re, sys, time
from decimal import ROUND_HALF_UP, Decimal
from contextlib import closing
from statistics import mean
import figures as f
import year1 as y

b, M = f.b, f.b.GROUPS
R = json.loads((f.HERE / "full.json").read_text("utf8"))
X = pickle.load(open(sys.argv[1], "rb"))
D, G = X["days"], X["group"]
spec = json.loads((b.RUN / "manifest.json").read_bytes())
models_of = spec["assignments"][str(b.SEED)]
days = b.Days()
with closing(b.open_ledger()) as db:
    days.read(db, models_of)
    asked, lost = y.requests(db, 1080), y.missed(db, 1080)
assert len(days.stats) == 1081
Y, W = R["years"], R["welfare"]
E3 = ("360", "720", "1080")
num = lambda v, d=0: f"{Decimal(str(v)).quantize(Decimal(1).scaleb(-d), ROUND_HALF_UP):,}".replace("-", "−")
sign = lambda v, d=2: ("+" if v > 0 else "") + num(v, d)
ref = lambda v: f"<span class=paper>{v}</span>"
both = lambda v, p, d=2, u="": f"{num(v, d)}{u} {ref(num(p, d) + u)}"
signs = lambda v, p, d=2: f"{sign(v, d)} {ref(sign(p, d))}"


def table(head, rows, name=""):
    cell = lambda t, c, i: f"<{t}{' class=left' if i == 0 else ''}>{c}</{t}>"
    return (f'<div class="scroll wide{" " + name if name else ""}" tabindex="0"><table><thead><tr>' + "".join(cell("th", c, i) for i, c in enumerate(head)) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(cell("td", c, i) for i, c in enumerate(r)) + "</tr>" for r in rows) + "</tbody></table></div>")


# Paper values that board.py does not hold.
P = b.PAPER
paper = dict(plus=[.5750, .5491, .6173], friends=[453, 529, 553], partners=[27, 28, 34], happy=[70.363, 68.629, 67.925], founders=[70.363, 70.411, 70.777], kids=[None, 53.775, 52.916], children=[0, 12, 19],
             split={"720": {1: (.0526, -.0187), 14: (.0320, -.0051), 30: (.0167, .0169), 60: (.0230, .0434), 90: (.0365, .0568)}, "1080": {1: (.0042, .0447), 14: (-.0131, .0606), 30: (-.0252, .0520), 60: (-.0145, .0364), 90: (-.0126, .0270)}},
             endSeats=dict(Granite=[1, 2, 2], GLM=[2, 4, 3], Ministral=[7, 4, 5], Llama=[0, 0, 0], Qwen=[0, 0, 0]),
             visits=dict(friends={"720": [65, 71, 95, 152, 226, 289], "1080": [84, 90, 112, 175, 242, 325]}, partners={"720": [1, 1, 2, 3, 6, 7], "1080": [2, 2, 3, 4, 5, 5]}),
             parts={"254": [.03, -6.01, .36, -.92, -.73, .04], "1026": [.04, -5.16, .28, -1.27, -.64, .01]}, town={"254": [70.56, 63.33, 70.87, 7.23], "1026": [70.39, 63.64, 69.94, 6.75]},
             who={"254": ((23, 64.28, 56.29, 66.37, 7.99), (77, 72.44, 65.43, 72.22, 7.00)), "1026": ((27, 63.87, 56.38, 64.75, 7.49), (73, 72.80, 66.33, 71.86, 6.48))},
             lags={"254": (.986, .926, 1.224), "1026": (1.015, -.463, -.572)},
             jobs=dict(Granite=(3805, 10.62, 11.35, 93.52), GLM=(2738, 8.98, 13.37, 67.21), Ministral=(3985, 7.85, 8.18, 96.01), Llama=(2117, 9.45, 16.49, 57.31), Qwen=(3011, 10.30, 12.19, 84.47), All=(15656, 9.41, 11.75, 80.05)),
             groups=dict(Granite=(.7562, 236, 14, 69.1), GLM=(.6804, 280, 18, 71.6), Ministral=(.6078, 101, 5, 73.5), Llama=(.4531, 236, 12, 69.3), Qwen=(.6321, 152, 10, 70.5)))

win, jobs, S1, S2 = R["windows"], R["jobs"], R["shortage"]["254"], R["shortage"]["1026"]
loss = lambda s: s["town"][0] - s["town"][1]
share = R["split"]["1080"][1] / sum(R["split"]["1080"])
three = [sum(R["seats"][m][k] for m in M[:3]) for k in range(3)]
FR, PA = R["friends"], R["partners"]
broke = {t: 100 * (1 - FR[t]["visits"]["1"] / FR[t]["shared"]) for t in E3[1:]}
fall, grown = W["1080"]["town"] - W["360"]["town"], W["1080"]["founders"] - W["360"]["founders"]
founders = [mean(d["welfare"][:100]) for d in D]
month = [mean(founders[t - 29:t + 1]) for t in (360, 1080)]
low = [min(sum(v <= 0 for v in D[t - u]["net"]) for u in range(30)) for t in (360, 720, 1080)]
high = [max(sum(v <= 0 for v in D[t - u]["net"]) for u in range(30)) for t in (360, 720, 1080)]
wrong = sum(asked["errors"].values())
limited = sum(v for (e, _), v in asked["errors"].items() if e == "HTTP 429")
free = {m: asked["answered"][m, "SiliconFlow"] / sum(v for (g, _), v in asked["answered"].items() if g == m) for m in ("GLM", "Qwen")}
cost = asked["fee"]

# The wording below rests on these. If one fails, the sentence has to be rewritten.
assert Y["360"]["gini"] < Y["720"]["gini"] < Y["1080"]["gini"] and all(abs(Y[t]["gini"] - Y[t]["stored"]) < 1e-4 for t in E3)
assert .3 < share < .45 and all(win["1080"][h][1] > max(0, win["1080"][h][0]) for h in ("14", "30", "60", "90")) and win["1080"]["1"][0] > win["1080"]["1"][1]
assert all(win["720"][h][1] > win["720"][h][0] for h in win["720"]) and abs(win["720"]["1"][0]) < 1e-9
assert R["topKept"] == [3, 4, 4, 3] and three[2] > 9.8 and R["seats"]["Llama"][1] == R["seats"]["Llama"][2] == 0
assert max(M, key=lambda m: R["seats"][m][2]) == "Ministral" and max(M, key=lambda m: R["seats"][m][1]) == "GLM" and max(M, key=lambda m: R["seats"][m][0]) == "Ministral"
assert R["endSeats"]["GLM"][2] == R["endSeats"]["Ministral"][2] == 4 and R["seatDays"]["Qwen"][2] == 64
assert all(65 < v < 77 for v in broke.values()) and fall < -2.9 and -.3 < grown < -.2 and .25 < month[1] - month[0] < .35
assert S1["excess"] > 2 and abs(S1["lags"]["7"]) < .05 and max(S2["lags"].values()) < -1.8 and loss(S2) > loss(S1) and S2["town"][2] > S2["town"][0] and S1["town"][2] < S1["town"][0]
assert R["ordinary"]["eligible"] == R["ordinary"]["used"] == 684 and R["ordinary"]["biggest"] < 1 and R["ordinary"]["atLeast"]["1026"][0] == 0
assert S2["gap"][1] > 2 and all(abs(s["affect"]["impulse"]) > 5 * abs(s["affect"]["friends"]) and not s["affect"]["unmatched"] for s in (S1, S2))
assert jobs["Ministral"]["joint"] < jobs["Llama"]["joint"] and jobs["Ministral"]["keep"] > jobs["Llama"]["keep"] and jobs["Granite"]["keep"] == max(jobs[m]["keep"] for m in M)
assert all(lo <= seen <= hi for name in ("friendsCross", "partnersCross") for seen, _, lo, hi in R[name].values())
assert min(M, key=lambda m: R["groups"][m]["friends"]) == max(M, key=lambda m: R["groups"][m]["welfare"]) == "Ministral" and max(M, key=lambda m: R["groups"][m]["gini"]) == "Llama"
assert len(lost) == 18 and [r[:2] for r in lost if r[2] == ["pick"]] == [(960, "210801/960/90/work")] and all(r[1].endswith("/social") for r in lost if r[0] != 960)
assert max(abs(e[4] - e[3]) for e in R["events"] if e[2] != "原料断供") < 1

claims = table(["论文的发现", "结果", "这次", "论文"], [[a, z, v, q] for a, v, q, z in [
    ["贫富差距逐年扩大（年末基尼系数）", " → ".join(num(Y[t]["gini"], 2) for t in E3), ref(" → ".join(num(v, 2) for v in P["years"]["gini"])), "<b>重现</b>"],
    ["第 3 年差距扩大，主要因为有净资产的人之间拉开了", f"只看年末那天，占 {num(100 * share)}%；看年末 14 至 90 天的平均，仍是主因", ref("占 91.5%；看平均也是主因"), "部分重现"],
    ["富人集中在三个模型，但具体是谁换得快", f"三个模型日均占 {num(three[2], 1)} 席；第 3 年前十换了 {10 - R['topKept'][1]} 人", ref("9.9 席；换了 6 人"), "<b>重现</b>"],
    ["年初和年末都在的朋友，多数中途断过（第 3 年）", f"{num(broke['1080'])}% 断过", ref("74% 断过"), "<b>重现</b>"],
    ["全镇福利下降，创始居民自己反而略升（第 1 年末到第 3 年末）", f"全镇 {sign(fall, 1)}；创始居民 {sign(grown, 1)}", ref("全镇 −2.4；创始居民 +0.4"), "部分重现"],
    ["原料断供时福利大跌，主要因为吃得少了", f"两次各跌 {num(loss(S1), 1)}、{num(loss(S2), 1)} 分", ref("7.2、6.7 分"), "<b>重现</b>"],
    ["断供时没有净资产的人跌得更多", f"第一次多跌 {num(S1['excess'], 1)} 分，第二次反而少跌 {num(-S2['excess'], 1)} 分", ref("两次都多跌约 1 分"), "没有重现"],
    ["Ministral 和 Llama 谁更爱守着旧工作，换个算法次序就反过来", f"按全部亏损算，{num(jobs['Ministral']['joint'], 1)}% 对 {num(jobs['Llama']['joint'], 1)}%；只算有更好选择时，{num(jobs['Ministral']['keep'], 1)}% 对 {num(jobs['Llama']['keep'], 1)}%", ref("7.9% 对 9.5%；96.0% 对 57.3%"), "<b>重现</b>"]]], "claims")

ends = ["第 360 天", "第 720 天", "第 1,080 天"]
wealth = table(["年末", *ends], [
    ["财富基尼系数", *[both(Y[t]["gini"], p, 4) for t, p in zip(E3, P["years"]["gini"])]],
    ["最富十人占全镇财富", *[both(Y[t]["top"], p, 1, "%") for t, p in zip(E3, P["years"]["top"])]],
    ["净资产不为正的居民", *[f"{Y[t]['poor']} 人 {ref(str(p) + ' 人')}" for t, p in zip(E3, P["years"]["poor"])]],
    ["只看净资产为正的人，基尼系数", *[both(Y[t]["plus"], p, 4) for t, p in zip(E3, paper["plus"])]]])
why = table(["按哪段时间比较", "第 2 年：没有净资产的人变多", "第 2 年：有净资产的人拉开", "第 3 年：没有净资产的人变多", "第 3 年：有净资产的人拉开"],
    [[("只看年末那天" if h == 1 else f"年末 {h} 天平均"), *[f"{sign(win[t][str(h)][k], 3) if abs(win[t][str(h)][k]) >= 5e-4 else '0'} {ref(sign(paper['split'][t][h][k], 3))}" for t in E3[1:] for k in (0, 1)]] for h in (1, 14, 30, 60, 90)])
key = {m: f'<i class="key" style="border-color:var(--c{i + 1})"></i>{m}' for i, m in enumerate(M)}
seats = table(["模型", "第 1 年日均", "第 2 年日均", "第 3 年日均", "第 360 天", "第 720 天", "第 1,080 天"],
    [[key[m], *[both(R["seats"][m][k], P["seats"][m][k]) for k in range(3)], *[f"{R['endSeats'][m][k]} {ref(paper['endSeats'][m][k])}" for k in range(3)]] for m in M])
names = {1: "每天都看", 7: "每 7 天看一次", 30: "每 30 天看一次", 90: "每 90 天看一次", 180: "每 180 天看一次", 360: "只看年初和年末"}
tie_rows = [["年初的总数", *[f"{T[t]['earlier']} {ref(p)}" for T, ps in ((FR, (453, 529)), (PA, (27, 28))) for t, p in zip(E3[1:], ps)]]]
for n, h in reversed(list(enumerate((1, 7, 30, 90, 180, 360)))):
    tie_rows.append([names[h] + ("，一直都在" if h == 1 else ""), *[f"{T[t]['visits'][str(h)]} {ref(paper['visits'][name][t][n])}" for name, T in (("friends", FR), ("partners", PA)) for t in E3[1:]]])
ties = table(["看起来一直保持的关系", "朋友，第 2 年", "朋友，第 3 年", "伴侣，第 2 年", "伴侣，第 3 年"], tie_rows)
people = table(["年末", *ends], [
    ["全镇平均福利", *[both(W[t]["town"], p) for t, p in zip(E3, paper["happy"])]],
    ["创始居民平均福利", *[both(W[t]["founders"], p) for t, p in zip(E3, paper["founders"])]],
    ["孩子平均福利", "—", *[both(W[t]["kids"], p) for t, p in zip(E3[1:], paper["kids"][1:])]],
    ["孩子人数", *[f"{W[t]['children']} {ref(p)}" for t, p in zip(E3, paper["children"])]]])
events = table(["事件", "天数", "之前 14 天", "期间", "之后 14 天", "期间的变化"],
    [[n, f"{num(a)}–{num(z)}", *[both(v, q) for v, q in zip(x, p[3:])], signs(x[1] - x[0], p[4] - p[3])] for (a, z, n, *x), p in zip(R["events"], P["events"])])
parts = table(["福利的组成", "第一次（第 254 天起）", "第二次（第 1,026 天起）"],
    [[k, *[signs(s["parts"][i], paper["parts"][t][i]) for t, s in (("254", S1), ("1026", S2))]] for i, k in enumerate(y.PARTS)] + [["合计", *[f"<b>{sign(-loss(s))}</b> {ref(sign(-paper['town'][t][3]))}" for t, s in (("254", S1), ("1026", S2))]]])
who_rows = []
for t, s, label in (("254", S1, "第一次"), ("1026", S2, "第二次")):
    for g, q, n, word in (("poor", paper["who"][t][0], s["n"], "不为正"), ("rest", paper["who"][t][1], 100 - s["n"], "为正")):
        who_rows.append([f"{label}，净资产{word}", f"{n} {ref(q[0])}", *[both(v, z) for v, z in zip([*s[g], s[g][0] - s[g][1]], q[1:])]])
who = table(["按断供前一天的净资产分组", "人数", "之前 14 天", "断供期间", "之后 14 天", "福利下降"], who_rows)
lags = table(["按哪天的净资产分组", "第一次", "第二次"], [[f"断供前 {d} 天", *[signs(s["lags"][str(d)], paper["lags"][t][n]) for t, s in (("254", S1), ("1026", S2))]] for n, d in enumerate((1, 7, 14))])
work = table(["模型", "连亏两天后又自营的次数", "守着更差的旧工作，占全部", "其中有更好选择的，占全部", "有更好选择时仍不换"],
    [[key.get(m, "合计"), f"{num(jobs[m]['H'])} {ref(num(paper['jobs'][m][0]))}", *[both(jobs[m][k], paper["jobs"][m][n], 2, "%") for n, k in enumerate(("joint", "exposure", "keep"), 1)]] for m in (*M, "All")])
last = table(["第 1,080 天", "组内基尼系数", "朋友", "伴侣", "平均福利"],
    [[key[m], both(R["groups"][m]["gini"], paper["groups"][m][0]), f"{R['groups'][m]['friends']} {ref(paper['groups'][m][1])}", f"{R['groups'][m]['partners']} {ref(paper['groups'][m][2])}", both(R["groups"][m]["welfare"], paper["groups"][m][3], 1)] for m in M])

page_css = (f.HERE.parent / "dashboard/index.html").read_text("utf8")
js = re.search(r"const MODELS = .*?(?=const beside)", page_css, re.S)[0]
css = re.search(r"<style>\n(.*?)</style>", page_css, re.S)[1]
bands = [dict(name=n, start=a, end=z) for a, z, n, *_ in R["events"]]
data = dict(day=1080, days=1080, bands=[[e["start"], e["end"]] for e in bands], bandNames=bands,
    town={**{k: [d["stats"][k] for d in D] for k in ("gini", "top", "ties")}, "happy": [round(mean(d["welfare"]), 2) for d in D], "founders": [round(v, 2) for v in founders]},
    groups={k: {m: [q[m][k] for q in days.groups] for m in M} for k in ("worth", "seats")}, paper={k: P["years"][k] for k in ("gini", "top", "ties")} | {"happy": paper["happy"]})
title = "青禾镇全程对照：1,080 天"
page = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>
{css}
main {{ max-width: 920px; font-size: 15px; line-height: 1.7; }}
h1 {{ font-size: 26px; line-height: 1.3; }} h2 {{ font-size: 19px; margin: 40px 0 8px; }}
main > p, main > ul {{ max-width: 720px; }} main > p + p {{ margin-top: 10px; }}
ul {{ margin: 0; padding-left: 20px; }} li + li {{ margin-top: 8px; }}
.scroll.wide {{ margin-top: 12px; max-height: none; }} .lead {{ margin-top: 10px; }} .scroll + p {{ margin-top: 16px; }} table {{ font-size: 14px; }}
.claims td, .claims th {{ text-align: left; white-space: normal; vertical-align: top; }} .claims td:nth-child(2) {{ white-space: nowrap; }} .claims table {{ min-width: 600px; }} .claims td:first-child {{ width: 34%; }}
@media (max-width: 860px) {{ h1 {{ font-size: 22px; }} }}
@media print {{ .card {{ break-inside: avoid; }} figure header button {{ display: none; }} }}
</style></head><body><main>
<h1>{title}</h1>
<p class="quiet lead">LifeLab 复现实验 World 1，种子 210801，100 位创始居民，五个模型各控制 20 人。实验于 2026 年 12 月 25 日开始，27 日跑完。表里的灰字是论文数值。</p>

<h2>结论</h2>
<p>论文的八项发现里，五项重现，两项部分重现，一项没有重现。没有重现的是“断供时没有净资产的人跌得更多”：第二次断供时，他们反而跌得更少。</p>
{claims}
<p>两边都只跑了一个小镇，所以“没有重现”不等于论文错了，只说明这一项换一次运行就可能变。</p>

<h2>贫富差距</h2>
<p>三个年末的基尼系数都与论文接近，最后一天只差 {num(abs(Y['1080']['gini'] - .7512), 3)}。</p>
{wealth}
<div class="grid" id="town"></div>
<p class="quiet lead">灰色竖带是九次重大事件，空心点是论文的年末数值。净资产不为正的人数每天变动很大：第 3 年最后 30 天在 {low[2]} 到 {high[2]} 人之间。</p>
<p>基尼系数上升有两种原因：没有净资产的人变多，或者有净资产的人之间拉开。论文只看年末那天时，第 2 年主要是前者，第 3 年主要是后者。这次正好相反。但改看一段时间的平均，这次两年都主要是后者，论文第 3 年也是。论文提醒过，只看一天容易得出不稳的结论，这次又是一例。</p>
{why}
<p class="quiet lead">数值是对基尼系数变化的贡献，两列相加就是总变化。</p>

<h2>前十名</h2>
<p>Granite、GLM 和 Ministral 第 3 年日均占 {num(three[2], 1)} 席，论文是 9.9 席。但人换得很快：第 1 年末的前十到第 2 年末只剩 {R['topKept'][0]} 位（论文 4 位），第 2 年末的到第 3 年末只剩 {R['topKept'][1]} 位（论文也是 4 位）。三个年末都在的有 {R['topKept'][3]} 位，论文是 4 位。</p>
{seats}
<div class="grid" id="groups"></div>
<p class="quiet lead">曲线是最近 14 天的平均。净资产单位是小镇里的模拟币，每人开局 100。</p>
<p>三个模型之间谁领先，和论文不同。第 3 年日均席位最多的是 Ministral，论文是 GLM。Qwen 第 3 年有 {R['seatDays']['Qwen'][2]} 天进过前十，论文是 21 天。</p>

<h2>朋友和伴侣</h2>
<p>第 3 年年初有 {FR['1080']['earlier']} 对朋友，年末仍是朋友的有 {FR['1080']['shared']} 对（{num(FR['1080']['overlap'], 1)}%，论文 61.4%）。可是每天都查的话，一天都没断过的只有 {FR['1080']['visits']['1']} 对。看得越少，关系就显得越稳，这一点和论文一致。</p>
{ties}
<p>第 3 年末有 {Y['1080']['friends']} 对朋友（论文 553 对）、{Y['1080']['partners']} 对伴侣（论文 34 对）。朋友里有 {num(100 * R['friendsCross']['1080'][0] / Y['1080']['friends'], 1)}% 跨了模型，论文是 81.7%。照论文的办法和随机打乱的关系网比较，三个年末的朋友和伴侣都在随机范围内，看不出居民偏爱同模型的人。</p>

<h2>福利和孩子</h2>
<p>从第 1 年末到第 3 年末，全镇平均福利降了 {num(-fall, 1)} 分，其中 {num(grown - fall, 1)} 分是因为后来出生的孩子也算进了平均，他们的分数低得多。创始居民自己只降了 {num(-grown, 1)} 分，论文是升 0.4 分。</p>
{people}
<p>创始居民的升降取决于看哪天：如果比较年末最后 30 天的平均，他们升了 {num(month[1] - month[0], 1)} 分。所以更稳妥的说法是，创始居民的福利三年里基本没变。</p>

<h2>九次重大事件</h2>
<p>事件日子由随机种子决定，与论文完全相同。只有两次原料断供让全镇福利大跌，其余七次的变化都不到 1 分。</p>
{events}

<h2>两次原料断供</h2>
<p>断供期间，开工的人共用一份有限的原料，做饭和提供服务都要用它。两次下跌里，吃饭一项各占 {num(-100 * S1['parts'][1] / loss(S1))}% 和 {num(-100 * S2['parts'][1] / loss(S2))}%，论文是 83% 和 76%。避开重大事件，拿任意相邻两段 14 天相比，福利最多只跌 {num(R['ordinary']['biggest'], 1)} 分，所以这两次明显不寻常。</p>
{parts}
<p>论文里第二次跌得略浅，之后没有完全恢复。这次相反：第二次跌得略深，但之后 14 天比断供前还高 {num(S2['town'][2] - S2['town'][0], 1)} 分。</p>
<h2>断供时谁跌得更多</h2>
<p>论文发现，断供前一天没有净资产的人，两次都多跌约 1 分。这次第一次多跌 {num(S1['excess'], 1)} 分，第二次却少跌 {num(-S2['excess'], 1)} 分，主要因为他们那次吃饭少得没那么多。</p>
{who}
<p>换个日期分组，结果也会变。第一次按前 7 天分组，差距几乎消失。第二次无论按哪天分组，都是没有净资产的人跌得更少。论文第二次按前 7 天和前 14 天分组时也是如此。所以两边都不能说没有净资产的人在断供里一定更吃亏。</p>
{lags}
<p class="quiet lead">数值是没有净资产的人比其他人多跌几分，负数表示跌得更少。</p>

<h2>亏损以后换不换工作</h2>
<p>这一节看的是：居民做同一份自营工作连亏两天后，第三天又选自营时换不换。“更好的选择”指选项里有另一份工作，预计毛利更高，其他六项都不更差。</p>
{work}
<p>按全部情况算，Ministral 守着更差旧工作的比例低于 Llama。只看确实有更好选择的时候，Ministral 有 {num(jobs['Ministral']['keep'])}% 不换，远高于 Llama 的 {num(jobs['Llama']['keep'])}%。次序反转的原因也和论文一样：Llama 的居民遇到更好选择的机会多得多。</p>

<h2>第 1,080 天的五个模型</h2>
<p>Ministral 朋友最少、福利却最高，和论文一样。组内贫富差距则不同：这次 Llama 组最大，论文里它最小。</p>
{last}

<h2>读这份报告要注意</h2>
<ul>
<li>模型的回答每次都不同，一次运行和一次运行之间本来就会有出入。不能据此判断哪个模型更好，也分不清差别来自随机还是来自下面这些不同之处。</li>
<li>GLM 和 Qwen 的接口与原项目不同。原配置只用 Featherless，这次先用硅基流动的免费接口，限流时再转 Featherless。全程 GLM 有 {num(100 * free['GLM'])}%、Qwen 有 {num(100 * free['Qwen'])}% 的回答来自硅基流动。同名模型在两家的回答可能不完全一样。</li>
<li>有两题因为连续无效回答，由我们移出旧回答后重问：第 107 天 12 号居民 1 轮，第 249 天 83 号居民 10 轮，都是买菜题。</li>
<li>从第 263 天起，连续问不到有效回答的题会跳过，不再停机。这条规则只用过一次：第 960 天 90 号居民的上班题，按“不选”处理。另有 {len(lost) - 1} 次社交题连续 8 次格式不对，按原程序自己的规则记为未执行。</li>
<li>换工作一节是我们按论文文字写的算法，没有下载原作者的分析脚本核对。总次数与论文接近（{num(jobs['All']['H'])} 对 15,656），但细节可能有出入。</li>
<li>没有对照的内容：论文附录里关于跳过买菜、超预算加购、失约等决策指标，以及居民问卷。</li>
<li>全程共有 {num(asked['total'])} 次模型请求（论文 585,182 次），其中 {num(wrong)} 次出错后重问，{num(limited)} 次是因为限流。账上记了 {num(cost['ok'] + cost['fee'], 1)} 元，上限是 5,000 元：正常回答约 {num(cost['ok'], 1)} 元，按标价估算；出错请求约 {num(cost['fee'], 1)} 元，按最高价预留，实际不一定扣费。</li>
</ul>
<p class="quiet lead">论文指《What Aggregate Trends Conceal in a Generative Agent Society》，数值取自表 1 至表 11、表 15、表 16 和 4.2 至 5.2 节。净资产是现金加上工具的剩余价值和房产，减去贷款和欠租。福利由睡眠、吃饭、现金、心情和朋友、空闲时间、技能六项各占六分之一组成。{time.strftime("%Y 年 %-m 月 %-d 日")}生成。</p>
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
    one("gini", "财富基尼系数", "越接近 1，贫富差距越大", s.town.gini, v => num(v, 2), {{ zero: true, paper: s.paper.gini }}),
    one("top", "最富十人占全镇财富", "百分比", s.town.top, v => num(v, 1), {{ zero: true, paper: s.paper.top }}),
    {{ id: "happy", title: "平均福利", sub: "满分 100 分，空心点是论文的全镇数值", lines: [{{ name: "全镇", color: "var(--c1)", values: s.town.happy }}, {{ name: "创始居民", color: "var(--c2)", values: s.town.founders }}], fmt: v => num(v, 1), paper: s.paper.happy }},
    one("ties", "朋友关系", "对数", s.town.ties, v => num(v), {{ zero: true, paper: s.paper.ties }}),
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
out = f.HERE / "全程对照报告.html"
out.write_text(page, "utf8")
print(out, len(page))
text = re.sub(r"<style>.*?</style>|<script>.*?</script>", "", page, flags=re.S)
text = re.sub(r"</td>|</th>", " | ", text)
print(re.sub(r"\n\s*\n+", "\n", re.sub(r"<[^>]+>", "", text.replace("</tr>", "\n"))))
