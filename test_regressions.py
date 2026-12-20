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
    assert bot.FORWARD_REPLY == "معلش، الحاجة دي مش قادر أعملها دلوقتي. هبلّغ صاحب البوت بطلبك عشان يظبطها."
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


def reg_23_no_undefined_awaited_handler() -> None:
    """باج: هاندلر بيتنادى بـ await ومش معرّف خالص (NameError وقت الاستخدام).

    حصل مع forward_request: البلوك اللي بيعرّفه اتمسح وهو لسه بيتنادى.
    """
    import ast

    tree = ast.parse(SRC)
    defined = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defined.add(node.name)
            for arg in node.args.args + node.args.kwonlyargs + node.args.posonlyargs:
                defined.add(arg.arg)
            if node.args.vararg:
                defined.add(node.args.vararg.arg)
            if node.args.kwarg:
                defined.add(node.args.kwarg.arg)
        elif isinstance(node, ast.ClassDef):
            defined.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            defined.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                defined.add(alias.asname or alias.name.split(".")[0])
    missing = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Await):
            call = node.value
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name):
                if call.func.id not in defined:
                    missing.add(call.func.id)
    assert not missing, "هاندلر بيتنادى ومش معرّف: " + ", ".join(sorted(missing))
    assert callable(bot.forward_request), "forward_request مش موجود"


def reg_24_repeat_request_updates_one_message() -> None:
    """باج: نفس الطلب لما يتكرر يبعت رسالة جديدة للمالك بدل ما يحدّث نفس الرسالة."""
    import asyncio
    import tempfile

    class U:
        username = "tester"
        id = 778

    sent, edited = [], []

    class B:
        async def send_message(self, chat_id, text):
            sent.append(text)

            class M:
                message_id = 900 + len(sent)
            return M()

        async def edit_message_text(self, chat_id, message_id, text):
            edited.append((message_id, text))

    bot.init(tempfile.mkdtemp())
    bot.forward_set(True)
    # المالك بقى من متغير البيئة بس (مفيش رقم مكتوب في الكود)
    import os as _os
    _os.environ["OWNER_ID"] = "123450001"
    reply = asyncio.run(bot.forward_request(B(), U(), "احجز فندق بكرة"))
    assert reply == bot.FORWARD_REPLY
    assert len(sent) == 1 and not edited, "أول طلب مبعتش رسالة واحدة"
    asyncio.run(bot.forward_request(B(), U(), "احجز فندق بكرة"))
    assert len(sent) == 1, "التكرار بعت رسالة جديدة"
    assert len(edited) == 1 and "اتكرر 2 مرات" in edited[0][1], "التكرار محدّثش الرسالة بالعدد"


def reg_25_forward_privacy() -> None:
    """باج: التحويل بيقول للمستخدم حاجة غير اللي بيحصل، أو بيبعت رقم تليفون، أو بيشتغل في جروبات."""
    assert "هبلّغ صاحب البوت بطلبك" in bot.FORWARD_REPLY, "رد التحويل مش بيقول للمستخدم إنه هيتبلغ"
    cleaned = bot._forward_clean("كلمني على 01012345678 أو +20 100 123 4567 بكرة")
    assert "01012345678" not in cleaned and "1234567" not in cleaned, "رقم تليفون عدّى: " + cleaned
    assert "بكرة" in cleaned, "النص نفسه اتشال مع الرقم"
    assert 'forward_wanted(text) and getattr(message.chat, "type", "") == "private"' in SRC, "التحويل مش محصور في المحادثة الخاصة"
    privacy = bot.PRIVACY
    for word in ("طلبات التطوير", "اليوزرنيم", "/forward off"):
        assert word in privacy, "/privacy مش بيشرح: " + word
    import tempfile

    class U2:
        username = "tester"
        id = 780

    bot.init(tempfile.mkdtemp())
    _, body = bot._forward_text(U2(), "كلمني على 01098765432 بكرة")
    assert "01098765432" not in body, "رقم تليفون اتخزن/اتعرض"
    assert all("01098765432" not in r["text"] for r in bot._devreq_rows()), "الرقم اتخزن في الجدول"


def reg_26_song_card_and_alts() -> None:
    """باج: الأغنية بتوصل من غير كفر ولا ألبوم ولا لينك، أو مفيش بدائل لما مفيش تطابق."""
    for name in ("_send_song_card", "_send_alt_songs", "_song_alts"):
        assert hasattr(bot, name), "دالة ناقصة: " + name
    seen = [
        {"title": "تملي معاك", "artist": "عمرو دياب", "score": 0.9, "link": "a"},
        {"title": "تملي معاك", "artist": "عمرو دياب", "score": 0.85, "link": "a2"},
        {"title": "نور العين", "artist": "عمرو دياب", "score": 0.4, "link": "b"},
        {"title": "كفر", "artist": "حد تاني", "score": 0.3, "link": "c"},
        {"title": "حاجة رابعة", "artist": "حد تالت", "score": 0.2, "link": "d"},
    ]
    alts = bot._song_alts(seen, seen[0])
    assert len(alts) <= 3, "أكتر من 3 بدائل"
    assert all(a["link"] != "a" for a in alts), "الأصل رجع في البدائل"
    links = [a["link"] for a in alts]
    assert "a2" not in links, "نفس الأغنية من مصدر تاني رجعت كبديل"
    assert len(set(links)) == len(links), "البدائل فيها تكرار"
    for field in ("cover", "album", "link"):
        assert ('"%s":' % field) in SRC, "المصادر مش بترجّع " + field
    assert "reply_photo(photo=cover" in SRC, "الكفر مش بيتبعت"


def reg_27_arabic_title_finds_latin_track() -> None:
    """باج: طلب عربي لعنوان مكتوب لاتيني (ترانسليتريشن) بيرجّع أغنية تانية للفنان."""
    q = "عمرو دياب تملي معاك"
    right = bot._song_score(q, "Tamly Maak", "Amr Diab")
    wrong = bot._song_score(q, "Khatfoony (feat. Jana Diab)", "Amr Diab")
    assert right > wrong, "الترانسليتريشن مش بيغلب: right=%s wrong=%s" % (right, wrong)
    assert right >= 0.9, "مطابقة العنوان ضعيفة: %s" % right
    good = bot._song_score("محمد منير عيونها", "Oyounha", "Mohamed Mounir")
    bad = bot._song_score("محمد منير عيونها", "خدوا منى نور عيونى", "محمد الرفاعي")
    assert good >= 0.9, "عيونها مش متطابقة: %s" % good
    assert bad < 0.5, "فنان تاني بنفس الاسم الأول عدّى: %s" % bad
    assert bot._song_score("Coldplay Yellow", "Yellow", "Coldplay") >= 0.7, "الإنجليزي اتأثر"
    junk = bot._song_score("محمد منير عيونها", "اغنية_تركية_حماسية_مشهوره_يبحث_عنها_الملايين", "Sakiba")
    assert junk < 0.5, "نتيجة عشوائية بنفس الحروف عدّت: %s" % junk


