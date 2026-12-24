"""Claude Messages adapter. No shared conversation state or model-selected destinations."""
import asyncio
import http.client
import json
import os
import socket

from .engine import ProviderError


from .actions import prepare


def request(payload):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ProviderError("Missing ANTHROPIC_API_KEY")
    connection = http.client.HTTPSConnection("api.anthropic.com", timeout=20)
    try:
        connection.request("POST", "/v1/messages", json.dumps(payload), {
            "x-api-key": key, "anthropic-version": "2023-06-01",
            "content-type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ProviderError(f"Anthropic HTTP {response.status}")
        return json.loads(response.read())
    except socket.gaierror:
        raise ProviderError("Cannot resolve api.anthropic.com") from None
    except (OSError, ValueError, http.client.HTTPException):
        raise ProviderError("Claude transport or response error") from None
    finally:
        connection.close()


class Claude:
    def __init__(self, transport=request):
        self.transport = transport
        self.model = os.environ.get("NODIRA_MODEL", "claude-haiku-4-5-20251001")

    async def step(self, context):
        system, data, tools = prepare(context)
        payload = dict(model=self.model, max_tokens=512, system=system,
                       messages=[dict(role="user", content=json.dumps(data, ensure_ascii=False))],
                       tools=tools, tool_choice={"type": "any", "disable_parallel_tool_use": True})
        response = await asyncio.to_thread(self.transport, payload)
        if not isinstance(response, dict) or response.get("stop_reason") != "tool_use":
            return {}
        blocks = response.get("content")
        if not isinstance(blocks, list):
            return {}
        calls = [b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_use"]
        if len(calls) != 1:
            return {}
        name, args = calls[0].get("name"), calls[0].get("input")
        if name not in [t["name"] for t in tools] or not isinstance(args, dict) or "action" in args:
            return {}
        return {"action": name, **args}
