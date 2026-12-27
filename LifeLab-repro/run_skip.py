"""续跑 World 1，遇到出错的请求或题目就跳过，不停机。用户 2026-12-26 要求。

用法与 python -m town.world1_sf 相同。town/ 不改，规则只在本进程内生效：
- 服务商报错（如 HTTP 400）、返回异常或连接中断：保留回执和费用，当场重问同一题。
- 同一问法连续被拒 REFUSALS 次：如果同一模型还在正常回答别的题，
  或者这道题已经问了 PATIENCE 秒，这次就算没有取得回答，换下一次作答。
  密钥被拒和余额用完不算在内，问题不在题目。取得的回答一律照用，不会因为之前被拒过而丢掉。
- 上班、买菜题连续 8 次无效：这一题按“不选”处理，记为技术未执行，不替居民编答案。
- 加购题连续 8 次无效：按“不加购”处理，已选的食材照常结算。
- 交易确认、社交题、邀约页里有截断或拒答：和格式错误一样，记为技术未执行。
- 跳过太多时原程序会停机，这里改为写进 guard38.jsonl。
- Featherless 余额用完：不充值，Qwen 和 GLM 只用硅基流动。
- Featherless 出错后，出错的模型歇 REST 秒，这段时间优先等硅基流动，免得出错请求的预留费占满预算。
  硅基流动自己限流时马上改回 Featherless。
仍会停下：密钥被拒、OpenRouter 余额用完、到达预算上限、账本或结算核对不符。
每次跳过的题写进实验文件夹的 skips.jsonl。
"""

import json
import math
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from functools import wraps
from unittest.mock import patch

from town import (
    audit30,
    confirm33,
    feedback30,
    guard38,
    launch21,
    launch28,
    menu41,
    policy,
    replay35,
    server,
    watch27,
    world1,
    world1_sf,
)
from town.v45 import choice
from town.v49b import invitations
from town.v49c.transport import PacedMeter
from town.v49j.concurrency import FeatherPace

REFUSED = {"HTTP 401", "HTTP 402", "HTTP 403"}  # asking again cannot help
ACCOUNT = ("HTTP 401", "HTTP 402")  # about the key or the balance, never about a question
NO_CREDIT = "没有可用额度"
MISSED = "questionMiss"
NO_ANSWER = "多次提问都没有取得有效回答"
REST = 300  # seconds
REFUSALS = 4
PATIENCE = 600  # seconds. After so long a refused question is given up in any case.
TURN = threading.local()  # the question that this thread is asking or checking
LOCK = threading.Lock()