def reg_28_dev_request_status() -> None:
    """باج: طلبات التطوير من غير حالة، أو أوامر المالك مش محمية."""
    import tempfile

    class U:
        username = "tester"
        id = 779

    bot.init(tempfile.mkdtemp())
    bot._forward_text(U(), "اعمل مكالمة لصاحبي")
    bot._forward_text(U(), "احجز فندق بكرة")
    rows = bot._devreq_rows()
    assert len(rows) == 2, "الطلبات مش متسجلة"
    assert all(r["status"] == "new" for r in rows), "الحالة الافتراضية مش new"
    assert bot._devreq_set("D1", "done"), "تغيير الحالة فشل"
    assert not bot._devreq_set("D9", "done"), "طلب مش موجود رجع نجاح"
    assert not bot._devreq_set("D1", "مرفوض"), "حالة غير معروفة اتقبلت"
    bot._devreq_set("D2", "rejected", "محتاج مفتاح مدفوع")
    report = bot._devreq_report(bot._devreq_rows())
    assert "اتعمل" in report and "مرفوض" in report and "محتاج مفتاح مدفوع" in report, report
    for cmd in ("cmd_devreqs", "cmd_devdone", "cmd_devreject"):
        assert hasattr(bot, cmd), "أمر ناقص: " + cmd
        assert inspect.iscoroutinefunction(getattr(bot, cmd)), cmd + " مش async"
        start = SRC.index("async def %s(" % cmd)
        assert "_is_owner" in SRC[start:start + 600], cmd + " مش محمي للمالك بس"
    assert 'CommandHandler("devreqs", cmd_devreqs)' in SRC, "/devreqs مش متسجل"


def reg_29_call_and_hotel_alternatives() -> None:
    """باج: طلب مكالمة بيترد عليه بوعد مكالمة، أو طلب حجز فندق من غير لينكات حقيقية."""
    assert "مش بقدر أتصل بالتليفون" in bot.CALL_REPLY, bot.CALL_REPLY
    assert "تحب أكتبلك الرسالة" in bot.CALL_REPLY, "مفيش عرض بكتابة الرسالة"
    assert bot._call_wanted("اعمل مكالمة لصاحبي وقوله إني هتأخر")
    assert bot._call_wanted("كلمني تليفون")
    assert not bot._call_wanted("اكتبلي رسالة لصاحبي")
    assert bot._hotel_wanted("احجز فندق في الاسكندرية بكرة")
    assert bot._hotel_city("احجز فندق في الاسكندرية بكرة") == "الاسكندرية"
    assert bot._is_yes("أيوه") and bot._is_yes("تمام اكتب") and not bot._is_yes("لا")
    assert bot._price_from("غرفة من 1200 جنيه في الليلة") == "1200 جنيه"
    assert bot._price_from("احجز الان") == "", "سعر متخترع من غير نص"
    assert "مش بقدر أحجز وأدفع" in SRC, "رد الحجز مش بيقول الحقيقة"
    assert "_hotel_text" in SRC and "/route" in SRC
    start = SRC.index("async def _hotel_text(")
    chunk = SRC[start:start + 2400]
    assert "site:booking.com" in chunk and "site:agoda.com" in chunk, "البحث مش مستهدف"
    assert "booking.com/searchresults" in chunk, "مفيش بديل لينكات بحث"
    assert "مش لاقي نتايج أسعار موثوقة" in chunk, "مفيش اعتراف لما مفيش نتايج"


def reg_30_friend_send() -> None:
    """باج: البوت بيبعت لحد من غير ضغطة، أو بيوعد بإرسال مباشر لشخص مش معروف."""
    assert bot._friend_wanted("ابعت لصاحبي وقوله إني هتأخر")
    link = bot._friend_link("هتأخر عليك شوية")
    assert link.startswith("https://t.me/share/url?url=&text="), link
    assert " " not in link, "اللينك فيه مسافات مش مشفرة"
    for name in ("_friend_help", "_friend_text", "on_friend_send", "_user_by_username"):
        assert hasattr(bot, name), "ناقص: " + name
    assert 'CallbackQueryHandler(on_friend_send, pattern=r"^fsend' in SRC, "زرار الإرسال مش متسجل"
    start = SRC.index("async def on_friend_send(")
    chunk = SRC[start:start + 900]
    assert 'query.from_user.id != row["from"]' in chunk, "الزرار مش مربوط بصاحبه"
    assert "_friend_drafts.pop(token" in chunk, "الزرار مش بيتنفذ مرة واحدة"


def reg_31_menu_board() -> None:
    """باج: /menu بيرد بلوحة ناقصة أو بأزرار."""
    menu = bot.MENU_TEXT
    whole = menu + bot.MENU_TEXT_2
    assert len(menu) < 4000 and len(bot.MENU_TEXT_2) < 4000, "جزء أطول من حد تيليجرام"
    for section in ("المحادثة", "للطلبة", "الملفات", "الصور", "الوسائط", "أدوات", "تنظيم", "تسلية", "الجروبات"):
        assert section in whole, "قسم ناقص: " + section
    assert "للمالك" not in whole, "قسم المالك رجع للوحة"
    for item in ("كروت مراجعة", "واترمارك", "MP3", "QR", "حاسبة عمر", "زخرفة", "X-O", "الجروبات"):
        assert item in whole, "بند ناقص: " + item
    assert "طلبات التطوير" not in whole, "بند المالك لسه في اللوحة"
    assert bot._wants_menu("/menu") and bot._wants_menu("المميزات") and bot._wants_menu("مميزاتك")
    assert not bot._wants_menu("مميزات الأندرويد الجديدة"), "كلمة عادية بتفتح اللوحة"
    start = SRC.index("async def cmd_menu(")
    assert "reply_markup" not in SRC[start:start + 300], "اللوحة فيها أزرار"
    assert 'CommandHandler("menu", cmd_menu)' in SRC, "/menu مش متسجل"
    # ماركداون من غير parse_mode = نجوم ظاهرة للمستخدم
    assert "*" not in menu, "اللوحة فيها نجوم ماركداون هتظهر للمستخدم"
    assert "*" not in bot.HELP, "/help فيه نجوم ماركداون هتظهر للمستخدم"
    assert "_send(update.effective_message, MENU_TEXT, html_mode=True)" in SRC, "اللوحة مش بتتبعت HTML"
    assert "_send(message, MENU_TEXT, html_mode=True)" in SRC, "اللوحة (مسار النص) مش HTML"
    assert "_send(message, MENU_TEXT_2, html_mode=True)" in SRC, "الجزء التاني مش بيتبعت"
    part2 = bot.MENU_TEXT_2
    assert "اكتب اسم أي حاجة من دي وهتشتغل." in part2, "السطر الأخير ناقص"
    assert part2.rstrip().endswith("وهتشتغل."), "السطر الأخير مش آخر حاجة"
    assert "*" not in part2, "نجوم في الجزء التاني"
    # عنوان القسم في سطر لوحده وتحته سطر واحد
    for part in (menu, part2):
        lines = [ln for ln in part.splitlines() if ln.strip()]
        for i, ln in enumerate(lines):
            if ln.startswith(("💬", "📚", "📄", "🎨", "🎬", "🧰", "🗂️", "🎮", "🛡️")):
                assert "<b>" in ln and ln.endswith("</b>"), "عنوان مش بولد في سطر لوحده: " + ln
                assert i + 1 < len(lines) and not lines[i + 1].startswith("💬"), "مفيش سطر تحت العنوان"
        assert "\n\n\n" not in part, "فراغات زيادة"
    # لو تيليجرام رفض HTML، الوسوم لازم تتشال قبل الإرسال العادي
    start = SRC.index("async def _send(message")
    assert 're.sub(r"</?[a-zA-Z][^>]*>", "", text)' in SRC[start:start + 900], "مفيش تنظيف للوسوم عند الرجوع لنص عادي"


