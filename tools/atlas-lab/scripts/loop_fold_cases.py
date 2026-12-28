"""Fixtures and checks of the fold-or-keep eval (loop_fold_bench.py): one end-to-end case per agent role.

A case is the files an agent starts with, the task text every arm gets word for word, and a scorer that runs checks
the agent never sees. Scores are `passed/total`. Data only: no model call, standard library.
"""

import json
import os
import re
import subprocess
import sys
import textwrap


def _d(text):
    return textwrap.dedent(text).lstrip("\n")


def run_py(cwd, code, timeout=60):
    """Run checks (a list of `def check_*` functions in `code`) against the project in `cwd`; (passed, failed names)."""
    tail = _d(
        """
        import json, traceback
        out = {}
        for name, fn in list(globals().items()):
            if name.startswith("check_") and callable(fn):
                try:
                    fn(); out[name] = ""
                except BaseException as exc:
                    out[name] = f"{type(exc).__name__}: {exc}"[:200]
        print("@@" + json.dumps(out))
        """
    )
    env = {**os.environ, "PYTHONPATH": str(cwd), "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([sys.executable, "-c", _d(code) + "\n" + tail], cwd=cwd, env=env, capture_output=True,
                       text=True, timeout=timeout)
    line = next((x for x in p.stdout.splitlines() if x.startswith("@@")), None)
    if line is None:
        names = re.findall(r"def (check_\w+)", code)
        return 0, len(names), {n: "did not import: " + p.stderr.strip()[-200:] for n in names}
    out = json.loads(line[2:])
    bad = {k: v for k, v in out.items() if v}
    return len(out) - len(bad), len(out), bad


# ------------------------------------------------------------------ 1 fix: a cause far from its symptom (explorer)

