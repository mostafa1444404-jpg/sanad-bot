"""اختبار راوتر النوايا على كلام عادي: ولا جملة تطلع سؤال توضيح."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import sanad_intent as intents  # noqa: E402

SENTENCES = [
    "عامل اي",
    "ازيك",
    "اخبارك",
    "ايه الاخبار",
    "صباح الخير",
    "مساء الخير",
    "تصبح على خير",
    "وحشتني",
    "تمام",
    "ماشي",
    "تسلم",
    "شكرا",
    "ايه رأيك في القهوة",
    "ايه الجديد",
    "مالك",
    "انت مين",
    "بتعمل ايه",
    "نايم",
    "صاحي",
    "ازيك يا صاحبي",
    "عامل ايه يا سند",
    "السلام عليكم",
    "اهلا بيك",
    "كله تمام",
    "اخبارك ايه يا صاحبي",
    "عامل إيه",
    "إزيك",
    "صباحو",
    "الدنيا عامله ايه",
    "انت فين",
]


def main() -> None:
    rows = []
    bad = []
    for text in SENTENCES:
        kind = intents.detect(text)
        ask = intents.needs_clarification(kind, text)
        rows.append((text, kind, ask))
        if ask:
            bad.append((text, kind, ask))

    width = max(len(t) for t, _, _ in rows)
    for text, kind, ask in rows:
        print(f"{text:<{width}} | kind={kind:<8} | clarification={'YES -> ' + ask if ask else 'لا'}")
    print()
    print(f"عدد الجمل: {len(rows)} | اللي طلع فيها سؤال توضيح: {len(bad)}")
    assert not bad, bad

    # الكلمة الواحدة بتروح للموديل برضه — مفيش سؤال توضيح خلاص
    singles = ["هلوو", "ايه", "تمام", "ماشي", "لا", "ايوه", "كوباية", "ازيكك",
               "تمامم", "حبيبيي", "هلو", "صباحو", "يسعد صباحك", "اخبار الدنيا", "مالك"]
    for text in singles:
        kind = intents.detect(text)
        ask = intents.needs_clarification(kind, text)
        print(f"{text:<12} | kind={kind:<8} | clarification={'YES' if ask else 'لا'}")
        assert ask is None, (text, ask)
    assert intents.needs_clarification("unclear", "") is None
    assert intents.detect("هلوو") == "greeting" and intents.detect("ازيكك") == "greeting"
    print("PASS: ولا جملة ولا كلمة واحدة طلعت سؤال توضيح — كله بيروح للموديل")


if __name__ == "__main__":
    main()
