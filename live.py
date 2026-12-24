"""Synthetic questions only. Sends data to the configured provider, never Telegram."""
import asyncio
import tempfile
import os
from pathlib import Path
from nodira.openai import OpenAI
from dataclasses import replace

from demo import question, setup
from nodira.claude import Claude
from nodira.engine import Engine, ProviderError


def provider(path=Path(__file__).with_name(".env")):
    if path.is_file():
        for line in path.read_text().splitlines():
            name, _, value = line.partition("=")
            name = name.strip()
            if name in {"TELEGRAM_BOT_TOKEN", "NODIRA_ADMIN_ID", "NODIRA_DATA", "OPENAI_API_KEY", "NODIRA_PROVIDER", "NODIRA_MODEL", "ANTHROPIC_API_KEY"}:
                os.environ.setdefault(name, value.strip().strip("'\""))
    choice = os.getenv("NODIRA_PROVIDER", "openai")
    if choice == "openai":
        if not os.getenv("OPENAI_API_KEY"):
            raise ProviderError("Set OPENAI_API_KEY in .env")
        return OpenAI()
    if choice == "claude":
        return Claude()
    raise ProviderError("Choose openai or claude for NODIRA_PROVIDER")


async def run():
    with tempfile.TemporaryDirectory() as root:
        out = []
        engine = Engine(root, [101, 102], provider(), out.append)
        try:
            setup(engine)
            states = await asyncio.gather(*(engine.handle(question(g)) for g in engine.rooms))
            if states != ["sent", "sent"]:
                raise SystemExit(f"Unexpected results: {states}")
            for reply in out:
                print(reply)
                expected, foreign = ("gradient", "foiz") if reply.chat == 101 else ("foiz", "gradient")
                if expected not in reply.text.lower() or foreign in reply.text.lower():
                    raise SystemExit("Check lesson grounding")
            for n, text, expected in [
                (784, "Oddiyroq tushuntir.", "sent"),
                (785, "Bu xabarga javob berma.", "skip")]:
                result = await engine.handle(replace(question(101), message=n, text=text))
                print(text, result, out[-1].text if result == "sent" else "")
                if result != expected:
                    raise SystemExit("Unexpected follow-up behavior")
        finally:
            engine.close()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except ProviderError as error:
        raise SystemExit(str(error))
