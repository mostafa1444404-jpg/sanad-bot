"""فحص ستيكرز سند: الرسم، المقاس، الشفافية، واختيار اللحظة المناسبة."""
import io

import bot
import sanad_stickers as S
from PIL import Image

assert S.available(), "Pillow مش موجودة"
assert len(S.KEYS) == 16, S.KEYS
assert len(set(S.KEYS)) == 16

for kind in S.KEYS:
    png = S.render(kind)
    img = Image.open(io.BytesIO(png))
    assert img.size == (512, 512), (kind, img.size)
    assert img.mode == "RGBA", (kind, img.mode)
    # الشفافية: الركن لازم يكون شفاف تمامًا
    assert img.getpixel((2, 2))[3] == 0, (kind, "corner not transparent")
    # النص/الرمز لازم يبقى موجود: لازم فيه بكسلات معتمة كتير
    hist = img.getchannel("A").histogram()
    solid = sum(hist[201:])
    assert solid > 60_000, (kind, "sticker looks empty", solid)
    webp = S.webp(kind)
    assert webp[:4] == b"RIFF" and webp[8:12] == b"WEBP", kind
    assert 2_000 < len(webp) < 64_000, (kind, len(webp))

# اختيار اللحظة
assert bot._sticker_kind("ازيك يا سند", "أهلاً، تحت أمرك", "chat") == "welcome"
assert bot._sticker_kind("شكرا جدا", "العفو", "chat") == "thanks"
assert bot._sticker_kind("ههههه", "ضحكتني", "chat") == "joke"
assert bot._sticker_kind("اعمل ملف", "تم، الملف جاهز", "chat") == "ok"
assert bot._sticker_kind("ازيك", "أهلاً", "photo") is None
# الجد والزعل: ممنوع ستيكر خالص
assert bot._sticker_kind("انا زعلان اوي", "أهلاً", "chat") is None
assert bot._sticker_kind("ازيك", "معلش، مش متاح دلوقتي", "chat") is None
assert bot._sticker_kind("عندي مشكلة في الشغل", "تمام", "chat") is None
# الكلام العادي من غير إشارة: مفيش ستيكر
assert bot._sticker_kind("احسب 12*30", "360", "chat") is None

print("stickers ok: %d kinds, %d bytes webp each" % (len(S.KEYS), len(S.webp("welcome"))))


# الإيموجي المميزة: ١٠٠×١٠٠، والـoffset/length بحساب UTF-16
png = S.emoji_png("ok")
img = Image.open(io.BytesIO(png))
assert img.size == (S.EMOJI_SIZE, S.EMOJI_SIZE), img.size
assert img.mode == "RGBA"
assert img.getpixel((1, 1))[3] == 0

ids = {"ok": "501", "idea": "502", "thanks": "503"}
text = "تم ✅ الملف جاهز. عندك فكرة 💡 أحسن؟ شكرًا 🙏 على الصبر"
out, ents = S.annotate(text, ids, limit=2)
assert out == text, "annotate must not change the text"
assert len(ents) == 2, ents
for e in ents:
    assert e["type"] == "custom_emoji"
    seg = out.encode("utf-16-le")[e["offset"] * 2:(e["offset"] + e["length"]) * 2]
    assert seg.decode("utf-16-le") in ("💡", "🙏"), seg
    assert e["custom_emoji_id"] in ("502", "503")

# إيموجي مش عندنا في المخزن: ما تتلمسش
out2, ents2 = S.annotate("تم ✅", {}, limit=2)
assert ents2 == []
# الإيموجي العادية بتفضل في النص دايمًا (fallback لغير البريميوم)
assert "✅" in S.annotate("تم ✅", {"ok": "9"}, limit=2)[0]

# من غير مخزن: الرد ما يتغيرش
body, ents3 = bot._custom_emoji(424242, "تمام ✅")
assert ents3 == [] and body == "تمام ✅"

print("emoji ok: %d bytes, utf16 offsets verified" % len(png))