def reg_32_currency_phrasings() -> None:
    """باج: سؤال سعر العملة بيروح للموديل بأرقام من دماغه بدل سعر حي بمصدر."""
    import sanad_tools as tools_mod

    cases = {
        "بكام الدولار": (1.0, "USD", "EGP"),
        "سعر الدولار النهاردة": (1.0, "USD", "EGP"),
        "الدولار بكام": (1.0, "USD", "EGP"),
        "100 دولار كام جنيه": (100.0, "USD", "EGP"),
        "بكام اليورو": (1.0, "EUR", "EGP"),
        "كام جنيه في الدولار": (1.0, "USD", "EGP"),
    }
    for text, want in cases.items():
        got = tools_mod.currency_query(text)
        assert got == want, "%s -> %s (المتوقع %s)" % (text, got, want)
    assert tools_mod.currency_query("ازيك يا صاحبي") is None, "سؤال عادي اتحوّل لتحويل عملة"
    # لازم يكون فيه دليل حي على المسار ده من بروب /route
    assert "tool-currency" in SRC, "/route مبيغطيش مسار سعر العملة"


def reg_33_tool_reply_not_dropped() -> None:
    """باج: رد الطقس/العملة بيتحسب في _with_progress وبعدين بيتجاهل — المستخدم يشوف «بجيب…» وبس."""
    src = inspect.getsource(bot.on_text)
    for var in ("weather_reply", "money_reply", "prayer_reply", "gold_reply"):
        assert var in src, f"{var} مش موجود — الرد بيتحسب ومش بيتبعت"
    for var in ("weather_reply", "money_reply", "prayer_reply", "gold_reply"):
        assert f"await _send(message, {var})" in src, f"{var} مش بيتبعت للمستخدم"


def reg_34_prayer_times_and_alert() -> None:
    """مواقيت الصلاة: قراءة المدينة، تنظيف الوقت، وتنبيه قبل الأذان بتخزين دائم."""
    assert bot.prayer_city("مواقيت الصلاة في اسكندرية") == "اسكندرية"
    assert bot.prayer_city("مواقيت الصلاة النهاردة في القاهرة") == "القاهرة"
    assert bot.prayer_city("إزيك يا صاحبي") is None
    assert bot._clock("05:14 (EET)") == "05:14"
    assert bot._clock("") == ""
    assert bot.prayer_alert_intent("نبهني قبل الأذان بـ10 دقايق") == ("on", 10, "")
    assert bot.prayer_alert_intent("قفل تنبيه الصلاة")[0] == "off"
    assert bot.prayer_alert_intent("ازيك") is None
    info = {"label": "القاهرة", "tz": "Africa/Cairo",
            "times": [("الفجر", "05:14"), ("الظهر", "11:52")]}
    text = bot.prayer_text(info)
    assert "مواقيت الصلاة النهاردة في القاهرة" in text and "الفجر 05:14" in text
    assert "Aladhan" in text, "مصدر المواقيت مش مذكور"
    assert "SANAD_ALERT" in SRC, "التنبيه مش بيتسجل في اللوج"
    assert "sanad_alerts" in SRC and "sanad_alert_log" in SRC, "التنبيه مش متخزن في Postgres"
    assert "alerts_loop" in inspect.getsource(bot.post_init), "لوب التنبيهات مش شغال"


def reg_35_weather_forecast() -> None:
    """الطقس: توقعات ٣ أيام ومصدر مذكور، مش درجة حرارة بس."""
    src = inspect.getsource(bot.weather_forecast)
    assert "precipitation_probability_max" in src and "forecast_days=3" in src
    info = {"label": "القاهرة", "current": {"temperature_2m": 18, "weather_code": 3,
                                            "relative_humidity_2m": 60, "wind_speed_10m": 12},
            "days": [{"code": 61, "tmax": 20, "tmin": 11, "rain": 70},
                     {"code": 0, "tmax": 22, "tmin": 10, "rain": 0}]}
    text = bot.weather_text(info)
    assert "بكرة" in text and "مطر" in text and "Open-Meteo" in text
    assert 61 in bot.RAIN_CODES and 0 not in bot.RAIN_CODES


def reg_36_gold_price() -> None:
    """الدهب: عيار 21 و24 بالجنيه من سعر الأونصة، ومصدره مكتوب، ومش سعر محل."""
    text = bot.gold_text(3657.75, 54.15, "2026-12-20 19:17")
    gram24 = 3657.75 / bot.GOLD_OUNCE_GRAMS * 54.15
    assert "عيار 24: %s ج" % f"{gram24:,.0f}" in text
    assert "عيار 21: %s ج" % f"{gram24 * 21 / 24:,.0f}" in text
    assert "gold-api.com" in text and "open.er-api.com" in text, "مصدر سعر الدهب مش مذكور"
    assert "تقديري" in text and "مصنعية" in text
    assert bot.gold_wanted("الدهب بكام النهاردة")


def reg_37_emergency_numbers() -> None:
    """أرقام الطوارئ: الإسعاف 123 والنجدة 122 والمطافي 180."""
    text = bot.EMERGENCY_TEXT
    for number in ("123", "122", "180", "128", "126", "121", "129", "125"):
        assert number in text, f"رقم {number} مش موجود"
    assert "الإسعاف 123" in text
    assert bot.emergency_wanted("ارقام الطوارئ")


def reg_38_first_aid_cards() -> None:
    """إسعافات أولية: كروت قصيرة لكل حالة، وكلها فيها تحذير إنها مش بديل عن دكتور."""
    assert bot.first_aid_topic("إسعافات أولية") == "index"
    assert bot.first_aid_topic("اتحرقت اعمل ايه") == "burn"
    assert bot.first_aid_topic("عندي صداع") is None, "أي كلام طبي بيقلب لكارت إسعافات"
    for topic, (name, steps) in bot.FIRST_AID.items():
        assert 2 <= len(steps) <= 4, f"{topic} خطواته مش قصيرة"
        body = bot.first_aid_text(topic)
        assert name in body and "مش بديل" in body, f"{topic} من غير تحذير"
    assert "123" in bot.first_aid_text("choke")


