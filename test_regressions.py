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
