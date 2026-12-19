"""حقائق الذاكرة: استخراج الاسم والتفضيلات والمواعيد من كلام المستخدم."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bot

facts = dict(bot.extract_facts("اسمي مصطفى وبحب القهوة السادة وموعدي يوم 25"))
assert facts.get("اسم") == "مصطفى", facts
assert facts.get("بحب") == "القهوة السادة", facts
assert facts.get("موعد") == "يوم 25", facts
print("اسم + تفضيل + موعد (PASS):", facts)

f2 = dict(bot.extract_facts("انا مصطفى عندي 18 سنة وبشتغل مبرمج"))
assert f2.get("شغل") == "مبرمج" and f2.get("سن") == "18", f2
print("شغل + سن (PASS):", f2)

assert bot.extract_facts("النهاردة حر اوي") == []
assert bot.extract_facts("") == []
assert bot.extract_facts("x" * 500) == []
print("مش بيطلّع حقائق من كلام عادي (PASS)")

block = bot.mem_facts_block([("اسم", "مصطفى"), ("بحب", "القهوة السادة")])
assert "حقائق ثابتة" in block and "مصطفى" in block
assert bot.mem_facts_block([]) == ""
print("بلوك الحقائق (PASS)")
assert bot.MEM_TURNS >= 30
print("PASS: memory facts extract and inject, window is", bot.MEM_TURNS, "messages")
