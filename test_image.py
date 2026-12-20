"""استوديو الصور: تعديل حقيقي بـPillow على صورة نصنعها هنا."""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from PIL import Image, ImageDraw

import sanad_image as si

img = Image.new("RGB", (320, 480), (30, 30, 40))
draw = ImageDraw.Draw(img)
draw.rectangle([40, 60, 280, 200], fill=(200, 60, 60))
draw.ellipse([100, 260, 220, 380], fill=(60, 200, 120))
buf = io.BytesIO(); img.save(buf, format="JPEG", quality=85)
src = buf.getvalue()

assert si.available()
assert si.wants_edit("اعملي ايدت للصورة دي وخليها جودة 8k")
assert si.wants_edit("كبر الصورة ونضفها")
assert not si.wants_edit("لخصلي اللي في الصورة")

out, info, plan = si.edit(src, "اعملي ايدت للصورة دي وخليها جودة 8k")
assert info["before"] == (320, 480), info
assert info["after"] == (640, 960), info
assert plan["asked_8k"] and plan["factor"] == 2.0
assert len(out) > 1000 and out[:2] == b"\xff\xd8"
print("8k request (PASS):", info["before"], "->", info["after"], len(src), "->", len(out), "bytes")

out2, info2, plan2 = si.edit(src, "خليها ابيض واسود")
assert info2["after"] == (320, 480), info2
assert "gray" in plan2["ops"], plan2
print("grayscale (PASS):", info2["after"], plan2["ops"])

out3, info3, plan3 = si.edit(src, "ضيف واترمارك: سند")
assert plan3["text"] == "سند", plan3
print("watermark (PASS):", plan3["text"], len(out3), "bytes")

out4, info4, plan4 = si.edit(src, "حولها png")
assert info4["format"] == "png" and out4[:4] == b"\x89PNG", info4
print("format png (PASS):", info4["format"], info4["after"])

out5, info5, plan5 = si.edit(src, "اقصها ولفها وسطوع")
assert plan5["crop"] and plan5["rotate"] == 90 and "brightness" in plan5["ops"], plan5
print("crop+rotate+brightness (PASS):", info5["after"], plan5["ops"])

out6, info6, plan6 = si.edit(src, "كبر المقاس وخلي العرض 800 بكسل")
assert info6["after"][0] == 800, info6
print("resize width (PASS):", info6["after"])

branded = si.brand(src, "@sanad1_ai")
assert branded[:2] == b"\xff\xd8", branded[:2]
bimg = Image.open(io.BytesIO(branded))
assert bimg.size == (320, 480), bimg.size
corner = bimg.convert("RGB").getpixel((bimg.width - 10, bimg.height - 10))
assert sum(corner) < 200, corner     # الركن بقى غامق = العلامة اتغطت
assert si.brand(src).startswith(b"\xff\xd8")
print("brand pill (PASS): corner pixel", corner)

assert "8K" in si.HONEST_8K and "مقدرش" in si.HONEST_8K
assert si.safe_name("صورة", "png").endswith(".png")
print("PASS: image studio works offline on real pixels")
