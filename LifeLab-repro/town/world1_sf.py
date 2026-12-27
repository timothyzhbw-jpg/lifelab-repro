"""World 1 with SiliconFlow first and Featherless as overflow for Qwen and GLM.

Every physical request keeps its own row in `calls`. The first try of a window uses
the window key, later tries use /net/N, exactly like the original meter. On replay
the stored digest tells which service answered, so no request is sent twice.
OpenRouter models keep their provider, with a limit on how long a stuck reply may hang.
"""

import argparse
import http.client
import json
import math
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from types import SimpleNamespace
from unittest.mock import patch

from . import (
    launch21,
    launch27,
    meter21,
    policy,
    replay35,
    routes16,
    screen16,
    server,
    watch27,
    world1,
)
from .v49c import transport as paced
from .v49c.limits import DETAILS, QWEN
from .v49e import feather
from .v49f import transport as wire
from .v49j import glm

SERVICE = "SiliconFlow"
# Free endpoints only. Paid "Pro/" variants must never be added here.
FREE = (QWEN, launch27.GLM)
# Models listed here would never go to Featherless and would wait instead.
FREE_ONLY = ()
STRAY_TOKENS = 32
STRAY_LIMIT = 5
# OpenRouter answers within about 3 seconds or hangs for 120, sending blanks that
# keep the ordinary 90 second timeout from firing. Doubles on each repeat.
PATIENCE = 15
PATIENCE_LIMIT = 150
DEADLINE = ContextVar("reply_deadline", default=None)
WINDOW = 60
ORIGIN = "https://api.siliconflow.cn"
RPM, TPM = 1000, 50000
SHARE = 0.9
COOLDOWN = 30
QUOTA_PAUSE = 1800
QUOTA = {"HTTP 402", "HTTP 403"}
WAIT_LIMIT = 300


def folder_for(days):
    return world1.ROOT / f"runs/world1_overflow_{days}d"


def free_route(route):
    result = dict(route, service=SERVICE, input=0, output=0, currency="CNY")
    result.pop("provider", None)
    return result


def guess_tokens(body):
    # Deliberately high for Chinese text. The real count replaces it on receipt.
    return sum(len(m["content"]) for m in body["messages"]) + 64


class Gate:
    """Per-model sliding minute. Used only while holding the meter lock."""

    def __init__(self):
        self.sent = deque()
        self.closed_until = 0.0
        self.reason = ""

    def trim(self, now):
        while self.sent and self.sent[0][0] <= now - WINDOW:
            self.sent.popleft()

    def delay(self, tokens, now):
        """Seconds until this request fits, 0 when it can go now."""
        self.trim(now)
        wait = max(0.0, self.closed_until - now)
        used = sum(n for _, n in self.sent)
        count = len(self.sent)
        for at, n in self.sent:
            if used + tokens <= TPM * SHARE and count < RPM * SHARE:
                break
            used -= n
            count -= 1
            wait = max(wait, at + WINDOW - now)
        return wait

    def open(self, tokens, now):
        entry = [now, tokens]
        self.sent.append(entry)
        return entry

    def close(self, seconds, now, reason):
        self.closed_until = max(self.closed_until, now + seconds)
        self.reason = reason


def options(route, messages):
    """Every route one window may use, keyed by the digest each would record."""
    if route["model"] not in FREE:
        body = routes16.payload(route, messages)
        return {policy.fingerprint(body): (route, body)}
    if route["service"] != feather.SERVICE:
        raise ValueError("Qwen 与 GLM 的后备渠道应为 Featherless")
    result = {}
    for item in (free_route(route), route):
        body = routes16.payload(item, messages)
        result[policy.fingerprint(body)] = item, body
    if len(result) != 2:
        raise ValueError("两个渠道的请求摘要无法区分")
    return result