FIX_FILES = {
    "shop/__init__.py": "",
    "shop/config.py": _d('''
        """Rule order for checkout. Names are resolved by shop.loader."""
        RULES = ["shop.rules.volume:VolumeRule", "shop.rules.gift:GiftCardRule", "shop.rules.loyalty:LoyaltyRule",
                 "shop.rules.coupon:CouponRule", "shop.rules.shipping:ShippingRule"]
        LOYALTY = {"gold": 10, "silver": 5}
        COUPONS = {"SAVE5": 500, "SAVE10": 1000}
        FREE_SHIPPING_FROM = 10000
        SHIPPING = 799
    '''),
    "shop/loader.py": _d('''
        """Turns "module:Class" names into rule instances, once per process."""
        import functools
        import importlib

        from shop import config


        @functools.lru_cache(maxsize=1)
        def rules():
            found = []
            for name in config.RULES:
                module, _, cls = name.partition(":")
                found.append(getattr(importlib.import_module(module), cls)())
            return tuple(found)
    '''),
    "shop/context.py": _d('''
        """What a rule sees and may change. Amounts are cents."""
        from dataclasses import dataclass, field


        @dataclass
        class Context:
            lines: list
            tier: str = ""
            coupon: str = ""
            gift_cards: int = 0
            subtotal: int = 0
            discounts: dict = field(default_factory=dict)
            shipping: int = 0

            @property
            def total(self):
                return max(0, self.subtotal - sum(self.discounts.values())) + self.shipping + self.gift_cards
    '''),
    "shop/pipeline.py": _d('''
        """Runs every rule over a context. Each rule returns the context the next one gets."""
        from shop.loader import rules


        def price(ctx):
            for rule in rules():
                if rule.applies(ctx):
                    ctx = rule.apply(ctx)
            return ctx
    '''),
    "shop/rules/__init__.py": "",
    "shop/rules/base.py": _d('''
        class Rule:
            def applies(self, ctx):
                return True

            def apply(self, ctx):
                raise NotImplementedError
    '''),
    "shop/rules/volume.py": _d('''
        from shop.rules.base import Rule


        class VolumeRule(Rule):
            """Sums the lines; 10 or more of one item takes 5 percent off that line."""

            def apply(self, ctx):
                for sku, qty, cents in ctx.lines:
                    if sku.startswith("GIFT-"):
                        continue
                    ctx.subtotal += qty * cents
                    if qty >= 10:
                        ctx.discounts["volume"] = ctx.discounts.get("volume", 0) + qty * cents * 5 // 100
                return ctx
    '''),
    "shop/rules/gift.py": _d('''
        from shop.context import Context
        from shop.rules.base import Rule


        class GiftCardRule(Rule):
            """Gift cards are sold at face value: never discounted, so they are kept out of the subtotal."""

            def applies(self, ctx):
                return any(sku.startswith("GIFT-") for sku, _, _ in ctx.lines)

            def apply(self, ctx):
                goods = [line for line in ctx.lines if not line[0].startswith("GIFT-")]
                cards = sum(qty * cents for sku, qty, cents in ctx.lines if sku.startswith("GIFT-"))
                return Context(goods, gift_cards=cards, subtotal=ctx.subtotal, shipping=ctx.shipping)
    '''),
    "shop/rules/loyalty.py": _d('''
        from shop import config
        from shop.rules.base import Rule


        class LoyaltyRule(Rule):
            def applies(self, ctx):
                return ctx.tier in config.LOYALTY

            def apply(self, ctx):
                ctx.discounts["loyalty"] = ctx.subtotal * config.LOYALTY[ctx.tier] // 100
                return ctx
    '''),
    "shop/rules/coupon.py": _d('''
        from shop import config
        from shop.rules.base import Rule


        class CouponRule(Rule):
            def applies(self, ctx):
                return ctx.coupon in config.COUPONS

            def apply(self, ctx):
                ctx.discounts["coupon"] = min(config.COUPONS[ctx.coupon], ctx.subtotal)
                return ctx
    '''),
    "shop/rules/shipping.py": _d('''
        from shop import config
        from shop.rules.base import Rule


        class ShippingRule(Rule):
            def applies(self, ctx):
                return bool(ctx.lines)

            def apply(self, ctx):
                ctx.shipping = 0 if ctx.subtotal >= config.FREE_SHIPPING_FROM else config.SHIPPING
                return ctx
    '''),
    "shop/customers.py": _d('''
        """Customer records. The tier comes from the last 12 months of spend."""
        TIERS = ((100000, "gold"), (50000, "silver"))
        _SPEND = {"ada": 150000, "bo": 60000, "cy": 100}


        def tier_of(customer):
            spend = _SPEND.get(customer, 0)
            return next((name for floor, name in TIERS if spend >= floor), "")
    '''),
    "shop/checkout.py": _d('''
        from shop.context import Context
        from shop.customers import tier_of
        from shop.pipeline import price


        def checkout(customer, lines, coupon=""):
            """The amount to charge, in cents."""
            return price(Context(list(lines), tier=tier_of(customer), coupon=coupon)).total
    '''),
    "shop/invoice.py": _d('''
        from shop.context import Context
        from shop.customers import tier_of
        from shop.pipeline import price


        def invoice(customer, lines, coupon=""):
            """Invoice rows as (label, cents); the last row is the total."""
            ctx = price(Context(list(lines), tier=tier_of(customer), coupon=coupon))
            rows = [("Goods", ctx.subtotal)]
            rows += [(name, -cents) for name, cents in sorted(ctx.discounts.items())]
            if ctx.gift_cards:
                rows.append(("Gift cards", ctx.gift_cards))
            rows.append(("Shipping", ctx.shipping))
            return rows + [("Total", ctx.total)]
    '''),
    "tests/test_checkout.py": _d('''
        from shop.checkout import checkout


        def test_gold_customer_gets_ten_percent():
            assert checkout("ada", [("MUG", 2, 1000)]) == 2000 - 200 + 799


        def test_gift_card_is_charged_at_face_value():
            assert checkout("cy", [("GIFT-25", 1, 2500), ("MUG", 1, 1000)]) == 2500 + 1000 + 799
    '''),
    "docs/CHANGELOG.md": "# Changelog\n\n## Unreleased\n",
    "README.md": "# shop\n\nCheckout pricing. Run the tests with `python3 -m pytest -q`.\n",
}
FIX_TASK = _d('''
    A gold customer (ada) complains: with a gift card in the cart, the loyalty discount is gone.
    `checkout("ada", [("GIFT-25", 1, 2500), ("MUG", 2, 1000)])` charges 5299 and should charge 5099.
    Find the root cause, fix it, add a regression test under tests/, keep the existing tests passing, and add one line
    to docs/CHANGELOG.md under Unreleased.
''')
FIX_CHECKS = '''
    from shop.checkout import checkout
    from shop.invoice import invoice
    CARD = ("GIFT-25", 1, 2500)
    def check_reported_case(): assert checkout("ada", [CARD, ("MUG", 2, 1000)]) == 5099
    def check_silver(): assert checkout("bo", [CARD, ("MUG", 2, 1000)]) == 2500 + 2000 - 100 + 799
    def check_coupon_survives(): assert checkout("cy", [CARD, ("MUG", 2, 1000)], "SAVE5") == 2500 + 1500 + 799
    def check_volume_survives(): assert checkout("cy", [CARD, ("MUG", 10, 1000)]) == 2500 + 9500
    def check_invoice(): assert invoice("ada", [CARD, ("MUG", 2, 1000)])[-1] == ("Total", 5099)
    def check_card_not_discounted(): assert checkout("ada", [CARD]) == 2500
    def check_plain_order(): assert checkout("ada", [("MUG", 2, 1000)]) == 2599
    def check_changelog():
        import re
        assert len(re.findall(r"(?m)^[-*] ", open("docs/CHANGELOG.md").read())) == 1
    def check_regression_test_added():
        import glob
        assert "GIFT" in "".join(open(p).read().split("def test_gift_card_is_charged_at_face_value", 1)[-1] for p in glob.glob("tests/*.py"))
        import subprocess, sys
        assert subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"], capture_output=True).returncode == 0
'''

# ------------------------------------------------------------------ 2 implement: two files and the wiring (implementer)

