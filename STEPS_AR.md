# بوت «سند» — دليل التشغيل والصيانة

## الحالة دلوقتي (اتعمل فعلاً)

| الحاجة | الرابط / القيمة |
| --- | --- |
| حساب GitHub | https://github.com/mostafa1444404-jpg |
| كود البوت | https://github.com/mostafa1444404-jpg/sanad-bot |
| الاستضافة (Render) | https://sanad-bot-4tox.onrender.com |
| فحص إنه صاحي | https://sanad-bot-4tox.onrender.com/health |
| البوت نفسه | @sanad1_ai_bot |

**الفاضل خطوة واحدة بس:** مفتاح جوجل (Gemini). من غيره البوت بيرد على أي حد بـ «البوت لسه بيتظبط».

1. افتح **https://aistudio.google.com/apikey** بنفس حساب جوجل.
2. اضغط **Create API key** → اختار مشروع → **Create**.
3. انسخ المفتاح (بيبدأ بـ `AIza`).
4. حطه في الفاولت على اللينك اللي جالك (اسمه GEMINI_API_KEY). متفعّلش Billing.
5. أول ما يوصل، بيتحط في Render وبيرجع يشتغل لوحده.

**خطوة تانية صغيرة (اختيارية بس مهمة):** افتح @sanad1_ai_bot وابعت `/id`، هيرد عليك برقمك. الرقم ده هو اللي بيتحط في `ADMIN_IDS` في Render، وبيه تشوف `/stats` وتقفل أي حد بـ `/ban`.

---

## لو حبيت تعيد كل حاجة من الأول

### ١ — توكن البوت
@BotFather → `/mybots` → sanad1_ai_bot → **API Token**.
لو التوكن اتكشف: `/revoke` وهات واحد جديد.

### ٢ — مفتاح جوجل
https://aistudio.google.com/apikey → **Create API key**. متفعّلش Billing.

### ٣ — رقمك على تيليجرام
@userinfobot → ابعتله أي رسالة → هيرد برقمك.

### ٤ — الكود على GitHub
المستودع موجود. لو عايز ترفع نسخة جديدة:
1. https://github.com/new → اسم `sanad-bot` → **Public** → Create.
2. **Add file → Upload files** → اسحب كل الملفات (مش الفولدر) → **Commit changes**.

### ٥ — الاستضافة على Render
1. https://render.com → **Get Started** → **GitHub** → وافق.
2. **New** → **Web Service**.
3. اختار تاب **Public Git Repository** وحط:
   `https://github.com/mostafa1444404-jpg/sanad-bot`
   (أو اربط GitHub واختار المستودع — الاتنين شغالين.)
4. الإعدادات:
   - **Name**: `sanad-bot`
   - **Language**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python bot.py`
   - **Instance Type**: **Free**
5. **Environment Variables**:

| Key | Value |
| --- | --- |
| `BOT_TOKEN` | توكن BotFather |
| `GEMINI_API_KEY` | مفتاح جوجل |
| `ADMIN_IDS` | رقمك من @userinfobot |
| `DATA_DIR` | `./data` |

6. **Deploy web service** → استنى لحد **Live**.
7. افتح `https://اسم-الخدمة.onrender.com/health` → لازم تلاقي **sanad ok**.

### ٦ — خليه ماينامش
Render المجاني بينيّم الخدمة بعد ١٥ دقيقة من غير زيارات.
1. https://uptimerobot.com → **Sign up** (بجوجل أو GitHub أسهل).
2. **Add New Monitor**:
   - **Type**: HTTP(s)
   - **URL**: `https://sanad-bot-4tox.onrender.com/health`
   - **Interval**: 5 minutes
3. **Create Monitor**.

المراقب ده بيدق الخدمة كل ٥ دقايق، فتفضل صاحية. (الحد ٧٥٠ ساعة شهريًا، والشهر ٧٣٠ ساعة.)

### ٧ — جرّب
1. افتح **@sanad1_ai_bot** → **Start**.
2. ابعت `ازيك`.
3. جرّب: سؤال، لينك، ملف PDF، و`/search سعر الدولار`.

---

## الأوامر

| الأمر | الوظيفة |
| --- | --- |
| `/start` | البداية |
| `/help` | كل الأوامر والحدود |
| `/reset` | يمسح ذاكرة المحادثة |
| `/id` | رقمك على تيليجرام |
| `/search كلمة` | بحث في النت |
| `/video` | فيديو شرح (لو متفعل) |
| `/stats` | إحصائيات (أدمن) |
| `/settings` | الإعدادات الشغالة (أدمن) |
| `/ban رقم` / `/unban رقم` | قفل/فتح مستخدم (أدمن) |
| `/broadcast رسالة` | رسالة لكل المستخدمين (أدمن) |

---

## لو حصلت مشكلة

| المشكلة | الحل |
| --- | --- |
| البوت مش بيرد | Render → الخدمة → **Logs** → شوف آخر سطر |
| بيرد «البوت لسه بيتظبط» | مفتاح `GEMINI_API_KEY` مش موجود أو غلط |
| `Unauthorized` | التوكن غلط — عدّله في Environment |
| `Conflict: terminated by other getUpdates` | نسخة تانية شغالة بنفس التوكن |
| «مش قادر أرد دلوقتي» | حصة الموديل خلصت — جرب بعد شوية |
| «البوت زحم شوية النهاردة» | وصلت `GLOBAL_DAILY_CALLS` — ارفعه |
| أول رسالة بعد سكون بطيئة | المراقب واقف — اتأكد إن UptimeRobot شغال |
| عايز تغيّر إعداد | Render → **Environment** → عدّل → **Save** |

---

## حاجات لازم تعرفها

1. **الذاكرة بتتمسح مع كل نشر.** الخطة المجانية مفيهاش هارد ثابت. الذاكرة بترجع من الأول بعد كل تحديث.
2. **٧٥٠ ساعة في الشهر** لكل الحساب — خدمة واحدة بس على الخطة المجانية.
3. **الفيديو مقفول افتراضيًا** (`ENABLE_VIDEO=false`) لأنه تقيل على معالج الخطة المجانية.
4. **حصة جوجل المجانية** حوالي ٥٠٠ طلب في اليوم (≈٥٠ مستخدم). للزيادة: فعّل الفاتورة أو ضيف `GROQ_API_KEY` / `OPENROUTER_API_KEY`.
5. **التوكن مكانه الوحيد** خانة Environment. لو ظهر في أي لوج أو شات، اعمل `/revoke` فورًا.

---

## التكلفة المتوقعة

على أساس ١٠ رسايل لكل مستخدم يوميًا (~١٠٠٠ توكن دخل و٢٠٠ خرج للرسالة):

| | ١٠٠ مستخدم | ١٠٠٠ مستخدم |
| --- | --- | --- |
| Gemini 3.5 Flash-Lite | ~24$ | ~240$ |
| Gemini 3.1 Flash-Lite | ~17$ | ~165$ |
| Gemini 3.8 Flash | ~90$ | ~900$ |
| + تلخيص ملفات | +13$ | +135$ |
| + استضافة | 0$ | 0–7$ |

المجاني بيغطي حوالي ٥٠ مستخدم. بعد كده يا دفع يا مفاتيح مجانية إضافية.
