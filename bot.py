"""Sanoqchi bot — guruhga kim nechta odam qo'shganini sanaydi, reklamani o'chiradi.

aiogram 3, SQLite. Sozlamalar .env da:
  BOT_TOKEN=...            (majburiy)
  GROUP_ID=-100...         (ixtiyoriy; bo'lmasa bot qo'shilgan birinchi guruhga bog'lanadi)
  OQ_DOMENLAR=example.uz,...  (ixtiyoriy; bu saytlar havolasi o'chirilmaydi)
  OQ_USERNAMELAR=kanal1    (ixtiyoriy; bu @nomlar o'chirilmaydi)
  BAZA=/srv/sanoqchi/data/sanoqchi.db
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

import qoidalar
import reklama
from db import Baza


def _env_yukla(yol: Path) -> None:
    if not yol.exists():
        return
    for qator in yol.read_text(encoding="utf-8").splitlines():
        qator = qator.strip()
        if qator and not qator.startswith("#") and "=" in qator:
            k, v = qator.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


PAPKA = Path(__file__).resolve().parent
_env_yukla(PAPKA / ".env")

TOKEN = os.environ.get("BOT_TOKEN", "")
BAZA_YOL = os.environ.get("BAZA", str(PAPKA / "data" / "sanoqchi.db"))
ZAXIRA_PAPKA = os.environ.get("ZAXIRA", str(Path(BAZA_YOL).parent.parent / "zaxira"))
OQ_DOMENLAR = {d.strip().lower() for d in os.environ.get("OQ_DOMENLAR", "").split(",") if d.strip()}
OQ_USERNAMELAR = {u.strip().lstrip("@").lower() for u in os.environ.get("OQ_USERNAMELAR", "").split(",") if u.strip()}

ANONIM_ADMIN = 1087968824   # GroupAnonymousBot
JAVOB_UMRI = 60             # guruhdagi buyruq va javob shuncha soniyadan keyin o'chadi
KUTISH = 30                 # bir odam buyruqni shuncha soniyada bir marta ishlata oladi
SHAXSIY_KUTISH = 3          # shaxsiy chatda ikki buyruq orasidagi eng kam vaqt (soniya)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("sanoqchi")

db = Baza(BAZA_YOL)
router = Router()

_adminlar: dict[int, tuple[float, set[int]]] = {}
_username_kesh: dict[str, bool] = {}
_oxirgi_buyruq: dict[tuple[int, str], float] = {}
_bot_id: int = 0
_bot_username: str = ""


# ---------------- yordamchilar ----------------

def _ism(u) -> str:
    return " ".join(x for x in (u.first_name, u.last_name) if x) or (u.username or str(u.id))


def _eslab_qol(u) -> None:
    if u and not u.is_bot:
        db.odam(u.id, _ism(u), u.username)


def _e(s: str) -> str:
    return html.escape(s or "")


async def adminlar(bot: Bot, chat_id: int) -> set[int]:
    v = _adminlar.get(chat_id)
    if v and time.time() - v[0] < 600:
        return v[1]
    try:
        r = await bot.get_chat_administrators(chat_id)
    except TelegramAPIError as x:
        log.warning("adminlar ro'yxati olinmadi: %s", x)
        return v[1] if v else set()  # xato keshlanmaydi
    ids = {a.user.id for a in r}
    _adminlar[chat_id] = (time.time(), ids)
    return ids


async def adminmi(bot: Bot, m: Message) -> bool:
    if m.sender_chat and m.sender_chat.id == m.chat.id:
        return True  # anonim admin
    if not m.from_user:
        return False
    return m.from_user.id in await adminlar(bot, m.chat.id)


async def _keyin_ochir(bot: Bot, chat_id: int, ids: list[int], soniya: int = JAVOB_UMRI) -> None:
    await asyncio.sleep(soniya)
    for i in ids:
        try:
            await bot.delete_message(chat_id, i)
        except TelegramAPIError:
            pass


async def javob(m: Message, matn: str) -> None:
    """Guruhda javob beradi va buyruq bilan javobni bir daqiqadan keyin o'chiradi."""
    j = await m.answer(matn, disable_web_page_preview=True)
    if m.chat.type != "private":
        asyncio.create_task(_keyin_ochir(m.bot, m.chat.id, [m.message_id, j.message_id]))


