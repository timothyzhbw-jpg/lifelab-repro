"""SiliconFlow-first routing, exercised over real HTTP against local fake providers."""

import json
import random
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
from collections import Counter
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from town import launch27, routes16, server, world1, world1_sf
from town.v49c.limits import QWEN
from town.v49e import feather
from town.v49j import glm

KEYS = {"SiliconFlow": "fake-silicon", "Featherless": "fake-feather", "OpenRouter": "fake-router"}
NAMES = {"SiliconFlow": "SILICONFLOW_API_KEY", "Featherless": "FEATHERLESS_API_KEY", "OpenRouter": "OPENROUTER_API_KEY"}


class Fake:
    def __init__(self, silicon=None):
        self.silicon = silicon or (lambda n: None)
        self.seen, self.bad = Counter(), []
        self.lock = threading.Lock()
        self.after = lambda total: None
        self.spoil = None  # answers for one invitation page
        self.page = None
        self.paid_down = 0
        self.router = lambda n: None  # replaces OpenRouter's reply
        self.dropped = 0  # hung replies the client gave up on
        self.think = lambda n: None  # spoils Qwen replies from Featherless
        self.unpaid = None  # Featherless answers 402 from this request on

    def reply(self, service, token, body):
        with self.lock:
            self.seen[service] += 1
            self.seen[service, body["model"]] += 1
            number, total = self.seen[service], sum(self.seen[s] for s in KEYS)
            if token != "Bearer " + KEYS[service]:
                self.bad.append((service, "key"))
            if (service == "OpenRouter") == (body["model"] in (*world1_sf.FREE, glm.WIRE)):
                self.bad.append((service, body["model"]))
        self.after(total)
        if service == "SiliconFlow":
            status = self.silicon(number)
            if status:
                return status, {"code": 1, "message": "TPM limit reached"}
        if service == "Featherless":
            with self.lock:
                if self.unpaid and number >= self.unpaid:
                    return 402, {"code": 1, "message": "no credits"}
                if self.paid_down:
                    self.paid_down -= 1
                    return 429, {"code": 1, "message": "RPD limit reached"}
        model = launch27.GLM if body["model"] == glm.WIRE else body["model"]
        route = next(r for r in self.models if r["model"] == model)
        if service == "SiliconFlow":
            route = world1_sf.free_route(route)
        call = world1.simulate(route, body)
        finish = "stop"
        text = body["messages"][1]["content"]
        if self.spoil and model in world1_sf.FREE and "本步只回应上表" in text:
            head = text.split("按编号分别决定")[0]
            with self.lock:
                self.page = self.page or head
                if head == self.page:
                    call["raw"] = "不是有效回答"
                    finish = self.spoil.pop(0)
                    self.spoil.append("stop")
        if service == "Featherless" and model == QWEN:
            kind = self.think(number)
            if kind == "tag":
                call["raw"] = "</think>" + call["raw"]
            elif kind == "reasoning":
                call.update(raw="<think>先想一想</think>" + call["raw"], output=300)
        usage = {"prompt_tokens": call["input"], "completion_tokens": call["output"]}
        answer = {
            "model": body["model"],
            "choices": [{"message": {"content": call["raw"]}, "finish_reason": finish}],
            "usage": usage,
        }
        if service == "OpenRouter":
            odd = self.router(number)
            if odd:
                return odd
            answer["provider"] = routes16.PROVIDERS[route["provider"]]
        if service != "SiliconFlow":
            usage["cost"] = routes16.estimate(route, 1, call["input"], call["output"])
        return 200, answer

    @contextmanager
    def running(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                status, data = fake.reply(self.path.strip("/"), self.headers["Authorization"], body)
                if status == "hang":
                    self.send_response(200)
                    self.end_headers()
                    try:
                        for _ in range(100):
                            self.wfile.write(b"\n         \n")
                            self.wfile.flush()
                            time.sleep(0.05)
                        self.wfile.write(json.dumps(data).encode())
                    except OSError:
                        fake.dropped += 1
                    return
                blob = json.dumps(data).encode()
                self.send_response(status)
                if status == 429:
                    self.send_header("Retry-After", "1")
                self.send_header("Content-Length", str(len(blob)))
                self.end_headers()
                self.wfile.write(blob)

            def log_message(self, *args):
                pass

        host = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        host.daemon_threads = True
        threading.Thread(target=host.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{host.server_port}/"
        try:
            with (
                patch.dict(routes16.SERVICES, {s: (base + s, NAMES[s]) for s in ("SiliconFlow", "OpenRouter")}),
                patch.object(feather, "ENDPOINT", base + "Featherless"),
                patch.dict("os.environ", {NAMES[s]: k for s, k in KEYS.items()}),
                patch.object(world1_sf.watch27, "log"),
            ):
                yield
        finally:
            host.shutdown()
            host.server_close()


def execute(fake, folder, budget=100, wait=0, days=1):
    spec = world1_sf.registration(budget, days, wait)
    fake.models = spec["models"]
    token = routes16.credentials({"SiliconFlow"})["SiliconFlow"]
    with world1_sf.protocol(lambda r, b: world1_sf.post_free(r, b, token), wait):
        world1.run(folder, spec, days)


def ledger(folder):
    with closing(sqlite3.connect(folder / "study.sqlite")) as db:
        calls = [
            (k, m, fee, server.unpack(blob) if blob else None)
            for k, m, fee, blob in db.execute("SELECT k,model,fee,reply FROM calls ORDER BY rowid")
        ]
        frame = db.execute("SELECT model FROM frames WHERE day=1").fetchone()
    return calls, server.unpack(frame[0]) if frame else None


class SiliconFirstTests(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)

    def reference(self):
        with tempfile.TemporaryDirectory() as directory:
            world1.run(Path(directory), world1.registration(0, 1), 1, world1.simulate)
            return ledger(Path(directory))[1]

    def test_free_first_then_overflow_and_same_world(self):
        fake = Fake()
        with fake.running():
            execute(fake, self.folder)
        calls, world = ledger(self.folder)
        self.assertEqual(fake.bad, [])
        self.assertGreater(fake.seen["SiliconFlow", QWEN], 10)
        self.assertGreater(fake.seen["SiliconFlow", launch27.GLM], 10)
        self.assertGreater(fake.seen["Featherless"], 0)
        self.assertEqual(len(calls), sum(fake.seen[s] for s in KEYS))
        for _, model, fee, call in calls:
            self.assertEqual(fee == 0, call["provider"] == "SiliconFlow")
            if model not in world1_sf.FREE:
                self.assertNotIn(call["provider"], ("SiliconFlow", "Featherless"))
        self.assertEqual(world, self.reference())

    def test_rate_limit_moves_to_featherless(self):
        fake = Fake(lambda n: 429 if n % 4 == 0 else None)
        with fake.running(), patch.object(world1_sf, "COOLDOWN", 0):
            execute(fake, self.folder)
        calls, world = ledger(self.folder)
        rows = {k: c for k, _, _, c in calls}
        limited = [k for k, c in rows.items() if c.get("error") == "HTTP 429"]
        self.assertTrue(limited)
        for key in limited:
            self.assertEqual(rows[key]["limit49c"], {"dimension": "TPM", "retryAfter": 1, "code": 1})
            follow = key.rsplit("/net/", 1)
            follow = f"{follow[0]}/net/{int(follow[1]) + 1 if len(follow) > 1 else 1}"
            self.assertIn(follow, rows)
        self.assertEqual(sum(f for _, _, f, c in calls if c.get("error")), 0)
        self.assertEqual(world, self.reference())

    def test_exhausted_quota_stops_free_service_only(self):
        fake = Fake(lambda n: 403)
        with fake.running():
            execute(fake, self.folder)
        _, world = ledger(self.folder)
        # At most one parallel batch per model can be in flight when the first 403 lands.
        self.assertLessEqual(fake.seen["SiliconFlow"], 40)
        self.assertEqual(world, self.reference())

    def test_bad_key_halts_without_paying(self):
        fake = Fake(lambda n: 401)
        with fake.running(), self.assertRaisesRegex(ValueError, "401|停"):
            execute(fake, self.folder)
        self.assertEqual(fake.seen["Featherless"], 0)

    def test_key_revoked_mid_run_never_pays(self):
        for trial in range(12):
            with tempfile.TemporaryDirectory() as directory:
                fake = Fake(lambda n: time.sleep(random.random() / 25) or (401 if n >= 90 else None))
                with (
                    fake.running(),
                    patch.object(world1_sf, "TPM", 10**9),
                    patch.object(world1_sf, "RPM", 10**9),
                    self.assertRaisesRegex(ValueError, "401"),
                ):
                    execute(fake, Path(directory))
                self.assertEqual(fake.seen["Featherless"], 0, trial)

    def test_pause_and_resume_never_resends(self):
        fake = Fake(lambda n: 429 if n % 7 == 0 else None)
        pause = self.folder / "PAUSE"
        with fake.running(), patch.object(world1_sf, "COOLDOWN", 0):
            for stop in (40, 150, 300):
                fake.after = lambda total, stop=stop: pause.touch() if total == stop else None
                with self.assertRaisesRegex(ValueError, "暂停"):
                    execute(fake, self.folder)
                before = ledger(self.folder)[0]
                self.assertTrue(all(c for *_, c in before))
                pause.unlink()
            fake.after = lambda total: None
            execute(fake, self.folder)
            calls, world = ledger(self.folder)
            self.assertEqual(calls[: len(before)], before)
            self.assertEqual(len(calls), sum(fake.seen[s] for s in KEYS))
            self.assertEqual(world, self.reference())

    def test_failed_invitation_page_does_not_stop_the_run(self):
        for silicon in (None, lambda n: 429 if n % 3 == 0 else None, lambda n: 403 if n % 90 == 0 else None):
            with self.subTest(silicon=silicon), tempfile.TemporaryDirectory() as directory:
                fake = Fake(silicon)
                fake.spoil = ["length"]
                with (
                    fake.running(),
                    patch.object(world1_sf, "TPM", 10**9),
                    patch.object(world1_sf, "RPM", 10**9),
                    patch.object(world1_sf, "COOLDOWN", 0),
                ):
                    execute(fake, Path(directory), days=2)
                self.assertIsNotNone(fake.page)
                with closing(sqlite3.connect(Path(directory) / "study.sqlite")) as db:
                    self.assertEqual(db.execute("SELECT max(day) FROM frames").fetchone()[0], 2)

    def test_wait_is_one_allowance_per_window(self):
        fake = Fake(lambda n: 503)
        with (
            fake.running(),
            patch.object(world1_sf, "COOLDOWN", 0.2),
            patch.object(world1_sf, "TPM", 10**9),
            patch.object(world1_sf, "RPM", 10**9),
        ):
            execute(fake, self.folder, wait=60)
        for key, _, _, call in ledger(self.folder)[0]:
            if call["provider"] == "SiliconFlow":
                self.assertNotIn("/net/", key)

    def test_takes_whichever_service_reopens_first(self):
        # Both services fail once. Featherless then cools down far longer than the test.
        fake = Fake(lambda n: 503 if n <= 5 else None)
        fake.paid_down = 5
        with (
            fake.running(),
            patch.object(world1_sf, "COOLDOWN", 0.5),
            patch.object(world1_sf, "TPM", 10**9),
            patch.object(world1_sf, "RPM", 10**9),
        ):
            begin = time.monotonic()
            execute(fake, self.folder)
        self.assertLess(fake.paid_down, 5)
        self.assertLess(time.monotonic() - begin, 30)
        self.assertEqual(ledger(self.folder)[1], self.reference())

    def test_check_reports_network_failure(self):
        with (
            patch.dict("os.environ", {NAMES[s]: k for s, k in KEYS.items()}),
            patch("urllib.request.OpenerDirector.open", side_effect=OSError("down")),
            patch("builtins.print") as shown,
        ):
            self.assertFalse(world1_sf.check())
        self.assertEqual(shown.call_count, 3)
        self.assertNotIn("fake-", str(shown.call_args_list))

    def test_restart_after_rejected_free_request(self):
        fake = Fake(lambda n: 401 if n == 30 else None)
        with fake.running():
            with self.assertRaisesRegex(ValueError, "401|停"):
                execute(fake, self.folder)
            execute(fake, self.folder)
        self.assertEqual(ledger(self.folder)[1], self.reference())

    def test_gateway_timeout_inside_status_200_is_retried(self):
        fake = Fake()
        stuck = {"id": "gen-1", "error": {"message": "Upstream idle timeout exceeded", "code": 504}}
        fake.router = lambda n: (200, stuck) if n in (3, 40, 41, 90) else None
        with fake.running(), patch.dict("town.v49c.limits.SCHEDULE", {"maximumBackoffSeconds": 0.1}):
            execute(fake, self.folder)
        calls, world = ledger(self.folder)
        rows = {k: c for k, _, _, c in calls}
        lost = [k for k, c in rows.items() if c.get("error") == "HTTP 504"]
        self.assertEqual(len(lost), 4)
        for key in lost:
            head, _, n = key.partition("/net/")
            self.assertIn(f"{head}/net/{int(n or 0) + 1}", rows)
        self.assertEqual(world, self.reference())

    def test_hung_openrouter_reply_is_cut_short_and_asked_again(self):
        fake = Fake()
        stuck = {"error": {"message": "Upstream idle timeout exceeded", "code": 504}}
        fake.router = lambda n: ("hang", stuck) if n in (3, 40, 41, 90) else None
        with (
            fake.running(),
            patch.object(world1_sf, "PATIENCE", 0.3),
            patch.dict("town.v49c.limits.SCHEDULE", {"maximumBackoffSeconds": 0.1}),
        ):
            execute(fake, self.folder)
        calls, world = ledger(self.folder)
        rows = {k: c for k, _, _, c in calls}
        lost = [k for k, c in rows.items() if c.get("error")]
        self.assertEqual([rows[k]["error"] for k in lost], ["TimeoutError"] * 4)
        for key in lost:
            head, _, n = key.partition("/net/")
            self.assertIn(f"{head}/net/{int(n or 0) + 1}", rows)
        self.assertEqual(fake.dropped, 4)
        self.assertEqual(world, self.reference())

    def test_slow_but_good_reply_is_kept(self):
        fake = Fake()
        real, late = fake.reply, {"left": 3}

        def slow(service, token, body):
            status, data = real(service, token, body)
            if service == "OpenRouter" and fake.seen[service] > 20 and late["left"]:
                late["left"] -= 1
                return "hang", data  # a good answer, but only after five seconds
            return status, data

        fake.reply = slow
        with (
            fake.running(),
            patch.object(world1_sf, "PATIENCE", 20),
            patch.dict("town.v49c.limits.SCHEDULE", {"maximumBackoffSeconds": 0.1}),
        ):
            execute(fake, self.folder)
        calls, world = ledger(self.folder)
        self.assertFalse([c for *_, c in calls if c.get("error")])
        self.assertEqual(world, self.reference())

    def test_wrong_provider_stops_then_resumes(self):
        for odd in ({"model": "x"}, {"error": {"code": 403}}, {"error": {"code": 504}, "choices": []}):
            with self.subTest(odd=odd), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory)
                fake = Fake()
                fake.router = lambda n, odd=odd: (200, odd) if n == 50 else None
                with fake.running():
                    with self.assertRaisesRegex(ValueError, "未通过核验"):
                        execute(fake, folder)
                    before = ledger(folder)[0]
                    fake.router = lambda n: (402, {"error": {"code": 402}}) if n == 120 else None
                    with self.assertRaisesRegex(ValueError, "402"):
                        execute(fake, folder)
                    fake.router = lambda n: None
                    execute(fake, folder)
                calls, world = ledger(folder)
                self.assertEqual(calls[: len(before)], before)
                self.assertEqual(world, self.reference())

    def test_restart_after_featherless_top_up(self):
        fake = Fake(lambda n: 403)
        fake.unpaid = 10
        with fake.running():
            with self.assertRaisesRegex(ValueError, "402|停"):
                execute(fake, self.folder)
            fake.unpaid = None
            execute(fake, self.folder)
        self.assertEqual(ledger(self.folder)[1], self.reference())

    def test_stray_think_tag_is_discarded_and_asked_again(self):
        fake = Fake(lambda n: 403)
        fake.think = lambda n: "tag" if n % 9 == 0 else None
        with fake.running():
            execute(fake, self.folder)
        calls, world = ledger(self.folder)
        rows = {k: c for k, _, _, c in calls}
        tagged = [k for k, c in rows.items() if c.get("redacted")]
        self.assertGreater(len(tagged), 3)
        for key in tagged:
            self.assertIsNone(rows[key]["raw"])
            head, _, n = key.partition("/net/")
            self.assertIn(f"{head}/net/{int(n or 0) + 1}", rows)
        self.assertTrue(all(f > 0 for _, _, f, c in calls if c.get("redacted")))
        self.assertEqual(world, self.reference())

    def test_real_reasoning_stops_then_resumes(self):
        fake = Fake(lambda n: 403)
        fake.think = lambda n: "reasoning" if n > 60 else None
        with fake.running():
            with self.assertRaisesRegex(ValueError, "检测到推理"):
                execute(fake, self.folder)
            before = ledger(self.folder)[0]
            fake.think = lambda n: None
            execute(fake, self.folder)
        calls, world = ledger(self.folder)
        self.assertEqual(calls[: len(before)], before)
        self.assertTrue(any(c.get("redacted") for *_, c in calls))
        self.assertEqual(world, self.reference())

    def test_endless_stray_tags_stop(self):
        fake = Fake(lambda n: 403)
        fake.think = lambda n: "tag"
        with fake.running(), self.assertRaisesRegex(ValueError, "推理标记"):
            execute(fake, self.folder)

    def test_restart_remembers_pauses(self):
        fake = Fake(lambda n: 403)
        pause = self.folder / "PAUSE"
        with fake.running():
            fake.after = lambda total: pause.touch() if total == 200 else None
            with self.assertRaisesRegex(ValueError, "暂停"):
                execute(fake, self.folder)
            pause.unlink()
            sent = fake.seen["SiliconFlow"]
            self.assertGreater(sent, 0)
            execute(fake, self.folder)
        self.assertEqual(fake.seen["SiliconFlow"], sent)

    def test_budget_guard(self):
        fake = Fake()
        with fake.running(), self.assertRaisesRegex(ValueError, "预算"):
            execute(fake, self.folder, budget=0.2)
        self.assertLessEqual(sum(f for _, _, f, _ in ledger(self.folder)[0]), 0.2)

    def test_network_drop_books_no_spend(self):
        fake = Fake()
        real = world1_sf.wire.urllib.request.OpenerDirector.open
        state = {"left": 60}
        lock = threading.Lock()

        def flaky(opener, *args, **kwargs):
            with lock:
                down = state["left"] > 0
                state["left"] -= down
            if down:
                raise urllib.error.URLError(OSError("unreachable"))
            return real(opener, *args, **kwargs)

        with (
            fake.running(),
            patch.object(world1_sf, "COOLDOWN", 0.2),
            patch.object(world1_sf.wire.urllib.request.OpenerDirector, "open", flaky),
            patch.dict("town.v49c.limits.SCHEDULE", {"maximumBackoffSeconds": 1}),
        ):
            execute(fake, self.folder)
        calls, world = ledger(self.folder)
        dropped = [f for _, _, f, c in calls if c.get("error") == "URLError"]
        self.assertGreater(len(dropped), 0)
        self.assertEqual(sum(dropped), 0)
        self.assertEqual(world, self.reference())

    def main(self, *argv):
        with (
            patch("sys.argv", ["x", "--start", "--days", "2", *argv]),
            patch.object(world1_sf, "folder_for", lambda days: self.folder),
            patch.object(world1_sf, "check", return_value=True),
            patch.object(world1_sf, "rehearse"),
            patch.object(world1_sf, "TPM", 0),  # everything goes to paid services
        ):
            world1_sf.main()

    def test_limit_can_be_raised_and_time_limit_pauses(self):
        fake = Fake()
        fake.models = world1_sf.registration(0, 2)["models"]
        with fake.running():
            with self.assertRaisesRegex(ValueError, "预算"):
                self.main("--budget-cny", "0.2")
            before = ledger(self.folder)[0]
            with self.assertRaisesRegex(ValueError, "暂停"):
                self.main("--budget-cny", "100", "--hours", "0.0001")
            self.assertTrue((self.folder / "PAUSE").exists())
            (self.folder / "PAUSE").unlink()
            self.main("--budget-cny", "100")
        calls = ledger(self.folder)[0]
        self.assertEqual(calls[: len(before)], before)
        self.assertEqual(len(calls), sum(fake.seen[s] for s in KEYS))
        self.assertTrue((self.folder / "summary.json").exists())
        log = (self.folder / "approvals.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(r)["budgetCNY"] for r in log], [0.2, 100, 100])

    def test_gate(self):
        gate = world1_sf.Gate()
        limit = int(world1_sf.TPM * world1_sf.SHARE)
        self.assertEqual(gate.delay(limit, 100), 0)
        entry = gate.open(limit, 100)
        self.assertEqual(gate.delay(1, 110), 50)
        entry[1] = 10
        self.assertEqual(gate.delay(1, 110), 0)
        gate.close(30, 110, "HTTP 429")
        self.assertEqual(gate.delay(1, 120), 20)
        self.assertEqual(gate.delay(1, 200), 0)

    def test_only_registered_free_requests(self):
        spec = world1_sf.registration(0, 1)
        route = dict(next(r for r in spec["models"] if r["model"] == QWEN), max_tokens=None)
        free = world1_sf.free_route(route)
        body = routes16.payload(free, [{"role": "system", "content": "x"}])
        for r, b in (
            (dict(free, model="Pro/" + QWEN), dict(body, model="Pro/" + QWEN)),
            (route, body),
            (free, dict(body, max_tokens=5)),
        ):
            with patch.object(world1_sf.wire, "post", side_effect=AssertionError("sent")):
                with self.assertRaises(ValueError):
                    world1_sf.post_free(r, b, "k")


class FreeOnlyTests(unittest.TestCase):
    reference = SiliconFirstTests.reference

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)
        only = patch.object(world1_sf, "FREE_ONLY", (QWEN,))
        only.start()
        self.addCleanup(only.stop)

    def check(self, fake):
        calls, world = ledger(self.folder)
        self.assertEqual(fake.bad, [])
        self.assertEqual(fake.seen["Featherless", QWEN], 0)
        self.assertGreater(fake.seen["SiliconFlow", QWEN], 90)
        self.assertEqual(len(calls), sum(fake.seen[s] for s in KEYS))
        self.assertEqual(world, self.reference())
        return calls

    def test_registered_default(self):
        self.doCleanups()
        self.assertEqual(world1_sf.FREE_ONLY, ())
        self.assertEqual(world1_sf.registration(0, 1)["siliconFirst"]["freeOnly"], [])

    def test_failures_wait_and_only_glm_overflows(self):
        for status in (429, 403, 503):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as directory:
                self.folder = Path(directory)
                fake = Fake(lambda n, status=status: status if n % 9 == 0 else None)
                with (
                    fake.running(),
                    patch.object(world1_sf, "TPM", 10**9),
                    patch.object(world1_sf, "RPM", 10**9),
                    patch.object(world1_sf, "COOLDOWN", 0.05),
                    patch.object(world1_sf, "QUOTA_PAUSE", 0.05),
                    patch("town.v49c.limits.retry_after", return_value=0),
                ):
                    execute(fake, self.folder)
                self.check(fake)
                self.assertGreater(fake.seen["Featherless", glm.WIRE], 0)

    def test_full_window_waits_instead_of_paying(self):
        fake = Fake()
        with fake.running(), patch.object(world1_sf, "WINDOW", 0.5):
            execute(fake, self.folder)
        calls = self.check(fake)
        self.assertGreater(fake.seen["Featherless", glm.WIRE], 0)
        self.assertEqual(sum(f for _, m, f, _ in calls if m == QWEN), 0)

    def test_pause_and_resume(self):
        fake = Fake(lambda n: 429 if n % 7 == 0 else None)
        pause = self.folder / "PAUSE"
        with (
            fake.running(),
            patch.object(world1_sf, "WINDOW", 0.5),
            patch.object(world1_sf, "COOLDOWN", 0.05),
            patch("town.v49c.limits.retry_after", return_value=0),
        ):
            for stop in (60, 220):
                fake.after = lambda total, stop=stop: pause.touch() if total == stop else None
                with self.assertRaisesRegex(ValueError, "暂停"):
                    execute(fake, self.folder)
                before = ledger(self.folder)[0]
                pause.unlink()
            fake.after = lambda total: None
            execute(fake, self.folder)
        self.assertEqual(self.check(fake)[: len(before)], before)

    def test_think_tag_still_stops(self):
        fake = Fake()
        real = world1.simulate

        def tagged(route, body):
            call = real(route, body)
            if route["model"] == QWEN and fake.seen["SiliconFlow", QWEN] > 30:
                call["raw"] = "</think>" + call["raw"]
            return call

        with fake.running(), patch.object(world1, "simulate", tagged), patch.object(world1_sf, "WINDOW", 0.5):
            with self.assertRaisesRegex(ValueError, "推理"):
                execute(fake, self.folder)


if __name__ == "__main__":
    unittest.main()
