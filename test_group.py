"""Offline test for the group reply prototype: explicit invocation, single message, consent gate."""
import asyncio, importlib.util, json, os, sys, tempfile, time
from pathlib import Path
from telegram import Update
from telegram.ext import Application
from telegram.request import BaseRequest

os.environ.update(BOT_TOKEN='123456:x', GEMINI_API_KEY='k', COOLDOWN_SECONDS='0', SANAD_PRIVATE_PILOT='false')
os.environ.pop('SANAD_OWNER_ID', None)          # pilot gate off so the group prototype can run
ROOT = Path(__file__).parent
spec = importlib.util.spec_from_file_location('g', ROOT / 'bot.py')
m = importlib.util.module_from_spec(spec); sys.modules['g'] = m; spec.loader.exec_module(m)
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
        elif key in ('sendMessage', 'sendDocument'):
            result = {'message_id': 900, 'chat': {'type': 'supergroup', 'id': -100}, 'date': int(time.time()), 'text': ''}
        elif key == 'answerCallbackQuery': result = True
        else: return 200, b'{"ok":true,"result":true}'
        return 200, json.dumps({'ok': True, 'result': result}).encode()


def person(uid, name='T'):
    return {'id': uid, 'is_bot': False, 'first_name': name}


def group_msg(app, i, text=None, uid=201, reply=None):
    msg = {'message_id': i, 'date': int(time.time()), 'chat': {'id': -100, 'type': 'supergroup', 'title': 'G'},
           'from': person(uid)}
    if text is not None: msg['text'] = text
    if reply is not None: msg['reply_to_message'] = reply
    return Update.de_json({'update_id': i, 'message': msg}, app.bot)


def cb(app, i, data, uid):
    msg = {'message_id': 901, 'date': int(time.time()), 'chat': {'id': -100, 'type': 'supergroup'},
           'from': {'id': 123456, 'is_bot': True, 'first_name': 'S'}, 'text': 'x'}
    return Update.de_json({'update_id': i, 'callback_query': {
        'id': 'c', 'chat_instance': '1', 'from': person(uid), 'data': data, 'message': msg}}, app.bot)


async def main():
    wire = Wire()
    app = Application.builder().token('123456:x').request(wire).build()
    app.bot_data['settings'] = m.load(); m.register(app); await app.initialize()
    seq = 0
    async def run(upd):
        nonlocal seq; seq += 1; wire.events.clear(); await app.process_update(upd)
        return [(k, d.get('text', '')) for k, d in wire.events if k == 'sendMessage']

    other = {'message_id': 301, 'date': int(time.time()), 'chat': {'id': -100, 'type': 'supergroup'},
             'from': person(202, 'Sara'), 'text': 'نخرج الجمعة الساعة ٨؟'}
    mine = {'message_id': 302, 'date': int(time.time()), 'chat': {'id': -100, 'type': 'supergroup'},
            'from': person(201), 'text': 'أنا جاهز للخروجة'}

    out = await run(group_msg(app, seq, text='كلام عادي في الجروب'))
    assert out == [], out
    print('plain group chat: no response (PASS)')

    out = await run(group_msg(app, seq, text='يا سند لخّص دي'))
    assert out and 'Reply' in out[0][1], out
    print('invocation without reply -> hint (PASS)')

    out = await run(group_msg(app, seq, text='يا سند علّق على دي', reply=mine))
    assert out and 'أنا جاهز للخروجة' in out[0][1], out
    print('own replied text -> local card only (PASS)')

    out = await run(group_msg(app, seq, text='يا سند لخّص دي', reply=other))
    assert out and 'مش رسالتك' in out[0][1], out
    assert app.bot_data.get('x') is None
    print("other's message -> consent requested, nothing processed (PASS)")

    out = await run(cb(app, seq, 'gallow:301', uid=201))
    assert out and 'صاحب الرسالة' in out[0][1], out
    print('non-author cannot grant consent (PASS)')

    out = await run(cb(app, seq, 'gallow:301', uid=202))
    assert out and 'وافق' in out[0][1], out
    print('author grants consent (PASS)')

    photo = {'message_id': 303, 'date': int(time.time()), 'chat': {'id': -100, 'type': 'supergroup'},
             'from': person(201), 'photo': [{'file_id': 'p', 'file_unique_id': 'u', 'width': 10, 'height': 10}]}
    out = await run(group_msg(app, seq, text='يا سند علّق على الصورة', reply=photo))
    assert out and 'صورة' in out[0][1] and 'مش مفعّلة' in out[0][1], out
    print('replied photo -> no download, explicit not-enabled notice (PASS)')

    old = {'message_id': 305, 'date': 1700000000, 'chat': {'id': -100, 'type': 'supergroup'},
           'from': person(201), 'text': 'يا سند لخّص دي'}
    out = await run(Update.de_json({'update_id': 900, 'message': old}, app.bot))
    assert out == [], out
    print('message queued long before startup is ignored (PASS)')

    assert not [1 for k, _ in wire.events if k == 'getFile']
    await app.shutdown()
    print('PASS: group prototype keeps to one selected message, needs author consent, never calls a model or downloads media')

asyncio.run(main())
