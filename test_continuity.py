"""Offline acceptance test for id-keyed continuity. No Telegram, no live storage."""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from continuity import Continuity, ContinuityError

store = Path(tempfile.mkdtemp()) / 'continuity.json'
mustafa = 701          # stable Telegram user id
other = 702

c = Continuity(store)
assert not c.is_remembered(mustafa)
try:
    c.list_items(mustafa)
    raise AssertionError('read before opt-in')
except ContinuityError as exc:
    print('nothing is kept before opt-in (PASS):', exc)

c.remember(mustafa)
c.save_item(mustafa, 'quote-omar', 'draft', {'title': 'عرض عمر', 'total_minor': 450000, 'currency': 'EGP'})
c.save_item(mustafa, 'list-omar', 'list', {'items': ['بنود', 'كميات']})
c.save_item(mustafa, 'remind-thu', 'task', {'when': 'الخميس', 'what': 'مراجعة العرض'})
assert len(c.list_items(mustafa)) == 3
print('three linked items saved for one account (PASS)')

# the chat is deleted on the user's side: nothing here depends on a chat id
fresh = Continuity(store)
draft = fresh.get_item(mustafa, 'quote-omar')
assert draft and draft['payload']['total_minor'] == 450000
print('same account, reopened chat, work is still there (PASS)')

# a different account sees nothing
assert not fresh.is_remembered(other)
try:
    fresh.list_items(other)
    raise AssertionError('other account read data')
except ContinuityError as exc:
    print('another account cannot read it (PASS):', exc)

# changing the username changes nothing, because the key is the numeric id
fresh.save_item(mustafa, 'quote-omar', 'draft', {'title': 'عرض عمر', 'total_minor': 450000, 'currency': 'EGP', 'handle_changed': True})
assert len(fresh.list_items(mustafa, 'draft')) == 1
print('username change is irrelevant to the key (PASS)')

# a restart is a new process reading the same store
script = f'''
import sys
sys.path.insert(0, r"{Path(__file__).parent}")
from continuity import Continuity
c = Continuity(r"{store}")
print("restart", c.is_remembered(701), len(c.list_items(701)), c.get_item(701, "quote-omar")["payload"]["currency"])
'''
r = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True)
print('restart:', r.stdout.strip() or r.stderr.strip()[-200:])
assert 'restart True 3 EGP' in r.stdout

# explicit deletion is the app's own action, and it is complete
assert fresh.delete_item(mustafa, 'quote-omar')
assert fresh.get_item(mustafa, 'quote-omar') is None
assert fresh.forget(mustafa) and not fresh.is_remembered(mustafa)
try:
    fresh.list_items(mustafa)
    raise AssertionError('data survived forget')
except ContinuityError:
    print('explicit deletion removes everything and stops access (PASS)')

print('PASS: continuity keyed to the account id, survives restart, isolated and deletable')
