"""Sanoqchi bot — counts how many people each member invited to the group and deletes ads.

aiogram 3, SQLite. Settings live in .env:
  BOT_TOKEN=...                  (required)
  GROUP_ID=-100...               (optional; if empty, the bot binds to the first group it is added to)
  ALLOWED_DOMAINS=example.com,...  (optional; links to these sites are not deleted)
  ALLOWED_USERNAMES=channel1     (optional; these @usernames are not deleted)
  BOT_LANG=en                    (optional; language of the bot's messages: en or uz)
  DB_PATH=/srv/sanoqchi/data/sanoqchi.db
  BACKUP_DIR=/srv/sanoqchi/backups
"""
import asyncio
import html
import logging
import os
import time
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramAPIError, TelegramMigrateToChat, TelegramRetryAfter
from aiogram.filters import Command, CommandObject
from aiogram.types import ChatMemberUpdated, Message

import ads
import rules
import texts
from db import Database


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


APP_DIR = Path(__file__).resolve().parent
_load_env(APP_DIR / ".env")

TOKEN = os.environ.get("BOT_TOKEN", "")
DB_PATH = os.environ.get("DB_PATH", str(APP_DIR / "data" / "sanoqchi.db"))
BACKUP_DIR = os.environ.get("BACKUP_DIR", str(Path(DB_PATH).parent.parent / "backups"))
ALLOWED_DOMAINS = {d.strip().lower() for d in os.environ.get("ALLOWED_DOMAINS", "").split(",") if d.strip()}
ALLOWED_USERNAMES = {u.strip().lstrip("@").lower()
                     for u in os.environ.get("ALLOWED_USERNAMES", "").split(",") if u.strip()}
LANG = texts.pick_lang(os.environ.get("BOT_LANG"))

ANONYMOUS_ADMIN = 1087968824   # GroupAnonymousBot
REPLY_LIFETIME = 60            # a command and its reply in the group are deleted after this many seconds
COOLDOWN = 30                  # one person can use a given command in the group once per this many seconds
PRIVATE_COOLDOWN = 3           # minimum seconds between two commands in a private chat

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("sanoqchi")

db = Database(DB_PATH)
router = Router()

_admins: dict[int, tuple[float, set[int]]] = {}
_username_cache: dict[str, bool] = {}
_last_command: dict[tuple[int, str], float] = {}
_bot_id: int = 0
_bot_username: str = ""


# ---------------- helpers ----------------

def tr(key: str, **values) -> str:
    """A user-facing text in the configured language (see texts.py)."""
    return texts.text(LANG, key, **values)


def _full_name(u) -> str:
    return " ".join(x for x in (u.first_name, u.last_name) if x) or (u.username or str(u.id))


def _remember(u) -> None:
    if u and not u.is_bot:
        db.save_user(u.id, _full_name(u), u.username)


def _e(s: str) -> str:
    return html.escape(s or "")


async def admins(bot: Bot, chat_id: int) -> set[int]:
    v = _admins.get(chat_id)
    if v and time.time() - v[0] < 600:
        return v[1]
    try:
        r = await bot.get_chat_administrators(chat_id)
    except TelegramAPIError as x:
        log.warning("could not get the admin list: %s", x)
        return v[1] if v else set()  # errors are not cached
    ids = {a.user.id for a in r}
    _admins[chat_id] = (time.time(), ids)
    return ids


async def is_admin(bot: Bot, m: Message) -> bool:
    if m.sender_chat and m.sender_chat.id == m.chat.id:
        return True  # anonymous admin
    if not m.from_user:
        return False
    return m.from_user.id in await admins(bot, m.chat.id)


async def _delete_later(bot: Bot, chat_id: int, ids: list[int], seconds: int = REPLY_LIFETIME) -> None:
    await asyncio.sleep(seconds)
    for i in ids:
        try:
            await bot.delete_message(chat_id, i)
        except TelegramAPIError:
            pass


async def reply(m: Message, text: str) -> None:
    """Replies; in a group, the command and the reply are deleted after a minute."""
    r = await m.answer(text, disable_web_page_preview=True)
    if m.chat.type != "private":
        asyncio.create_task(_delete_later(m.bot, m.chat.id, [m.message_id, r.message_id]))