def record(folder, key, reason):
    """Note a skipped question once, although a restart may come past it again."""
    path = folder / "skips.jsonl"
    row = {"k": key, "reason": reason, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with LOCK:
        text = path.read_text("utf8", errors="replace") if path.exists() else ""
        if f'"k": "{key}"' in text:
            return
        with path.open("a", encoding="utf8") as stream:
            torn = "\n" if text and not text.endswith("\n") else ""  # cut off by a power loss
            print(torn + json.dumps(row, ensure_ascii=False), file=stream)
    watch27.log(f"{key} {reason}，跳过这一题，继续")


def record_social(folder, log):
    """Note the other choices of a settled day that were not carried out for technical reasons."""
    for key, row in log.items():
        for field in confirm33.missed_fields(row):
            if field not in ("pick", "extra"):  # these are noted when they are skipped
                record(folder, f"{key}/{field}", NO_ANSWER + "，记为技术未执行")


def question_skipper(folder):
    ask = launch28.StrictSession.request

    @wraps(ask)
    def request(self, route, messages, budget):
        try:
            return ask(self, route, messages, budget)
        except ValueError as exc:
            key = self.context.key
            if str(exc) != f"{key} 连续无效回答，保留日初存档，不替居民选择":
                raise
        view, choices, allowed = self.context.validation
        (code,) = [code for code, pick in view.mapping.items() if pick == "pass"]
        answer = launch28.normalize(
            view, policy.encode({"pick": code}), choices, allowed, typed_codes=self.typed_codes
        )
        self.context.validation_result = {
            "answerNumber": launch28.MAX_ANSWERS,
            "emptyFieldsOmitted": False,
            MISSED: "pick",
        }
        record(folder, key, NO_ANSWER + "，按不选处理")
        return answer

    return patch.object(launch28.StrictSession, "request", request)


def service_skipper(folder):
    ask = choice.SplitSession.send_menu

    @wraps(ask)
    def send_menu(self, key, route, messages):
        try:
            return ask(self, key, route, messages)
        except ValueError as exc:
            base = self.context.key
            if str(exc) != f"{base} 服务回答连续无效，保留购粮回执，未结算":
                raise
        service = self.context.menu41["service45"]
        service.update(choice=choice.DECLINE, missed=True)
        record(folder, base + "/service", NO_ANSWER + "，按不加购处理")
        return service["draft"]

    return patch.object(choice.SplitSession, "send_menu", send_menu)


def missed_fields():
    """Let the program's own record of unexecuted choices include skipped questions."""
    known = menu41.missed_fields

    def missed(row):
        fields = known(row)
        if MISSED in row:
            fields.append(row[MISSED])
        if row.get("menu41", {}).get("service45", {}).get("missed"):
            fields.append("extra")
        return fields

    return patch.object(menu41, "missed_fields", missed)


def told():
    """The next day's prompt must not say that the resident chose what was in fact skipped."""
    tell = feedback30.supplement

    def supplement(w, p, choice, detail):
        tell(w, p, choice, detail)
        if "pick" in choice.get("技术未执行", ()):
            detail.update(意向="本次未取得有效回答", 结果="技术原因未执行")

    return patch.object(feedback30, "supplement", supplement)


def counted():
    """Do not count a skipped question as one the resident declined."""
    count = launch21.count_decision

    def count_decision(counts, record):
        declined = counts["主动放弃"]
        count(counts, record)
        if MISSED in record:
            counts["主动放弃"] = declined

    return patch.object(launch21, "count_decision", count_decision)


def lenient(module, folder=None):
    """Turn a stop for too many unexecuted choices into a warning."""
    check = module.check_frequency

    def check_frequency(db, arm, day, *rest):
        if folder:
            record_social(folder, rest[-1])
        try:
            return check(db, arm, day, *rest)
        except ValueError as exc:
            if "多次" not in str(exc) and "比例过高" not in str(exc):
                raise
            watch27.log(f"第 {day} 天 {exc}，只记录，不停机")
            return [{"world": arm, "day": day, "warning": str(exc)}]

    return patch.object(module, "check_frequency", check_frequency)


def must_stop(call):
    """Other errors that used to stop the run on arrival are kept and asked again at once."""
    if call.get("halt") and call["error"] in REFUSED:
        return True
    if call.get("halt"):
        watch27.log(f"{call['error']}，跳过这次请求，重问同一题")
    return False


def tidy(call, original=world1_sf.tidy):
    """A refusal by SiliconFlow is passed over there and then, and Featherless takes the question."""
    original(call)
    if call.get("halt"):
        watch27.log(f"硅基流动 {call['error']}，跳过这次请求，重问同一题")
        call.update(halt=False, refusedSF=True)
        if call["error"] == "HTTP 401":
            call["quotaSF"] = True  # leaves the free service alone for half an hour
    return call


def passed_over(call, original=world1_sf.passed_over):
    """Also covers errors that the program has no name for, such as a broken TLS record.

    dispatch and verify read each receipt of a question once and in order, so this is
    also where refusals of one question are counted. Only a refusal may end the question.
    An answer is always used, or a restart would drop one that the day already rests on.
    """
    error = call.get("error")
    over = original(call) or error not in (None, *watch27.TRANSIENT)
    turn = getattr(TURN, "now", None)
    if turn:
        refusal = error not in ACCOUNT and bool(
            call.get("halt") or call.get("refusedSF") or (over and world1_sf.reasoned(call))
        )
        turn.seen += 1
        turn.refused += refusal
        if refusal and turn.meter and turn.refused >= REFUSALS and turn.hopeless():
            raise GivenUp
    return over


class GivenUp(Exception):
    pass


class Turn:
    """One question and what has come back for it so far."""

    def __init__(self, key, model, meter=None):
        self.key, self.model, self.meter = key, model, meter
        self.seen = self.refused = 0

    def attempt(self, number):
        return f"{self.key}/net/{number}" if number else self.key

    def hopeless(self):
        """Whether the refusals are about this question and not about the whole model."""
        with self.meter.lock:
            db = self.meter.db
            if db.execute("SELECT 1 FROM calls WHERE k=?", (self.attempt(self.seen),)).fetchone():
                return False  # it was asked again before a restart
            first = self.key.rsplit("/", 1)[0] + "/1"  # when this question was first asked
            row, began = db.execute(
                "SELECT rowid,started FROM calls WHERE k IN (?,?) ORDER BY rowid", (first, self.key)
            ).fetchone()
            others = db.execute(
                "SELECT reply FROM calls WHERE rowid>? AND model=? AND started+elapsed>? "
                "AND reply IS NOT NULL AND k<>? AND k NOT GLOB ?",
                (row - 1000, self.model, began, self.key, self.key + "/net/*"),
            )
            if any(not server.unpack(blob).get("error") for (blob,) in others):
                return True
        return time.time() - began > PATIENCE


def stubborn():
    """Give up one wording of a question that is refused every time, as if its reply was cut off."""
    ask, check, close = PacedMeter.__call__, replay35.Receipts.__call__, world1_sf.Gate.close

    def dispatch(self, key, model, messages):
        TURN.now = Turn(key, model, self)
        try:
            return ask(self, key, model, messages)
        except GivenUp:
            watch27.log(f"{key} 连续被拒 {TURN.now.refused} 次，这次算没有取得回答")
            return None
        finally:
            TURN.now = None

    def verify(self, key, model, messages):
        TURN.now = turn = Turn(key, model)
        try:
            return check(self, key, model, messages)
        except ValueError as exc:
            missing = f"缺少请求 {turn.attempt(turn.seen)}"
            if turn.refused < REFUSALS or str(exc) != missing:
                raise
            self.verified[key] = model, self.calls[turn.attempt(turn.seen - 1)][1], None
            return None
        finally:
            TURN.now = None

    def shut(self, seconds, now, reason):
        """SiliconFlow is closing for this model, so end the rest from Featherless."""
        close(self, seconds, now, reason)
        turn = getattr(TURN, "now", None)
        if turn and turn.meter:
            pace = turn.meter.paces[turn.model]
            pace.rest_until = 0.0
            pace.blocked_until = getattr(pace, "true_block", pace.blocked_until)

    return (
        patch.object(PacedMeter, "__call__", dispatch),
        patch.object(replay35.Receipts, "__call__", verify),
        patch.object(world1_sf.Gate, "close", shut),
    )


def rester():
    """After a costly failure at Featherless, let that model prefer SiliconFlow for a while.

    The program already takes whichever service reopens first, judging Featherless by
    blocked_until. The pacing itself works on the true value, which is put back around it,
    so a question that has turned to Featherless is never held up by the rest.
    """
    take = FeatherPace.received

    @wraps(take)
    def received(self, model, call, now, elapsed):
        self.blocked_until = getattr(self, "true_block", self.blocked_until)
        take(self, model, call, now, elapsed)
        self.true_block = self.blocked_until
        if call.get("error") not in (None, "HTTP 429", "URLError"):  # these two cost nothing
            self.rest_until = now + REST
        self.blocked_until = max(self.true_block, getattr(self, "rest_until", 0.0))

    return patch.object(FeatherPace, "received", received)


def out_of_credit(folder):
    """Whether Featherless refused a request for lack of credit on the day being run."""
    path = folder / "study.sqlite"
    if not path.exists():
        return False
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        day = db.execute("SELECT max(day) FROM frames").fetchone()[0]
        rows = db.execute(
            "SELECT reply FROM calls WHERE k GLOB ? AND fee>0 AND reply IS NOT NULL "
            "AND model IN (?,?)",
            (f"{world1.SEED}/{(day or 0) + 1}/*", *world1_sf.FREE),
        )
        return any(server.unpack(blob).get("error") == "HTTP 402" for (blob,) in rows)


@contextmanager
def skipping(folder, free_only=False):
    """Must be entered inside world1_sf.protocol, whose dispatch and verify it wraps."""
    asking, checking, closing_gate = stubborn()
    with (
        asking,
        checking,
        closing_gate,
        told(),
        counted(),
        question_skipper(folder),
        service_skipper(folder),
        missed_fields(),
        lenient(guard38, folder),
        lenient(audit30),
        rester(),
        patch.object(confirm33, "exhausted_formats", bool),
        patch.object(invitations, "verify_page", lambda *args: None),
        patch.object(world1_sf, "must_stop", must_stop),
        patch.object(world1_sf, "tidy", tidy),
        patch.object(world1_sf, "passed_over", passed_over),
        patch.object(world1_sf, "STRAY_LIMIT", math.inf),
        patch.object(world1_sf, "FREE_ONLY", world1_sf.FREE if free_only else ()),
    ):
        yield


def main():
    """The ordinary start, with the rules above around the paid run only."""
    run, probe = world1.run, world1_sf.check_feather
    empty = []

    def check_feather(token):
        try:
            return probe(token)
        except ValueError as exc:
            if NO_CREDIT not in str(exc):
                raise
            empty.append(True)
            return "余额已用完，不充值，Qwen 和 GLM 只用硅基流动"

    def guarded(folder, spec, days, simulator=None):
        if simulator is not None:
            return run(folder, spec, days, simulator)
        with skipping(folder, bool(empty) or out_of_credit(folder)):
            return run(folder, spec, days)

    with (
        patch.object(world1, "run", guarded),
        patch.object(world1_sf, "check_feather", check_feather),
    ):
        world1_sf.main()


if __name__ == "__main__":
    main()
