import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from live import provider
from nodira.engine import Context, ProviderError
from nodira.openai import OpenAI


class Tests(unittest.IsolatedAsyncioTestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_config(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/".env"
            path.write_text("OPENAI_API_KEY=fixture\n")
            self.assertIsInstance(provider(path), OpenAI)
            self.assertEqual(os.environ["OPENAI_API_KEY"], "fixture")

    async def test_actions(self):
        calls = [{"type":"function_call","name":"latest_lesson","arguments":"{}"}]
        def fake(payload):
            self.assertFalse(payload["store"])
            self.assertFalse(payload["parallel_tool_calls"])
            return {"status":"completed","output":calls}
        model = OpenAI(fake)
        ctx = Context("Nodira","AI","friendly","Dars?")
        self.assertEqual(await model.step(ctx), {"action":"latest_lesson"})
        calls[0].update(name="reply", arguments='{"text":"ok"}')
        self.assertEqual(await model.step(ctx), {"action":"reply","text":"ok"})
        calls[0]["arguments"] = '{"action":"skip"}'
        self.assertEqual(await model.step(ctx), {})
        calls.append(calls[0])
        self.assertEqual(await model.step(ctx), {})