def _private_too_fast(m: Message) -> bool:
    """Stops someone from keeping the bot busy by spamming it in a private chat (True — do not reply)."""
    if m.chat.type != "private" or not m.from_user:
        return False
    k = (m.from_user.id, "private")
    now = time.time()
    if now - _last_command.get(k, 0) < PRIVATE_COOLDOWN:
        return True
    if len(_last_command) > 20000:
        _last_command.clear()
    _last_command[k] = now
    return False


def _on_cooldown(m: Message, command: str) -> bool:
    """True — the person has to wait (do not reply, silently delete the command)."""
    if m.chat.type == "private" or not m.from_user:
        return False
    k = (m.from_user.id, command)
    now = time.time()
    if now - _last_command.get(k, 0) < COOLDOWN:
        return True
    _last_command[k] = now
    return False


async def is_own_group(bot: Bot, chat_id: int, title: str) -> bool:
    """The bot works in one group only. It leaves any other group."""
    g = db.group()
    if g is None:
        db.set("group_id", chat_id)
        log.info("Bound to group: %s (%s)", title, chat_id)
        return True
    if g == chat_id:
        return True
    try:
        await bot.get_chat(g)
    except TelegramMigrateToChat as x:
        if x.migrate_to_chat_id == chat_id:
            db.group_migrated(g, chat_id)
            log.info("Group upgraded to a supergroup: %s -> %s", g, chat_id)
            return True
    except TelegramAPIError:
        pass
    log.warning("Foreign group %s (%s) — leaving", title, chat_id)
    try:
        await bot.leave_chat(chat_id)
    except TelegramAPIError:
        pass
    return False


# ---------------- the bot is added to a group ----------------

@router.my_chat_member()
async def bot_status_changed(u: ChatMemberUpdated, bot: Bot) -> None:
    if u.chat.type not in ("group", "supergroup"):
        return
    if rules.is_inside(u.new_chat_member.status, getattr(u.new_chat_member, "is_member", None)):
        if await is_own_group(bot, u.chat.id, u.chat.title or ""):
            _admins.pop(u.chat.id, None)


# ---------------- members joining / leaving ----------------

@router.chat_member()
async def member_changed(u: ChatMemberUpdated, bot: Bot) -> None:
    if u.chat.id != db.group():
        return
    old, new = u.old_chat_member, u.new_chat_member
    if new.status in ("administrator", "creator") or old.status in ("administrator", "creator"):
        _admins.pop(u.chat.id, None)
    kind = rules.change(old.status, getattr(old, "is_member", None),
                        new.status, getattr(new, "is_member", None))
    if kind is None:
        return
    person = new.user
    _remember(person)
    _remember(u.from_user)

    if kind == "left":
        method = "removed" if new.status == "kicked" else "left"
        inviter = db.left(u.chat.id, person.id, method)
        log.info("left: %s (invited by: %s)", person.id, inviter)
        return

    link = u.invite_link
    owner = None
    created_by_bot = False
    if link:
        created_by_bot = bool(link.creator and link.creator.id == _bot_id)
        if created_by_bot:
            owner = db.link_owner(u.chat.id, link.invite_link)
            if owner is None and link.name and link.name.startswith("sanoqchi-"):
                try:
                    owner = int(link.name.split("-", 1)[1])
                except ValueError:
                    owner = None
    inviter, method = rules.who_invited(
        member_id=person.id, member_is_bot=person.is_bot,
        from_id=u.from_user.id, from_is_bot=u.from_user.is_bot,
        has_link=link is not None, link_created_by_bot=created_by_bot, link_owner=owner,
        via_request=bool(getattr(u, "via_join_request", False)))
    if person.is_bot:
        return
    db.joined(u.chat.id, person.id, inviter, method)
    log.info("joined: %s, invited by: %s, method: %s", person.id, inviter, method)


# ---------------- commands ----------------
# English names come first; the Uzbek names are kept as aliases.

@router.message(Command("start", "help", "yordam"))
async def cmd_help(m: Message, bot: Bot) -> None:
    if m.chat.type == "private":
        if not _private_too_fast(m):
            await m.answer(tr("help"))
    elif m.chat.id == db.group() and not await check_for_ad(m, bot):
        if not _on_cooldown(m, "help"):
            await reply(m, tr("help"))


