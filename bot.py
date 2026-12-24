"""Run one polling process per bot. Local data contains personal information."""
import asyncio
import os
from pathlib import Path

from live import provider
from nodira.engine import ProviderError
from nodira.pilot import Pilot
from nodira.telegram import Telegram, TelegramError


async def clock(bot):
    import time
    while True:
        try:
            await bot.tick(int(time.time()))
        except Exception as error:
            print("Schedule error:", type(error).__name__, flush=True)
        await asyncio.sleep(10)


async def main():
    os.umask(0o077)
    model = provider()
    token = os.getenv("TELEGRAM_BOT_TOKEN","")
    admin = os.getenv("NODIRA_ADMIN_ID","")
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env (BotFather /newbot).")
    api = Telegram(token)
    me = await api.call("getMe")
    if (await api.call("getWebhookInfo")).get("url"):
        raise SystemExit("An existing webhook is configured. Use a dedicated polling bot.")
    if not admin.isdecimal() or int(admin)<1:
        print(f"ID lookup only. Send /id to @{me['username']} privately. No admin assigned.",flush=True)
        offset = 0
        while True:
            for update in await api.call("getUpdates",offset=offset,timeout=25,allowed_updates=["message"]):
                offset = update["update_id"]+1
                msg = update.get("message",{})
                if msg.get("chat",{}).get("type")=="private" and msg.get("text")=="/id":
                    actor = msg["chat"]["id"]
                    await api.send(actor,f"Telegram ID — {actor}")
    root = Path(os.getenv("NODIRA_DATA","data"))
    bot = Pilot(root, model, api, int(admin), me)
    print(f"Nodira @{me['username']} running. Ctrl+C to stop.", flush=True)
    timer = asyncio.create_task(clock(bot))
    offset = None
    try:
        while True:
            try:
                updates = await api.call("getUpdates",offset=offset or 0, timeout=25,
                                         allowed_updates=["message","callback_query","my_chat_member"])
            except TelegramError as error:
                print(error, flush=True)
                await asyncio.sleep(5)
                continue
            for update in updates:
                try:
                    await bot.handle(update)
                except Exception as error:
                    print("Update failed:", type(error).__name__, flush=True)
                offset = update["update_id"]+1
    finally:
        timer.cancel()
        bot.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (ProviderError, TelegramError) as error:
        raise SystemExit(str(error))
    except KeyboardInterrupt:
        pass
