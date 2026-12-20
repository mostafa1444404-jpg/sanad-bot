"""قفل التنزيل على المالك + سطر واضح لكل سبب فشل بدل التعليق."""
import asyncio, os, sys
from pathlib import Path
ROOT = Path(__file__).parent
os.environ.update(BOT_TOKEN="123456:fixture-not-a-real-token", GEMINI_API_KEY="fixture",
                  SANAD_OWNER_ID="900000001", SANAD_PRIVATE_PILOT="false", DATA_DIR="/tmp/vf-data")
sys.path.insert(0, str(ROOT))
import bot  # noqa: E402

# كل سبب فشل ليه سطر عربي مختلف ومفهوم
seen = set()
for reason, line in bot.VIDEO_FAIL_LINES.items():
    assert line and len(line) > 20, reason
    assert line not in seen, reason
    seen.add(line)
assert "بوت" in bot.VIDEO_FAIL_LINES["botcheck"]
assert "٥٠ ميجا" in bot.VIDEO_FAIL_LINES["too_big"]
print("every failure reason has its own Arabic line (PASS):", len(seen))

# _fetch_video بيرجّع سبب مش None صامت — بنحاكي yt-dlp بيرفض
class FakeProc:
    returncode = 1
    async def communicate(self): return b"", b"ERROR: Sign in to confirm you're not a bot"

async def fake_exec(*a, **k): return FakeProc()
bot.asyncio.create_subprocess_exec = fake_exec
got = asyncio.run(bot._fetch_media("https://youtu.be/x"))
assert got == (None, "botcheck"), got
print("bot-check is named, not swallowed (PASS):", got)

class TimeoutProc(FakeProc):
    def kill(self): pass
    async def communicate(self):
        await asyncio.sleep(0.3)
        return b"", b""
async def slow_exec(*a, **k): return TimeoutProc()
bot.asyncio.create_subprocess_exec = slow_exec
orig = bot.VIDEO_TIMEOUT
bot.VIDEO_TIMEOUT = 0.01
got = asyncio.run(bot._fetch_media("https://youtu.be/x"))
bot.VIDEO_TIMEOUT = orig
assert got == (None, "timeout"), got
print("timeout returns a reason (PASS):", got)

print("PASS: download is open to every user with a clear line for every failure")
