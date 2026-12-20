"""اختبارات منع الرجوع (regression) للأخطاء اللي المستخدم قال إنها ممنوع ترجع تاني.

كل اختبار اسمه بيقول الباج اللي بيمنعه، ولو وقع يبقى الباج رجع.
"""
from __future__ import annotations

import inspect
import re
from pathlib import Path

import bot

HERE = Path(__file__).parent
SRC = (HERE / "bot.py").read_text(encoding="utf-8")


def reg_01_no_clarification_question() -> None:
    """باج: البوت بيسأل سؤال توضيح قبل ما ينفذ طلب واضح."""
    assert bot.intents is not None, "راوتر النوايا مش متحمّل"
    for text in ("اكتبلي بوست عن القهوة", "احسب 12*30", "لخصلي الكلام ده"):
        kind = bot.intents.detect(text)
        assert not bot.intents.needs_clarification(kind, text), f"سؤال توضيح على: {text}"


def reg_02_no_repeated_fixed_block() -> None:
    """باج: بلوك ثابت («اسمك صاصا… كل كلامنا خاص») بيتكرر قبل كل رد."""
    assert SRC.count('START_INVITED = """') == 1, "أكتر من ترحيب واحد في الملف"
    assert "كل كلامنا خاص" not in SRC, "بلوك ثابت رجع"
    chat = bot.CHAT_SYSTEM
    for bad in ("اسمك صاصا", "مش بقدر أحذف رسايل"):
        assert bad not in chat, f"بلوك ثابت في CHAT_SYSTEM: {bad}"


def reg_03_no_invented_name() -> None:
    """باج: البوت بيقول اسم المستخدم أو معلومة عنه من غير ما تكون في جدول الحقائق."""
    chat = bot.CHAT_SYSTEM
    assert "حقائق ثابتة" in chat and "معرفش" in chat, "قاعدة الحقائق اتشالت"
    lines = [ln for ln in chat.splitlines() if "ومفيش غيره" in ln]
    assert len(lines) <= 1, "صيغة الاسم المخترع اتكررت"
    assert all(ln.strip().startswith("- ممنوع") for ln in lines), "صيغة الاسم بقت مسموحة"


def reg_04_no_topic_mixing() -> None:
    """باج: البوت بيخلط مواضيع ويجيب كلام من فوق على تحت."""
    assert "موضوع واحد" in bot.CHAT_SYSTEM, "قاعدة موضوع واحد اتشالت"


def reg_05_no_unprompted_image_request() -> None:
    """باج: «ابعت الصورة» من غير ما المستخدم يطلب صورة."""
    prompts = " ".join([bot.CHAT_SYSTEM, bot.SUMMARY_SYSTEM, bot.SCHOOL_STYLE])
    assert "ابعت الصورة" not in prompts, "طلب صورة من غير سبب رجع"


def reg_06_no_fake_memory_claim() -> None:
    """باج: البوت بيدّعي إنه حفظ حاجة وهو مش حافظها."""
    chat = bot.CHAT_SYSTEM
    for bad in ("هفتكر كل حاجة", "أنا فاكر كل حاجة"):
        assert bad not in chat, f"ادعاء حفظ مش حقيقي: {bad}"
    assert hasattr(bot, "mem_recall"), "قراءة الذاكرة اتشالت"
    assert "def delete_fact" in SRC, "مسح الحقائق اتشال"


def reg_07_no_buttons() -> None:
    """باج: أزرار inline في الترحيب أو أي مكان (قرار المستخدم: نص بس)."""
    for name in ("cmd_start", "cmd_help"):
        src = inspect.getsource(getattr(bot, name))
        assert "reply_markup" not in src, f"{name} بيبعت أزرار"
    assert "START_KEYS" not in SRC, "قاموس أزرار الترحيب رجع"


def reg_08_school_colloquial() -> None:
    """باج: فصحى في مسار الطلبة (مذاكرة / صفحة كتاب)."""
    for name, text in (("SCHOOL_STYLE", bot.SCHOOL_STYLE), ("PAGE_PACK_SYSTEM", bot.PAGE_PACK_SYSTEM)):
        assert "ممنوع الفصحى" in text, f"{name} من غير قاعدة العامية"


