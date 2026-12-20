"""Offline prototype of Sanad's expense-split ledger.

No storage, no network, no money movement. The point is the arithmetic and the
rules that must survive a real database:

- amounts are integer minor units per currency (never floats);
- an equal split distributes the remainder deterministically, and the parts
  always add back up to the total;
- corrections and undo recompute balances from the event log, so history stays
  auditable instead of being silently overwritten;
- an accidental double submission is refused;
- the monthly export is filtered by a configured timezone and is safe to open in
  a spreadsheet (no formula injection);
- one owner per ledger; nobody else can add, edit or void entries.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta

ADD, VOID, SETTLE = "expense", "void", "settle"


class LedgerError(RuntimeError):
    pass


@dataclass
class Event:
    seq: int
    kind: str
    actor: int
    at: int
    expense_id: int | None = None
    payer: int | None = None
    amount: int = 0
    currency: str = ""
    participants: list = field(default_factory=list)
    note: str = ""
    duplicate_key: str = ""


def split_equal(amount_minor: int, participants: list[int]) -> dict[int, int]:
    """Split an integer amount; the remainder goes to the lowest ids first."""
    people = sorted(set(participants))
    if not people:
        raise LedgerError("no participants")
    if amount_minor <= 0:
        raise LedgerError("amount must be positive")
    base, rest = divmod(amount_minor, len(people))
    shares = {pid: base for pid in people}
    for pid in people[:rest]:
        shares[pid] += 1
    assert sum(shares.values()) == amount_minor
    return shares


class Ledger:
    def __init__(self, owner_id: int, tz_offset_minutes: int = 120):
        self.owner_id = owner_id
        self.tz = timezone(timedelta(minutes=tz_offset_minutes))
        self.events: list[Event] = []
        self._seq = 0
        self._next_expense = 0
        self._seen: set[str] = set()

    # -- guards ------------------------------------------------------
    def _require_owner(self, actor: int) -> None:
        if actor != self.owner_id:
            raise LedgerError("only the ledger owner can change it")

    def _append(self, **kwargs) -> Event:
        self._seq += 1
        event = Event(seq=self._seq, **kwargs)
        self.events.append(event)
        return event

    def _claim_request(self, request_id: str) -> None:
        """Only a repeated request id is a duplicate. Two real identical purchases are not."""
        if not request_id or len(request_id) > 64:
            raise LedgerError("a stable request id is required")
        if request_id in self._seen:
            raise LedgerError("this request was already recorded")
        self._seen.add(request_id)

    def similar_recent(self, payer: int, amount: int, currency: str, participants: list,
                       at: int, window_seconds: int = 120) -> str | None:
        """A hint for the user, never a block."""
        for e in self.live_expenses():
            if (e.payer == payer and e.amount == amount and e.currency == currency.upper()
                    and sorted(e.participants) == sorted(set(participants))
                    and abs(e.at - at) <= window_seconds):
                return f"فيه عملية شبهها اتسجلت قبل كده (#{e.expense_id}). لو دي عملية تانية فعلًا كمّل عادي."
        return None

    # -- writes ------------------------------------------------------
    def add_expense(self, actor: int, payer: int, amount: int, currency: str,
                    participants: list[int], at: int, note: str = "",
                    request_id: str = "", confirm_similar: bool = False) -> int:
        self._require_owner(actor)
        if not isinstance(amount, int) or amount <= 0:
            raise LedgerError("amount must be a positive integer in minor units")
        if len(currency) != 3 or not currency.isalpha():
            raise LedgerError("currency must be a three-letter code")
        split_equal(amount, participants)
        if not request_id or len(request_id) > 64:
            raise LedgerError("a stable request id is required")
        if request_id in self._seen:
            # An exact retry: the same submission arriving twice.
            raise LedgerError("this request was already recorded")
        hint = self.similar_recent(payer, amount, currency, participants, at)
        if hint and not confirm_similar:
            # Nothing is recorded, so the same request id can be reused once the user confirms.
            raise LedgerError(hint)
        self._seen.add(request_id)
        self._next_expense += 1
        self._append(kind=ADD, actor=actor, at=at, expense_id=self._next_expense, payer=payer,
                     amount=amount, currency=currency.upper(), participants=sorted(set(participants)),
                     note=note[:200], duplicate_key=request_id)
        return self._next_expense

    def void_expense(self, actor: int, expense_id: int, at: int, reason: str = "") -> None:
        self._require_owner(actor)
        if not any(e.kind == ADD and e.expense_id == expense_id for e in self.events):
            raise LedgerError("unknown expense")
        if any(e.kind == VOID and e.expense_id == expense_id for e in self.events):
            raise LedgerError("already voided")
        self._append(kind=VOID, actor=actor, at=at, expense_id=expense_id, note=reason[:200])

    def edit_expense(self, actor: int, expense_id: int, at: int, amount: int | None = None,
                     participants: list[int] | None = None) -> int:
        """Correcting an entry voids it and records the corrected version."""
        self._require_owner(actor)
        old = next((e for e in self.events if e.kind == ADD and e.expense_id == expense_id), None)
        if old is None or any(e.kind == VOID and e.expense_id == expense_id for e in self.events):
            raise LedgerError("can only correct a live expense")
        new_amount = amount if amount is not None else old.amount
        new_people = participants if participants is not None else old.participants
        split_equal(new_amount, new_people)
        self._append(kind=VOID, actor=actor, at=at, expense_id=expense_id, note="corrected")
        self._next_expense += 1
        self._append(kind=ADD, actor=actor, at=at, expense_id=self._next_expense, payer=old.payer,
                     amount=new_amount, currency=old.currency, participants=sorted(set(new_people)),
                     note=old.note, duplicate_key="")
        return self._next_expense

    def settle(self, actor: int, payer: int, payee: int, amount: int, currency: str, at: int) -> None:
        self._require_owner(actor)
        if payer == payee or amount <= 0:
            raise LedgerError("invalid settlement")
        self._append(kind=SETTLE, actor=actor, at=at, payer=payer, amount=amount,
                     currency=currency.upper(), participants=[payee])

    # -- reads -------------------------------------------------------
    def live_expenses(self) -> list[Event]:
        voided = {e.expense_id for e in self.events if e.kind == VOID}
        return [e for e in self.events if e.kind == ADD and e.expense_id not in voided]

    def balances(self, currency: str | None = None) -> dict[int, int]:
        """Positive means the person is owed money; negative means they owe."""
        net: dict[int, int] = {}
        for e in self.live_expenses():
            if currency and e.currency != currency.upper():
                continue
            shares = split_equal(e.amount, e.participants)
            net[e.payer] = net.get(e.payer, 0) + e.amount
            for pid, share in shares.items():
                net[pid] = net.get(pid, 0) - share
        for e in self.events:
            if e.kind != SETTLE or (currency and e.currency != currency.upper()):
                continue
            net[e.payer] = net.get(e.payer, 0) + e.amount
            net[e.participants[0]] = net.get(e.participants[0], 0) - e.amount
        assert sum(net.values()) == 0
        return {pid: v for pid, v in sorted(net.items()) if v}

    def month_csv(self, year: int, month: int, currency: str | None = None) -> str:
        def safe(value: str) -> str:
            text = str(value)
            return "'" + text if text[:1] in {"=", "+", "-", "@", "\t", "\r"} else text

        voided = {e.expense_id for e in self.events if e.kind == VOID}
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(["date", "kind", "payer", "amount_minor", "currency", "participants", "note"])
        for e in self.events:
            stamp = datetime.fromtimestamp(e.at, self.tz)
            if (stamp.year, stamp.month) != (year, month):
                continue
            if currency and e.currency != currency.upper():
                continue
            if e.kind == ADD:
                kind = "expense_voided" if e.expense_id in voided else "expense"
            elif e.kind == VOID:
                kind = "correction"
            else:
                kind = "settlement"
            writer.writerow([stamp.strftime("%Y-%m-%d %H:%M"), kind, safe(e.payer), e.amount,
                             safe(e.currency), safe("/".join(map(str, e.participants))), safe(e.note)])
        return buffer.getvalue()
