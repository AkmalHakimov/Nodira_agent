# Research notes · 24 December 2026

The public sources below were inspected for design guidance. Links track upstream branches. The earlier chat's benchmark results and Luna's private deployment were not independently reproduced.

## Primary references

1. [Hamroh](https://github.com/Rustam-Z/hamroh) provides the behavioral reference. The [dispatcher](https://github.com/Rustam-Z/hamroh/blob/main/hamroh/telegram_io/dispatcher.py) forwards incoming messages. The [engine](https://github.com/Rustam-Z/hamroh/blob/main/hamroh/engine/engine.py) handles buffering, injection and a ten-continuation heartbeat cap. The [system prompt](https://github.com/Rustam-Z/hamroh/blob/main/prompts/system.md) distinguishes stop, skip and heartbeat. The [worker spec](https://github.com/Rustam-Z/hamroh/blob/main/hamroh/cc_worker/spec.py) includes a memory index. The [note store](https://github.com/Rustam-Z/hamroh/blob/main/hamroh/storage/memory_store.py) ranks lines by matching query terms. The [formatter](https://github.com/Rustam-Z/hamroh/blob/main/hamroh/engine/format.py) includes chat ID in reply lookup while [session routing](https://github.com/Rustam-Z/hamroh/blob/main/hamroh/privacy/sessions.py) shares a session across non-private chats. See [private chat design](https://github.com/Rustam-Z/hamroh/blob/main/docs/private-chats.md) and [technical documentation](https://github.com/Rustam-Z/hamroh/blob/main/docs/documentation.md). The [custom template](https://github.com/Rustam-Z/hamroh-custom-agent) was reported unavailable by the user. No dependency on it.
2. [OpenClaw group sessions](https://docs.openclaw.ai/channels/groups#session-keys) and [repository documentation](https://github.com/openclaw/openclaw/blob/main/docs/channels/groups.md) show per-group keys and Telegram topic suffixes. Apply the same boundary to running work.
3. [Claude Messages](https://platform.claude.com/docs/en/build-with-claude/working-with-messages) is stateless by default. Construct the authorized conversation explicitly and preserve tool exchanges within a turn.
4. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) requires attention to owner and bypass privileges. Test with the actual application role.
5. [Telegram privacy mode](https://core.telegram.org/bots/features#privacy-mode) limits visible messages. Verify the selected interaction against the [Bot API](https://core.telegram.org/bots/api) in a test group before promising passive observation.

## Additional reading supplied by the user

- [Hamroh tools](https://github.com/Rustam-Z/hamroh/blob/main/docs/tools.md) and [OpenClaw](https://github.com/openclaw/openclaw)
- [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) for tool execution and [Google ADK](https://github.com/google/adk-python) for session management
- [AutoGen](https://github.com/microsoft/autogen), [Open Deep Research](https://github.com/langchain-ai/open_deep_research) and [Anthropic research architecture](https://www.anthropic.com/research/multi-agent-research-system) for later comparisons
- [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing) for future estimates using measured turns, tool calls and token counts

## Participation constraints

[Telegram bot developer terms §4.3](https://telegram.org/tos/bot-developers#4-3-data-scraping) address data minimization and direct voluntary submissions. [Content licensing terms](https://telegram.org/tos/content-licensing) restrict AI use and describe potential exceptions tied to individual, ongoing, context-specific consent. Treat ambient processing as unresolved until eligibility is established. Visibility and group configuration alone cannot establish permission.

The integrated pilot uses [BotFather registration](https://core.telegram.org/bots/tutorial), [OpenAI audio transcription](https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create) and [image inputs](https://developers.openai.com/api/docs/guides/images-vision). It does not require a private Luna configuration or a Hamroh process.
