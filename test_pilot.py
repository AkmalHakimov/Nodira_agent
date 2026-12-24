import asyncio
import tempfile
import time
import unittest
from datetime import datetime
from unittest.mock import patch

from nodira.pilot import Pilot, UZ
from nodira.materials import extract, clean


class TelegramStub:
    def __init__(self):
        self.out = []

    async def send(self, chat, text, topic=0, reply=0, buttons=()):
        self.out.append((chat,text,topic,reply,buttons))
        return len(self.out)+900

    async def call(self,*args,**kwargs):
        pass

    async def download(self, file_id):
        return b"Transformer architecture and attention"


class Model:
    def __init__(self):
        self.ctx = []

    async def step(self, ctx):
        self.ctx.append(ctx)
        if ctx.task=="digest":
            return dict(action="reply",text="Tadqiqot https://arxiv.org/abs/1234.56789")
        if "Transformer" in ctx.question and not ctx.searched:
            return dict(action="search_materials",query="Transformer")
        if ctx.searched:
            return dict(action="reply",text=" ".join(ctx.evidence) or "missing")
        if ctx.sources is None:
            return dict(action="latest_lesson")
        return dict(action="reply",text=" ".join(ctx.sources) or "unknown")


class BotTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.model, self.api, self.n = Model(), TelegramStub(), 0
        self.bot = self.open()
        await self.say(2,2,"/start")
        for chat, subject in [(-101,"AI"),(-102,"Bank")]:
            await self.bot.join(chat,subject)
            await self.say(1,1,f"/bind {chat} 2 Uni | G{chat} | {subject}")
            await self.say(chat,2,"/grant 300")
            await self.say(chat,3,"/grant 300")
            await self.say(chat,2,"/lesson "+subject)
        self.api.out.clear()

    def open(self):
        bot = Pilot(self.root,self.model,self.api,1,dict(id=9,username="nodira_bot"),delay=0)
        self.addCleanup(bot.close)
        return bot

    async def say(self,chat,user,text,**fields):
        self.n+=1
        m = {"chat":{"id":chat,"type":"private" if chat>0 else "supergroup"},
             "message_id":self.n,"from":{"id":user},"text":text,**fields}
        await self.bot.handle(dict(update_id=self.n,message=m))
        return m

    async def drain(self):
        await asyncio.gather(*self.bot.tasks)

    async def test_isolation(self):
        await self.say(-101,3,"/ask last?")
        await self.say(-102,3,"@nodira_bot last?")
        await self.drain()
        self.assertEqual({(v[0],v[1]) for v in self.api.out},{(-101,"AI"),(-102,"Bank")})
        await self.say(-101,3,"/ask last?",message_thread_id=11)
        await self.drain()
        self.assertEqual(self.api.out[-1][1],"unknown")

    async def test_unauthorized(self):
        await self.say(-101,3,"/lesson fake")
        await self.say(-101,3,"/mode PAUSED")
        await self.say(-101,3,"hi")
        await self.say(-101,4,"/ask secret")
        await self.say(-101,3,"/ask hidden",sender_chat={"id":-101})
        await self.drain()
        self.assertFalse(self.model.ctx)
        self.assertEqual(self.bot.rooms[-101].latest(0),("AI",))
        self.assertEqual(self.bot.rooms[-101].state(),"DIRECT_ONLY")

    async def test_burst_and_expiry(self):
        await self.say(-101,3,"/ask one")
        await self.say(-101,3,"/ask two")
        await self.drain()
        self.assertEqual(self.model.ctx[0].question,"one\ntwo")
        self.assertEqual(len(self.api.out),1)
        await self.say(-101,3,"simple?",reply_to_message={"from":{"id":9},"message_id":901})
        await self.drain()
        self.assertTrue(self.model.ctx[-1].prior)
        await self.say(-101,3,"/forget")
        self.assertFalse(self.bot.rooms[-101].history)

    async def test_doc_search(self):
        await self.say(-101,2,"/material paper",document={"file_id":"x","file_name":"a.txt"})
        await self.say(-101,3,"/ask Transformer")
        await self.drain()
        self.assertIn("attention",self.api.out[-1][1])
        await self.say(-102,3,"/ask Transformer")
        await self.drain()
        self.assertNotIn("attention",repr(self.model.ctx[-1]))

    async def test_private(self):
        await self.say(3,3,"/personal")
        await self.say(3,3,"/save SECRET")
        await self.say(4,4,"/personal")
        await self.say(4,4,"/notes")
        self.assertNotIn("SECRET",self.api.out[-1][1])
        await self.say(-101,3,"/ask last")
        await self.drain()
        self.assertNotIn("SECRET",repr(self.model.ctx))
        await self.say(3,3,"/forget")
        self.assertFalse(self.bot.db.execute("SELECT * FROM notes").fetchall())

    async def test_review_and_restart(self):
        await self.say(-101,2,"/revision")
        await self.drain()
        self.assertEqual(self.api.out[-1][0],2)
        await self.say(3,3,"/approve -101 1")
        await self.bot.tick(int(time.time()))
        self.assertFalse([v for v in self.api.out if v[0]<0])
        await self.say(2,2,"/approve -101 1")
        self.bot.close()
        self.bot = self.open()
        await self.bot.tick(int(time.time()))
        await self.bot.tick(int(time.time()))
        self.assertEqual([v[1] for v in self.api.out if v[0]<0],["AI"])

    async def test_proactive(self):
        room=self.bot.rooms[-101]
        await self.say(-101,2,"/mode PROACTIVE")
        await self.say(-101,3,"/grant share")
        room.put("wait",0)
        await self.say(-101,3,"/share tushunmadim")
        await self.say(-101,2,"explaining")
        await self.drain()
        self.assertFalse(self.model.ctx)
        await self.say(-101,3,"/share tushunmadim")
        await self.drain()
        self.assertEqual(self.model.ctx[-1].task,"proactive")
        count=len(self.model.ctx)
        await self.say(-101,3,"/share tushunmadim")
        await self.drain()
        self.assertEqual(len(self.model.ctx),count)

    async def test_daily_digest(self):
        now = datetime(2027,1,1,7,30,tzinfo=UZ)
        await self.say(-101,2,"/plan digest 0 08:00")
        with patch("nodira.pilot.news",return_value=("Preprint https://arxiv.org/abs/1234.56789\nTitle",)):
            await self.bot.tick(int(now.timestamp()))
            await self.bot.tick(int(now.timestamp()))
            await self.drain()
        self.assertEqual(len(self.model.ctx),1)
        self.assertEqual(self.api.out[-1][0],2)
        self.assertIn("arxiv.org",self.api.out[-1][1])

    async def test_context_only(self):
        await self.say(-101,2,"/mode CONTEXT_AWARE")
        await self.say(-101,3,"/grant share")
        await self.say(-101,3,"/share gradient")
        self.assertFalse(self.model.ctx)
        await self.say(-101,2,"/ask test")
        await self.drain()
        self.assertIn("gradient",repr(self.model.ctx[-1].prior))
        await self.say(-101,3,"/forget")
        self.assertFalse(self.bot.rooms[-101].history)

    def test_materials(self):
        self.assertEqual(extract("lesson.ipynb",b'{"cells":[{"source":["print(1)"]}]}'),"print(1)")
        self.assertNotIn("private",clean("password: private"))

    async def test_edit_requires_approval(self):
        await self.say(2,2,"/select -101")
        await self.say(2,2,"/revision")
        await self.drain()
        await self.say(2,2,"/approve -101 1")
        await self.say(2,2,"/edit 1 new version")
        await self.bot.tick(int(time.time()))
        self.assertFalse([v for v in self.api.out if v[0]<0])
        await self.say(2,2,"/approve -101 2")
        await self.bot.tick(int(time.time()))
        self.assertEqual(self.api.out[-1][:2],(-101,"new version"))

    async def test_callback_and_reply_source(self):
        m = await self.say(-101,2,"/material linked paper")
        await self.say(-101,3,"/ask explain",reply_to_message=m)
        await self.drain()
        self.assertIn("linked paper",repr(self.model.ctx[-1].evidence))
        await self.bot.handle({"update_id":999,"callback_query":{
            "id":"A","data":"/setmode -101 PAUSED","from":{"id":3},
            "message":{"chat":{"id":3,"type":"private"},"message_id":2}}})
        self.assertNotEqual(self.bot.rooms[-101].state(),"PAUSED")

    async def test_private_capture(self):
        from nodira.openai import OpenAI
        self.bot.model=OpenAI()
        await self.say(3,3,"/personal")
        await self.say(3,3,"/capture")
        with patch("nodira.pilot.capture",return_value="VOICE") as stub:
            await self.say(3,3,"",voice={"file_id":"a"})
            await self.drain()
            await self.say(3,3,"",voice={"file_id":"b"})
            await self.drain()
            self.assertEqual(stub.call_count,1)
        await self.say(3,3,"/notes")
        self.assertIn("VOICE",self.api.out[-1][1])

    async def test_removal_during_turn(self):
        await self.say(-101,3,"/ask last?")
        await self.bot.handle({"update_id":992,"my_chat_member":{
            "chat":{"id":-101,"type":"supergroup"},"new_chat_member":{"status":"left"}}})
        await self.drain()
        self.assertFalse(self.api.out)

    async def test_actual_pilot_ten_groups(self):
        for i in range(10):
            chat = -800-i
            await self.bot.join(chat,"g")
            await self.say(1,1,f"/bind {chat} 2 Uni | g | subject")
            await self.say(chat,2,"/grant 300")
            await self.say(chat,3,"/grant 0")
            await self.say(chat,2,"/lesson isolated"+str(i))
        self.api.out.clear()
        for i in range(10):
            await self.say(-800-i,3,"/ask last?",message_id=783)
        await self.drain()
        self.assertEqual({c:t for c,t,*_ in self.api.out},{-800-i:"isolated"+str(i) for i in range(10)})

    async def test_openai_through_telegram(self):
        from nodira.openai import OpenAI
        import json
        calls=[]
        def transport(payload):
            calls.append(payload)
            content=json.loads(payload["input"])
            name,args=("search_materials",{"query":"attention"}) if not content["evidence"] else ("reply",{"text":"manba #1"})
            return {"status":"completed","output":[{"type":"function_call","name":name,
                                                     "arguments":json.dumps(args)}]}
        self.bot.model=OpenAI(transport)
        await self.say(-101,2,"/material attention example")
        await self.say(-102,2,"/material bank_secret")
        await self.say(-101,3,"/ask attention?")
        await self.drain()
        self.assertEqual(len(calls),2)
        self.assertIn("attention example",json.loads(calls[-1]["input"])["evidence"][0])
        self.assertNotIn("bank_secret",repr(calls))
        self.assertEqual(self.api.out[-1][:2],(-101,"manba #1"))

    async def test_late_teacher_suppresses_proactive(self):
        room=self.bot.rooms[-101]
        await self.say(-101,2,"/mode PROACTIVE")
        await self.say(-101,3,"/grant share")
        room.put("wait",0)
        started,proceed=asyncio.Event(),asyncio.Event()
        async def wait(ctx):
            started.set()
            await proceed.wait()
            return {"action":"reply","text":"interrupt"}
        self.model.step=wait
        await self.say(-101,3,"/share tushunmadim")
        await asyncio.wait_for(started.wait(),1)
        await self.say(-101,2,"/lesson new lesson")
        proceed.set()
        await self.drain()
        self.assertNotIn("interrupt",repr(self.api.out))

    async def test_duplicate_update(self):
        m = await self.say(-101,3,"/ask question")
        await self.drain()
        await self.bot.handle({"update_id":self.n,"message":m})
        await self.drain()
        self.assertEqual(len(self.api.out),1)

    async def test_no_retention(self):
        await self.say(-101,3,"/grant 0")
        await self.say(-101,3,"/ask brief")
        await self.drain()
        self.assertFalse(self.bot.rooms[-101].history)