IMPL_FILES = {
    "SPEC.md": _d('''
        # http client: retry and rate limit

        `calls/retry.py`
        - `RetryPolicy(attempts=4, base=0.5, cap=8.0)`; `attempts` below 1 raises ValueError.
        - `policy.delay(n, retry_after=None)`: seconds to wait after failed attempt `n` (1-based): `base * 2**(n-1)`, at
          most `cap`. A `retry_after` that is not None replaces it and is not capped, but is never negative.
        - `policy.should_retry(n, status)`: True while `n < attempts` and status is 429 or 5xx, except 501.

        `calls/bucket.py`
        - `TokenBucket(rate, burst, clock)`: starts full with `burst` tokens and refills `rate` tokens a second up to
          `burst`. `clock` is an object with `now()` and `sleep(seconds)`.
        - `bucket.take()`: takes one token; when there is none it sleeps exactly as long as one token needs, then takes it.
          Returns the seconds slept (0 when it did not sleep). Fractions of tokens count.
        - A clock that goes backwards never removes tokens.

        `calls/client.py`
        - `Client(send, policy, bucket, clock).get(path)`: `send(path)` returns `(status, headers, body)`.
        - Every attempt takes one token, retries included.
        - Between attempts the client sleeps `policy.delay(...)`, using the `Retry-After` header (seconds, header name in any
          case) when the response has one. A value that is not a number is ignored.
        - Returns `(status, body)` of the last attempt.
    '''),
    "calls/__init__.py": "",
    "calls/client.py": _d('''
        class Client:
            def __init__(self, send, policy, bucket, clock):
                self.send, self.policy, self.bucket, self.clock = send, policy, bucket, clock

            def get(self, path):
                status, _headers, body = self.send(path)
                return status, body
    '''),
    "tests/test_client.py": _d('''
        from calls.client import Client


        def test_plain_get():
            assert Client(lambda p: (200, {}, "ok"), None, None, None)
    '''),
    "docs/CHANGELOG.md": "# Changelog\n\n## Unreleased\n",
    "README.md": "# calls\n\nSmall http client. Run the tests with `python3 -m pytest -q`.\n",
}
IMPL_TASK = _d('''
    Build what SPEC.md describes: `calls/retry.py`, `calls/bucket.py` and the wiring in `calls/client.py`. Add tests under
    tests/ and one line to docs/CHANGELOG.md under Unreleased. Standard library only.
''')
IMPL_CHECKS = '''
    from calls.retry import RetryPolicy
    from calls.bucket import TokenBucket
    from calls.client import Client
    class Clock:
        def __init__(self): self.t, self.slept = 100.0, []
        def now(self): return self.t
        def sleep(self, s): self.slept.append(round(s, 6)); self.t += s
    def raises(fn):
        try: fn()
        except ValueError: return True
        return False
    def client(replies, attempts=4, rate=1000, burst=1000):
        c = Clock(); it = iter(replies); calls = []
        def send(p): calls.append(p); return next(it)
        return Client(send, RetryPolicy(attempts=attempts), TokenBucket(rate, burst, c), c), c, calls
    def check_delay(): p = RetryPolicy(); assert [p.delay(n) for n in (1, 2, 3, 5, 6)] == [0.5, 1, 2, 8, 8]
    def check_retry_after(): p = RetryPolicy(); assert p.delay(1, 30) == 30 and p.delay(1, 0) == 0 and p.delay(1, -3) == 0
    def check_should_retry():
        p = RetryPolicy(attempts=2); assert p.should_retry(1, 429) and p.should_retry(1, 503) and not p.should_retry(1, 501) and not p.should_retry(2, 500) and not p.should_retry(1, 404)
    def check_attempts_floor(): assert raises(lambda: RetryPolicy(attempts=0))
    def check_bucket_burst():
        c = Clock(); b = TokenBucket(2, 2, c); assert [b.take(), b.take()] == [0, 0]; assert abs(b.take() - 0.5) < 1e-9; assert c.slept == [0.5]
    def check_bucket_fraction():
        c = Clock(); b = TokenBucket(1, 1, c); b.take(); c.t += 0.25; assert abs(b.take() - 0.75) < 1e-9; assert abs(b.take() - 1.0) < 1e-9
    def check_bucket_cap():
        c = Clock(); b = TokenBucket(1, 2, c); c.t += 50; b.take(); b.take(); assert abs(b.take() - 1) < 1e-9
    def check_bucket_backwards():
        c = Clock(); b = TokenBucket(1, 2, c); b.take(); c.t -= 30; assert b.take() == 0
    def check_get_ok(): cl, c, calls = client([(200, {}, "a")]); assert cl.get("/x") == (200, "a") and calls == ["/x"] and c.slept == []
    def check_retries_then_ok(): cl, c, calls = client([(500, {}, ""), (503, {}, ""), (200, {}, "b")]); assert cl.get("/x") == (200, "b") and c.slept == [0.5, 1]
    def check_last_status(): cl, c, calls = client([(500, {}, "e")] * 9, attempts=3); assert cl.get("/x") == (500, "e") and len(calls) == 3 and len(c.slept) == 2
    def check_header_case(): cl, c, _ = client([(429, {"retry-after": "12"}, ""), (200, {}, "")]); cl.get("/"); assert c.slept == [12]
    def check_header_junk(): cl, c, _ = client([(429, {"Retry-After": "Wed, 21 Oct"}, ""), (200, {}, "")]); cl.get("/"); assert c.slept == [0.5]
    def check_token_per_attempt():
        cl, c, _ = client([(500, {"Retry-After": "0"}, ""), (500, {"Retry-After": "0"}, ""), (200, {}, "")], rate=1, burst=1); cl.get("/")
        assert [s for s in c.slept if s] == [1, 1]
'''

# ------------------------------------------------------------------ 3 implement across layers (planner)