def _shaxsiy_tez(m: Message) -> bool:
    """Shaxsiy chatda ketma-ket yozib botni band qilishga yo'l qo'ymaydi (True — javob bermaymiz)."""
    if m.chat.type != "private" or not m.from_user:
        return False
    k = (m.from_user.id, "shaxsiy")
    hozir = time.time()
    if hozir - _oxirgi_buyruq.get(k, 0) < SHAXSIY_KUTISH:
        return True
    if len(_oxirgi_buyruq) > 20000:
        _oxirgi_buyruq.clear()
    _oxirgi_buyruq[k] = hozir
    return False


def _shoshilmasin(m: Message, buyruq: str) -> bool:
    """True — kutish kerak (javob bermaymiz, buyruqni jim o'chiramiz)."""
    if m.chat.type == "private" or not m.from_user:
        return False
    k = (m.from_user.id, buyruq)
    hozir = time.time()
    if hozir - _oxirgi_buyruq.get(k, 0) < KUTISH:
        return True
    _oxirgi_buyruq[k] = hozir
    return False


async def guruhga_tegishli(bot: Bot, chat_id: int, nomi: str) -> bool:
    """Bot faqat bitta guruhda ishlaydi. Begona guruhdan chiqib ketadi."""
    g = db.guruh()
    if g is None:
        db.qoy("guruh_id", chat_id)
        log.info("Guruhga bog'landi: %s (%s)", nomi, chat_id)
        return True
    if g == chat_id:
        return True
    try:
        await bot.get_chat(g)
    except TelegramMigrateToChat as x:
        if x.migrate_to_chat_id == chat_id:
            db.guruh_kochdi(g, chat_id)
            log.info("Guruh supergruppaga aylandi: %s -> %s", g, chat_id)
            return True
    except TelegramAPIError:
        pass
    log.warning("Begona guruh %s (%s) — chiqib ketyapman", nomi, chat_id)
    try:
        await bot.leave_chat(chat_id)
    except TelegramAPIError:
        pass
    return False


# ---------------- bot guruhga qo'shilganda ----------------

@router.my_chat_member()
async def bot_holati(u: ChatMemberUpdated, bot: Bot) -> None:
    if u.chat.type not in ("group", "supergroup"):
        return
    if qoidalar.ichidami(u.new_chat_member.status, getattr(u.new_chat_member, "is_member", None)):
        if await guruhga_tegishli(bot, u.chat.id, u.chat.title or ""):
            _adminlar.pop(u.chat.id, None)


# ---------------- a'zolar kirishi / chiqishi ----------------

@router.chat_member()
async def azo_ozgardi(u: ChatMemberUpdated, bot: Bot) -> None:
    if u.chat.id != db.guruh():
        return
    eski, yangi = u.old_chat_member, u.new_chat_member
    if yangi.status in ("administrator", "creator") or eski.status in ("administrator", "creator"):
        _adminlar.pop(u.chat.id, None)
    tur = qoidalar.ozgarish(eski.status, getattr(eski, "is_member", None),
                            yangi.status, getattr(yangi, "is_member", None))
    if tur is None:
        return
    odam = yangi.user
    _eslab_qol(odam)
    _eslab_qol(u.from_user)

    if tur == "chiqdi":
        usul = "chiqarildi" if yangi.status == "kicked" else "chiqdi"
        inviter = db.chiqdi(u.chat.id, odam.id, usul)
        log.info("chiqdi: %s (qo'shgan: %s)", odam.id, inviter)
        return

    havola = u.invite_link
    egasi = None
    bot_yaratgan = False
    if havola:
        bot_yaratgan = bool(havola.creator and havola.creator.id == _bot_id)
        if bot_yaratgan:
            egasi = db.havola_egasi(u.chat.id, havola.invite_link)
            if egasi is None and havola.name and havola.name.startswith("sanoqchi-"):
                try:
                    egasi = int(havola.name.split("-", 1)[1])
                except ValueError:
                    egasi = None
    inviter, usul = qoidalar.kim_qoshdi(
        member_id=odam.id, member_is_bot=odam.is_bot,
        from_id=u.from_user.id, from_is_bot=u.from_user.is_bot,
        havola_bormi=havola is not None, havola_bot_yaratganmi=bot_yaratgan, havola_egasi=egasi,
        sorov_orqali=bool(getattr(u, "via_join_request", False)))
    if odam.is_bot:
        return
    db.kirdi(u.chat.id, odam.id, inviter, usul)
    log.info("kirdi: %s, qo'shgan: %s, usul: %s", odam.id, inviter, usul)


