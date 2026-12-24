"""Group-local records and bounded decisions used by the Telegram pilot."""
import asyncio
import time
from dataclasses import replace
from .engine import Context, Room
from .materials import clean, search


class Classroom(Room):
    def __init__(self, path):
        super().__init__(path)
        self.db.executescript("""
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS preferences(actor INTEGER PRIMARY KEY,ttl INTEGER,ambient INTEGER);
        CREATE TABLE IF NOT EXISTS material(id INTEGER PRIMARY KEY,topic INTEGER,title TEXT,body TEXT);
        CREATE TABLE IF NOT EXISTS drafts(id INTEGER PRIMARY KEY AUTOINCREMENT,topic INTEGER,
            due INTEGER,body TEXT,version INTEGER,status TEXT);
        CREATE TABLE IF NOT EXISTS timers(id INTEGER PRIMARY KEY AUTOINCREMENT,topic INTEGER,
            kind TEXT,weekday INTEGER,hour INTEGER,minute INTEGER,last_day TEXT);
        CREATE TABLE IF NOT EXISTS updates(id INTEGER PRIMARY KEY);
        """)
        self.history = {}
        self.activity = {}
        self.cooldown = 0
        self.lock = asyncio.Lock()
        self.active = True
        self.generation = 0

    def get(self, key, default=""):
        row = self.one("SELECT v FROM settings WHERE k=?", key)
        return row[0] if row else default

    def put(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, str(value)))

    def teacher(self):
        row = self.one("SELECT teacher FROM config")
        return row[0] if row else None

    def state(self):
        row = self.one("SELECT mode FROM config")
        return row[0] if row and self.active else "PAUSED"

    def invalidate(self):
        self.generation += 1
        self.history.clear()
        self.db.execute("UPDATE config SET version=version+1")
        self.db.execute("DELETE FROM drafts WHERE status IN ('ready','approved')")

    def consent(self, actor, ttl, ambient=False):
        self.history.clear()
        self.generation += 1
        if ttl is None:
            self.allow(actor, False)
            self.db.execute("DELETE FROM preferences WHERE actor=?", (actor,))
            if actor == self.teacher():
                for table in ("material", "drafts", "timers"):
                    self.db.execute("DELETE FROM " + table)
                self.db.execute("UPDATE config SET instructions='',style='friendly',name='Nodira'")
            return
        if not self.one("SELECT 1 FROM consent WHERE actor=?", actor):
            self.db.execute("INSERT INTO consent VALUES(?)", (actor,))
        else:
            self.db.execute("UPDATE config SET version=version+1")
        self.db.execute("INSERT OR REPLACE INTO preferences VALUES(?,?,?)", (actor, ttl, ambient))

    def access(self, actor):
        return self.one("SELECT ttl,ambient FROM preferences WHERE actor=?", actor) or (0, 0)

    def remember(self, topic, mid, actor, text, parent, shared=False):
        ttl, ambient = self.access(actor)
        if ttl and text:
            self.history[topic,mid] = (time.monotonic()+ttl, actor, text[:1600], parent, shared and ambient)
            asyncio.get_running_loop().call_later(ttl, self.trim)
            if len(self.history) > 300:
                self.history.pop(next(iter(self.history)))

    def trim(self):
        for key, value in list(self.history.items()):
            if value[0] <= time.monotonic():
                self.history.pop(key)

    def context(self, topic, actor, parent):
        self.trim()
        allow_shared = self.state() in ("CONTEXT_AWARE", "PROACTIVE")
        def visible(row):
            return row[1] == actor or (allow_shared and row[4])
        chain = []
        for _ in range(3):
            row = self.history.get((topic, parent))
            if not row or not visible(row):
                break
            chain.append((parent, row[2]))
            parent = row[3]
        recent = [(mid, row[2]) for (tid, mid), row in self.history.items()
                  if tid == topic and visible(row)][-5:]
        return tuple(dict.fromkeys(chain + recent))

    def latest(self, topic):
        return self.one("SELECT body FROM lessons WHERE topic=? ORDER BY rowid DESC LIMIT 1", topic) or ()

    def add_material(self, topic, mid, title, body):
        self.invalidate()
        self.db.execute("INSERT OR REPLACE INTO material VALUES(?,?,?,?)",
                        (mid, topic, clean(title)[:120], clean(body)[:100000]))

    def draft(self, topic, due, body):
        version, = self.one("SELECT version FROM config")
        return self.db.execute("INSERT INTO drafts(topic,due,body,version,status) VALUES(?,?,?,?,'ready')",
                               (topic, due, body, version)).lastrowid

    def review(self, actor, key, decision):
        version = self.authorized(actor, teacher=True)
        if not version or decision not in ("approved", "cancelled"):
            return False
        return bool(self.db.execute("""UPDATE drafts SET status=? WHERE id=? AND version=?
             AND (status='ready' OR (status='approved' AND ?='cancelled'))""",
             (decision, key, version[0], decision)).rowcount)


async def decide(model, room, topic, actor, question, parent=0, task="direct", evidence=(), valid=lambda: True):
    """Tools are closures over the authenticated room. No model-supplied identifiers."""
    version = room.authorized(actor)
    if not version or not valid():
        return
    config = room.one("SELECT name,instructions,style FROM config")
    index = tuple(room.db.execute("SELECT id,title FROM material WHERE topic=? ORDER BY id DESC LIMIT 24",
                                   (topic,)))
    prior = room.context(topic, actor, parent) if task in ("direct", "proactive") else ()
    if parent:
        source = room.one("SELECT title,body FROM material WHERE id=? AND topic=?", parent,topic)
        if source:
            evidence += (f"#{parent} {source[0]} — {source[1][:3500]}",)
    ctx = Context(*config, question, prior=prior, evidence=evidence, index=index, task=task,
                  role="teacher" if actor == room.teacher() else "student")
    for _ in range(5):
        if not valid() or room.authorized(actor) != version:
            return
        action = await asyncio.wait_for(model.step(ctx), 25)
        if not valid() or room.authorized(actor) != version or not isinstance(action, dict):
            return
        if action == {"action":"latest_lesson"} and ctx.sources is None:
            ctx = replace(ctx, sources=room.latest(topic))
        elif (set(action) == {"action","query"} and action["action"] == "search_materials"
              and isinstance(action["query"], str) and not ctx.searched and index):
            hits = search(room, topic, action["query"][:180])
            ctx = replace(ctx, evidence=ctx.evidence + hits, searched=True)
        elif action == {"action":"heartbeat"}:
            continue
        elif set(action) == {"action","text"} and action["action"] == "reply" and isinstance(action["text"], str):
            return clean(action["text"])[:3500]
        else:
            return