def reg_09_short_question_short_reply() -> None:
    """باج: رد طويل على سؤال قصير."""
    src = inspect.getsource(bot.on_text)
    assert "else 340" in src, "حد الرد القصير اتشال"


def reg_10_logs_without_message_text() -> None:
    """باج: لوج فيه نص رسالة أو رقم تيليجرام خام."""
    src = inspect.getsource(bot._log_send)
    assert "chars=%d" in src, "عدد الحروف مش في اللوج"
    assert "SANAD_REPLY chars=%d status=sent" in SRC, "سطر الرد اتغيّر"
    for leak in ("text[:", "body[:"):
        assert leak not in src, "اللوج ممكن يطبع نص: " + leak
    assert "rid=" in src, "معرّف الطلب اتشال من اللوج"


def reg_11_no_cookies() -> None:
    """باج: استخدام كوكيز حساب جوجل في التنزيل."""
    assert "_cookie_file" in SRC and "مش هفتحه ولا هستخدمه" in SRC, "رفض ملفات الكوكيز اتشال"


def reg_12_welcome_is_the_approved_one() -> None:
    """باج: نص الترحيب بيتغيّر من غير قرار المستخدم."""
    assert bot.START_INVITED.startswith("مرحبا بك 👋"), bot.START_INVITED[:20]
    assert bot.START_INVITED.rstrip().endswith("ابعت اللي في دماغك وأنا أبدأ."), bot.START_INVITED[-40:]
    assert len(bot.START_INVITED) == 370, len(bot.START_INVITED)


def reg_13_search_for_changing_facts() -> None:
    """باج: سؤال عن سعر/تاريخ/خبر بيتجاوب من الذاكرة بدل البحث."""
    for q in ("سعر الدولار النهاردة كام", "بكام آيفون 17 في مصر", "إمتى موعد مباراة الأهلي",
              "آخر أخبار امتحانات الثانوية", "كام عدد سكان مصر"):
        assert bot._needs_search(q), f"مش بيروح بحث: {q}"
    assert not bot._needs_search("اشرحلي درس الضوء"), "سؤال شرح اتحوّل لبحث"


def reg_14_no_trailing_question() -> None:
    """باج: كل رد بيخلص بسؤال زيادة («محتاج حاجة تانية؟»)."""
    chat = bot.CHAT_SYSTEM
    assert "ممنوع تختم بسؤال" in chat, "قاعدة منع السؤال في الآخر اتشالت"
    assert "محتاج حاجة تانية؟" in chat, "المثال اللي بيمنع السؤال مش موجود"


def reg_15_no_telling_user_to_search() -> None:
    """باج: البوت بيقول للمستخدم «ابحث في مصادر» بدل ما يبحث هو."""
    assert "ابحث في مصادر" in bot.CHAT_SYSTEM, "قاعدة منع الإحالة للبحث اتشالت"


def reg_16_changing_numbers_need_source() -> None:
    """باج: رقم متغير (سكان/سعر) من غير مصدر ولينك."""
    chat = bot.CHAT_SYSTEM
    assert "لازم يبقى معاه المصدر" in chat, "قاعدة مصدر الأرقام اتشالت"
    assert "لينكه" in chat, "شرط اللينك اتشال"


def reg_17_no_unrequested_offers() -> None:
    """باج: اقتراح حجز/خدمة محدش طلبها."""
    assert "ممنوع تعرض خدمات أو حجوزات" in bot.CHAT_SYSTEM, "قاعدة منع الاقتراح اتشالت"


def reg_18_no_preamble() -> None:
    """باج: مقدمة عن أهمية الموضوع قبل الفايدة."""
    assert "ممنوع تفتح الرد بمقدمة" in bot.CHAT_SYSTEM, "قاعدة منع المقدمة اتشالت"


def reg_19_forward_only_missing_features() -> None:
    """باج: تحويل طلبات موجودة فعلًا (تنزيل/بحث) لصاحب البوت."""
    assert bot.forward_wanted("اتصل بيا بكرة"), "الطلب الناقص مش بيتحوّل"
    assert bot.forward_wanted("زود متابعين"), "طلب المتابعين مش بيتحوّل"
    assert not bot.forward_wanted("نزّل الفيديو https://vt.tiktok.com/ZSGjMtWkp/"), "التنزيل بيتحوّل غلط"
    assert not bot.forward_wanted("سعر الدولار كام"), "البحث بيتحوّل غلط"
    assert not bot.forward_wanted("اشرحلي الضوء"), "الشرح بيتحوّل غلط"