async def _allowed(m: Message, bot: Bot) -> int | None:
    """Returns the group ID, or None (do not reply).
    In the group: an ad hidden in the command is deleted. In a private chat: only group members get a reply."""
    g = db.group()
    if not g or not m.from_user:
        return None
    if m.chat.type == "private":
        if _private_too_fast(m):
            return None
        if not await _is_group_member(bot, g, m.from_user.id):
            await m.answer(tr("members_only"))
            return None
        return g
    if m.chat.id != g:
        return None
    if await check_for_ad(m, bot):
        return None
    return g


async def _is_group_member(bot: Bot, g: int, user_id: int) -> bool:
    try:
        a = await bot.get_chat_member(g, user_id)
    except TelegramAPIError:
        return False
    return rules.is_inside(a.status, getattr(a, "is_member", None))


async def _personal_link(bot: Bot, g: int, user_id: int) -> str | None:
    link = db.get_link(g, user_id)
    if link:
        return link
    try:
        r = await bot.create_chat_invite_link(g, name=f"sanoqchi-{user_id}")
    except TelegramAPIError as x:
        log.warning("could not create an invite link: %s", x)
        return None
    db.save_link(g, user_id, r.invite_link)
    return r.invite_link


@router.message(Command("my", "link", "mening", "havola"))
async def cmd_my(m: Message, bot: Bot) -> None:
    g = await _allowed(m, bot)
    if not g:
        return
    if _on_cooldown(m, "my"):
        await _delete_silently(m)
        return
    u = m.from_user
    _remember(u)
    if m.chat.type != "private" and not await _is_group_member(bot, g, u.id):
        return
    present, left = db.my_count(g, u.id)
    text = tr("my_count", name=_e(_full_name(u)), count=present)
    if left:
        text += tr("my_left", left=left)
    link = await _personal_link(bot, g, u.id)
    if not link:
        await reply(m, text + tr("link_failed"))
        return
    link_text = tr("link_text", link=link)
    if m.chat.type == "private":
        await m.answer(text + "\n\n" + link_text, disable_web_page_preview=True)
        return
    try:
        await bot.send_message(u.id, text + "\n\n" + link_text, disable_web_page_preview=True)
        await reply(m, text + tr("link_sent_dm"))
    except TelegramAPIError:
        await reply(m, text + tr("link_ask_dm", bot=_bot_username))


def _top_text(g: int, n: int, title: str) -> str:
    rows = db.top(g, n)
    if not rows:
        return title + tr("top_empty")
    medals = {0: "🥇", 1: "🥈", 2: "🥉"}
    lines = [title, ""]
    for i, (uid, count) in enumerate(rows):
        lines.append(tr("top_line", place=medals.get(i, f"{i + 1}."), name=_e(db.name(uid)), count=count))
    return "\n".join(lines)


@router.message(Command("top"))
async def cmd_top(m: Message, bot: Bot) -> None:
    g = await _allowed(m, bot)
    if not g:
        return
    if _on_cooldown(m, "top"):
        await _delete_silently(m)
        return
    await reply(m, _top_text(g, 10, tr("top_title")))


@router.message(Command("stats", "hisob"))
async def cmd_stats(m: Message, bot: Bot) -> None:
    g = await _allowed(m, bot)
    if not g:
        return
    if _on_cooldown(m, "stats"):
        await _delete_silently(m)
        return
    await reply(m, tr("stats", season=db.season(), **db.stats(g)))


@router.message(Command("winners", "golib"))
async def cmd_winners(m: Message, bot: Bot) -> None:
    g = db.group()
    if m.chat.id != g:
        return
    if not await is_admin(bot, m):
        await _delete_silently(m)
        return
    await m.answer(_top_text(g, 3, tr("winners_title")))  # the announcement stays in the group


@router.message(Command("reset", "tozalash"))
async def cmd_reset(m: Message, bot: Bot, command: CommandObject) -> None:
    g = db.group()
    if m.chat.id != g:
        return
    if not await is_admin(bot, m):
        await _delete_silently(m)
        return
    if (command.args or "").strip().lower() not in ("yes", "ha"):
        await reply(m, tr("reset_confirm"))
        return
    season, copy = db.new_season(BACKUP_DIR)
    log.info("New season %s, backup: %s", season, copy)
    await m.answer(tr("reset_done", season=season))


