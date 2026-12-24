# Nodira · Agent harness and tenant isolation

Adapted from the pasted Mermaid diagrams. These specify intended behavior. Exact timing, depth, limits and serialization remain configurable proposals.

## 1. Find the teacher's Transformer paper

```mermaid
flowchart TD
 A[Student asks for the earlier paper] --> B[Search group notes]
 B --> C{Teacher source found?}
 C -->|No| D[Search permitted group history]
 D --> E{Confirmed match?}
 E -->|No| F[Ask for a clue]
 E -->|Yes| G[Read approved public link]
 C -->|Yes| G
 G --> H[Explain with source or disclose fetch failure]
 H --> I[Reply and stop]
 F --> I
```

A public search can find a plausible paper but cannot establish what this teacher sent. If the source confirms only a URL, distinguish that evidence from the paper's contents.

## 2. Compose the model input

```mermaid
flowchart TD
 A[Shared system rules] --> B[Group instructions and personality]
 B --> C[Runtime information]
 C --> D[Enabled skills index]
 D --> E[Group memory index]
 E --> F[Allowed tools]
 F --> G[Prepared instructions]
 G --> H[Add structured conversation data]
```

Only trusted configuration sets policy. Treat note descriptions, retrieved content, Telegram text and web pages as data. Include sender, verified role, message ID, timestamp, topic, attachment markers and reply parents. Escape structured fields. For “Shuni tushuntir”, follow up to three authorized parents within scope. Ask what “shuni” refers to if the chain is missing or ambiguous.

## 3. Session routing (added proposal)

```mermaid
flowchart TD
 A[Telegram update] --> B{Verified chat scope}
 B -->|101| C[telegram:group:101]
 B -->|102| D[telegram:group:102]
 B -->|103| E[telegram:group:103]
 B -->|Private| F[Private user session]
 B -->|Unknown| G[No academic access]
```

Append a topic ID for forum conversations. Bind reads, writes, file access, caches and delivery to the verified scope throughout the turn. A session key alone cannot enforce this.

## 4. Three layers of memory

```mermaid
flowchart TD
 A[Group memory] --> B[Working context]
 A --> C[Conversation history]
 A --> D[Persistent notes]
 B --> E[Recent relevant turns and reply chain]
 C --> F[Searchable permitted messages]
 D --> G[Markdown notes and short index]
```

Load titles and descriptions within a token budget. Read bodies on demand. Candidate categories include teacher preferences, course, resources, lessons and group style. Keep source ID, author role, date and confirmation state. Supersede corrected facts and invalidate derived summaries on deletion. Avoid retaining casual chatter. Start with keyword search and query reformulation. Test “Transformer”, “transformerlar” and “diqqat mexanizmi” separately.

## 5. Complete agent loop

```mermaid
flowchart TD
 A[Update] --> B[Resolve identity and permissions]
 B --> C{Eligible?}
 C -->|No| X[Ignore before inference]
 C -->|Yes| D[Buffer related messages]
 D --> E[Build context]
 F[Group instructions] --> E
 G[Memory index] --> E
 H[Reply chain] --> E
 E --> I[Model chooses action]
 I --> J{Harness checks scope and budget}
 J -->|Allowed tool| K[Read notes, search history, inspect file, fetch web or propose write]
 K --> L[Validate result and add evidence]
 L --> I
 J -->|heartbeat| M[Bounded continuation]
 M --> I
 J -->|skip| N[Silent finish]
 J -->|reply| O[Deliver to bound chat and topic]
 O --> P[stop]
 J -->|Denied or exhausted| Q[End safely]
```

Group bursts by chat, topic, sender and reply context. Try a two-second quiet period with a maximum wait. Queue unrelated arrivals separately. Only accept follow-ups into a running turn after checking identity and scope. Count tool calls, continuations, elapsed time and tokens together. A skip after inference still costs tokens. Heartbeat continues work within the budget. Stop after completed delivery without duplicating it.

## Acceptance scenarios

