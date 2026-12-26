"""Run all checks: python check.py   (or one task: python check.py 5)"""
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import redis

import tasks as t

r = redis.Redis(db=15, decode_responses=True)


def run(f, n):
    with ThreadPoolExecutor(n) as p:
        return list(p.map(lambda _: f(), range(n)))


def c1():
    d = {1: {"name": "Ravi"}}
    n = []

    def db(i):
        n.append(i)
        return d.get(i)

    assert t.get_user(r, 1, db) == d[1]
    assert t.get_user(r, 1, db) == d[1] and len(n) == 1, "second read must hit cache"
    assert 55 <= r.ttl("user:1") <= 70
    assert t.get_user(r, 2, db) is None and t.get_user(r, 2, db) is None
    assert len(n) == 2, "cache missing users too"
    t.update_user(r, 1, {"name": "Amy"}, d.__setitem__)
    assert t.get_user(r, 1, db) == {"name": "Amy"}


def c2():
    n = []

    def load():
        n.append(1)
        time.sleep(0.2)
        return "v"

    assert run(lambda: t.get_hot(r, "hot", load), 20) == ["v"] * 20
    assert len(n) == 1, f"load ran {len(n)} times"


def limiter(f, key):
    assert sum(run(lambda: f(r, "a", 5, 1), 20)) == 5
    assert r.ttl(key) >= 0, "key needs an expiry"
    time.sleep(2.1)
    assert f(r, "a", 5, 1)


def c3():
    limiter(t.allow_fixed, "rate:a")


def c4():
    limiter(t.allow_sliding, "slide:a")


def c5():
    a = t.lock(r, "x", 5)
    assert a and t.lock(r, "x", 5) is None
    assert t.unlock(r, "x", "wrong") is False
    assert t.unlock(r, "x", a) is True
    assert t.lock(r, "x", 5)


def c6():
    assert t.send_otp(r, "9", "1234") and not t.send_otp(r, "9", "5555")
    assert 0 < r.ttl("otp:9") <= 120
    assert not t.verify_otp(r, "9", "0000")
    assert t.verify_otp(r, "9", "1234")
    assert not t.verify_otp(r, "9", "1234"), "single use"
    t.send_otp(r, "9", "1234")
    for _ in range(3):
        t.verify_otp(r, "9", "0000")
    assert not t.verify_otp(r, "9", "1234"), "locked after 3 tries"


def c7():
    s = t.login(r, 7, 100)
    r.expire(f"sess:{s}", 10)
    assert t.get_session(r, s, 100) == {"uid": "7"}
    assert r.ttl(f"sess:{s}") > 90
    assert t.get_session(r, "none") is None


def c8():
    for u, p in [("a", 10), ("b", 30), ("c", 20), ("a", 25)]:
        t.add_points(r, u, p)
    assert t.top(r, 2) == [("a", 35), ("b", 30)]
    assert t.rank(r, "c") == 3 and t.rank(r, "z") is None


def c9():
    out = []

    def bad(j):
        raise ValueError

    t.add_job(r, {"id": 1})
    t.add_job(r, {"id": 2})
    assert t.work(r, lambda j: out.append(j["id"]))
    assert t.work(r, lambda j: out.append(j["id"]))
    assert out == [1, 2] and r.llen("doing") == 0, "FIFO and ack"
    assert t.work(r, bad) is False
    t.add_job(r, {"id": 3})
    for _ in range(3):
        t.work(r, bad)
    assert r.llen("dead") == 1 and r.llen("jobs") == 0 and r.llen("doing") == 0
    r.lpush("doing", '{"id": 4}')
    t.recover(r)
    assert r.llen("jobs") == 1 and r.llen("doing") == 0


def c10():
    r.set("stock:tv", 10)
    assert sum(run(lambda: t.buy(r, "tv"), 50)) == 10
    assert r.get("stock:tv") == "0"


def c11():
    n = []

    def charge():
        n.append(1)
        time.sleep(0.1)
        return "paid"

    out = run(lambda: t.pay(r, "q1", charge), 10)
    assert len(n) == 1, "charged more than once"
    assert set(out) <= {"paid", "pending"} and t.pay(r, "q1", charge) == "paid"

    def fail():
        raise ValueError

    try:
        t.pay(r, "q2", fail)
    except ValueError:
        pass
    assert t.pay(r, "q2", charge) == "paid", "retry after failure"


def c12():
    assert t.notify(r, "news", "lost") == 0
    p = r.pubsub(ignore_subscribe_messages=True)
    p.subscribe("news")
    p.get_message(timeout=1)
    assert t.notify(r, "news", "hi") == 1
    end = time.time() + 2
    m = None
    while not m and time.time() < end:
        m = p.get_message(timeout=0.1)
    p.close()
    assert m["data"] == "hi"


if __name__ == "__main__":
    r.ping()
    if r.dbsize() and not r.exists("lab"):
        sys.exit("Redis db 15 has other data. Stopping so it isn't erased.")
    ids = [int(x) for x in sys.argv[1:]] or range(1, 13)
    ok = 0
    for i in ids:
        r.flushdb()
        r.set("lab", 1)
        try:
            globals()[f"c{i}"]()
            print(f"{i:2} PASS")
            ok += 1
        except NotImplementedError:
            print(f"{i:2} TODO")
        except Exception as e:
            print(f"{i:2} FAIL {type(e).__name__}: {e}")
    r.flushdb()
    print(f"{ok}/{len(ids)} passed")