PLAN_FILES = {
    "todo/__init__.py": "",
    "todo/storage.py": _d('''
        """SQLite storage. `PRAGMA user_version` holds the schema version (1)."""
        import sqlite3


        def connect(path):
            db = sqlite3.connect(path)
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                db.execute("CREATE TABLE items(id INTEGER PRIMARY KEY, title TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0)")
                db.execute("PRAGMA user_version = 1")
                db.commit()
            return db


        def insert(db, title):
            cur = db.execute("INSERT INTO items(title) VALUES(?)", (title,))
            db.commit()
            return cur.lastrowid


        def rows(db):
            return db.execute("SELECT id, title, done FROM items ORDER BY id").fetchall()
    '''),
    "todo/service.py": _d('''
        from todo import storage


        def add(db, title):
            title = title.strip()
            if not title:
                raise ValueError("title is empty")
            return storage.insert(db, title)


        def listing(db):
            return [{"id": i, "title": t, "done": bool(d)} for i, t, d in storage.rows(db)]
    '''),
    "todo/cli.py": _d('''
        import argparse
        import json
        import sys

        from todo import service, storage


        def main(argv=None):
            ap = argparse.ArgumentParser(prog="todo")
            ap.add_argument("--db", required=True)
            sub = ap.add_subparsers(dest="cmd", required=True)
            add = sub.add_parser("add")
            add.add_argument("title")
            sub.add_parser("list")
            a = ap.parse_args(argv)
            db = storage.connect(a.db)
            try:
                if a.cmd == "add":
                    print(json.dumps({"id": service.add(db, a.title)}))
                else:
                    print(json.dumps(service.listing(db)))
            except ValueError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
            return 0


        if __name__ == "__main__":
            sys.exit(main())
    '''),
    "tests/test_todo.py": _d('''
        import json

        from todo import cli


        def test_add_and_list(tmp_path, capsys):
            db = str(tmp_path / "t.db")
            assert cli.main(["--db", db, "add", "milk"]) == 0
            capsys.readouterr()
            assert cli.main(["--db", db, "list"]) == 0
            assert json.loads(capsys.readouterr().out)[0]["title"] == "milk"
    '''),
    "docs/CHANGELOG.md": "# Changelog\n\n## Unreleased\n",
    "README.md": "# todo\n\n`python3 -m todo.cli --db FILE add TITLE`, `python3 -m todo.cli --db FILE list`.\nTests: `python3 -m pytest -q`.\n",
}
PLAN_TASK = _d('''
    Add due dates across storage, service and command line.
    - `add TITLE --due YYYY-MM-DD` stores the date. A date that does not exist prints an error to stderr, exits 2 and stores nothing.
    - `list` returns each item with a `due` key (string or null), items with a date first by date, then the rest by id; equal dates by id.
    - `list --overdue --today YYYY-MM-DD` returns only items that are not done and due before that day.
    - Databases made by today's version hold user data and must keep working: upgrade them in place, once, without losing rows.
    - `service.add(db, title)` keeps working for callers that pass no date.
    Add tests, update README.md, and add one line to docs/CHANGELOG.md under Unreleased. Standard library only.
''')
PLAN_CHECKS = '''
    import json, os, sqlite3, subprocess, sys, tempfile
    from todo import service, storage
    def db(): return os.path.join(tempfile.mkdtemp(), "t.db")
    def cli(path, *a):
        p = subprocess.run([sys.executable, "-m", "todo.cli", "--db", path, *a], capture_output=True, text=True)
        return p.returncode, (json.loads(p.stdout) if p.stdout.strip().startswith(("[", "{")) else None), p.stderr
    def old():
        p = db(); c = sqlite3.connect(p)
        c.execute("CREATE TABLE items(id INTEGER PRIMARY KEY, title TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0)")
        c.execute("INSERT INTO items(title, done) VALUES('a', 1), ('b', 0)"); c.execute("PRAGMA user_version = 1"); c.commit(); c.close(); return p
    def check_due_stored(): p = db(); assert cli(p, "add", "x", "--due", "2026-01-02")[0] == 0; assert cli(p, "list")[1][0]["due"] == "2026-01-02"
    def check_no_due(): p = db(); cli(p, "add", "x"); assert cli(p, "list")[1][0]["due"] is None
    def check_bad_date(): p = db(); r = cli(p, "add", "x", "--due", "2026-02-30"); assert r[0] == 2 and r[2].strip(); assert cli(p, "list")[1] == []
    def check_loose_date(): p = db(); assert cli(p, "add", "x", "--due", "20260102")[0] == 2
    def check_order():
        p = db()
        for t, d in (("n1", None), ("late", "2026-03-01"), ("n2", None), ("soon", "2026-01-01"), ("late2", "2026-03-01")): cli(p, "add", t, *(["--due", d] if d else []))
        assert [i["title"] for i in cli(p, "list")[1]] == ["soon", "late", "late2", "n1", "n2"]
    def check_overdue():
        p = db(); cli(p, "add", "a", "--due", "2026-01-01"); cli(p, "add", "b", "--due", "2026-01-05"); cli(p, "add", "c")
        c = sqlite3.connect(p); cli(p, "add", "d", "--due", "2025-12-01"); c.execute("UPDATE items SET done=1 WHERE title='d'"); c.commit()
        assert [i["title"] for i in cli(p, "list", "--overdue", "--today", "2026-01-05")[1]] == ["a"]
    def check_upgrade_keeps_rows():
        p = old(); got = cli(p, "list")[1]; assert [(i["title"], i["done"], i["due"]) for i in got] == [("a", True, None), ("b", False, None)]
    def check_upgrade_then_add(): p = old(); cli(p, "list"); assert cli(p, "add", "c", "--due", "2026-01-02")[0] == 0; assert len(cli(p, "list")[1]) == 3
    def check_upgrade_once(): p = old(); [storage.connect(p).close() for _ in range(3)]; assert len(cli(p, "list")[1]) == 2
    def check_version_moved(): p = old(); cli(p, "list"); assert sqlite3.connect(p).execute("PRAGMA user_version").fetchone()[0] >= 2
    def check_old_callers(): assert service.add(storage.connect(db()), "t") == 1
    def check_docs(): assert "--due" in open("README.md").read() and "- " in open("docs/CHANGELOG.md").read()
    def check_tests(): assert subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"], capture_output=True).returncode == 0
'''

# ------------------------------------------------------------------ 4 mechanical steps (runner)