def load(response):
    """json.load with a limit on the whole reply, where dispatch has set one."""
    end = DEADLINE.get()
    if end is None:
        return json.load(response)
    parts = []
    while part := response.read1(65536):
        parts.append(part)
        if time.monotonic() > end:
            raise TimeoutError
    if response.length:
        raise http.client.IncompleteRead(b"", response.length)
    return json.loads(b"".join(parts))


def unwrap(answer):
    """Turn a gateway failure delivered with status 200 into that failure.

    OpenRouter waits 120 seconds for a stuck upstream, then sends status 200 with
    only {"error": {"code": 504}}. It holds no answer, so it gets the retry that a
    plain 504 already gets. Any other odd reply still stops the experiment.
    """
    if not isinstance(answer, dict) or "choices" in answer:
        return
    error = answer.get("error")
    code = error.get("code") if isinstance(error, dict) else None
    if type(code) is int and code in routes16.RETRY_HTTP:
        raise urllib.error.HTTPError("", code, "status 200 envelope", {}, None)


def outline(answer):
    """What an unverified reply looked like, without any of its text."""
    if not isinstance(answer, dict):
        return type(answer).__name__
    choices = answer.get("choices")
    first = choices[0] if isinstance(choices, list) and choices else {}
    error = answer.get("error") or (isinstance(first, dict) and first.get("error"))
    return {
        "keys": sorted(answer),
        "model": answer.get("model"),
        "provider": answer.get("provider"),
        "finish": first.get("finish_reason") if isinstance(first, dict) else None,
        "code": error.get("code") if isinstance(error, dict) else None,
    }


def reasoned(call):
    return bool(
        call.get("thinking_observed")
        or call.get("reasoning_tokens")
        or call.get("redacted")
    )


def stray_tag(call):
    """A short Qwen reply from Featherless with a bare think tag and no reasoning.

    routes16.normalize already withheld its text, so it is thrown away and the same
    question is asked again. Anything longer, or with reasoning reported, stops the
    experiment as before.
    """
    return bool(
        call.get("redacted")
        and call.get("model") == QWEN
        and call.get("provider") == feather.SERVICE
        and not call.get("error")
        and not call.get("reasoning_tokens")
        and call.get("finish") == "stop"
        and call["output"] <= STRAY_TOKENS
    )


def must_stop(call):
    """On arrival these stop the run, so that a person looks before it goes on."""
    return bool(call.get("halt") or (reasoned(call) and not stray_tag(call)))


def passed_over(call):
    """A settled receipt that can never supply an answer.

    One that stopped the run is passed over only after the operator restarts, with
    the key fixed, the balance topped up or the reply looked at. The window then
    moves on to its next attempt. The receipt and its fee are kept.
    """
    return bool(call.get("quotaSF") or call.get("halt") or reasoned(call))


def post_free(route, body, key):
    if (
        route["service"] != SERVICE
        or route["model"] not in FREE
        or route["thinking"] is not False
        or body.get("model") != route["model"]
        or "max_tokens" in body
        or body != routes16.payload(route, body["messages"])
    ):
        raise ValueError("硅基流动请求与登记的免费模型不符")
    return wire.post(route, body, key)


def tidy(call):
    """Mark the service, and turn an exhausted quota into an ordinary fallback."""
    call["provider"] = SERVICE
    if call.get("error") in QUOTA:
        call["halt"] = False
        call["quotaSF"] = True
    return call


