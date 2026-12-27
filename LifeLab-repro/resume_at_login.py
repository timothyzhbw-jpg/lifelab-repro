"""登录后从断点续跑 World 1。只续跑已有账本，不新建；条件不符就退出，并写明原因。

由 ~/Library/LaunchAgents/com.lifelab.world1-resume.plist 在登录时运行，一直守到实验停下。
突然断电时已发出但没有回执的请求，先备份账本，再记为超时，由程序照常重新提问。
出错的请求和答不出来的题由 run_skip.py 当场跳过。万一仍然停机，这里核对账本和账户后重启，
用户 2026-12-26 要求一直跑，不停下等批准。反复停在同一处也不退出，只是隔得久一点再试。
只有跑完、有 PAUSE 文件、到达预算上限、账本损坏或对不上，才写明原因后退出。
要让实验停着，请在实验文件夹里放一个 PAUSE 文件。
--dry-run 走完全部核对但不启动实验。
"""

import fcntl
import filecmp
import json
import sqlite3
import subprocess
import sys
import time
from contextlib import closing, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FOLDER = ROOT / "runs" / "world1_overflow_1080d"
NOTES = ROOT / "resume_at_login.log"
BACKUPS = ROOT.parent / "backups"
SEED = "210801"
DAYS = 1080
BUDGET = 5000
FLOOR = 100  # 安装时已结算到的天数，账本少于这个数说明不是原来那本
LANES = 100  # 程序最多同时发出的请求数
FREE = ("Qwen/Qwen3-8B", "THUDM/GLM-4-9B-0414")  # 只有这两个会发给硅基流动
PAUSE = 60  # 秒。在同一处每多停一次，重启前就多等这么久
LONGEST = 600  # 秒。重启前最多等这么久
GAP = 60  # 秒。等网络、账户核对或正在跑的实验时，多久看一次
RUNNER = [sys.executable, "-B", "-X", "utf8", "run_skip.py"]
START = [*RUNNER, "--start", "--days", str(DAYS), "--budget-cny", str(BUDGET)]
# 这两种启动通过或未通过账户核对后就退出了，没有发送请求，要看它之前那次运行
UNSENT = (
    "ValueError: 账户核对未通过，未发送推理请求",
    "ValueError: 存在回执未知的请求，需人工核对，禁止重发",
)
# 这两种启动连账户核对都没到，不影响正在跑或上次那次运行
ASIDE = (
    "BlockingIOError: [Errno 35] Resource temporarily unavailable",
    "ValueError: 已暂停或完成",
)

RUNNING = "实验已在运行"
# 到了预算上限，重启也只会马上再停
LIMIT = ("累计费用与在途预留已到预算保护线", "实际费用超出保护线")


def note(message):
    try:
        with NOTES.open("a", encoding="utf8") as stream:
            print(time.strftime("%Y-%m-%dT%H:%M:%S"), message, file=stream)
    except OSError:
        pass  # a full disk must not end this program


def running(folder):
    with (folder / "writer.lock").open("rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def failure(folder):
    """The error with which the experiment last stopped itself, or None if it was cut off.

    Starts that sent nothing are looked through, so they neither hide an earlier stop
    nor count as one. A traceback without a readable error counts as a stop.
    """
    stopped = before = None
    inside = False
    for line in (folder / "run.log").read_text("utf8", errors="replace").splitlines():
        if line.startswith(("通过 SiliconFlow ", "未通过 SiliconFlow ")):
            before, stopped, inside = stopped, None, False  # a new start took the lock
        elif "Traceback (most recent call last)" in line:
            if not inside:
                earlier = stopped
            stopped, inside = "未知错误", True
        elif inside and line and not line[0].isspace():
            if line in UNSENT:
                stopped = before
            elif line in ASIDE:
                stopped = earlier
            else:
                stopped = line
            inside = False
    return stopped


def cut_off(db):
    """The last settled day, and the requests that never got a receipt."""
    day = db.execute("SELECT max(day) FROM frames").fetchone()[0]
    rows = db.execute(
        "SELECT k,model,fee FROM calls WHERE reply IS NULL ORDER BY rowid"
    ).fetchall()
    return day, rows


@contextmanager
def reading(folder):
    uri = (folder / "study.sqlite").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=30, isolation_level=None)) as db:
        db.execute("BEGIN")  # one consistent view, even while the experiment runs
        yield db


