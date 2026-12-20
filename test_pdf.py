"""أدوات PDF: استخراج، بحث، تقسيم، دمج — على ملفات حقيقية نصنعها هنا."""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import sanad_pdf as P
from reportlab.pdfgen import canvas

tmp = Path(tempfile.mkdtemp())
src = tmp / "in.pdf"
c = canvas.Canvas(str(src))
for i, body in enumerate(["Cairo is the capital of Egypt", "Alexandria is a coastal city", "Aswan is in the south"], 1):
    c.drawString(72, 720, f"page {i}")
    c.drawString(72, 700, body)
    c.showPage()
c.save()

assert P.available()
text, pages = P.extract_text(src)
assert pages == 3, pages
assert "Cairo" in text and "Aswan" in text
print("extract text (PASS): pages =", pages, "chars =", len(text))

hits = P.search(src, "Alexandria")
assert len(hits) == 1 and hits[0][0] == 2, hits
print("search finds the page (PASS):", hits[0][0], hits[0][1][:30])

files = P.split(src, "1-2,3", tmp)
assert len(files) == 2 and all(f.exists() for f in files)
assert len(P.extract_text(files[0])[0]) > 0
print("split (PASS):", [f.name for f in files])

merged = P.merge(files, tmp / "merged.pdf")
assert len(P.extract_text(merged)[0]) > 0
_, mpages = P.extract_text(merged)
assert mpages == 3, mpages
print("merge (PASS): pages =", mpages)

assert "مقروء" in P.summarize_locally("")
print("empty pdf gets an honest line (PASS)")
print("PASS: pdf tools work offline on real files")
