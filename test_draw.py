"""أداة الرسم: قراءة الطلب، المقاس، والرابط — بدون شبكة في الاختبار."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sanad_draw as d

assert d.wants_draw("ارسملي قطة شقية بقبعة") == "قطة شقية بقبعة"
assert d.wants_draw("ارسم لي منظر غروب على النيل بمقاس 900×600") == "منظر غروب على النيل"
assert d.wants_draw("ولّد صورة عصفور") == "عصفور"
assert d.wants_draw("لخصلي الملف ده") is None
print("wants_draw (PASS)")

assert d.size_from("ارسم صورة طولية") == (768, 1024)
assert d.size_from("عريضة") == (1024, 768)
assert d.size_from("900x600") == (900, 600)
assert d.size_from("صورة") == (1024, 1024)
assert d.size_from("9999x9999") == (1536, 1536)
print("size_from (PASS)")

url = d.build_url("قطة بقبعة", 900, 600)
assert url.startswith("https://image.pollinations.ai/prompt/")
assert "width=900" in url and "height=600" in url and "nologo=true" in url and "model=flux" in url
print("build_url (PASS):", url[:80])

limit_body = b'{"status":402,"error":{"code":"FREE_LIMIT","message":"Retry after 41s"}}'
assert d.is_free_limit(402, limit_body)
assert d.retry_after(limit_body) == 41
assert d.retry_after(b"no info") == 45
assert d.is_free_limit(200, b"") is False
print("limit handling (PASS):", d.retry_after(limit_body))

assert d.is_image("image/jpeg", b"\xff\xd8\xff\xe0rest")
assert not d.is_image("text/html", b"<html>")
assert not d.is_image("image/jpeg", b"<html>")
print("content-type guard (PASS)")
assert "٤٥" in d.LIMIT_LINE and "مش قادر" in d.FAIL_LINE
print("PASS: draw tool parses requests and guards responses")