def look(folder):
    with reading(folder) as db:
        return cut_off(db)


def doubtful(day, rows):
    """Why these rows are not simply requests in flight when the power went, or None."""
    if len(rows) > LANES:
        return f"有 {len(rows)} 个请求没有回执，超过同时发出的上限 {LANES}，须人工核对"
    for key, model, fee in rows:
        if key.split("/")[:2] != [SEED, str(day + 1)]:
            return f"没有回执的请求 {key} 不在正在跑的第 {day + 1} 天，须人工核对"
        if fee is None or fee < 0 or (fee == 0 and model not in FREE):
            return f"没有回执的请求 {key} 预留费用异常，须人工核对"
    return None


def back_up(folder):
    target = BACKUPS / time.strftime("login_%Y%m%d-%H%M%S")
    target.mkdir(parents=True)
    for name in ("study.sqlite", "study.sqlite-wal", "manifest.json"):
        source, copy = folder / name, target / name
        if source.exists():
            # -c clones on APFS, so a large ledger costs almost no space.
            subprocess.run(["/bin/cp", "-c", source, copy], check=True)
            if not filecmp.cmp(source, copy, shallow=False):
                raise OSError(f"备份与原账本不一致 {copy}")
    return target


def settle(folder):
    """Book requests cut off by a power loss as timeouts, after a backup.

    The runner then treats them like any lost reply: the reserved fee stays booked
    and the same question goes out again as the next /net/N attempt.
    """
    sys.path.insert(0, str(ROOT))
    from town import server

    with (folder / "writer.lock").open("rb") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        copy = back_up(folder)
        uri = (folder / "study.sqlite").as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True, timeout=30, isolation_level=None)) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA fullfsync=ON")
            db.execute("BEGIN IMMEDIATE")  # an error below closes the ledger unchanged
            day, rows = cut_off(db)
            problem = doubtful(day, rows)
            if problem:
                raise ValueError(problem)
            for key, _, fee in rows:
                call = {"error": "TimeoutError", "interrupted": True}
                if fee == 0:
                    call["provider"] = "SiliconFlow"
                done = db.execute(
                    "UPDATE calls SET reply=?,elapsed=0 WHERE k=? AND reply IS NULL",
                    (server.pack(call), key),
                )
                if done.rowcount != 1:
                    raise ValueError(f"未能补记 {key}")
            db.execute("COMMIT")
    return len(rows), copy


def blocked(folder, ignore_running=False):
    """Why this ledger must not be resumed now, or None."""
    for name in ("study.sqlite", "manifest.json", "run.log", "writer.lock"):
        if not (folder / name).is_file():
            return f"账本不完整，缺少 {name}，不新建实验"
    if (folder / "summary.json").exists():
        return "实验已跑完"
    if (folder / "PAUSE").exists():
        return "存在 PAUSE 文件，保持暂停"
    if not ignore_running and running(folder):
        return RUNNING
    spec = json.loads((folder / "manifest.json").read_bytes())
    if spec["days"] != DAYS or spec["budgetCNY"]["limit"] != BUDGET:
        return "账本登记的天数或预算与启动项不一致"
    stopped = failure(folder) or ""
    if stopped.endswith(LIMIT):
        return f"已到 {BUDGET} 元预算上限，不再续跑"
    with reading(folder) as db:
        if db.execute("PRAGMA integrity_check(1)").fetchone()[0] != "ok":
            return "账本文件已损坏，须人工从备份恢复"
        day, rows = cut_off(db)
        if day is None or day < FLOOR:
            return f"账本只到第 {day} 天，少于第 {FLOOR} 天，不续跑"
    return doubtful(day, rows)


