"""Offline test of the Postgres preference store against a fake driver.

Proves the SQL shape and the interface; the real database is exercised by the
Render restart probe, not here.
"""
import sys, types

class FakeCursor:
    def __init__(self, state):
        self.state = state; self.sql = ""; self.params = ()
    def execute(self, sql, params=()):
        self.sql = " ".join(sql.split()); self.params = params
        up = self.sql.upper()
        if up.startswith("CREATE TABLE"): return
        if up.startswith("SELECT MODE"):
            self._row = (self.state.get(self.params[0]),) if self.params[0] in self.state else None; return
        if up.startswith("INSERT INTO"):
            self.state[self.params[0]] = self.params[1]; self._row = None; return
        if up.startswith("DELETE FROM"):
            self.state.pop(self.params[0], None); self._row = None; return
        raise AssertionError("unexpected sql: " + self.sql)
    def fetchone(self): return getattr(self, "_row", None)
    def __enter__(self): return self
    def __exit__(self, *a): return False

class FakeConn:
    def __init__(self, state): self.state = state
    def cursor(self): return FakeCursor(self.state)
    def commit(self): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False

class FakePsycopg(types.ModuleType):
    def __init__(self):
        super().__init__("psycopg"); self.state = {}; self.connects = 0
    def connect(self, dsn, connect_timeout=10):
        assert dsn.startswith("postgresql://"), dsn
        self.connects += 1
        return FakeConn(self.state)

fake = FakePsycopg()
sys.modules["psycopg"] = fake

import importlib.util
spec = importlib.util.spec_from_file_location("b", "bot.py")
bot = importlib.util.module_from_spec(spec); sys.modules["b"] = bot; spec.loader.exec_module(bot)
PostgresPrefs = bot.PostgresPrefs

store = PostgresPrefs("postgresql://user:pw@host/db?sslmode=require")
assert store.name == "postgres"
assert store.get(101) is None
store.set(101, "coach")
assert store.get(101) == "coach"
store.set(101, "quick")
assert store.get(101) == "quick"
store.set(101, None)
assert store.get(101) is None

# a second instance (new process equivalent) reads the same state
other = PostgresPrefs("postgresql://user:pw@host/db?sslmode=require")
other.set(202, "coach")
assert store.get(202) == "coach"

# missing dsn and missing driver both fail loudly instead of falling back
try:
    PostgresPrefs("")
    raise AssertionError("empty dsn must fail")
except RuntimeError as exc:
    assert "DATABASE_URL" in str(exc)

# غياب المكتبة بيتمثّل صريح (None في sys.modules) بدل الاعتماد على إنها مش متسطبة
saved = sys.modules.pop("psycopg")
sys.modules["psycopg"] = None
try:
    try:
        PostgresPrefs("postgresql://u:p@h/d")
        raise AssertionError("missing driver must fail")
    except RuntimeError as exc:
        assert "psycopg is not installed" in str(exc)
finally:
    if saved is None:
        sys.modules.pop("psycopg", None)
    else:
        sys.modules["psycopg"] = saved

print("PASS: postgres prefs store keeps state across instances, clears on delete, fails loudly without dsn or driver")
