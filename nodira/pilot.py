import asyncio
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .openai import OpenAI, capture
from .engine import ProviderError
from .classroom import Classroom, decide
from .materials import FEEDS, clean, extract, news
from .telegram import TelegramError

UZ = timezone(timedelta(hours=5))
MODES = ("DIRECT_ONLY", "CONTEXT_AWARE", "PROACTIVE", "PAUSED")
TASKS = {
    "revision": "Oxirgi tasdiqlangan darsdan keyingi mashg‘ulot oldidan qisqa takrorlash va savol tayyorlang.",
    "recap": "Oxirgi tasdiqlangan darsni uchta asosiy tushuncha va misol bilan umumlashtiring.",
    "quiz": "Oxirgi tasdiqlangan darsga oid uchta savol va oxirida javoblar kalitini yozing.",
    "digest": "Tanlangan manbalardan fanga mos 1–3 ta ilmiy yangilikni dars bilan bog‘lang. Havolalarni kiriting.",
}
HELP = """Nodira • Guruh yordamchisi
/consent — rozilik va xotira
/ask savol — savol bering yoki menga javob yozing
/share matn — muhokama uchun ixtiyoriy xabar
/forget — rozilikni bekor qilish va o‘chirish
O‘qituvchi uchun
/lesson mavzu — o‘tilgan darsni tasdiqlash
/material nom — matn, havola yoki fayl izohi
/announce matn — tasdiqlangan e’lon
/revision /recap /quiz /digest — shaxsiy qoralama
/settings — guruh sozlamalari"""
POLICY = """Faqat shu guruh uchun. Savolingiz va ruxsatli manbalar javob berish uchun tanlangan AI xizmatiga yuboriladi. Javob guruhda ko‘rinadi. Xotira vaqtinchalik. /share tanlansa, faqat maxsus /share xabarlari guruh kontekstida ishlatilishi mumkin. O‘qituvchi aniq belgilagan materiallar va qoralamalar o‘chirilguncha saqlanadi. /forget kelajakdagi ishlovni to‘xtatadi va mahalliy qaydlarni o‘chiradi. Telegramdagi yuborilgan xabarlar o‘chmaydi."""
PRIVATE = """Shaxsiy qaydlar guruhlarga berilmaydi. /media — ovoz yoki surat uchun alohida rozilik. /test raqam — qayddan AI savollar. /save matn yoki faylni /save izohi bilan yuboring. Qaydlar ushbu qurilmada o‘chirilguncha saqlanadi. /notes so‘z orqali qidiring. /delete raqam yoki /forget orqali o‘chiring. /explain raqam va savol tanlangan qaydni AI xizmatiga yuboradi."""
CONTROL = """O‘qituvchi sozlamalari
/mode DIRECT_ONLY | CONTEXT_AWARE | PROACTIVE | PAUSED
/style uslub • /name nom • /instructions qoida
/feed ai | ml | economics | finance | math | programming
/timing kutish_soniya tanaffus_soniya
/plan revision 1 08:30 — dushanba, Toshkent vaqti
/plan digest 0 07:00 — har kuni (1–7 hafta kunlari)
/drafts • /edit raqam matn
/plans • /unplan raqam • /remove xabar_raqami
/remind 2027-01-20 09:00 matn
/lesson mavzu • /material sarlavha • /announce matn
/revision /recap /quiz /digest"""


def parse(text, username):
    first, _, arg = text.strip().partition(" ")
    cmd, _, target = first.partition("@")
    if target and target.casefold() != username.casefold():
        return "foreign", ""
    return (cmd[1:].lower(), arg.strip()) if cmd.startswith("/") else ("", text)


