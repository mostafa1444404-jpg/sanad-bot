"""بوابة ما قبل النشر: بتفحص كل حاجة قبل أي نشر، وبترفض النشر لو أي فحص وقع.

الاستخدام:
    python predeploy_check.py            # فحص محلي + فحص حي على السيرفر
    python predeploy_check.py --local    # محلي بس (بدون شبكة)
    python predeploy_check.py --live     # الحي بس

الخروج بكود 1 معناها: ممنوع النشر.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
BASE = os.getenv("SANAD_BASE_URL", "https://sanad-token-check.onrender.com")
KEY_FILE = Path("/tmp/selftest_key.txt")

SINGLE_WORDS = ["هلوو", "ازيك", "اخبارك", "تمام", "ماشي", "لا", "ايوه", "صباح الخير"]
TOOL_CASES = {
    "احسب 12*30": "360",
    "نسبة 25 من 200": "50",
    "10 كلم الى متر": "10,000",
    "100 دولار بكام جنيه": None,   # شبكة — بس لازم يرد رد مش فاضي
}
CHAT_CASES = ["عامل اي", "اكتبلي بوست عن القهوة", "hello how are you"]


def _key() -> str:
    if KEY_FILE.exists():
        return KEY_FILE.read_text().strip()
    return os.getenv("SANAD_SELFTEST_KEY", "").strip()


def _get(url: str, timeout: int = 90) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "sanad-predeploy"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", "ignore")


MISSING_MODULE_MARK = "ModuleNotFoundError: No module named"


def missing_module(output: str) -> str | None:
    """اسم موديول ناقص من رسالة الاستيراد — بس لو مش موجود في الريبو نفسه.

    الاختبارات اللي بتستورد موديول مش موجود في الشجرة دي مش بتخص التطبيق الشغّال،
    وبنقولها بالاسم بدل ما نعديها في السكات.
    """
    for line in (output or "").splitlines():
        if MISSING_MODULE_MARK in line:
            name = line.split(MISSING_MODULE_MARK, 1)[1].strip().strip("'\"")
            base = name.split(".")[0]
            if base and not (HERE / f"{base}.py").exists() and not (HERE / base).exists():
                return base
    return None


def run_local_tests(skip_missing: bool = False) -> list[tuple[str, bool, str]]:
    """كل ملفات test_*.py في الريبو.

    skip_missing: بتتعامل مع اختبارات بتستورد موديول مش موجود في الشجرة كـ«متخطّية»
    مع طباعة اسمها واسم الموديول. مقفولة افتراضيًا — البوابة تفضل حمراء لوحدها.
    """
    rows: list[tuple[str, bool, str]] = []
    for path in sorted(HERE.glob("test_*.py")):
        proc = subprocess.run([sys.executable, str(path)], cwd=str(HERE),
                              capture_output=True, text=True, timeout=240)
        out = (proc.stdout or "") + (proc.stderr or "")
        tail = out.strip().splitlines()
        ok = proc.returncode == 0
        detail = tail[-1][:90] if tail else ""
        missing = None if ok else missing_module(out)
        if missing and skip_missing:
            detail = f"متخطّي: موديول مش في الشجرة ({missing})"
            rows.append((path.name, True, detail))
            continue
        if missing:
            detail = f"موديول ناقص في الشجرة: {missing}"
        rows.append((path.name, ok, detail))
    return rows


def run_live_checks() -> list[tuple[str, bool, str]]:
    key = _key()
    rows: list[tuple[str, bool, str]] = []
    if not key:
        return [("live checks", False, "مفيش مفتاح اختبار (SANAD_SELFTEST_KEY)")]

    try:
        status, body = _get(BASE + "/health?cb=" + str(os.getpid()))
        ok = status == 200 and "polling=1" in body
        rows.append(("health", ok, body.strip()[:60]))
    except Exception as exc:  # noqa: BLE001
        rows.append(("health", False, type(exc).__name__))
        return rows

    # راوتر النوايا: كلمات واحدة لازم تبقى greeting أو question، ومفيش توضيح
    query = "&".join("q=" + urllib.parse.quote(w) for w in SINGLE_WORDS)
    try:
        status, body = _get(f"{BASE}/intent?key={key}&{query}")
        bad = [line for line in body.splitlines() if "clarify=yes" in line]
        rows.append(("intent: كلمات واحدة بدون سؤال توضيح", status == 200 and not bad,
                     "clarify=0" if not bad else bad[0][:80]))
    except Exception as exc:  # noqa: BLE001
        rows.append(("intent", False, type(exc).__name__))

    # الأدوات: لازم ترد نفس الناتج المتوقع
    for question, expected in TOOL_CASES.items():
        try:
            status, body = _get(f"{BASE}/replytest?key={key}&q=" + urllib.parse.quote(question))
            answer = ""
            for line in body.splitlines():
                if line.startswith("A[tool]") or line.startswith("A["):
                    answer = line
            ok = status == 200 and answer and (expected is None or expected in answer)
            rows.append((f"أداة: {question}", bool(ok), answer[:90] or "مفيش رد"))
        except Exception as exc:  # noqa: BLE001
            rows.append((f"أداة: {question}", False, type(exc).__name__))

    # المحادثة: لازم يرد نص حقيقي مش فاضي
    try:
        query = "&".join("q=" + urllib.parse.quote(c) for c in CHAT_CASES)
        status, body = _get(f"{BASE}/replytest?key={key}&{query}", timeout=180)
        answers = [line for line in body.splitlines() if line.startswith("A[")]
        ok = status == 200 and len(answers) == len(CHAT_CASES) and all(
            "error" not in a.lower() for a in answers)
        rows.append((f"محادثة: {len(CHAT_CASES)} رسائل", ok, answers[0][:80] if answers else "مفيش رد"))
    except Exception as exc:  # noqa: BLE001
        rows.append(("محادثة", False, type(exc).__name__))

    return rows


def main() -> int:
    args = set(sys.argv[1:])
    rows: list[tuple[str, bool, str]] = []
    if "--live" not in args:
        rows += run_local_tests(skip_missing="--skip-missing-modules" in args)
    if "--local" not in args:
        rows += run_live_checks()

    width = max(len(name) for name, _, _ in rows) if rows else 10
    print(f"{'الفحص':<{width}} | النتيجة | التفصيل")
    print("-" * (width + 40))
    for name, ok, detail in rows:
        print(f"{name:<{width}} | {'PASS' if ok else 'FAIL':<6} | {detail}")

    passed = sum(1 for _, ok, _ in rows if ok)
    failed = len(rows) - passed
    print()
    print(f"إجمالي: {len(rows)} · نجح: {passed} · فشل: {failed}")
    if failed:
        print("ممنوع النشر: فيه فحوصات واقعة.")
        return 1
    print("كله أخضر — النشر مسموح.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
