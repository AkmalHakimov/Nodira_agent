"""Teaching harness. Only trusted adapters may construct events or configure rooms."""
import asyncio
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class Event:
    chat: int
    topic: int
    actor: int
    message: int
    text: str
    direct: bool = True


@dataclass(frozen=True)
class Context:
    name: str
    instructions: str
    style: str
    question: str
    # None means no lookup yet. Empty tuple means no confirmed source.
    sources: tuple | None = None
    prior: tuple = ()
    evidence: tuple = ()
    index: tuple = ()
    searched: bool = False
    task: str = "direct"
    role: str = "student"


@dataclass(frozen=True)
class Delivery:
    chat: int
    topic: int
    reply_to: int | None
    text: str


class ProviderError(Exception):
    pass


class Provider(Protocol):
    async def step(self, context: Context) -> dict: ...


class Room:
    """One private database per synthetic group. Changes invalidate in-flight work."""
    def __init__(self, path):
        self.recent = {}
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS config(
          id INTEGER PRIMARY KEY CHECK(id=1), teacher INTEGER, name TEXT,
          instructions TEXT, style TEXT, mode TEXT, version INTEGER);
        CREATE TABLE IF NOT EXISTS consent(actor INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS lessons(
          topic INTEGER, message INTEGER, body TEXT, PRIMARY KEY(topic,message));
        CREATE TABLE IF NOT EXISTS sent(key TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS jobs(
          key TEXT PRIMARY KEY, topic INTEGER, due INTEGER, draft TEXT,
          version INTEGER, approved INTEGER DEFAULT 0);
        """)

    def one(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def configure(self, teacher, instructions, style, name="Nodira"):
        self.recent.clear()
        previous = self.one("SELECT teacher FROM config")
        if previous and previous[0] != teacher:
            self.allow(previous[0], False)
        self.db.execute("""INSERT INTO config VALUES(1,?,?,?,?,'DIRECT_ONLY',1)
            ON CONFLICT(id) DO UPDATE SET teacher=excluded.teacher,
            instructions=excluded.instructions,style=excluded.style,
            name=excluded.name,version=version+1""",
            (teacher, name or "Nodira", instructions, style))

    def mode(self, value):
        self.recent.clear()
        if value not in {"DIRECT_ONLY", "CONTEXT_AWARE", "PROACTIVE", "PAUSED"}:
            raise ValueError(value)
        self.db.execute("UPDATE config SET mode=?, version=version+1", (value,))

    def allow(self, actor, enabled=True):
        self.recent.clear()
        self.db.execute("UPDATE config SET version=version+1")
        sql = "INSERT OR IGNORE INTO consent VALUES(?)" if enabled else "DELETE FROM consent WHERE actor=?"
        self.db.execute(sql, (actor,))
        if not enabled and self.one("SELECT 1 FROM config WHERE teacher=?", actor):
            self.db.execute("DELETE FROM lessons")
            self.db.execute("DELETE FROM jobs")

    def authorized(self, actor, teacher=False):
        return self.one("""SELECT version FROM config JOIN consent ON actor=?
            WHERE mode!='PAUSED' AND (teacher=? OR ?=0)""", actor, actor, teacher)

    def confirm(self, actor, topic, message, body):
        self.recent.clear()
        if not self.authorized(actor, teacher=True):
            raise PermissionError
        self.db.execute("UPDATE config SET version=version+1")
        self.db.execute("INSERT OR REPLACE INTO lessons VALUES(?,?,?)", (topic, message, body))

    def latest(self, topic):
        return self.one("SELECT body FROM lessons WHERE topic=? ORDER BY message DESC LIMIT 1", topic) or ()

    def schedule(self, actor, key, topic, due):
        version = self.authorized(actor, teacher=True)
        if not version:
            raise PermissionError
        source = self.latest(topic)
        if not source:
            raise ValueError("No confirmed lesson")
        draft = "Dars oldidan takrorlaymiz — " + source[0]
        self.db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,0)", (key, topic, due, draft, version[0]))
        return draft

    def approve(self, actor, key, draft):
        version = self.authorized(actor, teacher=True)
        if not version:
            raise PermissionError
        return bool(self.db.execute("""UPDATE jobs SET approved=1
            WHERE key=? AND draft=? AND version=?""", (key, draft, version[0])).rowcount)


class Engine:
    def __init__(self, root, groups, provider: Provider, sink):
        Path(root).mkdir(parents=True, exist_ok=True)
        self.rooms = {g: Room(Path(root) / f"{g:d}.sqlite") for g in groups}
        self.provider = provider
        self.sink = sink
        self.locks = {}

    def close(self):
        for room in self.rooms.values():
            room.recent.clear()
            room.db.close()

    def deliver(self, room, key, delivery):
        # Synchronous in-memory sink only. A real network needs delivery reconciliation.
        if room.db.execute("INSERT OR IGNORE INTO sent VALUES(?)", (key,)).rowcount:
            self.sink(delivery)
            return "sent"
        return "duplicate"

    async def handle(self, event: Event):
        room = self.rooms.get(event.chat)
        if not room or not event.direct:
            return "ignored"
        version = room.authorized(event.actor)
        if not version:
            return "ignored"
        key = f"message/{event.topic}/{event.message}"
        lock = self.locks.setdefault((event.chat, event.topic), asyncio.Lock())
        async with lock:
            if room.one("SELECT 1 FROM sent WHERE key=?", key):
                return "duplicate"
            if room.authorized(event.actor) != version:
                return "stale"
            config = room.one("SELECT name,instructions,style FROM config")
            scope = (event.chat, event.topic, event.actor)
            previous = room.recent.get(scope)
            prior = previous[2] if previous and previous[0] == version and previous[1] > time.monotonic() else ()
            sources = None
            for _ in range(5):
                try:
                    action = await asyncio.wait_for(
                        self.provider.step(Context(*config, event.text, sources, prior)), 25)
                except TimeoutError:
                    return "timeout"
                if room.authorized(event.actor) != version:
                    return "stale"
                if action == {"action": "latest_lesson"}:
                    sources = room.latest(event.topic)
                elif action == {"action": "heartbeat"}:
                    continue
                elif action == {"action": "skip"}:
                    return "skip"
                elif (isinstance(action, dict) and set(action) == {"action", "text"}
                      and action["action"] == "reply" and isinstance(action["text"], str)
                      and action["text"].strip()):
                    status = self.deliver(room, key, Delivery(
                        event.chat, event.topic, event.message, action["text"]))
                    if status == "sent":
                        room.recent[scope] = (version, time.monotonic()+300,
                                              (event.text, action["text"]))
                        asyncio.get_running_loop().call_later(300, self.expire, scope)
                    return status
                else:
                    return "denied"
            return "exhausted"

    def expire(self, scope):
        recent = self.rooms[scope[0]].recent
        entry = recent.get(scope)
        if entry and entry[1] <= time.monotonic():
            del recent[scope]

    def tick(self, now):
        for chat, room in self.rooms.items():
            rows = room.db.execute("""SELECT key,topic,draft FROM jobs JOIN config
                ON jobs.version=config.version
                WHERE approved=1 AND due<=? AND mode!='PAUSED'""", (now,)).fetchall()
            for key, topic, draft in rows:
                self.deliver(room, "job/" + key, Delivery(chat, topic, None, draft))