def restore(meter):
    """Rebuild both services' pauses from their own latest receipts after a restart."""
    wall, now = time.time(), time.monotonic()
    meter.gates = {model: Gate() for model in FREE}
    if meter.offline:
        return
    for model, gate in meter.gates.items():
        paid_seen = False
        rows = meter.db.execute(
            "SELECT started,elapsed,reply FROM calls WHERE model=? "
            "ORDER BY started+elapsed DESC, rowid DESC",
            (model,),
        )
        for started, elapsed, blob in rows:
            age = wall - started - elapsed
            if paid_seen and age > QUOTA_PAUSE:
                break
            call = server.unpack(blob)
            if call.get("provider") != SERVICE:
                if not paid_seen:
                    paid_seen = True
                    pace = paced.Pace.for_model(model)
                    # A halt was handled by the operator before this restart.
                    if not call.get("halt"):
                        pace.restore((started, elapsed, blob), wall, now)
                    meter.paces[model] = pace
                continue
            if call.get("quotaSF"):
                gate.close(QUOTA_PAUSE - age, now, call["error"])
            elif call.get("error"):
                after = call.get("limit49c", {}).get("retryAfter", 0)
                gate.close(max(COOLDOWN, after) - age, now, call["error"])
            if wall - started < WINDOW:
                tokens = call.get("input", 0) + call.get("output", 0)
                gate.sent.appendleft([now - (wall - started), tokens])


