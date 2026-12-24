import asyncio
import tempfile
import unittest
from dataclasses import replace
from demo import SimulatedModel, setup, question
from nodira.engine import Engine


class Probe(SimulatedModel):
    def __init__(self):
        self.calls = []
        self.block = None
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.action = None

    async def step(self, context):
        self.calls.append(context)
        if context.instructions == self.block and context.sources is not None:
            self.started.set()
            await self.release.wait()
        return self.action or await super().step(context)


class Experiment(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.out = []
        self.model = Probe()
        self.engine = self.open()
        setup(self.engine)
        self.a, self.b = self.engine.rooms.values()
        self.a.confirm(1, 7, 782, "AI_ONLY_101")
        self.b.confirm(1, 7, 782, "BANK_ONLY_102")

    def open(self):
        engine = Engine(self.root, [101, 102], self.model, self.out.append)
        self.addCleanup(engine.close)
        return engine

    async def overlap(self, first, change=lambda: None):
        self.model.block = "AI" if first == 101 else "Banking"
        task = asyncio.create_task(self.engine.handle(question(first)))
        await asyncio.wait_for(self.model.started.wait(), 1)
        change()
        self.assertEqual(await asyncio.wait_for(self.engine.handle(question(203-first)), 1), "sent")
        self.model.release.set()
        return await task

    async def test_interleaved(self):
        self.assertEqual(await self.overlap(101), "sent")
        self.assertEqual([(d.chat, d.topic, d.reply_to) for d in self.out], [(102,7,783),(101,7,783)])
        self.assertIn("BANK_ONLY_102", self.out[0].text)
        self.assertIn("AI_ONLY_101", self.out[1].text)
        for c in self.model.calls:
            foreign = "BANK_ONLY" if c.instructions == "AI" else "AI_ONLY"
            self.assertNotIn(foreign, repr(c))

    async def test_missing_reverse(self):
        self.b.db.execute("DELETE FROM lessons")
        await self.overlap(102)
        self.assertIn("aniqlashtira", self.out[1].text)
        self.assertNotIn("AI_ONLY", self.out[1].text)

    async def test_pause(self):
        self.assertEqual(await self.overlap(101, lambda: self.a.mode("PAUSED")), "stale")
        self.assertEqual([d.chat for d in self.out], [102])

    async def test_revoke(self):
        self.assertEqual(await self.overlap(101, lambda: self.a.allow(2, False)), "stale")
        self.assertEqual([d.chat for d in self.out], [102])

    async def test_pre_filter(self):
        for e in [question(999), replace(question(101), actor=9), replace(question(101), direct=False)]:
            self.assertEqual(await self.engine.handle(e), "ignored")
        self.assertFalse(self.model.calls)

    async def test_invalid_actions(self):
        for action, status in [
            ({"action":"latest_lesson","chat":102}, "denied"),
            ({"action":"reply","text":"hi","chat":102}, "denied"),
            ({"action":"heartbeat"}, "exhausted"),
            ({"action":"skip"}, "skip")]:
            self.model.action = action
            self.assertEqual(await self.engine.handle(question(101)), status)
        self.assertFalse(self.out)

    async def test_replay_and_schedule(self):
        e = question(101)
        results = await asyncio.gather(self.engine.handle(e), self.engine.handle(e))
        self.assertCountEqual(results, ["sent", "duplicate"])
        for r in (self.a, self.b):
            draft = r.schedule(1, "same", 7, 10)
            with self.assertRaises(PermissionError):
                r.approve(2, "same", draft)
            if r is self.a:
                self.assertFalse(r.approve(1, "same", "changed"))
                self.assertTrue(r.approve(1, "same", draft))
        self.engine.tick(9)
        self.assertEqual(len(self.out), 1)
        self.engine.close()
        engine = self.open()
        self.assertEqual(await engine.handle(e), "duplicate")
        engine.tick(10)
        engine.close()
        self.open().tick(11)
        self.assertEqual([d.chat for d in self.out], [101,101])
        self.assertIsNone(self.out[-1].reply_to)
        self.assertIn("AI_ONLY", self.out[-1].text)

    async def test_stale_revision(self):
        draft = self.a.schedule(1, "r", 7, 10)
        self.a.approve(1, "r", draft)
        self.a.confirm(1, 7, 784, "Updated")
        self.engine.tick(11)
        self.assertFalse(self.out)
        with self.assertRaises(PermissionError):
            self.a.confirm(2, 7, 785, "student claim")
        with self.assertRaises(ValueError):
            self.a.schedule(1, "new", 8, 10)

    async def test_ten_groups(self):
        engine = Engine(self.root, range(201,211), self.model, self.out.append)
        self.addCleanup(engine.close)
        for g, r in engine.rooms.items():
            r.configure(1, str(g), "formal", f"Name{g}")
            r.allow(1)
            r.allow(2)
            r.confirm(1, 7, 782, f"Lesson{g}")
        await asyncio.gather(*(engine.handle(question(g)) for g in engine.rooms))
        self.assertEqual({d.chat for d in self.out}, set(engine.rooms))
        for d in self.out:
            self.assertEqual(d.text, f"Name{d.chat} — O‘tgan dars mavzusi Lesson{d.chat}")

    async def test_teacher_revocation(self):
        self.a.schedule(1, "pending", 7, 100)
        self.a.allow(1, False)
        self.assertFalse(self.a.one("SELECT 1 FROM jobs"))
        await self.engine.handle(question(101))
        self.assertIn("aniqlashtira", self.out[0].text)
        self.assertEqual(self.b.latest(7), ("BANK_ONLY_102",))
