import asyncio
import tempfile
from nodira.engine import Engine, Event


class SimulatedModel:
    async def step(self, context):
        if context.sources is None:
            return {"action": "latest_lesson"}
        if not context.sources:
            text = "Oxirgi dars mavzusini aniqlashtira olasizmi?"
        else:
            intro = "Eslaysizmi?" if context.style == "friendly" else "O‘tgan dars mavzusi"
            text = f"{context.name} — {intro} {context.sources[0]}"
        return {"action": "reply", "text": text}


def setup(engine):
    for chat, course, style, lesson in [
        (101, "AI", "friendly", "Gradient descent"),
        (102, "Banking", "formal", "Murakkab foiz")]:
        room = engine.rooms[chat]
        room.configure(1, course, style)
        room.allow(1)
        room.allow(2)
        room.confirm(1, 7, 782, lesson)


def question(chat):
    return Event(chat, 7, 2, 783, "Nodira, o'tgan darsni eslat.")


async def main():
    with tempfile.TemporaryDirectory() as root:
        engine = Engine(root, [101, 102], SimulatedModel(), print)
        try:
            setup(engine)
            await asyncio.gather(*(engine.handle(question(g)) for g in engine.rooms))
            for chat, room in engine.rooms.items():
                draft = room.schedule(1, "revision", 7, 100)
                if chat == 101:
                    room.approve(1, "revision", draft)
            engine.tick(100)
        finally:
            engine.close()


if __name__ == "__main__":
    asyncio.run(main())