@contextmanager
def protocol(send, wait=0):
    original = paced.PacedMeter.__call__
    original_init = paced.PacedMeter.__init__
    original_charge = screen16.charge
    original_normalize = routes16.normalize

    def normalize(route, answer):
        unwrap(answer)
        try:
            return original_normalize(route, answer)
        except (IndexError, KeyError, TypeError, ValueError, AttributeError):
            watch27.log(f"{route['model']} 响应未通过核验 {outline(answer)}")
            raise

    def charge(route, call, exchange, reserve=routes16.estimate):
        # urllib raises URLError only while connecting or sending, so the provider
        # never got a complete request. Timeouts and lost replies stay reserved.
        if call.get("error") == "URLError" and not call.get("halt"):
            return 0.0
        return original_charge(route, call, exchange, reserve)

    def initialize(meter, *args, **kwargs):
        original_init(meter, *args, **kwargs)
        restore(meter)

    def admit(meter, key, model, digest, body, deadline):
        """Reserve one free request, or return None when Featherless should take it."""
        gate = meter.gates[model]
        tokens = guess_tokens(body)
        while True:
            if meter.stop.is_set():
                raise ValueError(meter.error)
            if (meter.folder / "PAUSE").exists():
                meter.fail("已暂停派发，保留全部回执")
            now = time.monotonic()
            delay = gate.delay(tokens, now)
            if delay <= 0 or (meter.offline and model in FREE_ONLY):
                break
            # While Featherless itself is cooling down, take whichever reopens first.
            paid_at = max(now, meter.paces[model].blocked_until)
            if meter.offline or now + delay > max(deadline, paid_at):
                return None
            meter.changed.wait(timeout=min(1, delay))
        with meter.db:
            meter.db.execute(
                "INSERT INTO calls VALUES(?,?,?,?,NULL,?,NULL)",
                (key, model, digest, 0.0, time.time()),
            )
        return gate.open(tokens, now)

    def transmit(meter, key, model, route, body, entry):
        details = {"dimension": "unknown", "retryAfter": 0}
        token = DETAILS.set(details)
        start = time.monotonic()
        try:
            call = tidy(send(route, body))
        except Exception:  # noqa: BLE001 - an unconfirmed send must never be repeated
            meter.error = "请求意外中断，核对在途记录"
            meter.stop.set()
            raise ValueError(meter.error) from None
        finally:
            DETAILS.reset(token)
        now = time.monotonic()
        error = call.get("error")
        if error == "HTTP 429":
            call["limit49c"] = details
        fee = screen16.charge(route, call, meter.exchange, meter21.reserve)
        with meter.changed:
            gate = meter.gates[model]
            if not error:
                entry[1] = call["input"] + call["output"]
            elif call.get("quotaSF"):
                gate.close(QUOTA_PAUSE, now, error)
            else:
                gate.close(max(COOLDOWN, details["retryAfter"]), now, error)
                if error == "HTTP 429":
                    entry[1] = 0  # rejected, so no tokens were used
            with meter.db:
                meter.db.execute(
                    "UPDATE calls SET fee=?,reply=?,elapsed=? WHERE k=?",
                    (fee, server.pack(call), now - start, key),
                )
            meter.spent += fee
            if call.get("halt"):
                # Stop under the same lock, before a waiting thread can turn to
                # the paid service. meter.result reports this same reason.
                meter.error = meter.error or "已停机，请核对服务或路由。原因 " + error
                meter.stop.set()
            meter.changed.notify_all()
            if error and not call.get("halt") and not meter.offline:
                then = "稍后重试" if model in FREE_ONLY else "暂转 Featherless"
                watch27.log(f"硅基流动 {model} {error}，{then}")
        return call

    def dispatch(meter, key, model, messages):
        paid = meter.route_for(key, model, messages)
        choices = options(paid, messages)
        *first, (paid_digest, (_, paid_body)) = choices.items()
        free_digest, (free, free_body) = first[0] if first else (None, (None, None))
        hold = meter21.reserve(paid, meter.exchange)
        # One allowance for the whole window. After a free failure it is spent.
        # A free-only model has no such allowance, so it is never handed over.
        deadline = math.inf if model in FREE_ONLY else time.monotonic() + wait
        retry = strays = 0
        while True:
            attempt = key if retry == 0 else f"{key}/net/{retry}"
            with meter.lock:
                hit = meter.db.execute(
                    "SELECT model,digest,reply FROM calls WHERE k=?", (attempt,)
                ).fetchone()
                if hit:
                    if hit[0] != model or hit[1] not in choices or hit[2] is None:
                        meter.fail("请求变更或回执缺失 " + attempt)
                    route = choices[hit[1]][0]
                    call = server.unpack(hit[2])
                else:
                    entry = free and admit(
                        meter, attempt, model, free_digest, free_body, deadline
                    )
                    route = free if entry else paid
                    if route is paid and model in FREE_ONLY:
                        meter.fail("只用硅基流动的模型不得转到付费服务")
                    if not entry:
                        meter.reserve_attempt(attempt, model, paid_digest, hold)
            if not hit:
                if entry:
                    call = transmit(meter, attempt, model, free, free_body, entry)
                else:
                    end = None
                    if paid["service"] == "OpenRouter":
                        end = time.monotonic() + min(PATIENCE_LIMIT, PATIENCE * 2**retry)
                    token = DEADLINE.set(end)
                    try:
                        call = meter.transmit(attempt, model, paid, paid_body, hold)
                    finally:
                        DEADLINE.reset(token)
            if route is free and call.get("error") and model not in FREE_ONLY:
                deadline = 0
            strays += stray_tag(call)
            if strays > STRAY_LIMIT:
                with meter.lock:
                    meter.fail("同一窗口反复出现推理标记，暂停实验")
            if passed_over(call) and (hit or not must_stop(call)):
                retry += 1
                continue
            try:
                with meter.lock:
                    return meter.result(route, call)
            except ConnectionError as exc:
                if str(exc) not in watch27.TRANSIENT:
                    meter.fail("无法确认的传输异常，停止结算")
                retry += 1

    def verify(receipts, key, model, messages):
        """replay35.Receipts check for windows that may mix services or pass one over."""
        choices = options(receipts.router.route_for(key, model, messages), messages)
        retry = 0
        while True:
            attempt = f"{key}/net/{retry}" if retry else key
            if attempt in receipts.used:
                raise ValueError(f"重复使用同一请求 {attempt}")
            if attempt not in receipts.calls:
                raise ValueError(f"缺少请求 {attempt}")
            receipts.used.add(attempt)
            receipts.retries += bool(retry)
            bound, digest, fee, blob = receipts.calls[attempt]
            if bound != model or digest not in choices:
                raise ValueError(f"请求模型或载荷指纹不符 {attempt}")
            if blob is None or fee is None:
                raise ValueError(f"已结算日缺少回执或费用 {attempt}")
            route, call = choices[digest][0], server.unpack(blob)
            skip = passed_over(call)
            if not skip:
                screen16.audit_call(route, call, input_limit=route["input_reserve"])
            charge = screen16.charge(
                route, call, receipts.router.exchange, meter21.reserve
            )
            if not math.isclose(charge, fee, rel_tol=0, abs_tol=1e-12):
                raise ValueError(f"回执与计费金额不符 {attempt}")
            error = call.get("error")
            if error and not skip and error not in watch27.TRANSIENT:
                raise ValueError(f"不可重试的传输错误 {attempt}")
            receipts.models[model] += 1
            receipts.phases["/".join(key.split("/")[3:-1])] += 1
            if error or skip:
                retry += 1
                continue
            cut = call.get("finish") == "length" or call.get("refusal")
            raw = None if cut else call.get("raw")
            receipts.verified[key] = model, digest, raw
            return raw

    with (
        patch.object(paced.PacedMeter, "__init__", initialize),
        patch.object(paced.PacedMeter, "__call__", dispatch),
        patch.object(replay35.Receipts, "__call__", verify),
        patch.object(screen16, "charge", charge),
        patch.object(routes16, "normalize", normalize),
        patch.object(wire, "json", SimpleNamespace(load=load, dumps=json.dumps)),
    ):
        yield


