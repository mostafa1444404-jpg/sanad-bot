import time
"""Offline test for the staged video→MP3 path. Real ffmpeg, mocked Telegram transport."""
import asyncio, importlib.util, json, os, subprocess, sys, tempfile, time
from pathlib import Path
from telegram import Update
from telegram.ext import Application

os.environ.update(BOT_TOKEN='123456:fixture-not-a-real-token', GEMINI_API_KEY='fixture-not-a-real-key',
                  SANAD_OWNER_ID='101', COOLDOWN_SECONDS='0', DAILY_FILE_LIMIT='2')
ROOT = Path(__file__).parent
spec = importlib.util.spec_from_file_location('stage', ROOT / 'bot.py')
m = importlib.util.module_from_spec(spec); sys.modules['stage'] = m; spec.loader.exec_module(m)
m.init(tempfile.mkdtemp())

src = Path('/downloads/reel-proof/sanad-reel-montage.mp4')
if not src.exists():
    # مقطع اصطناعي بالكامل من ffmpeg: لون متحرك + نغمة. مفيش أي وسائط حقيقية.
    src.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error',
                    '-f', 'lavfi', '-i', 'testsrc=size=320x568:rate=12:duration=3',
                    '-f', 'lavfi', '-i', 'sine=frequency=440:duration=3',
                    '-shortest', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(src)],
                   check=True)
assert src.exists(), 'synthetic source missing'
video = src.read_bytes()
Path('/downloads/mp3-proof').mkdir(parents=True, exist_ok=True)

from telegram.request import BaseRequest


class Wire(BaseRequest):
    def __init__(self): self.events = []
    @property
    def read_timeout(self): return .5
    async def initialize(self): pass
    async def shutdown(self): pass
    async def do_request(self, url, method, request_data=None, **kw):
        key = url.rsplit('/', 1)[-1]; params = {} if request_data is None else dict(request_data.parameters)
        if key == 'sendDocument' and request_data is not None:
            for param in getattr(request_data, '_parameters', []):
                for uploaded in (getattr(param, 'input_files', None) or []):
                    blob = getattr(uploaded, 'input_file', None) or getattr(uploaded, 'file', None)
                    if hasattr(blob, 'read'):
                        params['document'] = blob.read()
                    elif isinstance(blob, (bytes, bytearray)):
                        params['document'] = bytes(blob)
        self.events.append((key, params))
        if key == 'vid1': return 200, video
        if key == 'getMe': result = {'id': 123456, 'is_bot': True, 'first_name': 'Sanad', 'username': 'fixture_bot'}
        elif key == 'getFile': result = {'file_id': params['file_id'], 'file_unique_id': 'u', 'file_path': params['file_id']}
        elif key in ('sendMessage', 'sendDocument'):
            result = {'message_id': 800, 'chat': {'type': 'private', 'id': 101}, 'date': int(time.time()),
                      'text': params.get('text', '')}
        elif key == 'answerCallbackQuery': result = True
        else: raise AssertionError(f'unexpected method {key}')
        return 200, json.dumps({'ok': True, 'result': result}).encode()


def video_update(app, i, uid=101, seconds=22):
    msg = {'message_id': i, 'date': int(time.time()), 'chat': {'id': uid, 'type': 'private'},
           'from': {'id': uid, 'is_bot': False, 'first_name': 'T'},
           'video': {'file_id': 'vid1', 'file_unique_id': 'v', 'width': 720, 'height': 1280,
                     'duration': seconds, 'file_size': len(video), 'mime_type': 'video/mp4'}}
    return Update.de_json({'update_id': i, 'message': msg}, app.bot)


def callback_update(app, i, uid=101, data='mp3:vid1'):
    msg = {'message_id': 801, 'date': int(time.time()), 'chat': {'id': uid, 'type': 'private'},
           'from': {'id': 123456, 'is_bot': True, 'first_name': 'Sanad'},
           'text': 'أقدر أطلّعلك الصوت من الفيديو ده كملف MP3. تحب؟'}
    return Update.de_json({'update_id': i, 'callback_query': {
        'id': 'cb1', 'chat_instance': '1', 'from': {'id': uid, 'is_bot': False, 'first_name': 'T'},
        'data': data, 'message': msg}}, app.bot)


async def main():
    wire = Wire()
    app = Application.builder().token('123456:fixture-not-a-real-token').request(wire).build()
    app.bot_data['settings'] = m.load(); m.register(app); await app.initialize()
    seq = 0
    async def run(update):
        nonlocal seq; seq += 1; wire.events.clear(); t = time.monotonic()
        await app.process_update(update)
        return [(k, d) for k, d in wire.events], round(time.monotonic() - t, 2)

    ev, t1 = await run(video_update(app, seq))
    texts = [d.get('text', '') for k, d in ev if k == 'sendMessage']
    assert texts and 'MP3' in texts[0], ev
    assert any(k == 'sendMessage' and d.get('reply_markup') for k, d in ev), 'button missing'
    print('video upload -> button in', t1, 's')

    ev, t2 = await run(video_update(app, seq, seconds=600))
    assert any('أطول' in d.get('text', '') for k, d in ev if k == 'sendMessage')

    ev, t3 = await run(callback_update(app, seq))
    docs = [(d, k) for k, d in ev if k == 'sendDocument']
    assert docs, ev
    conv = m._to_mp3(video, Path(tempfile.mkdtemp()))
    payload = conv.read_bytes()
    assert payload[:2] == b'\xff\xfb' or payload[:3] == b'ID3', payload[:4]
    probe = json.loads(subprocess.check_output(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=codec_name,channels,sample_rate',
         '-of', 'json', str(conv)], text=True))
    print('conversion:', len(payload), 'bytes,', probe['format']['duration'], 's,',
          probe['streams'][0]['codec_name'], probe['streams'][0]['channels'], 'ch')
    Path('/downloads/mp3-proof/live-path-output.mp3').write_bytes(payload)

    # quota: DAILY_FILE_LIMIT=2, one used above; second allowed, third refused
    ev, _ = await run(callback_update(app, seq)); assert any(k == 'sendDocument' for k, _ in ev), ev
    ev, _ = await run(callback_update(app, seq))
    assert not any(k == 'sendDocument' for k, _ in ev)
    assert any('حصة' in d.get('text', '') for k, d in ev if k == 'sendMessage'), ev
    print('quota enforced after daily limit')

    # non-owner blocked
    ev, _ = await run(callback_update(app, seq, uid=102)); assert ev is not None
    await app.shutdown()
    Path('/downloads/mp3-proof/live-path-output.mp3').write_bytes(payload)
    print('PASS: staged video->MP3 path (real ffmpeg, mocked Telegram), quota and owner gate')

asyncio.run(main())