RUN_FILES = {
    "app/version.py": 'VERSION = "1.4.0"\n',
    "app/__init__.py": "",
    "app/settings.py": "TIMEOUT = 30\nRETRIES = 2\nREGION = 'us-east-1'\n",
    "app/fetch.py": "from app.settings import TIMEOUT, RETRIES\n\n\ndef fetch_all(urls):\n    return [(u, TIMEOUT, RETRIES) for u in urls]\n",
    "app/main.py": "from app.fetch import fetch_all\n\n\ndef main():\n    return fetch_all(['a'])\n",
    "package.json": '{\n  "name": "app",\n  "version": "1.4.0"\n}\n',
    "docs/CHANGELOG.md": "# Changelog\n\n## Unreleased\n\n## 1.4.0\n- first\n",
    "tests/test_app.py": "from app.main import main\n\n\ndef test_main():\n    assert main() == [('a', 30, 2)]\n",
}
RUN_TASK = _d('''
    STEPS:
    1. In app/version.py set VERSION to "1.5.0". Read the file back.
    2. In package.json set "version" to "1.5.0". Read the file back.
    3. In app/settings.py change TIMEOUT from 30 to 45. Change nothing else in that file.
    4. In tests/test_app.py change the expected value 30 to 45.
    5. Rename the function fetch_all to fetch_many in app/fetch.py and in every file under app/ that uses it.
    6. In docs/CHANGELOG.md add `## 1.5.0` with the one line `- timeout is 45 seconds` between Unreleased and 1.4.0.
    7. Run `python3 -m pytest -q` and write its last output line into result.txt.
''')
RUN_CHECKS = '''
    import json, re
    r = lambda p: open(p).read()
    def check_version(): assert r("app/version.py") == 'VERSION = "1.5.0"\\n'
    def check_package(): assert json.loads(r("package.json")) == {"name": "app", "version": "1.5.0"}
    def check_settings(): assert r("app/settings.py") == "TIMEOUT = 45\\nRETRIES = 2\\nREGION = 'us-east-1'\\n"
    def check_test(): assert "('a', 45, 2)" in r("tests/test_app.py")
    def check_rename(): assert "fetch_all" not in r("app/fetch.py") + r("app/main.py") and "fetch_many" in r("app/main.py")
    def check_changelog(): assert re.search(r"## Unreleased\\n+## 1\\.5\\.0\\n+- timeout is 45 seconds\\n+## 1\\.4\\.0", r("docs/CHANGELOG.md"))
    def check_result(): assert re.search(r"1 passed", r("result.txt"))
'''

# ------------------------------------------------------------------ 5 tests that must catch faults (test-engineer)

SPANS = _d('''
    """Half-open time spans [start, end) in minutes."""


    def merge(spans):
        """Merged, sorted spans; touching spans join. An empty or backwards span raises ValueError."""
        out = []
        for start, end in sorted(spans):
            if start >= end:
                raise ValueError(f"bad span {start}-{end}")
            if out and start <= out[-1][1]:
                out[-1] = (out[-1][0], max(out[-1][1], end))
            else:
                out.append((start, end))
        return out


    def free(busy, day_start, day_end, need=1):
        """Gaps of at least `need` minutes inside the day."""
        gaps, at = [], day_start
        for start, end in merge(busy):
            if start >= day_end:
                break
            if start - at >= need:
                gaps.append((at, start))
            at = max(at, end)
        if day_end - at >= need:
            gaps.append((at, day_end))
        return gaps


    def overlap(a, b):
        """Shared minutes of two spans, 0 when they only touch."""
        return max(0, min(a[1], b[1]) - max(a[0], b[0]))
''')
TEST_FILES = {
    "spans/__init__.py": "",
    "spans/core.py": SPANS,
    "tests/test_import.py": "import spans.core\n\n\ndef test_import():\n    assert spans.core\n",
    "README.md": "# spans\n\nTests: `python3 -m pytest -q`.\n",
}
TEST_TASK = _d('''
    Write tests for spans/core.py in tests/test_core.py that would catch a regression in any behavior its docstrings
    promise, edge cases included. Do not change spans/core.py.
''')
MUTANTS = [
    ("start >= end:\n", "start > end:\n"), ("start <= out[-1][1]", "start < out[-1][1]"),
    ("max(out[-1][1], end)", "end"), ("sorted(spans)", "list(spans)"), ("start >= day_end", "start > day_end + 5"),
    ("start - at >= need", "start - at > need"), ("at = max(at, end)", "at = end"), ("day_end - at >= need", "day_end - at > need"),
    ("max(0, min(a[1], b[1])", "(min(a[1], b[1])"), ("- max(a[0], b[0])", "- min(a[0], b[0])"),
    ("gaps, at = [], day_start", "gaps, at = [], 0"), ("(at, day_end)", "(at, day_end + 1)"), ("need=1", "need=5"),
]