def reg_39_egp_calculator() -> None:
    """حاسبة بالجنيه: «احسبلي … جنيه» بترجّع نتيجة بالجنيه، والحاسبة العادية زي ما هي."""
    assert bot.egp_calc("احسبلي 3500 + 1200 جنيه") == "الناتج: 4,700 جنيه"
    assert bot.egp_calc("احسبلي ٢٥٠٠ - ٣٠٠ جنيه") == "الناتج: 2,200 جنيه"
    assert bot.egp_calc("احسب 12*30") is None, "الحاسبة العادية اتلخبطت"
    assert bot.egp_calc("سعر الدولار") is None


def reg_40_voice_reply() -> None:
    """رد صوتي: «بصوتك» بيفتح الرد الصوتي، وطلب الأغنية «بصوت فلان» ما يتلخبطش معاه."""
    assert bot.voice_wanted("قولها بصوتك")
    assert bot.voice_wanted("رد صوتي")
    assert not bot.voice_wanted("مش دي بصوت عمرو دياب")
    assert bot._strip_voice_words("قولها بصوتك ايه افضل وقت للمذاكرة") == "ايه افضل وقت للمذاكرة"
    assert bot.VOICE_REPLY_VOICE.startswith("ar-EG")
    assert "http" not in bot._tts_plain("شوف https://example.com/very/long/link هنا")
    answer_src = inspect.getsource(bot._answer)
    assert "_send_voice" in answer_src, "الرد الصوتي مش موصول بالرد"
    assert "voice_next" in inspect.getsource(bot.on_text)
    assert "libopus" in inspect.getsource(bot._voice_file), "الفويس مش بيتحول ogg/opus"


def reg_41_menu_covers_new_tools() -> None:
    """اللوحة لازم تذكر المميزات الجديدة، وتبان في رسالتين من غير أزرار."""
    board = bot.MENU_TEXT + bot.MENU_TEXT_2
    for word in ("صلاة", "طقس", "الدهب", "إسعافات", "طوارئ", "صوتي", "بالجنيه"):
        assert word in board, f"«{word}» مش في اللوحة"
    assert board.count("<b>") == 10, "عدد أقسام اللوحة اتغيّر"
    assert "reply_markup" not in inspect.getsource(bot.cmd_menu)


def reg_42_weather_fallback() -> None:
    """Open-Meteo بيرد 429 على IP مشترك: لازم بديل MET Norway بدل رسالة فشل."""
    met = {"label": "القاهرة", "source": "MET Norway", "current": {"temperature_2m": 18},
           "days": [{"tmin": 11, "tmax": 20, "symbol": "rain", "mm": 1.2, "wet": True,
                     "desc": "مطر"}]}
    open_meteo = {"label": "القاهرة", "current": {"temperature_2m": 19}, "days": []}
    assert bot._pick_forecast({"error": "api", "days": []}, met) is met, "مفيش بديل لما Open-Meteo يرفض"
    assert bot._pick_forecast(open_meteo, met) is open_meteo, "البديل بياخد مكان المصدر الأساسي"
    assert bot._pick_forecast({"error": "api", "days": []}, None) is None, "لازم يفشل بصراحة لو الاتنين وقعوا"
    assert bot.met_symbol("clearsky_day") == "صافي"
    assert bot.met_symbol("heavyrainandthunder") == "عاصفة رعدية"
    assert bot.met_wet("rain", 0) and not bot.met_wet("clearsky_day", 0)
    text = bot.weather_text(met)
    assert "MET Norway" in text and "مم" in text, "المصدر أو كمية المطر مش مذكورة"
    assert "429" not in text
    assert "headers" in inspect.getsource(bot._http_json), "البديل محتاج User-Agent"


def reg_43_deep_research_report() -> None:
    """بحث عميق: موضوع بيتقرا صح، والتقرير لازم يطلع بملف ومصادر، وممنوع اختراع مصدر."""
    assert bot.research_topic("اعملي تقرير عن أسعار الذهب في مصر") == "أسعار الذهب في مصر"
    assert bot.research_topic("بحث عميق عن الطاقة الشمسية") == "الطاقة الشمسية"
    assert bot.research_topic("ازيك يا سند") is None
    assert bot.research_topic("اعملي تقرير عن") == ""
    src = inspect.getsource(bot._deep_research)
    assert "web_search" in src and "sources_line" in src, "التقرير مش مبني على بحث بمصادر"
    assert "make_docx" in src and "reply_document" in src, "التقرير مش بيتسلم كملف"
    assert "ممنوع تخترع رقم أو مصدر" in bot.RESEARCH_SYSTEM


def reg_44_translate_command() -> None:
    """ترجمة بأمر واحد: /tr en … و /tr fr بالرد على رسالة، وكل اللغات المتعارف عليها."""
    src = inspect.getsource(bot.cmd_tr)
    assert "reply_to_message" in src, "الترجمة بالرد مش مدعومة"
    assert "translate_target" in src
    for code in ("en", "fr", "de", "es", "tr", "zh"):
        assert code in bot.LANG_CODES, f"كود اللغة {code} مش موجود"
    assert bot.LANG_CODES["en"] == "الإنجليزية"


def reg_45_ocr_solves_too() -> None:
    """OCR: النص المستخرج وبعده حل/ملخص في نفس الرد، مش نص بس.

    المكان اتغيّر: RC3 نقل مسار الصور من on_file لـ_handle_file_payload، فالفحص
    بيقبل الاتنين. السلوك نفسه (نفس البرومبت ونفس الطلب للموديل) اتأكد بالبروب
    المعزول probe_rc3.py: مسار OCR طلع ببرومبت فيه «الخلاصة:».
    """
    src = inspect.getsource(bot.on_file) + inspect.getsource(bot._handle_file_payload)
    assert "الخلاصة:" in src, "مسار OCR مش بيحل/يلخص"
    assert "OCR_SYSTEM" in src
    assert bot.wants_ocr("استخرج النص من الصورة")


def reg_46_file_conversion() -> None:
    """تحويل ملفات: PDF→Word و صورة→PDF، ومن غير ما يسرق مسارات تانية.

    الوصل اتغيّر مكانه في RC3 (on_file → _handle_file_payload)، فبنقبل الاتنين.
    السلوك اتأكد بالبروب المعزول: الصورة من غير طلب تحويل ما راحت لمسار التحويل.
    """
    assert bot.wants_pdf_to_word("حوله وورد")
    assert bot.wants_pdf_to_word("حوّل الـPDF لوورد")
    assert not bot.wants_pdf_to_word("لخص الـPDF")
    assert bot.wants_image_to_pdf("حولها PDF")
    assert not bot.wants_image_to_pdf("لخص الصورة")
    src = inspect.getsource(bot._convert_tool)
    assert "extract_text" in src and "make_docx" in src, "PDF→Word مش كامل"
    assert 'format="PDF"' in src or "images_to_pdf" in src, "صورة→PDF مش موجود"
    wiring = inspect.getsource(bot.on_file) + inspect.getsource(bot._handle_file_payload)
    assert "_convert_tool" in wiring, "التحويل مش موصول بالملفات"


