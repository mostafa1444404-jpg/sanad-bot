"""Offline test for the expense-split ledger prototype. No money moves, no storage."""
import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ledger import Ledger, LedgerError, split_equal

owner, omar, karim = 601, 602, 603

# arithmetic: integer minor units, remainder distributed, parts add up
assert split_equal(60000, [owner, omar, karim]) == {601: 20000, 602: 20000, 603: 20000}
assert split_equal(60001, [601, 602, 603]) == {601: 20001, 602: 20000, 603: 20000}
assert split_equal(100, [601, 602, 603]) == {601: 34, 602: 33, 603: 33}
assert sum(split_equal(999, [601, 602]).values()) == 999
print('split arithmetic exact, remainder deterministic (PASS)')

book = Ledger(owner)
when = 1_766_000_000  # fixed timestamp for a stable month in the test
eid = book.add_expense(owner, owner, 60000, 'EGP', [owner, omar, karim], when, 'قهوة', request_id='r1')
assert book.balances('EGP') == {601: 40000, 602: -20000, 603: -20000}
print('600 split three ways: owner is owed 400, others owe 200 each (PASS)')

try:
    book.add_expense(owner, owner, 60000, 'EGP', [owner, omar, karim], when, request_id='r1')
    raise AssertionError('retry accepted')
except LedgerError as exc:
    print('retried request id refused (PASS):', exc)

try:
    book.add_expense(owner, owner, 60000, 'EGP', [owner, omar, karim], when + 20, request_id='r2')
    raise AssertionError('similar expense blocked outright')
except LedgerError as exc:
    print('similar expense warns instead of blocking (PASS):', exc)
second = book.add_expense(owner, owner, 60000, 'EGP', [owner, omar, karim], when + 20,
                          request_id='r2', confirm_similar=True)
assert second != eid
book.void_expense(owner, second, when + 30, 'اختبار')
print('override records the second real expense (PASS)')

try:
    book.add_expense(omar, omar, 5000, 'EGP', [omar], when, request_id='r3')
    raise AssertionError('non-owner wrote')
except LedgerError as exc:
    print('non-owner cannot write (PASS):', exc)

try:
    book.add_expense(owner, owner, -100, 'EGP', [owner], when, request_id='rneg')
    raise AssertionError('negative accepted')
except LedgerError as exc:
    print('negative amount refused (PASS):', exc)

# correction recomputes balances instead of silently overwriting
corrected = book.edit_expense(owner, eid, when + 60, amount=30000)
assert book.balances('EGP') == {601: 20000, 602: -10000, 603: -10000}
print('correction recomputed balances (PASS)')

book.void_expense(owner, corrected, when + 120, 'اتسجلت بالغلط')
assert book.balances('EGP') == {}
print('void removes the effect and keeps history (PASS):', len(book.events), 'events')

# a settlement reduces what is owed
eid2 = book.add_expense(owner, omar, 9000, 'EGP', [omar, karim], when + 300, 'تاكسي', request_id='r4')
assert book.balances('EGP') == {602: 4500, 603: -4500}
book.settle(owner, karim, omar, 4500, 'EGP', when + 400)
assert book.balances('EGP') == {}
print('settlement clears the balance (PASS)')

# month export: filtered by configured timezone, safe for spreadsheets
book.add_expense(owner, owner, 1200, 'EGP', [owner, omar], when + 900, '=SUM(A1:A9)', request_id='r5')
text = book.month_csv(2025, 12)
rows = list(csv.reader(io.StringIO(text)))
assert rows[0][0] == 'date' and len(rows) > 2
assert any(cell.startswith("'=") for row in rows for cell in row), 'formula not neutralised'
print('CSV escapes formula injection (PASS)')
assert book.month_csv(1999, 1).count('\n') == 1
print('CSV filtered to the requested month (PASS)')

print('PASS: ledger keeps integer arithmetic, owner-only writes, audit trail, dedupe and safe CSV')