async def _delete_silently(m: Message) -> None:
    if m.chat.type == "private":
        return
    try:
        await m.delete()
    except TelegramAPIError:
        pass


# ---------------- ads ----------------

def _entities(m: Message) -> list[dict]:
    out = []
    for e in (m.entities or []) + (m.caption_entities or []):
        out.append({"type": e.type, "offset": e.offset, "length": e.length, "url": e.url})
    return out


async def _username_is_ad(bot: Bot, u: str, group_username: str | None) -> bool:
    k = u.lower()
    if k in ALLOWED_USERNAMES or (group_username and k == group_username.lower()):
        return False
    if k in _username_cache:
        return _username_cache[k]
    chat_type = None
    try:
        c = await bot.get_chat("@" + u)
        chat_type = c.type
    except TelegramRetryAfter:
        # Telegram rate limit (for example, when someone floods the group with @mentions on purpose):
        # an @username that could not be checked is treated as an ad — otherwise this would be a way
        # to switch the filter off. Not cached.
        return True
    except TelegramAPIError:
        chat_type = None  # an ordinary person or a name that does not exist
    result = ads.username_is_ad(u, chat_type)
    if len(_username_cache) > 5000:
        _username_cache.clear()
    _username_cache[k] = result
    return result


async def check_for_ad(m: Message, bot: Bot) -> bool:
    """Deletes the message and returns True if it is an ad."""
    g = db.group()
    if m.chat.type not in ("group", "supergroup"):
        return False
    if m.migrate_to_chat_id or m.migrate_from_chat_id:
        old, new = ((m.chat.id, m.migrate_to_chat_id) if m.migrate_to_chat_id
                    else (m.migrate_from_chat_id, m.chat.id))
        if g == old:
            db.group_migrated(old, new)
            log.info("Group upgraded to a supergroup: %s -> %s", old, new)
        return False
    if g is not None and m.chat.id != g:
        await is_own_group(bot, m.chat.id, m.chat.title or "")
        return False
    if m.is_automatic_forward or await is_admin(bot, m):
        return False
    if m.from_user and m.from_user.id == _bot_id:
        return False
    text = m.text or m.caption or ""
    buttons = []
    if m.reply_markup and getattr(m.reply_markup, "inline_keyboard", None):
        for row in m.reply_markup.inline_keyboard:
            for b in row:
                if b.url:
                    buttons.append(b.url)
    reason, mentions = ads.check(text, _entities(m), buttons, ALLOWED_DOMAINS)
    if not reason:
        if len(mentions) > 5:
            reason = "username"  # more than 5 @mentions in one message — spam
        for u in ([] if reason else mentions):
            if await _username_is_ad(bot, u, m.chat.username):
                reason = "username"
                break
    if not reason:
        return False
    try:
        await m.delete()
    except TelegramAPIError as x:
        log.warning("could not delete: %s", x)
        return False
    uid = m.from_user.id if m.from_user else 0
    db.message_deleted(m.chat.id, uid, reason)
    log.info("ad deleted: user %s, reason %s", uid, reason)
    return True


@router.message()
async def any_message(m: Message, bot: Bot) -> None:
    await check_for_ad(m, bot)


@router.edited_message()
async def edited_message(m: Message, bot: Bot) -> None:
    await check_for_ad(m, bot)


# ---------------- start-up ----------------

async def main() -> None:
    global _bot_id, _bot_username
    if not TOKEN:
        raise SystemExit("BOT_TOKEN is missing from the .env file")
    env_group = os.environ.get("GROUP_ID", "").strip()
    if env_group:
        db.set("group_id", int(env_group))
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    me = await bot.get_me()
    _bot_id = me.id
    _bot_username = me.username or ""
    log.info("Bot started: @%s, group: %s, season: %s, language: %s", me.username, db.group(), db.season(), LANG)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot, allowed_updates=[
        "message", "edited_message", "chat_member", "my_chat_member"])


if __name__ == "__main__":
    asyncio.run(main())