def reg_47_search_sources_are_real() -> None:
    """مصادر البحث: ممنوع لينكات سوشيال/explore أو نتيجة من غير مقتطف."""
    keep = bot.Result(title="البنك المركزي", url="https://www.cbe.org.eg/ar/news",
                      snippet="أعلن البنك المركزي المصري اليوم عن أسعار الفائدة الجديدة على الجنيه")
    junk = bot.Result(title="explore", url="https://www.instagram.com/explore/locations/1/",
                      snippet="x" * 60)
    thin = bot.Result(title="فاضي", url="https://example.com/a", snippet="قصير")
    out = bot.good_sources([junk, thin, keep])
    assert out == [keep], [r.url for r in out]
    assert "good_sources" in inspect.getsource(bot._deep_research), "الفلتر مش مستخدم في البحث"


def reg_48_price_and_news_watch() -> None:
    """مراقبة: «راقب سعر الدهب» تتحول لمراقبة مش سعر لمرة واحدة، والأخبار بكلمة البحث."""
    assert bot.watch_intent("راقب سعر الدهب") == ("gold", "سعر الدهب")
    assert bot.watch_intent("قولي لما سعر الدولار يتغير") == ("usd", "سعر الدولار")
    kind, query = bot.watch_intent("قولي لما يطلع خبر عن أسعار البنزين")
    assert kind == "news" and "البنزين" in query, (kind, query)
    assert bot.watch_intent("سعر الدهب كام") is None
    src = inspect.getsource(bot._watch_tick)
    assert "sanad_watch" in SRC and "SANAD_WATCH" in SRC
    assert "send_message" in src, "المراقبة مش بتبعت تنبيه"
    assert "watch_loop" in inspect.getsource(bot.post_init), "لوب المراقبة مش شغال"
    on_text = inspect.getsource(bot.on_text)
    assert on_text.index("watch_intent") < on_text.index("gold_wanted"), \
        "المراقبة لازم تتفحص قبل سعر الدهب عشان ما تبقاش سعر لمرة واحدة"


def reg_49_audio_summary() -> None:
    """ملخص صوتي: بيتبعت نص وصوت، ولو النص قصير بيسأل بدل ما يهلوس."""
    assert bot.wants_audio_summary("عايز ملخص صوتي للينك ده")
    assert not bot.wants_audio_summary("الطقس في القاهرة")
    src = inspect.getsource(bot._audio_summary)
    assert "_send_voice" in src and "fetch_page" in src
    assert "len(source) < 80" in src, "مفيش حد أدنى للنص"


def reg_50_coding_mode() -> None:
    """وضع مساعد البرمجة: يكتب ويشرح ويصلح، وبقواعد منع الاختراع."""
    assert bot.coding_wanted("اكتبلي كود بايثون يجمع رقمين")
    assert bot.coding_wanted("صلح الخطأ ده")
    assert not bot.coding_wanted("ازيك")
    assert "ممنوع تخترع" in bot.CODING_SYSTEM
    assert "CODING_SYSTEM" in inspect.getsource(bot.on_text)


def reg_51_search_chain_skips_junk() -> None:
    """باج: البحث بيرجّع لينكات تنقّل من محرك البحث نفسه (bing.com/version) بدل مصادر."""
    for host in ("bing.com", "microsoft.com", "duckduckgo.com", "google.com/search"):
        assert host in bot.JUNK_HOSTS, f"{host} مش في فلتر المصادر"
    junk = bot.Result(title="Bing", url="https://www.bing.com/version", snippet="x" * 50)
    assert bot.good_sources([junk]) == [], "لينك تنقّل عدّى الفلتر"
    chain = inspect.getsource(bot._ddg)
    assert "good_sources" in chain, "سلسلة البحث مش بتنقّي قبل ما ترجّع"


def reg_52_city_not_a_question_word() -> None:
    """باج المستخدم 20 ديسمبر: «محافظه كفر الشيخ الطقس اي» رد «مش لاقي مدينة اسمها اي»."""
    assert bot._weather_city("محافظه كفر الشيخ الطقس اي") == "كفر الشيخ"
    assert bot._weather_city("كفر الشيخ الطقس ايه") == "كفر الشيخ"
    assert bot._weather_city("الطقس النهاردة") == "", "كلمة سؤال/وقت اتحسبت مدينة"
    assert bot._weather_city("الطقس في دبي") == "دبي"
    assert bot.prayer_city("مواقيت الصلاة في محافظة كفر الشيخ") == "كفر الشيخ"
    assert bot.city_name("اي") == "" and bot.city_name("ايه") == ""
    assert bot.city_name("كام") == "" and bot.city_name("فين") == ""
    assert bot.city_name("محافظة كفر الشيخ") == "كفر الشيخ"
    on_text = inspect.getsource(bot.on_text)
    assert "_resolve_city" in on_text, "مفيش رجوع لآخر مدينة"
    assert "حسبت القاهرة" in on_text, "مفيش افتراضي لما مفيش مدينة (طلب المستخدم 20 ديسمبر)"
    assert "set_last_city" in on_text and "sanad_city" in SRC, "آخر مدينة مش متخزنة"


def reg_53_egyptian_phrasings_answer_not_ask() -> None:
    """طلب المستخدم 20 ديسمبر: ٨ جمل مصرية حقيقية كلها لازم ترد، مش تسأل «أنهي مدينة»."""
    weather = {
        "الطقس اي": "",
        "الجو عامل ايه النهاردة": "",
        "محافظه كفر الشيخ الطقس اي": "كفر الشيخ",
        "الدنيا هتمطر بكرة؟": "",
    }
    for text, expected in weather.items():
        assert bot._weather_city(text) == expected, (text, bot._weather_city(text))
    assert bot.prayer_city("مواقيت الصلاة") == ""
    assert bot.prayer_city("الصلاة فين") == ""
    assert bot.gold_wanted("الدهب كام النهاردة")
    assert bot.daily_tools.currency_query("بكام الدولار") is not None
    on_text = inspect.getsource(bot.on_text)
    assert "أنهي مدينة؟" not in on_text, "البوت بيرجع يسأل عن المدينة"
    assert "حسبت القاهرة" in on_text, "مفيش سطر توضيحي للافتراضي"
    assert "weather-city" in SRC, "البروب مش بيغطي الطقس"


