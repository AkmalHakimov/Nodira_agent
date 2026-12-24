"""Small Telegram HTTP adapter. No token-bearing URLs in errors or logs."""
import asyncio
import http.client
import json


class TelegramError(Exception):
    pass


class Telegram:
    def __init__(self, token):
        self.token = token

    def _request(self, method, data, download=False):
        conn = http.client.HTTPSConnection("api.telegram.org", timeout=40)
        try:
            prefix = "/file/bot" if download else "/bot"
            conn.request("GET" if download else "POST", prefix + self.token + "/" + method,
                         None if download else json.dumps(data), {"Content-Type":"application/json"})
            response = conn.getresponse()
            raw = response.read(4_000_001)
            if response.status != 200 or len(raw) > 4_000_000:
                raise TelegramError(f"Telegram HTTP {response.status}")
            if download:
                return raw
            payload = json.loads(raw)
            if not payload.get("ok"):
                raise TelegramError("Telegram rejected request")
            return payload["result"]
        except (ValueError, OSError, http.client.HTTPException, KeyError):
            raise TelegramError("Telegram transport error") from None
        finally:
            conn.close()

    async def call(self, method, **data):
        return await asyncio.to_thread(self._request, method, data)

    async def download(self, file_id):
        info = await self.call("getFile", file_id=file_id)
        if info.get("file_size", 0) > 4_000_000:
            raise ValueError
        return await asyncio.to_thread(self._request, info["file_path"], {}, True)

    async def send(self, chat, text, topic=0, reply=0, buttons=()):
        data = {"chat_id":chat, "text":text[:4000], "link_preview_options":{"is_disabled":True}}
        if topic:
            data["message_thread_id"] = topic
        if reply:
            data["reply_parameters"] = {"message_id":reply}
        if buttons:
            data["reply_markup"] = {"inline_keyboard":[[{"text":label,"callback_data":value}]
                                                      for label,value in buttons]}
        return (await self.call("sendMessage", **data))["message_id"]