def reg_20_forward_reply_and_limit() -> None:
    """باج: رد التحويل بيوعد بحاجة، أو من غير حد أقصى."""
    assert bot.FORWARD_REPLY == "معلش، الحاجة دي مش قادر أعملها دلوقتي. بعتها لصاحب البوت وأكيد هيرد عليك."
    assert bot.FORWARD_LIMIT_PER_HOUR == 10
    assert "def forward_set" in SRC and "/forward" in SRC, "أمر إيقاف التحويل اتشال"


def reg_21_dev_request_format_and_dedupe() -> None:
    """باج: التحويل لصاحب البوت مش بصيغة «طلب تطوير»، أو بيبعت رسالة لكل تكرار."""
    import tempfile

    class U:
        username = "tester"
        id = 777

    bot.init(tempfile.mkdtemp())
    req_id, msg = bot._forward_text(U(), "اتصل بيا بكرة")
    lines = msg.splitlines()
    assert lines[0].startswith("طلب تطوير — "), f"العنوان مش بصيغة طلب تطوير: {lines[0]}"
    assert lines[1] == "المستخدم: @tester", lines[1]
    assert lines[2] == "نص الطلب: اتصل بيا بكرة", lines[2]
    assert lines[3] == "رقم الطلب: " + req_id, lines[3]
    assert len(lines) == 4, f"الرسالة فيها سطور زيادة: {len(lines)}"
    same_id, again = bot._forward_text(U(), "اتصل  بيا   بكرة")
    assert same_id == req_id, "نفس الطلب أخد رقم جديد"
    assert again.splitlines()[0] == "طلب تطوير (اتكرر 2 مرات) — " + again.splitlines()[0].split("— ")[1], again.splitlines()[0]
    other_id, _ = bot._forward_text(U(), "عايز ميزة تانية خالص")
    assert other_id != req_id, "طلب مختلف أخد نفس الرقم"
    assert "dev_requests" in SRC, "جدول الطلبات اتشال"


def reg_22_warm_examples_cover_thanks() -> None:
    """باج: «ربنا يكرمك» بيرد بسؤال مهمة («تسلم، محتاج إيه؟») بدل رد دافي."""
    chat = bot.CHAT_SYSTEM
    assert "«ربنا يكرمك» → «وإياك يا رب" in chat, "مثال «ربنا يكرمك» اتشال"
    assert "«العفو» → «دايمًا في خدمتك" in chat, "مثال «العفو» اتشال"
    for bad in ("محتاج إيه؟", "محتاج حاجة؟"):
        for line in chat.splitlines():
            if "→" in line and bad in line:
                raise AssertionError("مثال دافي بيرد بسؤال: " + line)


TESTS = [
    reg_01_no_clarification_question,
    reg_02_no_repeated_fixed_block,
    reg_03_no_invented_name,
    reg_04_no_topic_mixing,
    reg_05_no_unprompted_image_request,
    reg_06_no_fake_memory_claim,
    reg_07_no_buttons,
    reg_08_school_colloquial,
    reg_09_short_question_short_reply,
    reg_10_logs_without_message_text,
    reg_11_no_cookies,
    reg_12_welcome_is_the_approved_one,
    reg_13_search_for_changing_facts,
    reg_14_no_trailing_question,
    reg_15_no_telling_user_to_search,
    reg_16_changing_numbers_need_source,
    reg_17_no_unrequested_offers,
    reg_18_no_preamble,
    reg_19_forward_only_missing_features,
    reg_20_forward_reply_and_limit,
    reg_21_dev_request_format_and_dedupe,
    reg_22_warm_examples_cover_thanks,
]


def main() -> int:
    failed = 0
    for test in TESTS:
        try:
            test()
        except AssertionError as exc:
            failed += 1
            print("FAIL %s: %s" % (test.__name__, exc))
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("ERROR %s: %s: %s" % (test.__name__, type(exc).__name__, exc))
    print("regression: %d tests, %d failed" % (len(TESTS), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