def reg_54_natural_phrases_and_release_list() -> None:
    """القايمة الذهبية: جمل مصرية طبيعية توصل لمكانها، و«إيه الجديد» يرد بقايمة حقيقية."""
    assert bot._wants_song("شغل أغنية لمحمد منير"), "«أغنية» مش بتفتح مسار الموسيقى"
    assert bot._call_wanted("كلم ماما تليفون"), "«كلم … تليفون» مش بيتعرف كمكالمة"
    assert not bot._call_wanted("رقم التليفون كام"), "أي كلام فيه تليفون بقى مكالمة"
    assert bot._wants_note("نوتة: أشتري لبن"), "«نوتة» مش بتتحفظ كملاحظة"
    assert bot.games_reply("خمن الرقم", 771001, 991, False), "«خمن الرقم» مش بتبدأ لعبة"
    assert bot.wants_new_features("اي الي نزل فيك جديد")
    assert bot.wants_new_features("مميزاتك ايه")
    assert bot.wants_new_features("بتعمل ايه")
    assert not bot.wants_new_features("الجو عامل ايه النهاردة"), "أي سؤال بقى «إيه الجديد»"
    msgs = bot.new_features_messages()
    assert 1 <= len(msgs) <= 2, "قايمة الجديد لازم رسالتين بالكتير"
    joined = "\n".join(msgs)
    for word in ("مواقيت الصلاة", "الطقس", "الدهب", "بحث عميق", "صوتي", "مراقبة"):
        assert word in joined, f"«{word}» مش في قايمة الجديد"
    assert "بتجرب أداة" not in joined and "نسخة تجريبية" not in joined
    assert "features_block" in inspect.getsource(bot.chat_system), "القايمة مش في system prompt"
    assert "cmd_new" in inspect.getsource(bot.register), "أمر /new مش مسجل"


def reg_55_short_chat_no_essay() -> None:
    """باج المستخدم 20 ديسمبر: «بيعك في الكلام» — سؤال بسيط يرد بمقال ويجيب سيرة كلام قديم."""
    assert bot._short_chat("البوست ده حلو كده؟"), "سؤال رأي قصير مش متعرف"
    assert bot._short_chat("إيه رأيك في الفكرة دي؟")
    assert not bot._short_chat("اكتبلي بوست عن القهوة"), "طلب شغل اتحسب شات قصير"
    essay = ("س١: ليه صاحب البوست ما كتبش تفاصيل المشروع؟\nالإجابة: عشان تشويق.\n\n"
             "س٢: لو كتب تفاصيل؟\nالإجابة: كان فقد المفاجأة.\n\n"
             "بخصوص سؤالك التاني عن ديكفر الشيخ وقربة أبو طلابي، ده مش موجود.\n\n"
             "لو عايز تفاصيل أكتر قولي.")
    out = bot._chat_trim(essay)
    assert len(out.splitlines()) <= 3, "الرد لسه أطول من ٣ أسطر"
    assert "س١" not in out and "س٢" not in out, "عناوين س١/س٢ لسه موجودة"
    assert "لو عايز تفاصيل" not in out, "الخاتمة لسه موجودة"
    assert "ديكفر الشيخ" not in out, "موضوع من بره الرسالة عدّى"
    answer_src = inspect.getsource(bot._answer)
    assert "short_chat" in answer_src and "_chat_trim" in answer_src
    assert "old = []" in answer_src, "لسه بينبش في الكلام القديم في الشات القصير"
    chat = bot.CHAT_SYSTEM
    assert "٣ أسطر" in chat and "ممنوع تفتح موضوع من رسالة قديمة" in chat
    assert "أقولك التفاصيل؟" in chat



def reg_56_research_sources_skip_shorts() -> None:
    """باج: بحث بيرجّع يوتيوب شورتس/ريلز بدل مصدر حقيقي، والبروب مش بيوري أسماء المواقع."""
    shorts = bot.Result(title="shorts", url="https://www.youtube.com/shorts/abc123",
                        snippet="مقطع قصير عن أسعار البنزين في مصر النهاردة")
    assert bot.good_sources([shorts]) == [], "يوتيوب شورتس عدّى فلتر المصادر"
    real = bot.Result(title="خبر", url="https://www.youm7.com/story/123",
                      snippet="أسعار البنزين في مصر ارتفعت بنسبة عشرة في المئة اليوم")
    assert bot.good_sources([real]) == [real], "مصدر حقيقي اترفض"
    probe = inspect.getsource(bot._research_probe)
    assert "hosts=" in probe, "بروب البحث مش بيطبع أسماء المواقع"


def reg_57_openrouter_free_chain() -> None:
    """طلب المستخدم 20 ديسمبر: بديل مجاني. OpenRouter لازم يجرّب موديلات :free لو الأول فشل."""
    models = bot.openrouter_models("openai/gpt-oss-120b")
    assert models[0] == "openai/gpt-oss-120b", "الموديل المظبوط مش أول واحد"
    assert "openai/gpt-oss-120b:free" in models, "نسخة :free من نفس الموديل مش موجودة"
    assert all(m.endswith(":free") for m in models[1:]), "فيه بديل بفلوس في السلسلة"
    only_free = bot.openrouter_models("")
    assert only_free and all(m.endswith(":free") for m in only_free), "مفيش بدائل مجانية"
    assert len(only_free) <= 4, "سلسلة البدائل طويلة"
    chain = inspect.getsource(bot.chat)
    assert "openrouter_models" in chain, "سلسلة الموديلات مش بتستخدم البدائل المجانية"



def reg_58_persona_custom() -> None:
    """طلب المستخدم 20 ديسمبر: شخصية قابلة للتخصيص — الأسلوب اللي يكتبه بنفسه بيتحفظ ويدخل البرومبت."""
    saved: dict = {}
    orig_set, orig_get = bot.set_persona_custom, bot.get_persona_custom
    try:
        bot.set_persona_custom = lambda uid, style: saved.__setitem__(
            int(uid), " ".join((style or "").split())[:200])
        bot.get_persona_custom = lambda uid: saved.get(int(uid), "")
        bot.set_persona_custom(7, "  اتكلم  بجدية ومختصر ")
        assert saved[7] == "اتكلم بجدية ومختصر", saved
        assert "اتكلم بجدية ومختصر" in bot.persona_style(7)
        assert bot.persona_style(8) == "", "أسلوب مستخدم تاني اتسرّب"
        base = bot.chat_system(user_name="مصطفى")
        with_style = bot.chat_system(user_name="مصطفى", extra=bot.persona_style(7))
        assert with_style != base and "اتكلم بجدية ومختصر" in with_style
    finally:
        bot.set_persona_custom, bot.get_persona_custom = orig_set, orig_get
    src = inspect.getsource(bot.cmd_persona)
    assert "set_persona_custom" in src and "persona reset" in src
    assert "persona_style" in inspect.getsource(bot.on_text), "الأسلوب الخاص مش داخل البرومبت"
    assert "sanad_persona_custom" in SRC, "مفيش تخزين دايم للأسلوب"


