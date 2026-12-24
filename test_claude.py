import json
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from demo import setup, question
from nodira.claude import Claude, request
from nodira.engine import Engine, ProviderError


def response(name, **args):
    return dict(stop_reason="tool_use", content=[
        dict(type="tool_use", name=name, input=args, id="toolu_test")])


class ClaudeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.answers = []
        self.requests = []
        self.out = []

        def transport(payload):
            self.requests.append(payload)
            return self.answers.pop(0)

        self.engine = Engine(root.name, [101,102], Claude(transport), self.out.append)
        self.addCleanup(self.engine.close)
        setup(self.engine)

    def data(self):
        return json.loads(self.requests[-1]["messages"][0]["content"])

    async def test_tool_and_continuity(self):
        self.answers.extend([response("latest_lesson"), response("reply", text="Gradient descent"),
                             response("skip"), response("skip")])
        self.assertEqual(await self.engine.handle(question(101)), "sent")
        self.assertEqual(self.data()["confirmed_lesson_lookup"], ["Gradient descent"])
        self.assertNotIn("latest_lesson", [t["name"] for t in self.requests[-1]["tools"]])
        follow = replace(question(101), message=784, text="Oddiyroq tushuntir")
        self.assertEqual(await self.engine.handle(follow), "skip")
        self.assertEqual(self.data()["prior_exchange"][1], "Gradient descent")
        await self.engine.handle(replace(follow, chat=102))
        self.assertEqual(self.data()["prior_exchange"], [])
        self.assertNotIn("Gradient", str(self.requests[-1]))
        self.assertEqual(len(self.out), 1)

    async def test_memory_boundaries(self):
        room = self.engine.rooms[101]
        room.allow(3)
        self.answers.extend([response("reply", text="secret")] + [response("skip")]*3)
        await self.engine.handle(question(101))
        for change in (dict(actor=3), dict(topic=8)):
            await self.engine.handle(replace(question(101), message=784, **change))
            self.assertEqual(self.data()["prior_exchange"], [])
        room.allow(2, False)
        self.assertFalse(room.recent)
        room.allow(2)
        await self.engine.handle(replace(question(101), message=785))
        self.assertEqual(self.data()["prior_exchange"], [])

    async def test_fail_closed(self):
        multiple = response("skip")
        multiple["content"] *= 2
        for invalid in [multiple, {}, response("skip", action="reply"),
                        response("reply", text="bad", chat=102), response("sql")]:
            self.answers.append(invalid)
            self.assertEqual(await self.engine.handle(question(101)), "denied")
        self.assertFalse(self.out)

    @patch.dict("os.environ", ANTHROPIC_API_KEY="fixture")
    @patch("nodira.claude.http.client.HTTPSConnection")
    def test_api_error(self, connection):
        conn = connection.return_value
        conn.getresponse.return_value.status = 401
        with self.assertRaisesRegex(ProviderError, "^Anthropic HTTP 401$"):
            request({})
        conn.close.assert_called_once()