def registration(budget_cny, days, wait=0):
    if type(wait) is not int or not 0 <= wait <= WAIT_LIMIT:
        raise ValueError(f"等待秒数须在 0 至 {WAIT_LIMIT} 之间")
    spec = world1.registration(budget_cny, days)
    spec["stage"] = folder_for(days).name
    spec["siliconFirst"] = {
        "models": list(FREE),
        "order": [SERVICE, feather.SERVICE],
        "freeOnly": list(FREE_ONLY),
        "strayThinkTag": {
            "applies": [QWEN, feather.SERVICE],
            "rule": "discard and ask again, never used as an answer",
            "maxOutputTokens": STRAY_TOKENS,
            "maxPerWindow": STRAY_LIMIT,
            "otherwise": "stop",
        },
        "openRouterPatienceSeconds": [PATIENCE, PATIENCE_LIMIT],
        "status200Errors": "retried like the same HTTP code, never used as an answer",
        "limits": {"RPM": RPM, "TPM": TPM, "share": SHARE},
        "cooldownSeconds": COOLDOWN,
        "quotaPauseSeconds": QUOTA_PAUSE,
        "waitSeconds": wait,
        "note": "provider may differ between windows; see provider in each receipt",
    }
    return spec


def sealed_budget(folder, budget):
    """The limit in the sealed registration, which a later approval may differ from."""
    manifest = folder / "manifest.json"
    if manifest.exists():
        return json.loads(manifest.read_bytes())["budgetCNY"]["limit"]
    return budget


def approve(folder, budget):
    """Keep a dated record of every limit the operator typed for this ledger."""
    with (folder / "approvals.jsonl").open("a", encoding="utf8") as stream:
        row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "budgetCNY": budget}
        print(json.dumps(row), file=stream)
    return patch.object(world1, "remaining", lambda spec: budget)


def pause_after(folder, hours):
    """Ask for the ordinary safe pause once the time is up."""

    def stop():
        watch27.log(f"已运行 {hours} 小时，安全暂停")
        (folder / "PAUSE").touch()

    timer = threading.Timer(hours * 3600, stop)
    timer.daemon = True
    timer.start()
    return timer


def rehearse(spec):
    """One offline day in which every fifth free request is rate limited."""
    seen = []

    def send(route, body):
        seen.append(route["model"])
        if len(seen) % 5 == 0:
            return {"error": "HTTP 429", "halt": False}
        return world1.simulate(route, body)

    with protocol(send):
        world1.rehearse(spec)
    if set(seen) != set(FREE):
        raise ValueError("离线演练没有经过硅基流动")


