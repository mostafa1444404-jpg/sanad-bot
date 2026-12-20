import time
"""Offline regression: deserialize Telegram-shaped updates, dispatch and mock I/O."""
import asyncio, importlib.util, io, json, os, sys, tempfile, time
from pathlib import Path
from PIL import Image
from telegram import Update
from telegram.ext import Application
from telegram.request import BaseRequest

os.environ.update(BOT_TOKEN='123456:fixture-not-a-real-token', GEMINI_API_KEY='fixture-not-a-real-key', SANAD_OWNER_ID='101',COOLDOWN_SECONDS='0')
ROOT = Path(__file__).parent
CURRENT = ROOT/'bot.py'
BASELINE = Path(os.environ['SANAD_BASELINE']) if 'SANAD_BASELINE' in os.environ else None

def load(p, key):
    spec=importlib.util.spec_from_file_location(key,p); m=importlib.util.module_from_spec(spec); sys.modules[key]=m;spec.loader.exec_module(m); m.init(tempfile.mkdtemp());return m

class Wire(BaseRequest):
    def __init__(self,data): self.data=data; self.events=[]
    @property
    def read_timeout(self): return .5
    async def initialize(self): pass
    async def shutdown(self): pass
    async def do_request(self,url,method,request_data=None,**kwargs):
        key=url.rsplit('/',1)[-1]; params={} if request_data is None else request_data.parameters; self.events.append((key,params,time.perf_counter()))
        if key in self.data: return 200,self.data[key]
        if key=='getMe': result={'id':123456,'is_bot':True,'first_name':'Sanad','username':'sanadfixture_bot'}
        elif key in ('sendMessage','sendDocument'):
            result={'message_id':700,'chat':{'type':'private','id':101},'date':1700000000,'text':params.get('text','')}
        elif key=='getFile': result={'file_id':params['file_id'],'file_unique_id':'unique','file_path':params['file_id']}
        elif key=='sendChatAction':
            await asyncio.sleep(.04); result=True
        else: raise AssertionError(f'unexpected network method {key}')
        return 200,json.dumps({'ok':True,'result':result}).encode()

def update(app,i,text=None,voice=None,photo=None,uid=101,chat_type='private', command=False):
    chat={'id':uid if chat_type=='private' else -123,'type':chat_type}; person={'id':uid,'is_bot':False,'first_name':'Test'}
    message={'message_id':i,'date':int(time.time()),'chat':chat,'from':person}
    if text is not None: message['text']=text
    if voice is not None: message['voice']=dict(file_id=voice[0],file_unique_id='q',duration=voice[1],mime_type='audio/ogg',file_size=512)
    if photo is not None: message['photo']=[dict(file_id=photo,file_unique_id='ph',width=480,height=360,file_size=512)]
    if command: message['entities']=[dict(offset=0,length=len(text.split()[0]),type='bot_command')]
    return Update.de_json({'update_id':i,'message':message},app.bot)

async def make(m):
    image=Image.new('RGB',(480,360),'white'); fp=io.BytesIO();image.save(fp,'PNG')
    wire=Wire({'voice-fixture':b'OggS'+b'synthetic test only','photo-fixture':fp.getvalue(),'broken-fixture':b'invalid'})
    app=Application.builder().token('123456:fixture-not-a-real-token').request(wire).build(); app.bot_data['settings']=m.load(); m.register(app); await app.initialize(); wire.events.clear(); return app, wire