# ---------------- buyruqlar ----------------

YORDAM = (
    "<b>Sanoqchi bot</b> — guruhga kim nechta odam qo'shganini sanaydi.\n\n"
    "/mening — siz nechta odam qo'shgansiz va shaxsiy taklif havolangiz\n"
    "/top — eng ko'p odam qo'shgan 10 kishi\n"
    "/hisob — guruh bo'yicha umumiy hisob\n"
    "/golib — g'oliblarni e'lon qilish (faqat admin)\n"
    "/tozalash — hisobni noldan boshlash (faqat admin)\n\n"
    "Odam qo'shishning 2 yo'li: guruhga kontaktlardan «Add» qilish yoki "
    "/mening bergan shaxsiy havolani yuborish. Chiqib ketgan odam hisobdan ayiriladi."
)


@router.message(Command("start", "yordam", "help"))
async def boshlash(m: Message, bot: Bot) -> None:
    if m.chat.type == "private":
        if not _shaxsiy_tez(m):
            await m.answer(YORDAM)
    elif m.chat.id == db.guruh() and not await reklamani_tekshir(m, bot):
        if not _shoshilmasin(m, "yordam"):
            await javob(m, YORDAM)


async def _ruxsat(m: Message, bot: Bot) -> int | None:
    """Guruh ID'sini qaytaradi yoki None (javob bermaymiz).
    Guruhda: buyruqdagi reklama o'chiriladi. Shaxsiy chatda: faqat guruh a'zolariga javob."""
    g = db.guruh()
    if not g or not m.from_user:
        return None
    if m.chat.type == "private":
        if _shaxsiy_tez(m):
            return None
        if not await _guruh_azosimi(bot, g, m.from_user.id):
            await m.answer("Bu bot faqat guruh a'zolari uchun.")
            return None
        return g
    if m.chat.id != g:
        return None
    if await reklamani_tekshir(m, bot):
        return None
    return g


async def _guruh_azosimi(bot: Bot, g: int, user_id: int) -> bool:
    try:
        a = await bot.get_chat_member(g, user_id)
    except TelegramAPIError:
        return False
    return qoidalar.ichidami(a.status, getattr(a, "is_member", None))


async def _shaxsiy_havola(bot: Bot, g: int, user_id: int) -> str | None:
    h = db.havola_ol(g, user_id)
    if h:
        return h
    try:
        r = await bot.create_chat_invite_link(g, name=f"sanoqchi-{user_id}")
    except TelegramAPIError as x:
        log.warning("havola yaratilmadi: %s", x)
        return None
    db.havola_saqla(g, user_id, r.invite_link)
    return r.invite_link


