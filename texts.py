"""Every message the bot sends to users, in each supported language.

The language is chosen with BOT_LANG in .env ("en" by default, "uz" for Uzbek).
Texts are HTML (Telegram parse mode). Values put into {placeholders} must already be
HTML-escaped by the caller. To add a language, copy the "en" block and translate every key
(test_bot.py checks that all languages have the same keys and placeholders).
"""

DEFAULT_LANG = "en"

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "help": (
            "<b>Sanoqchi bot</b> counts how many people each member has invited to the group.\n\n"
            "/my — how many people you have invited, and your personal invite link\n"
            "/top — the 10 people who invited the most\n"
            "/stats — overall group statistics\n"
            "/winners — announce the winners (admins only)\n"
            "/reset — start the count from zero (admins only)\n\n"
            "Two ways to invite people: add them to the group from your contacts (\"Add member\") or "
            "share the personal link that /my gives you. People who leave are subtracted from the count."
        ),
        "members_only": "This bot is for members of the group only.",
        "my_count": "<b>{name}</b>, people you have invited: <b>{count}</b>",
        "my_left": "\n({left} more joined through you but have left since — they are not counted)",
        "link_failed": "\n\nCould not create a personal link: give the bot the \"Invite users\" admin right.",
        "link_text": ("Your personal invite link:\n{link}\n"
                      "Every new person who joins through this link is credited to you."),
        "link_sent_dm": "\n\nI have sent your personal link to you in a private chat with the bot.",
        "link_ask_dm": "\n\nTo get your personal link, message the bot privately: @{bot} → /my",
        "top_title": "<b>Top inviters</b>",
        "winners_title": "🏆 <b>Winners</b>",
        "top_empty": "\n\nNobody has invited anyone yet.",
        "top_line": "{place} {name} — <b>{count}</b>",
        "stats": (
            "<b>Group statistics</b> (season {season})\n\n"
            "New members still in the group: <b>{present}</b>\n"
            "  • invited by someone: {invited}\n"
            "  • joined on their own: {self}\n"
            "Joined and then left: {left}\n"
            "People who invited someone: {inviters}"
        ),
        "reset_confirm": ("The count will start again from zero (the old count is kept in a backup).\n"
                          "To confirm, send: <code>/reset yes</code>"),
        "reset_done": "The count has been reset (season {season}). Previous results are kept in a backup.",
    },
    "uz": {
        "help": (
            "<b>Sanoqchi bot</b> — guruhga kim nechta odam qo'shganini sanaydi.\n\n"
            "/mening — siz nechta odam qo'shgansiz va shaxsiy taklif havolangiz\n"
            "/top — eng ko'p odam qo'shgan 10 kishi\n"
            "/hisob — guruh bo'yicha umumiy hisob\n"
            "/golib — g'oliblarni e'lon qilish (faqat admin)\n"
            "/tozalash — hisobni noldan boshlash (faqat admin)\n\n"
            "Odam qo'shishning 2 yo'li: guruhga kontaktlardan «Add» qilish yoki "
            "/mening bergan shaxsiy havolani yuborish. Chiqib ketgan odam hisobdan ayiriladi."
        ),
        "members_only": "Bu bot faqat guruh a'zolari uchun.",
        "my_count": "<b>{name}</b>, siz qo'shgan odamlar: <b>{count}</b> ta",
        "my_left": "\n(yana {left} kishi qo'shilib, keyin chiqib ketgan — hisobga kirmaydi)",
        "link_failed": "\n\nShaxsiy havola yaratib bo'lmadi: botga «Foydalanuvchilarni taklif qilish» huquqini bering.",
        "link_text": ("Shaxsiy taklif havolangiz:\n{link}\n"
                      "Shu havola orqali kirgan har bir yangi odam sizga yoziladi."),
        "link_sent_dm": "\n\nShaxsiy havolangizni botning shaxsiy chatiga yubordim.",
        "link_ask_dm": "\n\nShaxsiy havola olish uchun botga shaxsiy yozing: @{bot} → /mening",
        "top_title": "<b>Eng ko'p odam qo'shganlar</b>",
        "winners_title": "🏆 <b>G'oliblar</b>",
        "top_empty": "\n\nHozircha hech kim odam qo'shmagan.",
        "top_line": "{place} {name} — <b>{count}</b> ta",
        "stats": (
            "<b>Guruh hisobi</b> ({season}-mavsum)\n\n"
            "Hozir guruhda turgan yangi a'zolar: <b>{present}</b>\n"
            "  • kimdir qo'shgan: {invited}\n"
            "  • o'zi kirgan: {self}\n"
            "Kirib, keyin chiqib ketganlar: {left}\n"
            "Odam qo'shganlar soni: {inviters} kishi"
        ),
        "reset_confirm": ("Hisob noldan boshlanadi (eski hisob zaxirada saqlanadi).\n"
                          "Tasdiqlash uchun yozing: <code>/tozalash ha</code>"),
        "reset_done": "Hisob noldan boshlandi ({season}-mavsum). Oldingi natijalar zaxirada saqlandi.",
    },
}


def pick_lang(value: str | None) -> str:
    """Normalises a BOT_LANG value; unknown or empty values fall back to English."""
    v = (value or "").strip().lower()
    return v if v in TEXTS else DEFAULT_LANG


def text(lang: str, key: str, **values) -> str:
    """Returns the text for `key` in `lang`, with {placeholders} filled in."""
    s = TEXTS.get(lang, TEXTS[DEFAULT_LANG])[key]
    return s.format(**values) if values else s
