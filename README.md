# Sanoqchi bot

A self-hosted Telegram group bot that **counts how many people each member has invited** and **deletes ads posted by members**. It never posts ads of its own: the code is open and it runs on your own server.

Many ready-made invite-counter bots push their own advertising into the group. We wrote ours for that reason and are sharing it. It suits any group owner who runs "invite the most people and win a prize" contests or simply wants an ad-free group.

*Sanoqchi* means "the counter" in Uzbek. The bot speaks English by default; set `BOT_LANG=uz` for Uzbek (Latin script). Every message text lives in `texts.py`, so adding another language means copying one block and translating it.

## Features

- **Two ways of inviting are counted:** adding people from contacts ("Add member") and a **personal invite link** issued by the bot (`/my`). People who join through a shared link or the group's public username count as "joined on their own".
- **Hard to cheat:** each person is counted once per season. Leaving and re-joining through someone else's link keeps the original inviter. People who leave are subtracted. Self-invites and bots are ignored.
- **Ads are removed:** links (t.me, websites, links hidden in text, button URLs) and @mentions of **channels, groups and bots**. Mentioning an ordinary person is allowed. Messages from admins are never touched. Ads added by editing a message are caught too.
- **Allow-lists:** your own website and channel can be whitelisted.
- **Seasons:** `/reset yes` restarts the scoreboard from zero. Old records stay in the database, and a backup copy is taken first.
- **The group stays clean:** a command and the bot's reply are deleted after 60 seconds (except the winners announcement). One person can use a command once every 30 seconds.
- **One group only:** the bot works in its own group and leaves any other group it is added to.

## Commands

| Command | What it does | Who |
|---|---|---|
| `/my` (also `/link`) | How many people you have invited, plus your personal invite link | everyone |
| `/top` | Top 10 inviters | everyone |
| `/stats` | Overall group statistics | everyone |
| `/winners` | Announces the top 3 (the message stays in the group) | admins |
| `/reset yes` | New season: scoreboard reset, old one backed up | admins |
| `/help`, `/start` | Short help | everyone |

The original Uzbek command names keep working as aliases, whatever `BOT_LANG` is set to: `/mening` and `/havola` (= `/my`), `/hisob` (= `/stats`), `/golib` (= `/winners`), `/tozalash` (= `/reset`; confirm with `yes` or `ha`) and `/yordam` (= `/help`).

## Getting started

Requires Python 3.10 or newer (tested on 3.14 with aiogram 3.34). On Ubuntu / Debian use `python3` in the commands below and run `sudo apt install python3-venv` first.

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. Get the code and configure it:

```bash
git clone https://github.com/shdr-group/sanoqchi-bot.git && cd sanoqchi-bot
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                               # put your BOT_TOKEN inside
python bot.py
```

3. Add the bot to your group and make it an **admin** with two rights: **Delete messages** and **Invite users**. Without admin rights Telegram does not send it join / leave events or other members' messages.

## Configuration (`.env`)

| Variable | Meaning |
|---|---|
| `BOT_TOKEN` | Token from BotFather (required) |
| `GROUP_ID` | Group ID. If empty, the bot binds to the **first** group it is added to |
| `BOT_LANG` | Language of the bot's messages: `en` (default) or `uz` |
| `ALLOWED_DOMAINS` | Whitelisted domains, comma-separated: `example.uz,example.com` |
| `ALLOWED_USERNAMES` | Whitelisted @usernames, comma-separated, without `@` |
| `DB_PATH` | Database file (default `./data/sanoqchi.db`) |
| `BACKUP_DIR` | Backup folder (default: `backups/` next to the data folder; set it explicitly if you change `DB_PATH`) |

**Important: set `GROUP_ID`.** While it is empty, a stranger who knows your bot's username can add it to their own group before you do and bind it there. You will find the ID in the bot's log: when you add the bot to your group it prints `Bound to group: … (-100…)`. Put that number into `.env` and restart the bot.

## Good to know

- If the bot is **not an admin**, counting does not work at all.
- People who joined **before** the bot was added are not counted.
- A forwarded message is deleted if it contains a link or a channel @mention; a forward without links (for example, a picture from a channel) passes. Join / leave service messages are not deleted.
- Fake or second accounts count as people. Look through the list before announcing a winner. The personal link of someone who has left the group keeps working.
- When a group is upgraded to a supergroup its ID changes. The bot handles this by itself, but update `GROUP_ID` in `.env` too, otherwise it goes back to the old ID on restart.
- If someone floods the group with @mentions until Telegram rate-limits the bot, every @mention it cannot verify during that time is deleted (mentions of ordinary people may be removed temporarily).
- The ad rules are simple (links and @mentions). A determined spammer can still get through with text inside an image, an address split by spaces, or a scheme-less domain in a rare zone.
- The bot stores members' Telegram IDs, names and usernames in its database. Never share the database or the `.env` file.

## Deploying to a server

The `deploy/` folder has examples: a systemd unit (dedicated user, restricted permissions), a nightly backup timer (keeps the last 14 daily copies `daily-YYYY-MM-DD.db` and the last 10 season copies `season-*.db`) and a deploy script:

```bash
DEPLOY_HOST=root@your-server bash deploy/deploy.example.sh
```

The script creates `/srv/sanoqchi/{app,venv,data,backups,.env}`. You write the token into `/srv/sanoqchi/.env` on the server yourself.

## Tests

```bash
python -m unittest -v test_bot
```

## Layout

| File | What |
|---|---|
| `bot.py` | aiogram 3 handlers: commands, membership events, ad check |
| `rules.py` | Pure rules: joined / left, and who invited whom |
| `ads.py` | Pure rules: detecting links and @mentions, allow-list |
| `texts.py` | Every user-facing message, in English and Uzbek |
| `db.py` | SQLite: `member` (current state of every member), `event` (history, never deleted), `invite_link` (personal links), `user`, `deleted_message`, `setting` (group ID, season) |
| `test_bot.py` | Tests for the rules, the database and the texts |
| `deploy/` | Server installation examples |

The rules are pure functions with no Telegram dependency. If you change one, write its test first.

## Contributing

Suggestions and fixes are welcome: open an issue, or fork and send a pull request. `python -m unittest` must pass.

Ideas: support for several groups, more message languages (e.g. Russian), an automatic weekly announcement, warnings and temporary mutes for advertisers.

## License

[MIT](LICENSE) — Copyright (c) 2026 SHDR PARTS.
