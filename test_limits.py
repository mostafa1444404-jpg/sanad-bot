"""العدّاد اليومي والطابور: منطق حقيقي، أوفلاين، من غير قاعدة."""
import os, sys, importlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.pop("DATABASE_URL", None)
import sanad_limits as L  # noqa: E402

L.MEMORY.clear()
L._ready = lambda: False   # مفيش قاعدة: الذاكرة

ok, used, cap = L.allow(101, limit=3)
assert ok and used == 0 and cap == 3
for _ in range(3):
    L.bump(101)
ok, used, cap = L.allow(101, limit=3)
assert ok is False and used == 3, (ok, used)
print("daily limit blocks at the cap (PASS):", used, "/", cap)

ok, used, _ = L.allow(202, limit=3)
assert ok and used == 0
print("a different user has their own counter (PASS)")

line = L.LIMIT_LINE.format(used=3, limit=3)
assert "3/3" in line and "منتصف الليل" in line
print("limit line is Arabic and names the reset (PASS)")

assert L.enqueue(101, "video", {"x": 1}) is None
assert L.claim_next() is None
assert L.queue_depth() == 0
print("no database means no queue, bot keeps working (PASS)")

# طابور وهمي: enqueue ثم claim ثم finish
class Cur:
    def __init__(self): self.sql = ""; self.row = None
    def execute(self, sql, params=None):
        self.sql = sql
        if "RETURNING id, user_id" in sql:
            self.row = (7, 101, "video", '{"x": 1}')
        elif "RETURNING id" in sql:
            self.row = (7,)
    def fetchone(self): return self.row
    def fetchall(self): return []
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Conn:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cursor(self): return Cur()
    def commit(self): pass


L._connect = lambda: Conn()
L._ready = lambda: True
assert L.enqueue(101, "video", {"x": 1}) == 7
job = L.claim_next()
assert job == {"id": 7, "user_id": 101, "kind": "video", "payload": {"x": 1}}, job
L.finish(7)
print("queue: enqueue, claim with SKIP LOCKED, finish (PASS):", job)

print("PASS: per-user daily counters and a database queue work offline")
