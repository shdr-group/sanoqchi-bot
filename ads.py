"""Ad detection rules — pure functions (no Telegram dependency, covered by tests).

Links and @username ads are deleted.
An @username is an ad only if it is a channel / group / bot; mentioning an ordinary person is allowed
(bot.py checks that via get_chat; this module only returns the list of usernames).
"""
import re
from urllib.parse import urlsplit

# Links in the text (to catch them even when Telegram sends no entity)
_LINK_RE = re.compile(
    r"(https?://\S+"
    r"|www\.\S+"
    r"|\b(?:t|telegram)\.(?:me|dog)/\S+"
    r"|\btg://(?!user\?id=)\S+)",
    re.IGNORECASE,
)
# A bare domain without a scheme (spam.uz): lowercase only and in known zones, so that ordinary
# sentences written without a space after the full stop (Uzbek "keldim.Su") are not deleted.
# The lookbehind also excludes the apostrophe variants used in Uzbek Latin script (bo'ldi.uz).
_ZONES = ("uz", "com", "ru", "org", "net", "io", "info", "xyz", "site", "online", "shop", "store",
          "biz", "link", "click", "me", "ly", "be", "cc", "tv", "app", "pro", "live", "vip", "win",
          "club", "fun", "bet", "kz", "kg", "tj")
_DOMAIN_RE = re.compile(
    r"(?<![\w.@'`ʻʼ‘’])[a-z0-9][a-z0-9-]{1,62}(?:\.[a-z0-9-]{1,62})*\."
    r"(?:" + "|".join(_ZONES) + r")(?![\w.])(?:/\S*)?")
# Telegram also marks a sentence like "keldim.Su" as a link: capital letter after the dot, no path, unknown zone
_SENTENCE_RE = re.compile(r"^[^\s./@:]+\.([A-ZА-ЯЁ][^\s./@:]*)$")


def _entity_is_link(s: str) -> bool:
    """Is a piece Telegram marked as a link really a link (and not an ordinary sentence)?"""
    m = _SENTENCE_RE.match(s)
    if m and m.group(1).lower() not in _ZONES:
        return False
    return True


_MENTION_RE = re.compile(r"(?<![\w@])@([a-zA-Z][a-zA-Z0-9_]{3,31})\b")


def _domain(link: str) -> str:
    """The real host of a link. Suspicious forms (login@, backslash) return an empty string."""
    h = link.strip()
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


def is_allowed(link: str, allowed_domains: set[str]) -> bool:
    d = _domain(link)
    if not d:
        return False
    return any(d == a or d.endswith("." + a) for a in allowed_domains)


def check(text: str, entities: list[dict], button_urls: list[str],
          allowed_domains: set[str] | None = None) -> tuple[str | None, list[str]]:
    """Returns (reason or None, @usernames that still need to be checked).

    entities: [{"type": "url"|"text_link"|"mention"|..., "offset": int, "length": int, "url": str|None}]
    Telegram offsets are in UTF-16 code units, so the text is sliced as UTF-16.
    """
    allowed = allowed_domains or set()
    text = text or ""
    u16 = text.encode("utf-16-le")

    def cut(off: int, ln: int) -> str:
        return u16[off * 2:(off + ln) * 2].decode("utf-16-le", errors="ignore")

    mentions: list[str] = []
    for e in entities or []:
        t = e.get("type")
        if t == "text_link":
            url = e.get("url") or ""
            if url.startswith("tg://user?id="):
                continue  # mentioning a person
            if not is_allowed(url, allowed):
                return "link", []
        elif t == "url":
            u = cut(e.get("offset", 0), e.get("length", 0))
            # Telegram may mark "keldim.Su" as a url too — confirm with our own rule
            if _entity_is_link(u) and not is_allowed(u, allowed):
                return "link", []
        elif t == "mention":
            m = cut(e.get("offset", 0), e.get("length", 0)).lstrip("@")
            if m:
                mentions.append(m)

    for url in button_urls or []:
        if not is_allowed(url, allowed):
            return "link", []

    for rx in (_LINK_RE, _DOMAIN_RE):
        for m in rx.finditer(text):
            if not is_allowed(m.group(0), allowed):
                return "link", []

    # @mentions that came without an entity (for example, in an edited message) too
    for m in _MENTION_RE.finditer(text):
        if m.group(1) not in mentions:
            mentions.append(m.group(1))

    return None, mentions


def username_is_ad(username: str, chat_type: str | None) -> bool:
    """Result of get_chat: a channel/group was found, or the name ends with 'bot' — it is an ad."""
    if username.lower().endswith("bot"):
        return True
    return chat_type in ("channel", "supergroup", "group")