class Pilot:
    def __init__(self, root, model, api, admin, me, delay=1.2):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.api, self.model, self.admin = api, model, admin
        self.uid, self.username = me["id"], me["username"]
        self.delay = delay
        self.media = set()
        self.private_versions = {}
        self.pending_reset = {}
        self.rooms, self.buffers, self.tasks = {}, {}, set()
        self.slots = asyncio.Semaphore(6)
        self.background = asyncio.Semaphore(2)
        self.db = sqlite3.connect(self.root/"directory.sqlite", isolation_level=None)
        self.db.executescript("""
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS groups(chat INTEGER PRIMARY KEY,title TEXT,active INTEGER);
        CREATE TABLE IF NOT EXISTS people(actor INTEGER PRIMARY KEY,selected INTEGER,notes INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY AUTOINCREMENT,actor INTEGER,body TEXT);
        CREATE TABLE IF NOT EXISTS handled(id INTEGER PRIMARY KEY);
        """)
        for chat, in self.db.execute("SELECT chat FROM groups WHERE active=1"):
            self.rooms[chat] = self.open_room(chat)

    def open_room(self, chat):
        return Classroom(self.root/f"group_{chat}.sqlite")

    def close(self):
        for task in self.tasks:
            task.cancel()
        for room in self.rooms.values():
            room.db.close()
        self.db.close()

    def spawn(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.finished)

    def finished(self, task):
        self.tasks.discard(task)
        if not task.cancelled() and task.exception():
            print("Background task failed:", type(task.exception()).__name__, flush=True)

    async def join(self, chat, title):
        if chat >= 0 or chat in self.rooms:
            return
        self.db.execute("INSERT OR REPLACE INTO groups VALUES(?,?,1)", (chat, title))
        self.rooms[chat] = self.open_room(chat)
        await self.api.send(self.admin, f"Yangi guruh {title} ({chat})\n/bind {chat} TEACHER_ID Universitet | Guruh | Fan")

    async def handle(self, update):
        if not self.db.execute("INSERT OR IGNORE INTO handled VALUES(?)",(update["update_id"],)).rowcount:
            return
        if update["update_id"] % 256 == 0:
            self.db.execute("DELETE FROM handled WHERE id NOT IN (SELECT id FROM handled ORDER BY id DESC LIMIT 10000)")
        if "my_chat_member" in update:
            change = update["my_chat_member"]
            chat = change["chat"]["id"]
            if change["chat"]["type"] not in ("group", "supergroup"):
                return
            if change["new_chat_member"]["status"] in ("administrator", "member"):
                await self.join(chat, change["chat"].get("title",""))
            elif chat in self.rooms:
                room = self.rooms.pop(chat)
                room.active = False
                room.mode("PAUSED")
                room.invalidate()
                self.db.execute("UPDATE groups SET active=0 WHERE chat=?", (chat,))
                # Outstanding tasks see active=False before accessing the room again.
                room.db.close()
            return
        cb = update.get("callback_query")
        m = cb.get("message", {}) if cb else update.get("message", {})
        user = cb["from"] if cb else m.get("from", {})
        if not m or user.get("is_bot") or not user.get("id") or m.get("sender_chat"):
            return
        actor, chat = user["id"], m["chat"]["id"]
        if cb:
            await self.api.call("answerCallbackQuery", callback_query_id=cb["id"])
        text = cb["data"] if cb else m.get("text", m.get("caption", ""))
        cmd, arg = parse(text, self.username)
        if cmd == "foreign":
            return
        try:
            if m["chat"]["type"] == "private" and chat == actor:
                return await self.private(actor, cmd, arg, m)
            if m["chat"]["type"] not in ("group","supergroup"):
                return
            if chat not in self.rooms:
                if cmd in ("start","help","consent"):
                    await self.join(chat, m["chat"].get("title",""))
                return
            await self.group(chat, actor, cmd, arg, m)
        except (ValueError, IndexError, ImportError, KeyError, sqlite3.IntegrityError):
            await self.api.send(chat, "Format yoki faylni tekshiring. /help")

    async def file(self, m):
        doc = m["document"]
        if doc.get("file_size", 0) > 4_000_000:
            raise ValueError
        raw = await self.api.download(doc["file_id"])
        return await asyncio.to_thread(extract, doc.get("file_name",""), raw)

    async def private(self, actor, cmd, arg, m):
        send = self.api.send
        self.db.execute("INSERT OR IGNORE INTO people(actor) VALUES(?)", (actor,))
        selected, notes = self.db.execute("SELECT selected,notes FROM people WHERE actor=?", (actor,)).fetchone()
        if cmd in ("start","help","id"):
            info = f"Assalomu alaykum! Telegram ID — {actor}\n" + PRIVATE
            if actor == self.admin:
                info += "\n/groups • /bind CHAT_ID TEACHER_ID Universitet | Guruh | Fan"
            buttons = [("Shaxsiy qaydlarga roziman", "/personal"), ("Guruhlarim", "/groups")]
            return await send(actor, info, buttons=buttons)
        if cmd == "groups":
            rows = [(f"{r.get('label') or c} · {r.get('subject')}", f"/select {c}")
                    for c,r in self.rooms.items() if r.teacher()==actor or actor==self.admin]
            return await send(actor, "Guruhni tanlang" if rows else "Guruh biriktirilmagan", buttons=rows)
        if cmd=="reset" and actor==self.admin:
            chat = int(arg)
            self.pending_reset[chat] = time.monotonic()+60
            return await send(actor, f"{chat} guruhining barcha mahalliy ma’lumotlarini o‘chirish?",
                              buttons=[("O‘chirish",f"/confirmreset {chat}")])
        if cmd=="confirmreset" and actor==self.admin:
            chat = int(arg)
            if self.pending_reset.pop(chat,0) < time.monotonic():
                return
            room = self.rooms[chat]
            room.mode("PAUSED")
            room.invalidate()
            for table in ("config","material","lessons","timers","jobs","drafts","consent","preferences","settings"):
                room.db.execute("DELETE FROM "+table)
            self.db.execute("UPDATE people SET selected=NULL WHERE selected=?", (chat,))
            return await send(actor,"Guruh ma’lumotlari o‘chirildi.")
        if cmd == "bind" and actor == self.admin:
            cid, tid, meta = arg.split(maxsplit=2)
            chat, teacher = int(cid), int(tid)
            university, label, subject = [clean(v) for v in meta.split("|")]
            room = self.rooms[chat]
            if not all((university,label,subject)) or not self.db.execute(
                    "SELECT 1 FROM people WHERE actor=?", (teacher,)).fetchone():
                return await send(actor, "O‘qituvchi botga shaxsiy /start yuborsin. Maydonlarni tekshiring.")
            if room.teacher() and room.teacher()!=teacher:
                return await send(actor,"Avval /reset CHAT_ID bilan eski guruhni tozalang.")
            if room.teacher() == teacher and (room.get("subject"),room.get("label"),room.get("university")) != (subject,label,university):
                return await send(actor,"Avval eski guruh ma’lumotlarini /reset CHAT_ID bilan tozalang.")
            if room.teacher()==teacher:
                return await send(actor, "Bu guruh allaqachon sozlangan.")
            room.configure(teacher, subject, "friendly, consistent siz")
            room.invalidate()
            for k,v in zip(("university","label","subject"),(university,label,subject)):
                room.put(k,v)
            await send(actor, f"{label} · {subject} → {teacher}")
            await send(teacher, f"{label} · {subject}", buttons=[("Sozlash", f"/select {chat}")])
            return await send(chat, f"Assalomu alaykum! Men Nodira. {label} · {subject}\n{HELP}",
                              buttons=[("Rozilik va maxfiylik", "/consent")])
        if cmd == "select":
            chat = int(arg)
            room = self.rooms[chat]
            if room.teacher()!=actor:
                if actor==self.admin:
                    return await send(actor, f"{chat} · {room.teacher()} · {room.state()}")
                return
            self.db.execute("UPDATE people SET selected=? WHERE actor=?", (chat, actor))
            return await send(actor, f"{room.get('label')} · {room.get('subject')}\n{CONTROL}",
                              buttons=[("Rozilik", "/teacher_consent " + str(chat))]+
                                      [(mode, f"/setmode {chat} {mode}") for mode in MODES]+
                                      [(label,f"/make {chat} {kind}") for kind,label in
                                       [("revision","Takrorlash"),("recap","Konspekt"),
                                        ("quiz","Test"),("digest","Yangiliklar")]])
        if cmd=="make":
            cid,kind=arg.split()
            if kind in TASKS and self.rooms[int(cid)].teacher()==actor:
                return await self.control(int(cid),actor,0,kind,"",m,actor)
            return
        if cmd in ("approve","cancel","teacher_consent","setmode"):
            cid, _, key = arg.partition(" ")
            chat = int(cid)
            room = self.rooms[chat]
            if room.teacher()!=actor:
                return
            if cmd=="teacher_consent":
                return await self.policy(actor, chat)
            if cmd=="setmode":
                return await self.control(chat, actor, 0, "mode", key, m, actor)
            ok = room.review(actor, int(key), "approved" if cmd=="approve" else "cancelled")
            return await send(actor, "Tasdiqlandi" if ok and cmd=="approve" else
                              "Bekor qilindi" if ok else "Qoralama eskirgan yoki ruxsat yo‘q")
        if cmd=="grant":
            cid, value = arg.split()
            room = self.rooms[int(cid)]
            if room.teacher()==actor:
                return await self.grant(room, actor, value, actor)
            return
        if cmd=="media" and notes:
            return await send(actor, "Keyingi shaxsiy ovozli xabar yoki surat OpenAI xizmatiga yuboriladi. "
                              "Faqat ruxsatli dars mazmunini yuboring. Matn qaydga saqlanadi. 4 MB gacha.",
                              buttons=[("Bir martalik rozilik","/capture")])
        if cmd=="capture" and notes and not isinstance(self.model,OpenAI):
            return await send(actor,"Ovoz va surat faqat OpenAI bilan ishlaydi.")
        if cmd=="capture" and notes and isinstance(self.model,OpenAI):
            self.media.add(actor)
            return await send(actor,"Endi ovozli xabar yoki surat yuboring. /forget — o‘chirish.")
        if ("photo" in m or "voice" in m) and actor in self.media and notes:
            self.media.discard(actor)
            kind = "photo" if "photo" in m else "voice"
            file = m["photo"][-1] if kind=="photo" else m["voice"]
            if file.get("file_size",0)>4_000_000 or file.get("duration",0)>300:
                raise ValueError
            self.spawn(self.capture_note(actor,kind,file["file_id"],self.private_versions.get(actor,0)))
            return
        if cmd == "personal":
            self.db.execute("UPDATE people SET notes=1 WHERE actor=?", (actor,))
            return await send(actor, "Qaydlar yoqildi. /save matn")
        if cmd=="forget":
            self.media.discard(actor)
            self.private_versions[actor] = self.private_versions.get(actor,0)+1
            self.db.execute("DELETE FROM notes WHERE actor=?", (actor,))
            self.db.execute("DELETE FROM people WHERE actor=?", (actor,))
            return await send(actor, "Shaxsiy qaydlar o‘chirildi. Guruh roziligini guruhdagi /forget bekor qiladi.")
        if cmd in ("notes","save","delete","explain","test","read"):
            if not notes:
                return await send(actor, PRIVATE, buttons=[("Roziman","/personal")])
            if cmd=="save":
                body = clean(arg + ("\n"+await self.file(m) if "document" in m else ""))
                if not body:
                    raise ValueError
                if not self.db.execute("SELECT 1 FROM people WHERE actor=? AND notes=1",(actor,)).fetchone():
                    return
                key = self.db.execute("INSERT INTO notes(actor,body) VALUES(?,?)",(actor,body)).lastrowid
                return await send(actor, f"Saqlandi #{key}")
            if cmd=="delete":
                self.db.execute("DELETE FROM notes WHERE actor=? AND id=?", (actor,int(arg)))
                return await send(actor, "Bajarildi")
            if cmd=="notes":
                rows = self.db.execute("SELECT id,body FROM notes WHERE actor=? ORDER BY id DESC",(actor,))
                hits = [f"#{i} {v[:250]}" for i,v in rows if arg.casefold() in v.casefold()]
                return await send(actor, "\n".join(hits[:14]) or "Qayd topilmadi")
            from .engine import Context
            key, _, question = arg.partition(" ")
            row = self.db.execute("SELECT body FROM notes WHERE actor=? AND id=?",(actor,int(key))).fetchone()
            if row:
                if cmd=="read":
                    return await send(actor,row[0][:3900])
                if cmd=="test":
                    question="Ushbu qayddan uchta mashq savoli va oxirida javoblar kalitini tuzing."
                ctx = Context("Nodira","Private study note","friendly",clean(question) or "Tushuntiring",
                              sources=(),evidence=(row[0][:8000],))
                result = await self.model.step(ctx)
                if result.get("action")=="reply" and self.db.execute(
                        "SELECT 1 FROM notes WHERE actor=? AND id=?",(actor,int(key))).fetchone():
                    return await send(actor, clean(result["text"]))
            return
        if selected in self.rooms and self.rooms[selected].teacher()==actor:
            return await self.control(selected, actor, 0, cmd, arg, m, actor)
        await send(actor, "/start • /groups • /notes")

    async def capture_note(self, actor, kind, file_id, version):
        def allowed():
            if self.private_versions.get(actor,0)!=version:
                return False
            return self.db.execute("SELECT 1 FROM people WHERE actor=? AND notes=1",(actor,)).fetchone()
        try:
            raw = await self.api.download(file_id)
            if not allowed():
                return
            body = clean(await asyncio.to_thread(capture,kind,raw))
            if not allowed():
                return
            if not body:
                raise ValueError
            key = self.db.execute("INSERT INTO notes(actor,body) VALUES(?,?)",(actor,body)).lastrowid
            await self.api.send(actor,f"Qayd #{key}"+chr(10)+body[:3500])
        except (ProviderError, ValueError, TelegramError):
            await self.api.send(actor,"Yozuvni o‘qib bo‘lmadi. /media")

    async def policy(self, destination, chat):
        prefix = f"/grant {chat} " if destination>0 else "/grant "
        await self.api.send(destination, POLICY + f"\nAI — {type(self.model).__name__} · {chat}",
                            buttons=[(label,prefix+v) for label,v in
                                     [("Faqat javob","0"),("5 daqiqa xotira","300"),
                                      ("5 daqiqa va /share","share"),("Bekor qilish","off")]])

    async def grant(self, room, actor, value, dest):
        if value not in ("0","300","share","off"):
            raise ValueError
        room.consent(actor, None if value=="off" else 0 if value=="0" else 300, value=="share")
        await self.api.send(dest, "Rozilik bekor qilindi" if value=="off" else "Rozilik saqlandi. /ask savol")

    async def group(self, chat, actor, cmd, arg, m):
        room = self.rooms[chat]
        topic, mid = m.get("message_thread_id",0), m["message_id"]
        if cmd in ("start","help"):
            return await self.api.send(chat, HELP, topic)
        if cmd=="consent":
            return await self.policy(chat,chat)
        if cmd in ("grant","forget"):
            return await self.grant(room, actor, "off" if cmd=="forget" else arg, chat)
        if cmd=="mode" and actor==room.teacher():
            return await self.control(chat, actor, topic, cmd, arg, m, chat)
        if room.state()=="PAUSED":
            return
        room.activity[topic] = mid
        parent = m.get("reply_to_message",{})
        parent_id = parent.get("message_id",0)
        reply = parent.get("from",{}).get("id")==self.uid
        mentioned = re.search(r"(?i)(?<!\w)@"+re.escape(self.username)+r"\b", arg)
        direct = cmd=="ask" or (not cmd and (reply or mentioned))
        if cmd and cmd not in ("ask","share"):
            if actor==room.teacher() and cmd in (set(TASKS)|{"settings","lesson","material","announce",
                    "feed","timing","instructions","style","name","remove","remind","plan","plans","unplan"}):
                return await self.control(chat, actor, topic, cmd, arg, m, chat)
            return
        if not direct and cmd!="share":
            return
        if not room.authorized(actor):
            return await self.policy(chat,chat)
        if m.get("forward_origin"):
            return
        text = clean(arg.replace(mentioned.group(), "") if mentioned else arg)
        if not text:
            return
        if not direct:
            if not room.access(actor)[1] or room.state() not in ("CONTEXT_AWARE","PROACTIVE"):
                return
            room.remember(topic,mid,actor,text,parent_id,True)
            if (room.state()!="PROACTIVE" or actor==room.teacher() or
                not re.search(r"(?i)\?|tushunmadim|tushunmay|yordam", text) or
                not room.latest(topic) and not room.one("SELECT 1 FROM material WHERE topic=?",topic)):
                return
            if any(t==topic and row[1]==room.teacher() and row[4] and row[0]>time.monotonic()+240
                   for (t,_),row in room.history.items()):
                return
        key = (chat,topic,actor,parent_id,direct,room.generation)
        if key in self.buffers:
            self.buffers[key].append((mid,text))
            return
        self.buffers[key] = [(mid,text)]
        self.spawn(self.turn(key, room, room.authorized(actor)))

    async def turn(self, key, room, version):
        chat, topic, actor, parent, direct, generation = key
        await asyncio.sleep(self.delay if direct else int(room.get("wait","40")))
        batch = self.buffers.pop(key)
        mid = batch[-1][0]
        text = "\n".join(s for _,s in batch)[:4500]
        def valid():
            return (room.active and room.generation==generation and room.authorized(actor)==version and
                    (direct or (room.state()=="PROACTIVE" and room.activity.get(topic)==mid
                                and room.cooldown<=time.monotonic())))
        if not valid():
            return
        async with room.lock, self.slots:
            if not valid():
                return
            try:
                answer = await decide(self.model,room,topic,actor,text,parent,
                                      "direct" if direct else "proactive", valid=valid)
            except (ProviderError,TimeoutError):
                if direct and valid():
                    await self.api.send(chat,"Hozir javob bera olmadim. Keyinroq qayta urinib ko‘ring.",topic,mid)
                return
            if not answer or not valid():
                return
            if not direct:
                room.cooldown = time.monotonic()+int(room.get("cool","900"))
            sent = await self.api.send(chat, answer, topic, mid)
            if valid():
                room.remember(topic,mid,actor,text,parent)
                room.remember(topic,sent,actor,"Nodira: "+answer,mid)

    async def control(self, chat, actor, topic, cmd, arg, m, dest):
        room = self.rooms[chat]
        send = self.api.send
        if actor!=room.teacher():
            return
        if cmd=="settings":
            return await send(dest, CONTROL)
        if cmd=="mode":
            if arg.upper() not in MODES:
                raise ValueError
            room.mode(arg.upper())
            room.invalidate()
            return await send(dest, room.state())
        version = room.authorized(actor,teacher=True)
        if not version:
            return await self.policy(dest,chat)
        arg = clean(arg)
        mid = m["message_id"] if dest<0 else -m["message_id"]
        if cmd in ("style","instructions","name"):
            column = {"style":"style","instructions":"instructions","name":"name"}[cmd]
            room.invalidate()
            room.db.execute(f"UPDATE config SET {column}=?", (arg[:1500] or "Nodira",))
        elif cmd=="timing":
            wait,cool = map(int,arg.split())
            if not 5<=wait<=300 or not 30<=cool<=86400:
                raise ValueError
            room.put("wait",wait)
            room.put("cool",cool)
        elif cmd=="feed" and arg in FEEDS:
            room.invalidate()
            room.put("feed",arg)
        elif cmd in ("lesson","announce","material"):
            if m.get("forward_origin"):
                raise ValueError
            body = arg
            if "document" in m:
                body += "\n"+await self.file(m)
            if not room.active or room.authorized(actor)!=version:
                return
            if not body.strip():
                raise ValueError
            title = arg[:90] or m["document"]["file_name"]
            room.add_material(topic,mid,cmd+" "+title,body)
            if cmd=="lesson":
                room.confirm(actor,topic,mid,body[:3000])
            return await send(dest, f"Saqlandi #{mid} · {title}", topic)
        elif cmd=="remove":
            room.invalidate()
            for table,column in [("material","id"), ("lessons","message")]:
                room.db.execute(f"DELETE FROM {table} WHERE topic=? AND {column}=?", (topic,int(arg)))
        elif cmd=="edit" and dest==actor:
            key, body = arg.split(maxsplit=1)
            row = room.one("SELECT topic,due FROM drafts WHERE id=? AND version=? AND status IN ('ready','approved')",
                           int(key),version[0])
            if not row or not room.review(actor,int(key),"cancelled"):
                raise ValueError
            return await self.preview(chat,room,row[0],row[1],body[:3400])
        elif cmd=="drafts" and dest==actor:
            rows = room.db.execute("SELECT id,status,due FROM drafts ORDER BY id DESC LIMIT 15")
            return await send(actor,"\n".join(f"#{i} {status} {datetime.fromtimestamp(due,UZ):%m-%d %H:%M}"
                                               for i,status,due in rows) or "Qoralama yo‘q")
        elif cmd in TASKS:
            self.spawn(self.prepare(chat,room,topic,cmd,int(time.time())))
            return
        elif cmd=="remind":
            date,clock,body = arg.split(maxsplit=2)
            due = int(datetime.strptime(date+" "+clock,"%Y-%m-%d %H:%M").replace(tzinfo=UZ).timestamp())
            if due<=time.time():
                raise ValueError
            return await self.preview(chat,room,topic,due,body[:3400])
        elif cmd=="plan":
            kind,day,clock = arg.split()
            h,minute = map(int,clock.split(":"))
            if kind not in TASKS or not 0<=int(day)<=7 or not 0<=h<24 or not 0<=minute<60:
                raise ValueError
            room.db.execute("INSERT INTO timers(topic,kind,weekday,hour,minute,last_day) VALUES(?,?,?,?,?, '')",
                            (topic,kind,int(day),h,minute))
        elif cmd=="plans":
            rows = room.db.execute("SELECT id,kind,weekday,hour,minute FROM timers")
            return await send(dest, "\n".join(f"#{i} {k} {d} {h:02}:{n:02}" for i,k,d,h,n in rows) or "Reja yo‘q")
        elif cmd=="unplan":
            room.db.execute("DELETE FROM timers WHERE id=?", (int(arg),))
            room.invalidate()
        else:
            return await send(dest, CONTROL)
        await send(dest,"Saqlandi",topic)

    async def preview(self, chat, room, topic, due, body):
        key = room.draft(topic,due,body)
        when = datetime.fromtimestamp(due, UZ).strftime("%Y-%m-%d %H:%M")
        await self.api.send(room.teacher(),
            f"{room.get('label')[:80]} · {room.get('subject')[:80]} · {chat}/{topic}\n{when} UZT · #{key}\n\n{body}",
            buttons=[("Tasdiqlash",f"/approve {chat} {key}"),("Bekor qilish",f"/cancel {chat} {key}")])

    async def prepare(self, chat, room, topic, kind, due):
        if not room.active:
            return
        actor = room.teacher()
        version = room.authorized(actor, True)
        if not version:
            return
        def valid():
            return room.active and room.authorized(actor, True)==version
        lesson = room.latest(topic)
        async with self.background:
            if not valid():
                return
            evidence = lesson
            if kind=="digest":
                try:
                    articles = await asyncio.to_thread(news,room.get("feed","ai"))
                except Exception:
                    articles = ()
                if not valid():
                    return
                if not articles:
                    return await self.api.send(actor,"Yangilik manbasidan ma’lumot olinmadi.")
                evidence += articles
            elif not lesson:
                return await self.api.send(actor,"Avval /lesson bilan o‘tilgan mavzuni tasdiqlang.")
            body = await decide(self.model,room,topic,actor,TASKS[kind], task=kind,
                                evidence=evidence,valid=valid)
            if body and valid():
                if kind=="digest":
                    urls = re.findall(r"https?://[^\s)\]]+",body)
                    if not urls or any(not any(f"Preprint {url.rstrip('.,')}\n" in a for a in articles) for url in urls):
                        return await self.api.send(actor,"Manbalar tekshiruvdan o‘tmadi. /digest orqali qayta urining.")
                await self.preview(chat,room,topic,due,body)

    async def tick(self, now):
        local = datetime.fromtimestamp(now, UZ)
        for chat,room in list(self.rooms.items()):
            if not room.active or room.state()=="PAUSED" or not room.authorized(room.teacher(),True):
                continue
            for i,topic,kind,day,h,minute,last in room.db.execute("SELECT * FROM timers").fetchall():
                for offset in (0,1):
                    target = local.replace(hour=h,minute=minute,second=0,microsecond=0)+timedelta(days=offset)
                    date = target.date().isoformat()
                    if day not in (0,target.isoweekday()) or last==date:
                        continue
                    if 0<=target.timestamp()-now<=3600:
                        room.db.execute("UPDATE timers SET last_day=? WHERE id=?", (date,i))
                        self.spawn(self.prepare(chat,room,topic,kind,int(target.timestamp())))
            room.db.execute("DELETE FROM drafts WHERE due<? OR version!=(SELECT version FROM config)",(now-86400,))
            rows = room.db.execute("""SELECT id,topic,body,version FROM drafts WHERE
                status='approved' AND due BETWEEN ? AND ?""", (now-1800,now)).fetchall()
            for key,topic,body,version in rows:
                if not room.active or room.authorized(room.teacher(),True)!=(version,):
                    break
                if not room.db.execute("UPDATE drafts SET status='sending' WHERE id=? AND status='approved'",(key,)).rowcount:
                    continue
                try:
                    await self.api.send(chat,body,topic)
                except TelegramError:
                    if room.active:
                        room.db.execute("UPDATE drafts SET status='uncertain' WHERE id=?", (key,))
                    continue
                if room.active:
                    room.db.execute("UPDATE drafts SET status='sent' WHERE id=?", (key,))
