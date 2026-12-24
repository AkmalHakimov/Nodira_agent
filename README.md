# Nodira · Telegram pilot

One Telegram account, a shared Python process and a separate SQLite database per group. The pilot targets ten university groups. Start with synthetic material in two private test groups.

## Start on a Mac

1. In Telegram open [@BotFather](https://t.me/BotFather), use `/newbot`, choose Nodira and an available username ending in bot. Use a dedicated token. Leave group privacy enabled for the initial trial.
2. Open the local `.env` beside `bot.py`. On a new machine copy `.env.example` once. Preserve your existing OpenAI key. Fill in `TELEGRAM_BOT_TOKEN`. Keep all credentials out of chats, screenshots and repositories.
3. If you know your numeric Telegram ID, set `NODIRA_ADMIN_ID`. Otherwise run `python3 bot.py` with this field blank, send `/id` privately to your new bot and copy the returned number into that field. Stop with Ctrl+C and restart. This lookup mode only responds to private ID requests. It never assigns privileges to the first visitor.
4. Run one polling process from the project directory. Python 3.11+ is required. For optional PDF support install the dependency in a virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python bot.py
```

Without PDF support simply run `python3 bot.py`. Alternatively use `docker compose up --build`. Local data is in `data/`. Do not run Docker and a local copy together. Keep the machine awake and online for scheduled delivery. The bot refuses to replace an existing webhook.

## Connect a class

- You and the teacher each send the bot a private `/start`. The teacher shares their numeric ID with you. The group owner adds Nodira. Posting permission is sufficient for the direct pilot. In a group that already contains the bot, use `/help@YourBotUsername` to trigger discovery.
- The administrator receives the chat ID and privately sends a command like `/bind -100123456789 784521 BuxDU | 1-1KIDT-23 | Sun’iy intellekt`. Verify the actual teacher identity and group before binding. The academic label is independent of Telegram's title. One teacher per chat.
- The teacher opens the private setup button, reads the consent notice and chooses a setting. `/groups` changes the active private teaching group. Teacher commands sent privately target that group's main topic. For a forum topic, issue commands in the topic itself.
- Students tap the group consent button or send `/consent`. They can choose a direct answer without chat history, five minutes of continuity, or five minutes plus explicitly shared discussion. Consent is individual in each group. Group `/forget` withdraws consent and clears temporary context. For teachers it also clears their lessons, materials, reminders and pending posts. Private `/forget` clears personal notes separately.
- Under Telegram privacy mode use `/ask@YourBotUsername` or reply to a bot message. Bare names and ordinary messages may never reach the bot. Do not grant extra admin permissions to get around consent.

## Try two groups

In group A send `/lesson Gradient Descent` as teacher. In B send `/lesson Murakkab foiz`. As a consenting student ask both `/ask O‘tgan darsda nima o‘tdik?`. Reply to each response with “Oddiyroq tushuntiring”. Check accuracy, style and whether either answer refers to the other class.

| Action | Telegram interaction |
|---|---|
| Confirm completed lesson | `/lesson Mavzu va dars tafsilotlari` |
| Save future material or a link | `/material Bu ertangi` in the caption or `/material Title https://...` |
| Confirm an announcement | `/announce Tugatganlar bo‘lsa topshiraversin` |
| Delete a source | `/remove 123` with the signed source number in the same topic |
| Change the group voice | `/name Nodira`, `/style Qisqa va samimiy`, `/instructions Python misollaridan foydalaning` |
| Request a private preview | `/revision`, `/recap`, `/quiz`, `/digest` or private teacher buttons |
| Choose an arXiv feed | `/feed ai`, or ml, economics, finance, math, programming |
| Schedule before Monday class | `/plan revision 1 08:30` sets the posting time, not the lesson start |
| Daily or weekly digest | `/plan digest 0 07:00` or `/plan digest 5 17:00` |
| One-time reminder | `/remind 2027-01-20 09:00 Seminar` with a future local date |
| Manage schedules | `/plans`, `/unplan 2`, private `/drafts`, `/edit 1 corrected text` |
| Change participation | `/mode DIRECT_ONLY`, CONTEXT_AWARE, PROACTIVE or PAUSED |

Use Tashkent time. Zero means daily. Monday is 1, Sunday is 7. A timer prepares a draft within the preceding hour. Check the preview's group and topic and approve or cancel privately. Editing creates a new draft requiring fresh approval. No automatic approval. A post expires 30 minutes after its target. A changed lesson, permission or group setting can invalidate pending posts. The scheduler avoids retrying uncertain delivery. Inspect the group manually before rescheduling. Removing a plan invalidates pending drafts in that group.

In CONTEXT_AWARE, users who opted into shared context can send `/share` followed by a relevant statement. In PROACTIVE, a shared question can trigger help after 40 seconds if there is classroom evidence and no intervening visible discussion. Default cooldown is 900 seconds. Configure with `/timing 40 900`. Ordinary chat text stays out of the model. PAUSED blocks academic processing and posting. Privacy and setup controls remain available.

## Personal study notebook

Anyone can start privately without joining a group. Accept the private note notice. Use `/save text` or attach a file with `/save` as its caption. Use `/notes keyword`, `/read 1`, `/explain 1 question`, `/test 1`, `/delete 1` or `/forget`. Only the owner can retrieve a note. Explanation and test requests send up to the first 8,000 characters to the configured provider. Use `/media` and the one-use consent button before sending your own photo or short voice note to OpenAI. Ensure permission from everyone recorded. Maximum five minutes and 4 MB. No background recording.

Teacher and private files support UTF-8 TXT, MD, CSV, PY, notebook source, DOCX, PPTX and optionally text PDFs. Inputs are limited to 4 MB, 100,000 characters and 40 PDF pages. No uploaded code runs. Links are stored as submitted. Digests use public arXiv feeds, not unrestricted browsing.

## Verification and limits

```sh
python3 -m unittest -v
python3 demo.py
python3 live.py
```

The first two commands are offline. The third sends synthetic prompts to a billable provider without Telegram. OpenAI is the default. For Claude use NODIRA_PROVIDER=claude and ANTHROPIC_API_KEY. NODIRA_MODEL optionally overrides the selected provider's model. The standalone demo and live.py use the original small experiment. The real bot runs through bot.py and the integration tests in test_pilot.py.

This is a local pilot. SQLite files are plaintext. Restrict access and use encrypted storage. Consent scope does not cover ambient scraping. Deletion affects local records, not Telegram posts or previously sent requests. Active network sends cannot be recalled. Group removal pauses the stored room. The administrator can reset an active group with `/reset CHAT_ID` and confirmation. Use a fresh group for a new cohort.

Polling deduplicates recent update IDs. Buffered turns are held in RAM and can be lost at restart. There is no distributed queue, guaranteed delivery, automatic retry of failed drafts, full chat archive, vector retrieval, HEMIS integration or scaling validation beyond simulated groups. Check provider, Telegram and institutional privacy requirements before introducing real student data.

Read [the brief](docs/TZ.md), [harness design](docs/HARNESS.md) and [research notes](docs/REFERENCES.md).