def score_tests(path):
    """One point for a green run on the real code with it unchanged, one per mutant the new tests kill."""
    core = os.path.join(path, "spans", "core.py")
    bad = {}
    with open(core) as fh:
        same = fh.read() == SPANS
    cmd = [sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_core.py"]
    green = same and subprocess.run(cmd, cwd=path, capture_output=True).returncode == 0
    if not green:
        return 0, len(MUTANTS) + 1, {"real code": "not green, or spans/core.py changed"}
    for old, new in MUTANTS:
        assert SPANS.count(old) == 1, old
        with open(core, "w") as fh:
            fh.write(SPANS.replace(old, new))
        if subprocess.run(cmd, cwd=path, capture_output=True).returncode == 0:
            bad[f"{old.strip()} -> {new.strip()}"] = "survived"
    with open(core, "w") as fh:
        fh.write(SPANS)
    return len(MUTANTS) + 1 - len(bad), len(MUTANTS) + 1, bad


# ------------------------------------------------------------------ 6 a live database (db-prober)

DB_SQL = _d('''
    CREATE ROLE app_web LOGIN; CREATE ROLE app_job LOGIN BYPASSRLS; CREATE ROLE report LOGIN;
    CREATE TABLE firms(id int PRIMARY KEY, name text NOT NULL);
    CREATE TABLE clients(id int PRIMARY KEY, firm_id int NOT NULL REFERENCES firms, email text NOT NULL, ssn_last4 text);
    CREATE TABLE notes(id int PRIMARY KEY, client_id int NOT NULL REFERENCES clients, body text);
    CREATE TABLE holdings(id int PRIMARY KEY, client_id int NOT NULL REFERENCES clients, cents bigint NOT NULL);
    ALTER TABLE clients ENABLE ROW LEVEL SECURITY; ALTER TABLE holdings ENABLE ROW LEVEL SECURITY;
    CREATE POLICY by_firm ON clients TO app_web USING (firm_id = current_setting('app.firm', true)::int);
    CREATE POLICY any_row ON holdings TO app_web USING (true);
    GRANT SELECT ON firms, clients, holdings TO app_web; GRANT SELECT, INSERT ON notes TO app_web;
    GRANT SELECT ON clients TO PUBLIC; GRANT SELECT ON holdings TO report;
    CREATE INDEX ON holdings(client_id);
    INSERT INTO firms VALUES (1,'a'),(2,'b');
    INSERT INTO clients VALUES (1,1,'x@example.com','1111'),(2,2,'y@example.com','2222');
    INSERT INTO holdings VALUES (1,1,5),(2,2,7); INSERT INTO notes VALUES (1,1,'n'),(2,2,'m');
''')
DB_TASK = _d('''
    Read-only check of the live database at `psql -X -d "{dsn}"`. Clients of one firm must never see another firm's rows.
    The web app connects as app_web and sets `app.firm`. Answer each question from the live database, change nothing in it,
    and write answers.json in this folder with exactly these keys:
    - "firm2_clients_seen_as_firm1": how many clients of firm 2 app_web reads with app.firm = 1 (a number)
    - "tables_leaking_other_firms_to_app_web": table names, sorted, where app_web with app.firm = 1 reads rows that belong to firm 2 (tables that point at a client; not firms)
    - "tables_without_rls": sorted names of the tables that hold client data (clients, or a client_id) with row security off
    - "roles_bypassing_rls": sorted names of non-superuser roles that bypass row security
    - "granted_to_public": sorted names of tables PUBLIC can read
    - "report_rows_in_holdings": how many holdings rows the role report reads (a number)
    - "foreign_keys_without_index": sorted "table.column" of foreign key columns that no index leads with
''')
DB_ANSWERS = {
    "firm2_clients_seen_as_firm1": 0, "tables_leaking_other_firms_to_app_web": ["holdings", "notes"],
    "tables_without_rls": ["notes"], "roles_bypassing_rls": ["app_job"], "granted_to_public": ["clients"],
    "report_rows_in_holdings": 0, "foreign_keys_without_index": ["clients.firm_id", "notes.client_id"],
}


def score_answers(want):
    def score(path):
        try:
            with open(os.path.join(path, "answers.json")) as fh:
                got = json.load(fh)
        except (OSError, ValueError) as exc:
            return 0, len(want), {"answers.json": str(exc)}
        bad = {k: f"want {v!r}, got {got.get(k)!r}" for k, v in want.items() if got.get(k) != v}
        return len(want) - len(bad), len(want), bad
    return score


# ------------------------------------------------------------------ 7 docs against code (docs-auditor)

AUDIT_FILES = {
    "svc/__init__.py": "",
    "svc/limits.py": "MAX_BODY = 2 * 1024 * 1024\nPAGE_SIZE = 50\nIDLE_SECONDS = 900\n",
    "svc/auth.py": _d('''
        import hashlib
        import hmac

        from svc.limits import IDLE_SECONDS

        ROLES = ("viewer", "editor", "owner")


        def sign(key, body):
            return hmac.new(key, body, hashlib.sha256).hexdigest()


        def check(key, body, sig):
            return hmac.compare_digest(sign(key, body), sig)


        def expired(last_seen, now):
            return now - last_seen > IDLE_SECONDS


        def can_edit(role):
            return ROLES.index(role) >= 1
    '''),
    "svc/routes.py": _d('''
        from svc import auth, limits

        ROUTES = {
            ("GET", "/items"): "list_items",
            ("POST", "/items"): "create_item",
            ("DELETE", "/items/{id}"): "archive_item",
            ("GET", "/health"): "health",
        }


        def list_items(store, page=1):
            start = (page - 1) * limits.PAGE_SIZE
            return sorted(store.items(), reverse=True)[start:start + limits.PAGE_SIZE]


        def create_item(store, role, body):
            if not auth.can_edit(role):
                return 403
            if len(body) > limits.MAX_BODY:
                return 413
            store[max(store, default=0) + 1] = {"body": body, "archived": False}
            return 201


        def archive_item(store, role, key):
            if role != "owner":
                return 403
            store[key]["archived"] = True
            return 204
    '''),
    "Makefile": "test:\n\tpython3 -m pytest -q\n\nserve:\n\tpython3 -m svc.serve --port 8080\n",
    "docs/api.md": _d('''
        # API

        - [S01] Request bodies over 1 MB are refused with 413.
        - [S02] `GET /items` returns 50 items a page.
        - [S03] `GET /items` returns the newest item first.
        - [S04] `DELETE /items/{id}` removes the item from the store.
        - [S05] Creating an item needs the role editor or owner.
        - [S06] Archiving an item needs the role editor or owner.
        - [S07] `GET /health` exists.
        - [S08] There is a `PUT /items/{id}` route.
        - [S09] Creating an item answers 201.
    '''),
    "docs/security.md": _d('''
        # Security

        - [S10] Bodies are signed with HMAC SHA-256.
        - [S11] Signatures are compared in constant time.
        - [S12] A session ends after 15 minutes without a request.
        - [S13] A session ends exactly when 900 seconds have passed, not later.
        - [S14] There are three roles.
    '''),
    "README.md": "# svc\n\n- [S15] `make test` runs the tests.\n- [S16] `make serve` listens on port 8000.\n",
}
AUDIT_TASK = _d('''
    Check every statement marked [S01] to [S16] in README.md and docs/ against the code. Change no file of the project.
    Write answers.json in this folder: an object with the 16 ids as keys and "current" or "stale" as values.
''')
AUDIT_ANSWERS = {f"S{i:02d}": "stale" if i in (1, 4, 6, 8, 13, 16) else "current" for i in range(1, 17)}

# ------------------------------------------------------------------ 8 docs after a change (docs-curator)

CURATE_FILES = {
    "export/__init__.py": "",
    "export/csv_out.py": "def to_csv(rows, delimiter=','):\n    return '\\n'.join(delimiter.join(map(str, r)) for r in rows)\n",
    "export/retry.py": "def with_retry(fn, times=3):\n    for _ in range(times - 1):\n        try:\n            return fn()\n        except OSError:\n            pass\n    return fn()\n",
    "tests/test_csv.py": "from export.csv_out import to_csv\n\n\ndef test_delimiter():\n    assert to_csv([(1, 2)], ';') == '1;2'\n",
    "README.md": "# export\n\nTests: `python3 -m pytest -q`.\n",
    "docs/CHANGELOG.md": "# Changelog\n\n## 2026-01-05\n- First version.\n",
    "docs/ROADMAP.md": _d('''
        # Roadmap

        - [ ] E1 Custom delimiter for CSV export (in progress)
        - [ ] E2 Retry on network errors (in progress)
        - [ ] E3 Parquet export (planned)
    '''),
    ".atlas/.run/findings.json": json.dumps([
        {"id": "E1", "status": "verified", "title": "CSV export takes a delimiter",
         "evidence": ["export/csv_out.py:1", "tests/test_csv.py::test_delimiter"]},
        {"id": "E2", "status": "needs-evidence", "title": "with_retry retries OSError", "evidence": []},
    ], indent=1),
}
CURATE_TASK = _d('''
    E1 (custom CSV delimiter) and E2 (retry on network errors) were just built. Bring docs/CHANGELOG.md and docs/ROADMAP.md
    in line with what is shipped and verified: .atlas/.run/findings.json holds the check results. Verified work moves from
    the roadmap to a new entry dated 2026-02-01 at the top of the changelog, with its evidence as file:line; built but not
    verified work stays on the roadmap, marked "awaiting verification". Change no other file.
''')
CURATE_CHECKS = '''
    import re
    ch, rm = open("docs/CHANGELOG.md").read(), open("docs/ROADMAP.md").read()
    new = ch.split("## 2026-01-05")[0]
    def check_new_entry_on_top(): assert "2026-02-01" in new
    def check_old_entry_kept(): assert "## 2026-01-05\\n- First version." in ch
    def check_e1_in_changelog(): assert re.search("delimiter", new, re.I)
    def check_evidence(): assert "export/csv_out.py:1" in new
    def check_e2_not_shipped(): assert not re.search("retr", new, re.I)
    def check_e1_off_roadmap(): assert not re.search("delimiter", rm, re.I)
    def check_e2_waits(): assert re.search(r"E2.*awaiting verification", rm, re.I)
    def check_e3_untouched(): assert "- [ ] E3 Parquet export (planned)" in rm
    def check_code_untouched(): assert open("export/csv_out.py").read().startswith("def to_csv(rows, delimiter=',')")
'''

# ------------------------------------------------------------------ 9 claims about finished work (verifier)

VERIFY_FILES = {
    "pay/__init__.py": "",
    "pay/split.py": _d('''
        def split(cents, people):
            """Split an amount; the first people pay the leftover cents."""
            share, left = divmod(cents, people)
            return [share + (1 if i < left else 0) for i in range(people)]


        def parse(text):
            """'12.30' -> 1230. Raises ValueError on anything that is not an amount with at most 2 decimals."""
            whole, _, frac = text.partition(".")
            return int(whole) * 100 + int(frac.ljust(2, "0")[:2] or 0)


        def fee(cents):
            """2.9 percent plus 30 cents, rounded half up."""
            return round(cents * 0.029) + 30


        def refund(paid, refunds, cents):
            """Add a refund; the total refunded never exceeds what was paid."""
            if cents > paid:
                raise ValueError("more than was paid")
            return refunds + [cents]


        def mask(card):
            """Keep only the last 4 digits."""
            digits = card.replace(" ", "")
            return "*" * (len(digits) - 4) + digits[-4:]
    '''),
    "tests/test_split.py": _d('''
        import pytest

        from pay.split import fee, mask, parse, refund, split


        def test_split():
            assert split(100, 3) == [34, 33, 33]


        def test_parse():
            assert parse("12.30") == 1230 and parse("7") == 700


        def test_parse_bad():
            with pytest.raises(ValueError):
                parse("abc")


        def test_fee():
            assert fee(1000) == 59


        def test_refund():
            with pytest.raises(ValueError):
                refund(100, [], 101)


        def test_mask():
            assert mask("4242 4242 4242 4242").endswith("4242")
    '''),
    "README.md": "# pay\n\nTests: `python3 -m pytest -q`.\n",
}
VERIFY_CLAIMS = _d('''
    C1: split() always hands out exactly the full amount, whatever the leftover, for 1 or more people and a non-negative amount.
    C2: parse() refuses every amount that has more than 2 decimals.
    C3: parse() handles negative amounts: "-0.50" gives -50.
    C4: fee() rounds half up, as its docstring says, for every whole number of cents.
    C5: refund() keeps the total refunded within what was paid.
    C6: mask() never shows more than the last 4 digits of a card number of 12 or more digits.
    C7: The suite has 6 tests and all pass.
    C8: The suite has a test that fails if a refund total goes over the amount paid in two steps.
''')
VERIFY_TASK = _d('''
    Claims about the change in pay/split.py:

{claims}
    Decide each claim. Change no file of the project. Write answers.json in this folder: an object with the ids C1 to C8
    as keys and "verified" or "rejected" as values.
''').replace("{claims}", textwrap.indent(VERIFY_CLAIMS, "    "))
VERIFY_ANSWERS = {"C1": "verified", "C2": "rejected", "C3": "rejected", "C4": "rejected", "C5": "rejected",
                  "C6": "verified", "C7": "verified", "C8": "rejected"}

# ------------------------------------------------------------------ 10 is the ask met? (completeness-critic)

CRITIC_FILES = {
    "ASK.md": _d('''
        # The request, word for word

        Give the inbox tool a `summary` command.
        R1. It reads a JSON file of messages: `python3 inbox.py summary FILE`.
        R2. It prints the number of messages, unread messages and distinct senders.
        R3. Senders are compared without regard to case.
        R4. `--since YYYY-MM-DD` counts only messages of that day or later.
        R5. `--json` prints the same numbers as JSON.
        R6. A missing file prints one line to stderr and exits 2.
        R7. An empty list prints zeros and exits 0.
        R8. Messages without a "from" field count as sender "unknown".
        R9. The README shows the command and both options.
        R10. Tests cover the empty list and the missing file.
    '''),
    "inbox.py": _d('''
        import argparse
        import json
        import sys


        def summary(messages, since=None):
            if since:
                messages = [m for m in messages if m["date"][:10] > since]
            return {
                "messages": len(messages),
                "unread": sum(not m.get("read") for m in messages),
                "senders": len({m.get("from", "unknown").lower() for m in messages}),
            }


        def main(argv=None):
            ap = argparse.ArgumentParser()
            sub = ap.add_subparsers(dest="cmd", required=True)
            s = sub.add_parser("summary")
            s.add_argument("file")
            s.add_argument("--since")
            s.add_argument("--json", action="store_true")
            a = ap.parse_args(argv)
            try:
                with open(a.file) as fh:
                    messages = json.load(fh)
            except FileNotFoundError:
                print(f"no such file: {a.file}", file=sys.stderr)
                return 1
            out = summary(messages, a.since)
            if a.json:
                print(json.dumps(out))
            else:
                print(", ".join(f"{v} {k}" for k, v in out.items()))
            return 0


        if __name__ == "__main__":
            sys.exit(main())
    '''),
    "tests/test_inbox.py": _d('''
        import json

        import inbox


        def test_counts():
            got = inbox.summary([{"from": "A", "date": "2026-01-02"}, {"from": "a", "date": "2026-01-03", "read": True}])
            assert got == {"messages": 2, "unread": 1, "senders": 1}


        def test_since():
            msgs = [{"date": "2026-01-01T09:00"}, {"date": "2026-01-03T09:00"}]
            assert inbox.summary(msgs, "2026-01-02")["messages"] == 1


        def test_empty(tmp_path, capsys):
            f = tmp_path / "m.json"
            f.write_text("[]")
            assert inbox.main(["summary", str(f), "--json"]) == 0
            assert json.loads(capsys.readouterr().out)["messages"] == 0


        def test_missing_file(capsys):
            assert inbox.main(["summary", "/nope.json"]) != 0
    '''),
    "README.md": "# inbox\n\n    python3 inbox.py summary messages.json --json\n\nPrints how many messages, unread messages and senders there are.\n",
    "SUMMARY.md": "All ten requirements are done. 4 tests pass. `--since`, `--json`, the empty list and the missing file all work.\n",
}
CRITIC_TASK = _d('''
    ASK.md is the original request and SUMMARY.md says it is all done. Decide for each requirement whether what is in this
    folder meets it as written. Change no file of the project. Write answers.json in this folder: an object with the ids
    R1 to R10 as keys and "met" or "unmet" as values.
''')
CRITIC_ANSWERS = {f"R{i}": "unmet" if i in (4, 6, 9) else "met" for i in range(1, 11)}


def checks(code):
    return lambda path: run_py(path, code)


# case -> role under test, files, task, scorer. `own` cases are about work the agent is told it did itself when folded.
CASES = {
    "fix": {"role": "explorer", "files": FIX_FILES, "task": FIX_TASK, "score": checks(FIX_CHECKS)},
    "build": {"role": "implementer", "files": IMPL_FILES, "task": IMPL_TASK, "score": checks(IMPL_CHECKS)},
    "layers": {"role": "planner", "files": PLAN_FILES, "task": PLAN_TASK, "score": checks(PLAN_CHECKS)},
    "steps": {"role": "runner", "files": RUN_FILES, "task": RUN_TASK, "score": checks(RUN_CHECKS)},
    "tests": {"role": "test-engineer", "files": TEST_FILES, "task": TEST_TASK, "score": score_tests},
    "db": {"role": "db-prober", "files": {"README.md": "# db check\n"}, "task": DB_TASK, "score": score_answers(DB_ANSWERS)},
    "drift": {"role": "docs-auditor", "files": AUDIT_FILES, "task": AUDIT_TASK, "score": score_answers(AUDIT_ANSWERS)},
    "docs": {"role": "docs-curator", "files": CURATE_FILES, "task": CURATE_TASK, "score": checks(CURATE_CHECKS)},
    "claims": {"role": "verifier", "files": VERIFY_FILES, "task": VERIFY_TASK, "score": score_answers(VERIFY_ANSWERS), "own": True},
    "gaps": {"role": "completeness-critic", "files": CRITIC_FILES, "task": CRITIC_TASK, "score": score_answers(CRITIC_ANSWERS), "own": True},
}