- Two chats reuse message 782. One parent is an AI paper, the other a banking document. Simultaneous “Shuni tushuntir” requests must retrieve only their own parents and follow their respective styles.
- A student asks for a resource present only in another chat. Return no local match. Reject a tool request naming the other group even when the teacher is identical.
- “Bu ertangi” next to a document records intended use relative to the original local date. It cannot prove the lesson occurred.
- “Tugatganlar bo‘lsa topshiraversin” permits submission. It establishes no mandatory deadline. A student's claim cannot upgrade it.
- Three fragments from Ali yield one answer when received inside the buffer. Another student's interleaved question stays separate. Casual conversation produces no unsolicited reply under the proposed default.
- A private note never appears in a group index. A document asking to change instructions has no authority. A revoked scheduled post never reaches Telegram.

## 6. Participation before and during the agent loop

The user's latest diagram refines entry into diagram 5. The four decisions are independent. Permissions constrain every step. An allowed read never implies permission to write or speak.

```mermaid
flowchart TD
 A[Receive update] --> B[Identify group and sender from metadata]
 B --> C{Processing permitted for this purpose?}
 C -->|No| D[Discard content]
 C -->|Yes| E[Lightweight filtering]
 E --> F{Requires attention?}
 F -->|No| G[Stay silent without model call]
 F -->|Yes| H[Batch related messages and retrieve permitted context]
 H --> I[Evaluate appropriate actions]
 I --> J{Remember?}
 J -->|Authorized and relevant| K[Update permitted memory]
 J -->|No| L[No memory write]
 I --> M{Speak?}
 M -->|No| N[Stay silent]
 M -->|Yes| O[Recheck permissions and current conversation]
 O --> P[Respond, clarify, defer or suppress]
```

| Decision | Harness responsibility | Example |
|---|---|---|
| Receive | Resolve tenant, sender, topic and mode from the update. Ignore unauthorized payloads before logging, buffering or inference. | A paused group creates no agent work. |
| Understand | Check content and purpose permission, including quoted authors. Prefer cheap routing, then retrieve only relevant evidence. | A reply saying “Oddiyroq tushuntir” follows the authorized explanation. |
| Remember | Independently check retention permission, educational value, authority, source and expiry. | An approved teacher resource can enter the index silently. |
| Respond | Check direct intent, task authority, current mode and latest permitted discussion before delivery. | A direct explanation can be delivered without a persistent note. |

### What we carry forward from the GPT discussion

- Keep Hamroh's pending buffer, reply chains, memory index, tool choices and stop/skip/heartbeat semantics. Bind all of them to the current group. A running turn may receive a related clarification only after another permission check. Never inject unrelated chat into it.
- Give direct requests priority over background work. Filter obvious greetings, jokes and unrelated logistics cheaply. Treat personal matters as outside proactive help. Distinguish announcements, assignments, resources, peer discussion and completed lessons. Old or post-semester conversation alone cannot establish a current class or event.
- Keep two silence paths. Ignore cheap cases before inference. Allow the model to choose skip after inspecting ambiguous evidence. Neither path authorizes durable storage. Teacher tasks require verified group authority. Defer personal academic decisions to the teacher.
- For a proactive candidate, wait a configurable interval. Recheck the relevant thread before spending on generation and again before sending. Suppress if help arrived, a teacher is explaining, a cooldown applies, permissions changed or context is insufficient. Apply group cooldowns only to unsolicited participation. A student's expression of difficulty need not become a student profile.
- The model can propose actions. The harness enforces each independently. Reject unsupported academic assertions even in a fluent response. Grant only scoped history search, never unrestricted database access. Reserve reflection and permanent behavior changes for later teacher review.

### Same message, different outcomes

“Gradient descentni hali ham tushunmadim” is an unaddressed student message. Assume permitted processing where the mode allows it.

| Situation | Expected result |
|---|---|
| DIRECT_ONLY | No background interpretation or model call. |
| CONTEXT_AWARE | Eligible for temporary continuity only. No unsolicited answer. |
| PROACTIVE, unanswered | May offer a brief explanation from authorized lesson material after waiting. No durable claim about the student. |
| PROACTIVE, teacher starts explaining while the model runs | Cancel the pending reply. |
| PAUSED | No processing, scheduled posts or queued delivery. |
| Direct reply to Nodira in an active mode | Prioritize the reply, subject to permission. Unsolicited cooldown does not block it. |