@router.message(Command("mening", "havola"))
async def mening(m: Message, bot: Bot) -> None:
    g = await _ruxsat(m, bot)
    if not g:
        return
    if _shoshilmasin(m, "mening"):
        await _jim_ochir(m)
        return
    u = m.from_user
    _eslab_qol(u)
    if m.chat.type != "private" and not await _guruh_azosimi(bot, g, u.id):
        return
    turibdi, chiqqan = db.mening(g, u.id)
    matn = f"<b>{_e(_ism(u))}</b>, siz qo'shgan odamlar: <b>{turibdi}</b> ta"
    if chiqqan:
        matn += f"\n(yana {chiqqan} kishi qo'shilib, keyin chiqib ketgan — hisobga kirmaydi)"
    h = await _shaxsiy_havola(bot, g, u.id)
    if not h:
        await javob(m, matn + "\n\nShaxsiy havola yaratib bo'lmadi: botga «Foydalanuvchilarni taklif qilish» huquqini bering.")
        return
    havola_matn = (f"Shaxsiy taklif havolangiz:\n{h}\n"
                   "Shu havola orqali kirgan har bir yangi odam sizga yoziladi.")
    if m.chat.type == "private":
        await m.answer(matn + "\n\n" + havola_matn, disable_web_page_preview=True)
        return
    try:
        await bot.send_message(u.id, matn + "\n\n" + havola_matn, disable_web_page_preview=True)
        await javob(m, matn + "\n\nShaxsiy havolangizni botning shaxsiy chatiga yubordim.")
    except TelegramAPIError:
        await javob(m, matn + f"\n\nShaxsiy havola olish uchun botga shaxsiy yozing: @{_bot_username} → /mening")


def _top_matn(g: int, n: int, sarlavha: str) -> str:
    qatorlar = db.top(g, n)
    if not qatorlar:
        return sarlavha + "\n\nHozircha hech kim odam qo'shmagan."
    belgi = {0: "🥇", 1: "🥈", 2: "🥉"}
    satr = [sarlavha, ""]
    for i, (uid, k) in enumerate(qatorlar):
        satr.append(f"{belgi.get(i, f'{i + 1}.')} {_e(db.ism(uid))} — <b>{k}</b> ta")
    return "\n".join(satr)


@router.message(Command("top"))
async def top(m: Message, bot: Bot) -> None:
    g = await _ruxsat(m, bot)
    if not g:
        return
    if _shoshilmasin(m, "top"):
        await _jim_ochir(m)
        return
    await javob(m, _top_matn(g, 10, "<b>Eng ko'p odam qo'shganlar</b>"))


@router.message(Command("hisob"))
async def hisob(m: Message, bot: Bot) -> None:
    g = await _ruxsat(m, bot)
    if not g:
        return
    if _shoshilmasin(m, "hisob"):
        await _jim_ochir(m)
        return
    s = db.umumiy(g)
    await javob(m, (
        f"<b>Guruh hisobi</b> ({db.mavsum()}-mavsum)\n\n"
        f"Hozir guruhda turgan yangi a'zolar: <b>{s['turibdi']}</b>\n"
        f"  • kimdir qo'shgan: {s['qoshilgan']}\n"
        f"  • o'zi kirgan: {s['ozi']}\n"
        f"Kirib, keyin chiqib ketganlar: {s['chiqqan']}\n"
        f"Odam qo'shganlar soni: {s['qoshuvchilar']} kishi"))


@router.message(Command("golib"))
async def golib(m: Message, bot: Bot) -> None:
    g = db.guruh()
    if m.chat.id != g:
        return
    if not await adminmi(bot, m):
        await _jim_ochir(m)
        return
    await m.answer(_top_matn(g, 3, "🏆 <b>G'oliblar</b>"))  # e'lon guruhda qoladi


@router.message(Command("tozalash"))
async def tozalash(m: Message, bot: Bot, command: CommandObject) -> None:
    g = db.guruh()
    if m.chat.id != g:
        return
    if not await adminmi(bot, m):
        await _jim_ochir(m)
        return
    if (command.args or "").strip().lower() != "ha":
        await javob(m, "Hisob noldan boshlanadi (eski hisob zaxirada saqlanadi).\n"
                       "Tasdiqlash uchun yozing: <code>/tozalash ha</code>")
        return
    yangi, nusxa = db.yangi_mavsum(ZAXIRA_PAPKA)
    log.info("Yangi mavsum %s, zaxira: %s", yangi, nusxa)
    await m.answer(f"Hisob noldan boshlandi ({yangi}-mavsum). Oldingi natijalar zaxirada saqlandi.")


async def _jim_ochir(m: Message) -> None:
    if m.chat.type == "private":
        return
    try:
        await m.delete()
    except TelegramAPIError:
        pass


# ---------------- reklama ----------------

