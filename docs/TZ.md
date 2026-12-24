# Nodira · Technical brief v0.2

Design stage, 24 December 2026. This consolidates the supplied conversation. The original exports, screenshots and earlier DOCX were unavailable. Examples below are scenarios from the conversation. No pilot has run here.

## Confirmed direction

One Telegram bot serves ten university groups through a shared single-agent engine. Each group has independent instructions, personality, teacher assignment, settings, enabled skills, knowledge, conversation state, persistent memory and scheduled tasks. The same teacher can teach two groups without linking them. No website or manual student signup. Uzbek is the primary interaction language.

The platform administrator assigns the university, academic group label, subject and teacher. Keep Telegram chat title separate from the academic label. Identify a teacher by Telegram user ID within that chat. A starosta may own the chat without academic authority. A teacher in A can be a student in B. Treat anonymous or unverifiable authors as unconfirmed.

## Participation policy

The GPT conversation and subsequent user clarification define the behavior. See [the four decisions and examples](HARNESS.md#6-participation-before-and-during-the-agent-loop). Support all modes from the first design. Configure and enforce them independently for each group.

| Mode | Conversational behavior |
|---|---|
| DIRECT_ONLY | Pilot starting point. Handle authorized explicit requests and replies to Nodira. |
| CONTEXT_AWARE | Use permitted discussion for context. Speak when called. |
| PROACTIVE | Additionally consider helping with unresolved educational questions. Silence is normal. |
| PAUSED | Suspend group activity including scheduled sends. Keep privacy and administrative controls available. |

Roll out in that order across the three active modes where permitted. Limit effective behavior to the intersection of configured mode, technical visibility and actual permission. Restrict to direct submissions if ambient processing is unavailable. Discard unauthorized content even in direct mode. Adding the bot or making it admin grants no individual consent.

Require explicit, informed, affirmative and revocable individual consent for the applicable chat, content and purpose. Support removal, configurable expiry and revocation. Do not transfer permission across groups. Do not assume an entire thread is eligible because one participant opted in. Background observation remains conditional on applicable Telegram terms.

### Separate state and retention

| State | Purpose and lifetime |
|---|---|
| Working memory | Evidence for a single active turn. Release when complete. |
| Short-term memory | Permitted recent exchanges for continuity. Expire ordinary conversation on a configured schedule. |
| Long-term memory | Select verified educational facts with provenance and correction history. Student claims alone never qualify. |
| Knowledge base | Authorized documents and resources with sources and removal controls. |
| Instructions | Group rules controlled by authorized people. |
| Personality | Tone and teaching style independent of academic authority. |
| Scheduled tasks | Group-specific plans, approval state, timing and cancellation. |

Diagram 4 describes the original three memory layers. Searchable history is bounded by retention. The other four state types are separate from those layers.

## Product goals and proposed order

1. In Telegram, notify the platform administrator of a new group. Proposed default is pending until assignment. Let the teacher establish their identity privately with Start. Confirm which account to assign. Recheck permissions when changing settings.
2. Answer questions naturally, explain teacher materials, recover resources and cite the source message or file when available. Distinguish who said what, planned versus completed lessons and permission versus obligation. Ask for clarification when evidence conflicts.
3. Before each lesson, offer a revision of the last confirmed lesson for that group. Prepare lesson recaps and optional daily subject digests with original links. Initial proactive educational posts require teacher approval. Include key concepts, revision questions, global developments connected to lessons, weekly digests and confirmed event reminders. Scheduled posting needs separate enablement. Define timing, time zone and cancellation per group.
4. Private student capture should work even without a teacher or existing profile. Keep personal notes separate from every group. Decide the first supported input and consent flow. Voice, full lectures, images, forwarded messages and files were discussed. No format commitment yet.

Later candidates include quizzes, spaced repetition, reflection with teacher approval, hybrid retrieval, analytics and authorized HEMIS integration. Separate teacher bots, a multi-agent team and Ollama are outside the pilot design.

## Approved architecture decisions

- Default to Nodira in every group. Allow a group-specific conversational name without changing the shared Telegram account or any other group. Clearing an override restores Nodira.
- Keep the harness model-independent. Use a provider interface for model calls and tool results so Claude, OpenAI or Gemini adapters can be added independently. The first live provider remains open.
- Develop and test locally on the Mac with Docker before server deployment.

## Proposed architecture

One Python application with aiogram, PostgreSQL and a bounded agent loop calling the provider interface. Keep durable state in our application. Rebuild a small authorized context for each turn. This avoids managing a persistent Claude Code process per group and makes the actual model input testable. Tradeoff is explicit history selection and repeated input cost. Provider, framework and storage choices await approval.

Use a group record keyed by Telegram chat ID. Bind all child records and message lookups to group ID, including foreign keys. Scope conversation sessions further by forum topic where present. Use a separate private namespace keyed by user. Never infer group access from shared teacher identity. No global fallback. Keep Markdown note bodies in scoped rows with source references and revision metadata. Store file references under group ownership.

Use transaction-local tenant scope and PostgreSQL row policies for reads and writes with a restricted non-owner runtime role. Deny missing scope. Recheck access when processing jobs and sending results. Separate admin configuration from academic content. No arbitrary SQL or file paths for the model. Limit web queries to public topic terms. Redact secrets before storage, logging or inference.

Start with bounded in-process concurrency, ordered turns per session and durable scheduled jobs. Deduplicate Telegram updates. Track delivery status and flag ambiguous sends for reconciliation. On removal disable pending posts. Measure response latency, model calls, tokens, skipped turns and failures without recording raw conversations.

## Open decisions in order

1. Choose the Telegram consent flow, retention windows, unanswered-question delay and unsolicited cooldown. Decide how to verify sufficient discussion visibility before offering help. A plain name in a message may never reach the bot.
2. How should teachers designate material and correct notes? Can multiple cohorts or teachers share a chat? Which knowledge crosses topics inside one group?
3. Approve the runtime, storage, tool budgets and deployment. Decide what evidence permits automatic note updates and what needs confirmation.
4. Choose private capture formats, digest review interface and pilot success thresholds.

## Implementation sequence after approval

Start with the [execution contract and two-group experiment](HARNESS.md#7-proposed-v1-execution-contract).

- Simulate two groups with identical message IDs and conflicting instructions. Inspect every model input, tool result and outbound target. Repeat concurrently and after restart with a reused database connection.
- Connect two test chats. Verify onboarding, membership changes, actual Telegram delivery under chosen privacy settings, role changes and replay handling.
- Add resource retrieval and teacher corrections. Run the [behavior scenarios](HARNESS.md). Test a slow fetch in A while B answers, timeouts, stale jobs and revoked access.
- Pilot two real groups, then five, then ten. Review incorrect answers, missed questions, unwanted replies, costs and teacher feedback before expansion. Any cross-group disclosure blocks expansion.

## Integrated pilot update

The user authorized implementation without intermediate approvals. See [operating guide](../README.md) for current behavior. The integrated implementation uses a single Python polling process, one SQLite file per group, an owner-filtered private notebook, direct Bot API calls and existing OpenAI/Claude adapters. This supersedes the earlier no-code status. PostgreSQL and aiogram remain proposals. The administrative identity comes from local configuration. Shared context is explicitly submitted with /share. Memory uses expiring conversation entries and indexed teacher sources. Scheduled content is teacher-reviewed.

Test evidence is offline. The earlier user-reported live model output exercised live.py, not the integrated Telegram bot. Telegram delivery, live media and RSS retrieval, optional PDF parsing and Docker runtime need separate verification.