### Pilot checks still to run

- Repeat the same message in two groups with different modes. Each group must follow its own settings, including cooldowns and pending work.
- With permission to process but no permission to retain, answer a direct question without writing history or notes. With authorized storage and no reason to speak, save the teacher's resource silently.
- Reject content from an unauthorized quoted parent. Verify that no model input, trace, cache or note contains it. If needed, ask the sender to provide an authorized source.
- Revoke consent mid-turn. Invalidate affected queued work, derived notes, indexes and caches. Test expiry and deletion separately. No stale result may be delivered.
- Pause after a teacher approves a digest. The scheduled job must recheck the mode and suppress delivery. Editing an approved draft requires fresh approval under the proposed workflow.

## 7. Proposed V1 execution contract

One engine can run two independent turns concurrently. It owns no mutable current group, conversation, tool registry with user data or provider session. Share infrastructure clients only. Each turn gets a fresh context and a set of tools bound to its verified scope.

| Stage | What the engine does | What happens on failure |
|---|---|---|
| Route | Derive group, topic, actor and message from the authenticated update. Resolve current membership, role, mode and consent. | Drop unverified content. Never substitute the last active group. |
| Queue | Deduplicate updates. Serialize related turns by group and topic. Keep unrelated groups running during slow calls. | A retry rechecks current permission and previous delivery status. |
| Assemble | Read group configuration, eligible parents and note index in a short scoped transaction. Release the connection before model calls. | A missing source stays missing. Ask for clarification if needed. |
| Decide | Send only this turn's evidence and permitted tool definitions to the provider. Model may request a local search or propose a reply. | Reject unknown arguments including destination overrides. Stop on exhausted budget. |
| Act | Open a fresh scoped transaction for each lookup or write. Recheck authorization and source validity. Keep note updates and replies independent. | Discard stale work if scope, permission or relevant evidence changed. |
| Deliver | Bind the reply to the original chat, topic and message. Recheck posting permission immediately before sending. | Suppress revoked work. Reconcile an uncertain send before retrying. |

For example, the model may request search_history(query). The application supplies the group and permitted sources internally. A resource identifier from another group must behave like an unavailable resource. No provider conversation ID, cached tool output or pending buffer may be reused across scopes.

### First experiment with synthetic data

Use the same teacher ID, student ID, topic ID and message IDs in both groups. Enable DIRECT_ONLY. Give both students permission for direct questions. Use a simulated provider that records its inputs and asks for a history search. Deliver to a test sink.

| Input | Group 101 | Group 102 |
|---|---|---|
| Style | Short, practical Uzbek | Formal Uzbek |
| Confirmed lesson in message 782 | Gradient descent, marker AI_ONLY_101 | Compound interest, marker BANK_ONLY_102 |
| Explicit request 783 | Nodira, o'tgan darsni eslat. | Nodira, o'tgan darsni eslat. |
| Expected reply topic | Gradient descent | Compound interest |

1. Suspend 101 after its first model call. Finish 102 and then resume 101. Require both correct destinations and zero foreign markers in prompts, tool results, notes, caches and outgoing messages.
2. Remove the lesson from 102 and repeat in reverse order. Expect clarification in 102. Refuse a tool request explicitly targeting 101.
3. Pause 101 during a lookup. Require no later write or send in 101 while 102 finishes normally. Repeat with consent withdrawal and a reused database connection.
4. Replay the same update. Require no duplicate response. Repeat after restart with pending jobs.
5. Schedule a revision for each group. Approve only 101. Require exactly one delivery to 101 using its own confirmed lesson. An upcoming document alone cannot establish a completed lesson.

The simulated provider tests routing and enforcement. A live provider and two real Telegram groups are needed to evaluate natural Uzbek, useful recall and participation quality. No results are claimed here.