def _entitylar(m: Message) -> list[dict]:
    out = []
    for e in (m.entities or []) + (m.caption_entities or []):
        out.append({"type": e.type, "offset": e.offset, "length": e.length, "url": e.url})
    return out


async def _username_reklamami(bot: Bot, u: str, guruh_username: str | None) -> bool:
    k = u.lower()
    if k in OQ_USERNAMELAR or (guruh_username and k == guruh_username.lower()):
        return False
    if k in _username_kesh:
        return _username_kesh[k]
    turi = None
    try:
        c = await bot.get_chat("@" + u)
        turi = c.type
    except TelegramRetryAfter:
        # Telegram cheklovi (masalan, @nomlar bilan ataylab to'ldirishganda): tekshirib bo'lmagan
        # @nom reklama deb olinadi — aks holda filtrni shu yo'l bilan o'chirib qo'yish mumkin. Keshlanmaydi.
        return True
    except TelegramAPIError:
        turi = None  # oddiy odam yoki yo'q nom
    natija = reklama.username_reklamami(u, turi)
    if len(_username_kesh) > 5000:
        _username_kesh.clear()
    _username_kesh[k] = natija
    return natija


async def reklamani_tekshir(m: Message, bot: Bot) -> bool:
    """Reklama bo'lsa o'chiradi va True qaytaradi."""
    g = db.guruh()
    if m.chat.type not in ("group", "supergroup"):
        return False
    if m.migrate_to_chat_id or m.migrate_from_chat_id:
        eski, yangi = ((m.chat.id, m.migrate_to_chat_id) if m.migrate_to_chat_id
                       else (m.migrate_from_chat_id, m.chat.id))
        if g == eski:
            db.guruh_kochdi(eski, yangi)
            log.info("Guruh supergruppaga aylandi: %s -> %s", eski, yangi)
        return False
    if g is not None and m.chat.id != g:
        await guruhga_tegishli(bot, m.chat.id, m.chat.title or "")
        return False
    if m.is_automatic_forward or await adminmi(bot, m):
        return False
    if m.from_user and m.from_user.id == _bot_id:
        return False
    matn = m.text or m.caption or ""
    tugmalar = []
    if m.reply_markup and getattr(m.reply_markup, "inline_keyboard", None):
        for qator in m.reply_markup.inline_keyboard:
            for t in qator:
                if t.url:
                    tugmalar.append(t.url)
    sabab, mentionlar = reklama.tekshir(matn, _entitylar(m), tugmalar, OQ_DOMENLAR)
    if not sabab:
        if len(mentionlar) > 5:
            sabab = "username"  # bitta xabarda 5 dan ortiq @nom — spam
        for u in ([] if sabab else mentionlar):
            if await _username_reklamami(bot, u, m.chat.username):
                sabab = "username"
                break
    if not sabab:
        return False
    try:
        await m.delete()
    except TelegramAPIError as x:
        log.warning("o'chirib bo'lmadi: %s", x)
        return False
    uid = m.from_user.id if m.from_user else 0
    db.ochirildi(m.chat.id, uid, sabab)
    log.info("reklama o'chirildi: user %s, sabab %s", uid, sabab)
    return True


@router.message()
async def har_xabar(m: Message, bot: Bot) -> None:
    await reklamani_tekshir(m, bot)


@router.edited_message()
async def tahrir(m: Message, bot: Bot) -> None:
    await reklamani_tekshir(m, bot)


# ---------------- ishga tushirish ----------------

async def main() -> None:
    global _bot_id, _bot_username
    if not TOKEN:
        raise SystemExit("BOT_TOKEN .env faylida yo'q")
    env_guruh = os.environ.get("GROUP_ID", "").strip()
    if env_guruh:
        db.qoy("guruh_id", int(env_guruh))
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    men = await bot.get_me()
    _bot_id = men.id
    _bot_username = men.username or ""
    log.info("Bot ishga tushdi: @%s, guruh: %s, mavsum: %s", men.username, db.guruh(), db.mavsum())
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot, allowed_updates=[
        "message", "edited_message", "chat_member", "my_chat_member"])


if __name__ == "__main__":
    asyncio.run(main())
