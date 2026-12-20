"""Proves preference state can live outside the bot process (stand-in for an external DB)."""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).parent
snap = Path(tempfile.mkdtemp()) / 'prefs.json'
env = dict(os.environ, BOT_TOKEN='123456:x', GEMINI_API_KEY='k', SANAD_OWNER_ID='101',
           SANAD_STORE='json', SANAD_STORE_PATH=str(snap))

write = f'''
import importlib.util, sys, tempfile
from pathlib import Path
spec = importlib.util.spec_from_file_location("b", r"{ROOT / 'bot.py'}")
m = importlib.util.module_from_spec(spec); sys.modules["b"] = m; spec.loader.exec_module(m)
m.init(tempfile.mkdtemp())
m.set_persona(101, "coach")
m.set_persona(202, "quick")
print("wrote", m._prefs().name, m.get_persona(101))
'''
read = f'''
import importlib.util, sys, tempfile
from pathlib import Path
spec = importlib.util.spec_from_file_location("b", r"{ROOT / 'bot.py'}")
m = importlib.util.module_from_spec(spec); sys.modules["b"] = m; spec.loader.exec_module(m)
m.init(tempfile.mkdtemp())
print("read", m._prefs().name, m.get_persona(101), m.get_persona(202), m.get_persona(303))
m.set_persona(101, None)
print("after-clear", m.get_persona(101))
'''
a = subprocess.run([sys.executable, '-c', write], capture_output=True, text=True, env=env)
b = subprocess.run([sys.executable, '-c', read], capture_output=True, text=True, env=env)
print('process 1:', a.stdout.strip() or a.stderr.strip()[-300:])
print('process 2:', b.stdout.strip() or b.stderr.strip()[-300:])
assert 'wrote external-file coach' in a.stdout, a.stdout + a.stderr[-500:]
assert 'read external-file coach quick None' in b.stdout, b.stdout + b.stderr[-500:]
assert 'after-clear None' in b.stdout
saved = json.loads(snap.read_text())
assert '101' not in saved and saved.get('202') == 'quick', saved

# default backend stays the local sqlite file
env2 = dict(os.environ, BOT_TOKEN='123456:x', GEMINI_API_KEY='k', SANAD_OWNER_ID='101')
env2.pop('SANAD_STORE', None)
c = subprocess.run([sys.executable, '-c', write.replace('m.set_persona(202, "quick")', 'pass')],
                   capture_output=True, text=True, env=env2)
assert 'wrote sqlite coach' in c.stdout, c.stdout + c.stderr[-400:]
print('PASS: preferences survive a process restart when the store is external; sqlite remains the default')

# preflight must fail closed on backlog, webhook or the wrong bot
pre = f'''
import importlib.util, sys, tempfile
from pathlib import Path
spec = importlib.util.spec_from_file_location("b", r"{ROOT / 'bot.py'}")
m = importlib.util.module_from_spec(spec); sys.modules["b"] = m; spec.loader.exec_module(m)
ok = m._preflight_ok
assert ok("sanad1_ai_bot", "", 0)
assert not ok("other_bot", "", 0)
assert not ok("sanad1_ai_bot", "https://x", 0)
assert not ok("sanad1_ai_bot", "", 1)
assert not ok("sanad1_ai_bot", "", None)
assert not ok("sanad1_ai_bot", "", "0")
print("preflight fail-closed ok")
'''
r = subprocess.run([sys.executable, '-c', pre], capture_output=True, text=True, env=env2)
print('preflight:', r.stdout.strip() or r.stderr.strip()[-300:])
assert 'preflight fail-closed ok' in r.stdout