def accounts_ready():
    """Account lookups only. Never sends a question."""
    result = subprocess.run(
        [*RUNNER, "--check"], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True
    )
    return result.returncode == 0


def prepare(folder, dry):
    """Check everything and book lost requests as timeouts. The reason not to start, or None."""
    reason = blocked(folder, dry)
    waiting = False
    while not reason and not accounts_ready():
        if dry:
            return "网络或账户核对没有通过"
        if not waiting:
            note("网络或账户核对没有通过，每分钟再试一次，通过后自动续跑")
        waiting = True
        time.sleep(GAP)
        reason = blocked(folder)
    reason = reason or blocked(folder, dry)
    if reason or dry:
        return reason
    if look(folder)[1]:
        count, copy = settle(folder)
        note(f"{count} 个请求在中断时没有回执，已记为超时，将重新提问。原账本备份在 {copy}")
        reason = blocked(folder)
        if not reason and look(folder)[1]:
            reason = "补记后仍有请求没有回执"
    return reason


def run(folder):
    """Run the experiment until it ends."""
    with (folder / "run.log").open("ab") as log:
        subprocess.run(
            ["/usr/bin/caffeinate", "-is", *START],
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
        )


def main():
    dry = sys.argv[1:] == ["--dry-run"]
    if sys.argv[1:] and not dry:
        raise SystemExit("只接受 --dry-run")
    with NOTES.open("a", encoding="utf8") as guard:
        try:
            if not dry:
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            note("未启动。已有一个自动续跑程序在守着实验")
            return
        seen = False  # whether this program watched a run end
        places = []  # where and why the runs it watched have stopped since the last settled day
        errors = []  # what went wrong in the checks since the last start
        while True:
            try:
                if not dry and (FOLDER / "writer.lock").is_file() and running(FOLDER):
                    note("实验已在运行，等它停下再看是否需要处理")
                    while running(FOLDER):
                        time.sleep(GAP)
                    seen = True
                reason = blocked(FOLDER) if seen else None
                if seen and not reason:
                    place = look(FOLDER)[0], failure(FOLDER)
                    places = [x for x in places if x[0] == place[0]] + [place]
                    count = places.count(place)
                    # A run that was killed leaves no error. Wait then too, in case the Mac is shutting down.
                    wait = min(PAUSE * (count - 1 if place[1] else count), LONGEST)
                    note(
                        f"实验停机，{wait} 秒后自动重启（第 {place[0] + 1} 天同一原因第 {count} 次）："
                        + (place[1] or "没有留下报错，可能是被外部结束")[:200]
                    )
                    time.sleep(wait)
                reason = reason or prepare(FOLDER, dry)
            except BlockingIOError:
                reason = RUNNING
            except Exception as exc:  # noqa: BLE001 - when in doubt, never start
                reason = f"核对时出错 {type(exc).__name__} {exc}"
                damaged = isinstance(exc, sqlite3.DatabaseError) and not isinstance(exc, sqlite3.OperationalError)
                if not dry and not damaged:
                    if reason not in errors:
                        note(f"{reason}。没有启动，稍后再试")
                    errors.append(reason)
                    time.sleep(min(GAP * len(errors), LONGEST))
                    seen = False  # this stop has been noted, or could not be read
                    continue
            if reason == RUNNING and not dry:
                time.sleep(1)  # someone started it in the meantime, so watch that run instead
                seen = False
                continue
            if reason:
                note(f"未启动。{reason}")
                return
            if dry:
                note("演练通过，未启动实验")
                return
            note("核对通过，从断点续跑，之后的情况见 run.log")
            run(FOLDER)
            seen, errors = True, []


if __name__ == "__main__":
    main()