def fetch(url, token):
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    try:
        with urllib.request.build_opener(routes16.NoRedirect()).open(
            request, timeout=15
        ) as result:
            return json.load(result)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise ValueError(f"HTTP {exc.code}") from None
    except (OSError, ValueError):
        raise ValueError("无法连接或响应格式异常") from None


def check_silicon(token):
    listed = {row["id"] for row in fetch(ORIGIN + "/v1/models", token)["data"]}
    missing = [m for m in FREE if m not in listed]
    if missing:
        raise ValueError("模型不可用 " + "、".join(missing))
    return "两个免费模型均可用"


def check_router(token):
    data = fetch("https://openrouter.ai/api/v1/key", token)["data"]
    left = data.get("limit_remaining")
    if left is not None and left <= 0:
        raise ValueError("密钥额度已用完")
    return "密钥有效，" + ("未设密钥额度" if left is None else f"密钥剩余额度 {left} 美元")


def check_feather(token):
    feather.catalog()
    glm.catalog()
    balance = feather.account(token)
    meta = feather.metadata(feather.PLAN_PATH, token)
    units = feather.metadata(feather.MODEL_PATH)["concurrency_cost"]
    if meta["concurrency"] < 20 * (units + 1) or (meta.get("max_model_size") or 9) < 9:
        raise ValueError("Featherless 容量不足")
    return f"按量付费账户可用，余额 {balance} 美元"


def check():
    """Account lookups only. Never sends an inference request or prints a key."""
    good = True
    with feather.endpoint():
        for service, probe in (
            (SERVICE, check_silicon),
            (feather.SERVICE, check_feather),
            ("OpenRouter", check_router),
        ):
            try:
                token = (
                    feather.key()
                    if service == feather.SERVICE
                    else routes16.credentials({service})[service]
                )
                print("通过", service, probe(token), flush=True)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                good = False
                print("未通过", service, exc, flush=True)
    return good


def main():
    args = argparse.ArgumentParser(description=__doc__)
    mode = args.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="只核对密钥和账户，不发推理请求")
    mode.add_argument("--start", action="store_true", help="使用真实 API，可能产生费用")
    mode.add_argument("--export", action="store_true", help="导出逐日指标，不调用 API")
    args.add_argument("--budget-cny", type=float, default=0, help="累计估算上限（元）")
    args.add_argument("--days", type=int, default=1, help="目标总天数，1 到 1080")
    args.add_argument("--wait", type=int, default=0, help="限流时最多等硅基流动几秒，再转 Featherless")
    args.add_argument("--hours", type=float, default=0, help="运行满几小时后安全暂停，0 为不限")
    options = args.parse_args()
    if options.check:
        raise SystemExit(0 if check() else 1)
    folder = folder_for(options.days)
    with patch.object(world1, "FOLDER", folder):
        if options.export:
            world1.export_metrics()
            return
        if options.start and not (
            math.isfinite(options.budget_cny) and options.budget_cny > 0
        ):
            args.error("正式实验必须显式指定正数 --budget-cny")
        if not (math.isfinite(options.hours) and options.hours >= 0):
            args.error("--hours 必须是非负数")
        limit = sealed_budget(folder, options.budget_cny) if options.start else 0.0
        spec = registration(limit, options.days, options.wait)
        rehearse(spec)
        if not options.start:
            return
        with launch21.exclusive(folder):
            if (folder / "PAUSE").exists() or (folder / "summary.json").exists():
                raise ValueError("已暂停或完成")
            if not check():
                raise ValueError("账户核对未通过，未发送推理请求")
            token = routes16.credentials({SERVICE})[SERVICE]
            world1.seal(spec)
            timer = pause_after(folder, options.hours) if options.hours else None
            try:
                with (
                    approve(folder, options.budget_cny),
                    protocol(lambda route, body: post_free(route, body, token), options.wait),
                ):
                    world1.run(folder, spec, spec["days"])
            finally:
                if timer:
                    timer.cancel()


if __name__ == "__main__":
    main()