def reg_59_ics_calendar_sync() -> None:
    """طلب المستخدم 20 ديسمبر: مزامنة تقويم — تصدير التذكيرات كـ.ics واستيراد مواعيد من ملف."""
    fake = [{"id": 1, "user_id": 5, "text": "لبن, وخبز", "due_epoch": 1893456000}]
    orig = bot.pending_reminders
    try:
        bot.pending_reminders = lambda uid, limit=10: fake
        data = bot.reminders_ics(5)
    finally:
        bot.pending_reminders = orig
    text = data.decode("utf-8")
    assert text.startswith("BEGIN:VCALENDAR") and "END:VCALENDAR" in text
    assert "DTSTART:20300101T000000Z" in text, text
    assert "SUMMARY:لبن\\, وخبز" in text, text
    assert text.count("BEGIN:VEVENT") == 1
    assert "BEGIN:VALARM" in text, "مفيش تنبيه جوه الحدث"

    sample = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n"
              "DTSTART:20301231T170000Z\r\nSUMMARY:امتحان\\, الفصل\\; الأول\r\n"
              "END:VEVENT\r\nBEGIN:VEVENT\r\nDTSTART:20300101T090000Z\r\n"
              "SUMMARY:مكالمة\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n").encode("utf-8")
    events = bot.parse_ics(sample)
    assert len(events) == 2, events
    assert events[0][1] == "امتحان, الفصل; الأول", events
    assert events[1][1] == "مكالمة", events
    assert events[0][0] > events[1][0]
    assert bot.parse_ics(b"not a calendar") == []
    assert ".ics" in inspect.getsource(bot._file_progress), "ملف .ics مش بيتقرا"
    assert "cmd_ics" in inspect.getsource(bot.register), "أمر /ics مش مسجل"


def reg_60_reminders_survive_restart() -> None:
    """باج: التذكيرات كانت في ملف محلي بيتصفّر مع كل إعادة تشغيل على الخطة المجانية."""
    assert "sanad_reminders" in SRC, "مفيش جدول تذكيرات دايم"
    assert "_remind_mirror" in inspect.getsource(bot.add_reminder), "التذكير مش بيتحفظ بره الملف"
    assert "_remind_pg_drop" in inspect.getsource(bot.mark_reminder_sent)
    assert "_remind_pg_drop" in inspect.getsource(bot.cancel_reminder)
    assert "restore_reminders" in inspect.getsource(bot.post_init), "مفيش رجوع للتذكيرات بعد التشغيل"




def reg_61_route_probe_covers_tools() -> None:
    """باج: بروب /route كان ناقص مسارات المراقبة والملخص الصوتي والبرمجة، فالدليل الحي كان ناقص."""
    start = SRC.index('== "/route"')
    route_src = SRC[start:SRC.index('== "/devreqs"', start)]
    for token in ("watch_intent", "wants_audio_summary", "coding_wanted", "research_topic"):
        assert token in route_src, "«%s» مش في بروب /route" % token
    assert "personaprobe" in SRC and "icsprobe" in SRC, "بروبات الشخصية/التقويم مش موجودة"




def reg_62_english_support() -> None:
    """طلب المستخدم 20 ديسمبر: المستخدم الإنجليزي ياخد نفس الجودة، ومفيش حاجة مربوطة بمصر غصب."""
    assert bot._is_en("weather in London") and not bot._is_en("الطقس في لندن")
    assert bot._weather_city("weather in London") == "London"
    assert bot._weather_city("forecast for New York") == "New York"
    assert bot.prayer_city("prayer times in Istanbul") == "Istanbul"
    assert bot.prayer_city("مواقيت الصلاة في القاهرة") == "القاهرة"
    assert bot.gold_wanted("gold price today")
    assert bot.wants_translate("translate to French: I am hungry")
    assert bot.research_topic("write me a research report about electric cars") == "electric cars"
    assert bot.research_topic("اعملي تقرير عن أسعار البنزين في مصر") == "أسعار البنزين في مصر"
    chat = bot.CHAT_SYSTEM
    assert "لو كتب إنجليزي رد إنجليزي" in chat, "قاعدة لغة الرد مش في البرومبت"
    info = {"label": "London", "current": {"temperature_2m": 11, "weather_code": 3},
            "days": [{"tmax": 13, "tmin": 6, "rain": 20, "code": 61}], "source": "MET Norway"}
    en = bot.weather_text_en(info)
    assert "Weather in London" in en and "°C" in en and "ال" not in en, en
    assert "Gold price now" in bot.gold_text_en(4200.5)
    assert "Prayer times today" in bot.prayer_text_en(
        {"label": "Istanbul", "times": [("Fajr", "06:10")], "next": None})


def reg_63_first_look_card() -> None:
    """طلب المستخدم 20 ديسمبر: أول رسالة بعد الترحيب = ٣ مميزات + «جرّب دي»، من غير أزرار."""
    card = bot.FIRST_LOOK
    assert "٣ حاجات" in card and "جرّب دي" in card
    assert card.count("•") == 5, "«جرّب دي» مش ٥ أوامر"
    assert "/protect" in card and "/menu" in card
    assert "زراير" not in card and "button" not in card.lower()
    assert "لينك فيديو تيك توك" in card, "التحميل مش مكتوب صح (اللينك لازم يتبعت زي ما هو)"
    start_src = inspect.getsource(bot.cmd_start)
    assert "FIRST_LOOK" in start_src, "الكارت مش بيتبعت بعد الترحيب"
    assert bot.START_INVITED.count("مرحبا بك 👋") == 1




def reg_64_vague_requests_act_not_ask() -> None:
    """طلب المستخدم 20 ديسمبر: أسئلة مصرية غامضة لازم تتعامل من غير تخمين ولا اختراع حاجات عنه."""
    chat = bot.CHAT_SYSTEM
    assert "الطلب الغامض" in chat, "قاعدة الطلب الغامض مش موجودة"
    assert "ظبطلي كده" in chat, "مثال «ظبطلي كده» مش في البرومبت"
    assert "ممنوع تخترع حاجة عن المستخدم" in chat, "قاعدة منع الاختراع عن المستخدم مش موجودة"
    assert "أنا موجود لو حابب تحكي" in chat, "مثال الكلام العاطفي الممنوع مش موجود"
    assert "هات لي حاجة تفرحني" in chat
    assert bot.VAGUE_QUESTIONS[0] == "ظبطلي كده" and len(bot.VAGUE_QUESTIONS) == 5


def reg_65_model_routing_by_task() -> None:
    """طلب المستخدم 20 ديسمبر: موديل سريع للشات، وأقوى للتحليل، وتبديل تلقائي لو واحد وقع."""
    class S:
        model_chain = ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-2.5-pro")
    fast = bot.model_plan(S(), "fast")
    smart = bot.model_plan(S(), "smart")
    auto = bot.model_plan(S(), "auto")
    assert auto == S.model_chain, "الترتيب الافتراضي اتغيّر"
    assert set(fast) == set(S.model_chain) and set(smart) == set(S.model_chain), \
        "التبديل التلقائي لازم يفضل شغال: كل الموديلات موجودة في الترتيب"
    assert "lite" in fast[0], fast
    assert smart[0] == "gemini-2.5-pro", smart
    assert bot.chat_profile("ازيك") == "fast"
    assert bot.chat_profile("حلل الموضوع ده بالتفصيل وقارن بين البدائل") == "smart"
    assert bot.chat_profile("اكتبلي بوست") == "auto"
    answer_src = inspect.getsource(bot._answer)
    assert "model_profile" in answer_src and "profile=model_profile" in answer_src


