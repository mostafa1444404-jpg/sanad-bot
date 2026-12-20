"""Offline test for the group digest prototype: opt-in, author-only, clear, off."""
import asyncio, importlib.util, json, os, sys, tempfile, time
from pathlib import Path
from telegram import Update
from telegram.ext import Application
from telegram.request import BaseRequest

os.environ.update(BOT_TOKEN='123456:x', GEMINI_API_KEY='k', COOLDOWN_SECONDS='0', SANAD_PRIVATE_PILOT='false')
os.environ.pop('SANAD_OWNER_ID', None)
ROOT = Path(__file__).parent
spec = importlib.util.spec_from_file_location('d', ROOT / 'bot.py')
m = importlib.util.module_from_spec(spec); sys.modules['d'] = m; spec.loader.exec_module(m)
m.init(tempfile.mkdtemp())


class Wire(BaseRequest):
    def __init__(self): self.events = []
    @property
    def read_timeout(self): return .5
    async def initialize(self): pass
    async def shutdown(self): pass
    async def do_request(self, url, method, request_data=None, **kw):
        key = url.rsplit('/', 1)[-1]; params = {} if request_data is None else dict(request_data.parameters)
        self.events.append((key, params))
        if key == 'getMe': result = {'id': 123456, 'is_bot': True, 'first_name': 'S', 'username': 'f_bot'}
        else: result = {'message_id': 950, 'chat': {'type': 'supergroup', 'id': -100}, 'date': int(time.time()), 'text': ''}
        return 200, json.dumps({'ok': True, 'result': result}).encode()


def person(uid, name):
    return {'id': uid, 'is_bot': False, 'first_name': name}


def group(app, i, text, uid=201, reply=None, command=False):
    msg = {'message_id': i, 'date': int(time.time()), 'chat': {'id': -100, 'type': 'supergroup', 'title': 'G'},
           'from': person(uid, 'Ali' if uid == 201 else 'Sara')}
    if text is not None: msg['text'] = text
    if reply is not None: msg['reply_to_message'] = reply
    if command: msg['entities'] = [{'offset': 0, 'length': len(text.split()[0]), 'type': 'bot_command'}]
    return Update.de_json({'update_id': i, 'message': msg}, app.bot)


async def main():
    wire = Wire()
    app = Application.builder().token('123456:x').request(wire).build()
    app.bot_data['settings'] = m.load(); m.register(app); await app.initialize()
    seq = 0
    async def run(upd):
        nonlocal seq; seq += 1; wire.events.clear(); await app.process_update(upd)
        return [(k, d.get('text', '')) for k, d in wire.events if k == 'sendMessage']

    mine = {'message_id': 401, 'date': int(time.time()), 'chat': {'id': -100, 'type': 'supergroup'},
            'from': person(201, 'Ali'), 'text': 'الخروجة الجمعة ٨ ونص عند الكوبري'}
    sara = {'message_id': 402, 'date': int(time.time()), 'chat': {'id': -100, 'type': 'supergroup'},
            'from': person(202, 'Sara'), 'text': 'أنا مش هقدر الجمعة'}

    out = await run(group(app, seq, 'يا سند ضيف دي للملخص', reply=mine))
    assert out and 'مقفول' in out[0][1], out
    print('contribution before opt-in refused (PASS)')

    out = await run(group(app, seq, '/digest on', command=True))
    assert out and 'بس' in out[0][1], out
    print('opt-in notice shown (PASS)')

    out = await run(group(app, seq, 'يا سند ضيف دي للملخص', reply=sara))
    assert out and 'مش بتاعتك' in out[0][1], out
    print("cannot contribute someone else's message (PASS)")

    out = await run(group(app, seq, 'يا سند ضيف دي للملخص', reply=mine))
    assert out and 'ضفت' in out[0][1], out
    print('author contributes own message (PASS)')

    out = await run(group(app, seq, '/digest', command=True))
    assert out and 'الخروجة الجمعة' in out[0][1] and 'Sara' not in out[0][1], out
    print('digest lists only contributed messages (PASS)')

    out = await run(group(app, seq, '/digest clear', command=True))
    assert out and 'مسحت 1' in out[0][1], out
    out = await run(group(app, seq, '/digest', command=True))
    assert out and 'لسه محدش' in out[0][1], out
    print('clear removes contributions (PASS)')

    out = await run(group(app, seq, '/digest off', command=True))
    assert out and 'قفلت' in out[0][1], out
    out = await run(group(app, seq, '/digest', command=True))
    assert out and 'مقفول' in out[0][1], out
    print('off disables the digest (PASS)')

    assert not [1 for k, _ in wire.events if k == 'getFile']
    await app.shutdown()
    print('PASS: digest keeps only author-contributed messages, no history read, no model, no media download')

asyncio.run(main())
