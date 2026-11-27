"""Reklama aniqlash qoidalari — toza funksiyalar (Telegram'ga bog'liq emas, testlanadi).

Havolalar va @username reklamalari o'chiriladi.
@username faqat kanal / guruh / bot bo'lsa reklama; oddiy odamni chaqirish o'chirilmaydi
(buni bot.py get_chat orqali tekshiradi, bu yerda faqat ro'yxat qaytariladi).
"""
import re
from urllib.parse import urlsplit

# Matndagi havolalar (entity bo'lmasa ham ushlash uchun)
_HAVOLA_RE = re.compile(
    r"(https?://\S+"
    r"|www\.\S+"
    r"|\b(?:t|telegram)\.(?:me|dog)/\S+"
    r"|\btg://(?!user\?id=)\S+)",
    re.IGNORECASE,
)
# Sxemasiz yalang domen (spam.uz): faqat kichik harflarda va tanish zonalarda — "keldim.Su" kabi
# nuqtadan keyin bo'shliqsiz yozilgan oddiy gaplar o'chib ketmasin.
_ZONALAR = ("uz", "com", "ru", "org", "net", "io", "info", "xyz", "site", "online", "shop", "store",
            "biz", "link", "click", "me", "ly", "be", "cc", "tv", "app", "pro", "live", "vip", "win",
            "club", "fun", "bet", "kz", "kg", "tj")
_DOMEN_RE = re.compile(
    r"(?<![\w.@'`ʻʼ‘’])[a-z0-9][a-z0-9-]{1,62}(?:\.[a-z0-9-]{1,62})*\."
    r"(?:" + "|".join(_ZONALAR) + r")(?![\w.])(?:/\S*)?")
# Telegram "keldim.Su" kabi gapni ham havola deb belgilaydi: nuqtadan keyin katta harf, yo'lsiz, notanish zona
_GAP_RE = re.compile(r"^[^\s./@:]+\.([A-ZА-ЯЁ][^\s./@:]*)$")


def _entity_havolami(s: str) -> bool:
    """Telegram havola deb belgilagan bo'lak rostdan havolami (oddiy gap emasmi)."""
    m = _GAP_RE.match(s)
    if m and m.group(1).lower() not in _ZONALAR:
        return False
    return True


_MENTION_RE = re.compile(r"(?<![\w@])@([a-zA-Z][a-zA-Z0-9_]{3,31})\b")


def _domen(havola: str) -> str:
    """Havolaning haqiqiy domeni. Shubhali ko'rinish (login@, teskari chiziq) — bo'sh qaytadi."""
    h = havola.strip()
    if "@" in h or "\\" in h or any(c.isspace() for c in h):
        return ""
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", h):
        h = "http://" + h
    try:
        d = (urlsplit(h).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    if d.startswith("www."):
        d = d[4:]
    return d


def oq_royxatda(havola: str, oq_domenlar: set[str]) -> bool:
    d = _domen(havola)
    if not d:
        return False
    return any(d == o or d.endswith("." + o) for o in oq_domenlar)


def tekshir(matn: str, entities: list[dict], tugma_havolalari: list[str],
            oq_domenlar: set[str] | None = None) -> tuple[str | None, list[str]]:
    """Qaytaradi: (sabab yoki None, tekshirilishi kerak bo'lgan @username'lar).

    entities: [{"type": "url"|"text_link"|"mention"|..., "offset": int, "length": int, "url": str|None}]
    Telegram offsetlari UTF-16 birligida — shuning uchun matnni UTF-16 bo'yicha kesamiz.
    """
    oq = oq_domenlar or set()
    matn = matn or ""
    u16 = matn.encode("utf-16-le")

    def kes(off: int, ln: int) -> str:
        return u16[off * 2:(off + ln) * 2].decode("utf-16-le", errors="ignore")

    mentionlar: list[str] = []
    for e in entities or []:
        t = e.get("type")
        if t == "text_link":
            url = e.get("url") or ""
            if url.startswith("tg://user?id="):
                continue  # odamni chaqirish
            if not oq_royxatda(url, oq):
                return "havola", []
        elif t == "url":
            u = kes(e.get("offset", 0), e.get("length", 0))
            # Telegram "keldim.Su" ni ham url deb belgilashi mumkin — o'z qoidamiz bilan tasdiqlaymiz
            if _entity_havolami(u) and not oq_royxatda(u, oq):
                return "havola", []
        elif t == "mention":
            m = kes(e.get("offset", 0), e.get("length", 0)).lstrip("@")
            if m:
                mentionlar.append(m)

    for url in tugma_havolalari or []:
        if not oq_royxatda(url, oq):
            return "havola", []

    for rx in (_HAVOLA_RE, _DOMEN_RE):
        for m in rx.finditer(matn):
            if not oq_royxatda(m.group(0), oq):
                return "havola", []

    # entity kelmagan (masalan, tahrirlangan) @mentionlar ham
    for m in _MENTION_RE.finditer(matn):
        if m.group(1) not in mentionlar:
            mentionlar.append(m.group(1))

    return None, mentionlar


def username_reklamami(username: str, chat_turi: str | None) -> bool:
    """get_chat natijasi: kanal/guruh topilsa yoki nomi 'bot' bilan tugasa — reklama."""
    if username.lower().endswith("bot"):
        return True
    return chat_turi in ("channel", "supergroup", "group")