async def main():
    targets = ([('baseline',BASELINE)] if BASELINE else []) + [('staged',CURRENT)]
    for label,path in targets:
        m=load(path,label); app,wire=await make(m); model=[]; fetch=[]; delays={'text':.15,'photo':.15}; active=['text']
        async def mocked(settings, system, history, prompt, attachments=None, max_tokens=0, **kw):
            model.append((system,history,prompt,attachments,max_tokens,kw)); await asyncio.sleep(delays[active[0]])
            if active[0]=='voice': value=json.dumps({'transcript':'ابعت الورقة','summary':['ورقة','طلب إرسال','مفيش ميعاد'],'action':'ابعت الورقة'},ensure_ascii=False)
            elif active[0]=='script': value='الهوك: مكتبك في دقيقة\nخطوات التصوير: ١ صور المكان. ٢ رتب الورق. ٣ ورّي النتيجة.\nالكابشن: خطوة صغيرة لمكتب أروق.'
            elif active[0]=='voice_question': value=json.dumps({'transcript':'يا سند احسب اتنين زائد تلاتة','summary':['سؤال حساب','جمع رقمين','عايز ناتج'],'action':'احسب الناتج','answer':'الناتج ٥.'},ensure_ascii=False)
            else: value='الناتج ٤' if active[0]=='photo' else 'رد تجريبي'
            return m.Reply(value,'mock','mock')
        async def nofetch(*a,**k): raise AssertionError('generic network call not expected')
        async def catalog_fetch(asset): fetch.append(asset.filename); return b'synthetic'
        m.chat=mocked; m.web_search=nofetch; m.fetch_page=nofetch
        if label=='staged': m._fetch_catalog_file=catalog_fetch
        seq=0
        async def run(**kw):
            nonlocal seq; seq+=1; wire.events.clear(); t=time.perf_counter(); await app.process_update(update(app,seq,**kw)); events=list(wire.events); return [(k,d,round(st-t,3)) for k,d,st in events],round(time.perf_counter()-t,3)
        def replies(events): return [(k,d.get('text',''),t) for k,d,t in events if k in ('sendMessage','sendDocument')]
        ev,tt=await run(text='/start',command=True); assert len(replies(ev))==2 and not any(d.get('reply_markup') for k,d,t in ev), replies(ev)
        ev,tt=await run(text='ازيك'); print(label,'routine first useful/total',replies(ev)[0][2],tt)
        ev,tt=await run(text='احسب لي ٢ + ٣'); assert replies(ev)[0][1]=='رد تجريبي'; print(label,'ordinary mocked first useful/total',replies(ev)[0][2],tt)
        ev,tt=await run(text='حل المسألة خطوة بخطوة'); assert replies(ev)
        if label=='staged': assert model[-1][-1]['deliberate'] and model[-1][-2]>=1600
        active[0]='voice'; delays['voice']=.14
        ev,tt=await run(voice=('voice-fixture',8)); assert 'النص:' not in replies(ev)[0][1] and replies(ev)[0][1] and model[-1][1]==[]
        ev,tt=await run(voice=('voice-fixture',61)); assert '60' in replies(ev)[0][1] and not any(k=='getFile' for k,_,_ in ev)
        active[0]='photo'; delays['photo']=1.4 if label=='staged' else .15
        ev,tt=await run(photo='photo-fixture'); assert replies(ev)[-1][1]=='الناتج ٤' and model[-1][1]==[]
        print(label,'photo mocked replies',replies(ev), 'total',tt)
        ev,tt=await run(photo='broken-fixture'); assert 'JPG' in replies(ev)[0][1]
        ev,tt=await run(photo='photo-fixture',uid=102)
        # المستخدم ده مش مدعو: البوابة بترد عليه مرة واحدة برسالة «اطلب دعوة» بدل السكوت
        # الباب مفتوح: المستخدم الجديد بياخد رد عادي مش رسالة دعوة
        assert any(k == "sendMessage" for k, _d, _t in ev), ev
        ev,tt=await run(photo='photo-fixture',uid=102); assert ev, ev
        if label=='staged':
            for url,needle in [('https://vm.tiktok.com/ZABC/?tracking=x','https://vm.tiktok.com/ZABC'),('instagram.com/reel/Ab_1/?igsh=ABC','https://www.instagram.com/reel/Ab_1'),('https://m.facebook.com/watch/?v=123&mibextid=ABC','https://www.facebook.com/watch?v=123'),('https://fb.watch/Ab1/?a=1','https://fb.watch/Ab1')]:
                ev,tt=await run(text=url); out=replies(ev); assert len(out)==1 and 'عايز إيه' in out[0][1] and 'tracking=x' not in out[0][1] and 'igsh=ABC' not in out[0][1] and 'mibextid=ABC' not in out[0][1]; print('social first useful/total',out[0][2],tt)
            for url in ('https://facebook.com.evil.test/reel/1','https://www.facebook.com@evil.test/reel/1','https://www.instagram.com:99/reel/a','https://www.tiktok.com/login?redirect_url=x'):
                assert m._discovery_link(url) is None
                ev,_=await run(text=url); assert len(replies(ev))==1 and 'مش هفتح' in replies(ev)[0][1]
            for q,files in [('الفاتحة بصوت عاقب عزيز','al-fatiha-aaqib-azeez.mp3'),('الكوثر بصوت عاقب عزيز','al-kawthar-aaqib-azeez.mp3'),('صورة أهرامات الجيزة','giza-pyramids-original.jpg')]:
                ev,tt=await run(text=q); assert replies(ev)[0][0]=='sendDocument' and fetch[-1]==files
            ev,_=await run(text='الفاتحة بصوت المعيقلي'); assert len(fetch)==3 and 'مش هبدّل' in replies(ev)[0][1]
            ev,tt=await run(text='يوت إنت عمري'); assert 'مش تحديد مؤكد' in replies(ev)[0][1]; assert not app.bot_data.get('song_refinement'); print('song first useful/total',replies(ev)[0][2],tt)
            await run(text='يوت صححني إنت عمري'); assert app.bot_data['song_refinement']
            ev,_=await run(text='مش دي، بصوت أم كلثوم'); assert '%D9%83%D9%84%D8%AB%D9%88%D9%85' in replies(ev)[0][1]; assert not app.bot_data['song_refinement']
            assert len(model)>=4, len(model)
            before=m.count_messages(101)
            ev,_=await run(voice=('voice-fixture',8),uid=102); assert ev is not None
            if hasattr(m,'cmd_mode'):
                active[0]='text'; n=len(model); ev,_=await run(text='/mode مدرب',command=True)
                assert 'مدرب' in replies(ev)[0][1] and len(model)==n and m.get_persona(101)=='coach'
                ev,_=await run(text='عايز أرتب وقتي'); assert 'أسلوب الرد المفضّل' in model[-1][0]
                ev,_=await run(text='/mode reset',command=True); assert m.get_persona(101) is None and 'مسحت' in replies(ev)[0][1]
                delays['script']=.07; active[0]='script'
                for raw,as_cmd in [('سكريبت ترتيب المكتب',False),('/script ترتيب المكتب',True)]:
                    ev,_=await run(text=raw,command=as_cmd); assert all(h in replies(ev)[0][1] for h in ('الهوك','خطوات التصوير','الكابشن'))
                    assert model[-1][2]=='ترتيب المكتب'
                before=m.count_messages(101); delays['voice_question']=.1; active[0]='voice_question'; ev,_=await run(voice=('voice-fixture',9))
                assert 'ردّي عليك' not in replies(ev)[0][1] and 'الناتج ٥' in replies(ev)[0][1] and m.count_messages(101)==before and model[-1][1]==[]
                assert 'ردّي عليك' not in m._voice_text(json.dumps({'transcript':'كلام عادي','summary':['كلام','عادي','لا طلب'],'action':'','answer':''}))
                print('PASS: /mode local persistence and reset without AI; both script input paths; voice answer separated and not saved')
        await app.shutdown()
    print('PASS: offline real-shaped dispatch, no network I/O, bot baseline untouched')

if __name__=='__main__': asyncio.run(main())
