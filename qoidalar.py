"""A'zolik o'zgarishini tushunish — toza funksiyalar (testlanadi)."""

ICHIDA = {"member", "administrator", "creator"}


def ichidami(status: str, is_member: bool | None = None) -> bool:
    if status in ICHIDA:
        return True
    if status == "restricted":
        return bool(is_member)
    return False


def ozgarish(eski_status: str, eski_is_member, yangi_status: str, yangi_is_member) -> str | None:
    """'kirdi', 'chiqdi' yoki None (masalan, mute qilish yoki admin qilish — kirish emas)."""
    a = ichidami(eski_status, eski_is_member)
    b = ichidami(yangi_status, yangi_is_member)
    if not a and b:
        return "kirdi"
    if a and not b:
        return "chiqdi"
    return None


def kim_qoshdi(member_id: int, member_is_bot: bool, from_id: int, from_is_bot: bool,
               havola_bormi: bool, havola_bot_yaratganmi: bool, havola_egasi: int | None,
               sorov_orqali: bool) -> tuple[int | None, str]:
    """Kirgan odamni kim qo'shganini aniqlaydi. Qaytaradi: (inviter_id yoki None, usul)."""
    if member_is_bot:
        return None, "bot"
    if havola_bormi:
        if havola_bot_yaratganmi and havola_egasi and havola_egasi != member_id:
            return havola_egasi, "havola"
        return None, "boshqa-havola"
    if sorov_orqali:
        # so'rovni admin tasdiqlagan — admin qo'shgan hisoblanmaydi
        return None, "sorov"
    if from_id != member_id and not from_is_bot:
        return from_id, "qoshdi"
    return None, "ozi"