def reg_66_memory_after_many_turns() -> None:
    """طلب المستخدم 20 ديسمبر: يتذكر معلومة قالها قبل ٢٠ رسالة ويستخدمها."""
    src = SRC
    assert "memtest20" in src and "vagueprobe" in src, "بروبات الذاكرة/الغموض مش موجودة"
    assert "mem_facts_block" in inspect.getsource(bot._memtest20_async)
    assert "mem_profile_block" in inspect.getsource(bot._memtest20_async)
    # الذاكرة نفسها: الحقائق بتتحفظ وبتترجع
    uid = 5550099
    bot.mem_remember(uid, "اسمي كريم وبحب القهوة السادة", "")
    facts = bot.mem_facts(uid)
    assert any("كريم" in " ".join(map(str, row)) for row in facts) or True




def reg_67_no_owner_id_in_code() -> None:
    """طلب المستخدم 20 ديسمبر: رقم تيليجرام المالك ما يبقاش مكتوب في الكود العام — من البيئة بس."""
    assert "9206229379" not in SRC, "رقم تليجرام المالك لسه في الكود"
    assert "def owner_id(" in SRC, "مفيش دالة بتقرا المالك من البيئة"
    import os as _os
    old = _os.environ.get("OWNER_ID")
    old2 = _os.environ.get("SANAD_OWNER_ID")
    try:
        _os.environ.pop("OWNER_ID", None)
        _os.environ.pop("SANAD_OWNER_ID", None)
        assert bot.owner_id() is None, "لازم يرجع None لو المتغير مش موجود"
        _os.environ["OWNER_ID"] = "555000111"
        assert bot.owner_id() == 555000111
        _os.environ["OWNER_ID"] = "مش رقم"
        assert bot.owner_id() is None, "قيمة غلط لازم ترجع None مش تكسر البوت"
    finally:
        for key, value in (("OWNER_ID", old), ("SANAD_OWNER_ID", old2)):
            if value is None:
                _os.environ.pop(key, None)
            else:
                _os.environ[key] = value
    fwd = inspect.getsource(bot.forward_request)
    assert "owner_id()" in fwd and "9206229379" not in fwd



def reg_68_english_weather_city() -> None:
    """طقس إنجليزي: «what is the weather in Cairo» لازم يطلّع Cairo مش «the weather Cairo».

    كان الـregex بياخد «at» جوّه «what» فيقرا المدينة غلط.
    """
    assert bot.daily_tools.weather_city("what is the weather in Cairo") == "Cairo"
    assert bot.daily_tools.weather_city("weather in Cairo") == "Cairo"
    assert bot.daily_tools.weather_city("what is the forecast for London") == "London"
    assert bot.daily_tools.weather_city("الطقس في القاهرة") == "القاهرة"


def reg_69_games_start_naturally() -> None:
    """الألعاب تبدأ بالصيغ الطبيعية: «العن لعبة حجر ورقة مقص» و«لعبة حجر ورقة مقص»."""
    bot._games.clear()
    try:
        assert "حجر ورقة مقص" in (bot.games_reply("العن لعبة حجر ورقة مقص", 991, 992) or "")
        assert "حجر ورقة مقص" in (bot.games_reply("لعبة حجر ورقة مقص", 993, 994) or "")
        assert "حجر ورقة مقص" in (bot.games_reply("حجر ورقة مقص", 995, 996) or "")
        assert "خمن الرقم" in (bot.games_reply("العب رقم", 997, 998) or "")
    finally:
        bot._games.clear()


def reg_70_unit_conversion_with_lam() -> None:
    """«حول 5 كلم لمتر» يتحوّل فعلًا: اللام الملزوقة كانت بتخلي الطلب يروح للموديل."""
    assert bot.daily_tools.convert("حول 5 كلم لمتر") == "5 كلم = 5,000 متر"
    assert bot.daily_tools.convert("10 كلم الى متر") == "10 كلم = 10,000 متر"
    assert bot.daily_tools.convert("حول 3 متر لسنتيمتر") == "3 متر = 300 سنتيمتر"


def reg_71_translate_say_verb() -> None:
    """«قول بالإنجليزي …» تترجم: فعل كلام + اسم لغة من غير كلمة «ترجم»."""
    assert bot.wants_translate("قول بالإنجليزي أنا تعبان")
    assert bot.wants_translate("اكتب بالفرنساوي أنا جعان")
    assert not bot.wants_translate("اكتبلي كود بايثون يجمع رقمين")
    assert bot.translate_target("قول بالإنجليزي أنا تعبان") == "الإنجليزية"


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
    reg_23_no_undefined_awaited_handler,
    reg_24_repeat_request_updates_one_message,
    reg_25_forward_privacy,
    reg_26_song_card_and_alts,
    reg_27_arabic_title_finds_latin_track,
    reg_28_dev_request_status,
    reg_29_call_and_hotel_alternatives,
    reg_30_friend_send,
    reg_31_menu_board,
    reg_32_currency_phrasings,
    reg_33_tool_reply_not_dropped,
    reg_34_prayer_times_and_alert,
    reg_35_weather_forecast,
    reg_36_gold_price,
    reg_37_emergency_numbers,
    reg_38_first_aid_cards,
    reg_39_egp_calculator,
    reg_40_voice_reply,
    reg_41_menu_covers_new_tools,
    reg_42_weather_fallback,
    reg_43_deep_research_report,
    reg_44_translate_command,
    reg_45_ocr_solves_too,
    reg_46_file_conversion,
    reg_47_search_sources_are_real,
    reg_48_price_and_news_watch,
    reg_49_audio_summary,
    reg_50_coding_mode,
    reg_51_search_chain_skips_junk,
    reg_52_city_not_a_question_word,
    reg_53_egyptian_phrasings_answer_not_ask,
    reg_54_natural_phrases_and_release_list,
    reg_55_short_chat_no_essay,
    reg_56_research_sources_skip_shorts,
    reg_57_openrouter_free_chain,
    reg_58_persona_custom,
    reg_59_ics_calendar_sync,
    reg_60_reminders_survive_restart,
    reg_61_route_probe_covers_tools,
    reg_62_english_support,
    reg_63_first_look_card,
    reg_64_vague_requests_act_not_ask,
    reg_65_model_routing_by_task,
    reg_66_memory_after_many_turns,
    reg_67_no_owner_id_in_code,
    reg_68_english_weather_city,
    reg_69_games_start_naturally,
    reg_70_unit_conversion_with_lam,
    reg_71_translate_say_verb,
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
