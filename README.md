# Sanoqchi bot

Telegram guruhi uchun bot: **guruhga kim nechta odam qo'shganini sanaydi** va **a'zolar tashlagan reklamani o'chiradi**. O'zi hech qanday reklama tashlamaydi — kod ochiq, o'z serveringizda ishlaydi.

Tayyor «sanoqchi» botlarning ko'pi guruhga o'z reklamasini yuboradi. Shu sababli o'zimiznikini yozdik va ulashyapmiz. Tanlov o'tkazadigan («kim ko'p odam qo'shsa — sovg'a»), guruhini reklamadan toza tutmoqchi bo'lgan har qanday guruh egasi uchun.

## Imkoniyatlar

- **Ikki yo'l bilan qo'shish sanaladi:** kontaktlardan «Add» qilish va bot bergan **shaxsiy taklif havolasi** (`/mening`). Umumiy havola yoki guruhning ochiq nomi orqali kirganlar «o'zi kirgan» hisoblanadi.
- **Hisobni aldash qiyin:** bitta odam bir mavsumda bir marta sanaladi. Chiqib, boshqa havola bilan qayta kirsa — baribir birinchi qo'shgan kishida qoladi. Chiqib ketgan odam hisobdan ayiriladi. O'zini o'zi qo'shish va botlar sanalmaydi.
- **Reklama o'chiriladi:** havolalar (t.me, saytlar, matn ichiga yashirilgan linklar, tugmadagi linklar) va **kanal / guruh / bot** @nomlari. Oddiy odamni @ bilan chaqirish o'chirilmaydi. Adminlarning xabarlariga tegilmaydi. Tahrirlab qo'shilgan reklama ham ushlanadi.
- **Oq ro'yxat:** o'z saytingiz va kanalingizni ruxsat etilganlar qatoriga qo'shasiz.
- **Mavsumlar:** `/tozalash ha` hisobni noldan boshlaydi. Eski yozuvlar bazada qoladi, undan tashqari avval zaxira nusxa olinadi.
- **Guruh toza qoladi:** buyruq va botning javobi 60 soniyadan keyin o'chadi (g'oliblar e'lonidan tashqari). Bir odam bir buyruqni 30 soniyada bir marta ishlata oladi.
- **Bitta guruh:** bot faqat o'z guruhida ishlaydi, begona guruhga qo'shilsa o'zi chiqib ketadi.

## Buyruqlar

| Buyruq | Nima qiladi | Kim |
|---|---|---|
| `/mening` | Nechta odam qo'shganingiz va shaxsiy taklif havolangiz | hamma |
| `/top` | Eng ko'p odam qo'shgan 10 kishi | hamma |
| `/hisob` | Guruh bo'yicha umumiy hisob | hamma |
| `/golib` | Birinchi 3 o'rinni e'lon qiladi (xabar guruhda qoladi) | admin |
| `/tozalash ha` | Yangi mavsum: hisob noldan, eskisi zaxirada | admin |
| `/yordam` | Qisqa yo'riqnoma | hamma |

## Ishga tushirish

Kerak: Python 3.10 yoki yangisi (3.14 va aiogram 3.34 da sinalgan). Ubuntu / Debian'da buyruqlarni `python3` deb yozing va avval `sudo apt install python3-venv` qiling.

1. Telegram'da [@BotFather](https://t.me/BotFather) orqali bot oching va tokenini oling. Bot guruhda admin bo'lgach hamma xabarni ko'radi; admin qilmasangiz reklamani ham, kirish-chiqishni ham ko'rmaydi.
2. Kodni oling va sozlang:

```bash
git clone https://github.com/shdr-group/sanoqchi-bot.git && cd sanoqchi-bot
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                               # ichiga BOT_TOKEN ni yozing
python bot.py
```

3. Botni guruhga qo'shing va **admin** qiling. Ikki huquq kerak: **xabarlarni o'chirish** va **foydalanuvchilarni taklif qilish**.

## Sozlamalar (`.env`)

| O'zgaruvchi | Nima |
|---|---|
| `BOT_TOKEN` | BotFather bergan token (majburiy) |
| `GROUP_ID` | Guruh ID'si. Bo'sh qolsa, bot qo'shilgan **birinchi** guruhga bog'lanadi |
| `OQ_DOMENLAR` | Havolasi o'chirilmaydigan saytlar, vergul bilan: `example.uz,example.com` |
| `OQ_USERNAMELAR` | O'chirilmaydigan @nomlar, vergul bilan |
| `BAZA` | Baza fayli (sukut bo'yicha `./data/sanoqchi.db`) |
| `ZAXIRA` | Zaxira papkasi (sukut bo'yicha baza papkasining yonidagi `zaxira/`; `BAZA` ni o'zgartirsangiz, buni ham aniq yozing) |

**Diqqat — `GROUP_ID` ni yozib qo'ying.** U bo'sh bo'lsa, botingiz nomini bilgan begona odam uni sizdan oldin o'z guruhiga qo'shib, o'ziga bog'lab olishi mumkin. Guruh ID'sini bot jurnalidan topasiz: botni guruhga qo'shganingizda «Guruhga bog'landi: … (-100…)» degan qator chiqadi. Shu raqamni `.env` ga yozib, botni qayta ishga tushiring.

## Bilib qo'ying

- Bot **admin bo'lmasa**, Telegram unga kirish-chiqish hodisalarini umuman yubormaydi — sanoq ishlamaydi.
- Bot qo'shilishidan **oldin** guruhga kirgan odamlar sanalmaydi.
- Forward qilingan xabar ichida havola yoki kanal @nomi bo'lsa — o'chiriladi; havolasiz forward (masalan, kanaldan rasm) o'tib ketadi. «Kirdi / chiqdi» xizmat xabarlari o'chirilmaydi.
- Soxta yoki ikkinchi akkauntlar ham «odam» bo'lib sanaladi — g'olibni e'lon qilishdan oldin ro'yxatni ko'zdan kechiring. Guruhdan chiqib ketgan kishining shaxsiy havolasi ishlashda davom etadi.
- Guruh supergruppaga aylansa, uning ID'si o'zgaradi. Bot buni o'zi ushlaydi, lekin `.env` dagi `GROUP_ID` ni ham yangisiga almashtiring — aks holda qayta ishga tushganda eski ID'ga qaytadi.
- Kimdir guruhni @nomlar bilan to'ldirib, Telegram cheklovini chaqirsa, bot shu paytda tekshira olmagan har qanday @nomli xabarni o'chiradi (oddiy odamni chaqirish ham vaqtincha o'chishi mumkin).
- Reklama qoidalari sodda (havola va @nom). Ayyor spamchi rasm ichidagi yozuv, bo'sh joy bilan ajratilgan manzil yoki kam uchraydigan zonadagi sxemasiz sayt nomi orqali o'tib ketishi mumkin.
- Bot a'zolarning Telegram ID'si, ismi va @nomini o'z bazasida saqlaydi. Baza va `.env` faylini hech kimga bermang.

## Serverga joylash

`deploy/` papkasida namunalar bor: systemd xizmati (alohida foydalanuvchi, cheklangan huquqlar), har kecha zaxira oladigan taymer (oxirgi 14 kunlik va oxirgi 10 ta mavsum nusxasi saqlanadi) va joylash skripti:

```bash
DEPLOY_HOST=root@sizning-server bash deploy/deploy.example.sh
```

Skript `/srv/sanoqchi/{app,venv,data,zaxira,.env}` tuzilmasini yaratadi. Tokenni serverda `/srv/sanoqchi/.env` ga o'zingiz yozasiz.

## Testlar

```bash
python -m unittest -v test_sanoqchi
```

## Tuzilishi

| Fayl | Nima |
|---|---|
| `bot.py` | aiogram 3 handlerlari: buyruqlar, a'zolik hodisalari, reklama tekshiruvi |
| `qoidalar.py` | Sof qoidalar: kirdi / chiqdi va kim qo'shganini aniqlash |
| `reklama.py` | Sof qoidalar: havola va @nomlarni aniqlash, oq ro'yxat |
| `db.py` | SQLite: `azo` (har a'zoning hozirgi holati), `hodisa` (o'chirilmaydigan tarix), shaxsiy havolalar, mavsumlar |
| `test_sanoqchi.py` | Qoidalar va baza testlari |
| `deploy/` | Serverga o'rnatish namunalari |

Qoidalar Telegram'ga bog'liq bo'lmagan sof funksiyalar — o'zgartirsangiz, avval testini yozing.

## Hissa qo'shish

Takliflar va tuzatishlar xush kelibsiz: issue oching yoki fork qilib pull request yuboring. `python -m unittest` o'tishi kerak. Matnlar toza o'zbek lotin yozuvida bo'lsin.

G'oyalar: bir nechta guruhni qo'llash, ruscha va inglizcha matnlar, haftalik avtomatik e'lon, reklama uchun ogohlantirish va vaqtincha yozishni cheklash.

## Litsenziya

[MIT](LICENSE) — Copyright (c) 2026 SHDR PARTS.

---

## English

**Sanoqchi** ("the counter") is a self-hosted Telegram group bot that **counts how many people each member has invited** and **deletes ads posted by members** — without posting any ads of its own, unlike many ready-made invite-counter bots.

- Counts both "Add member" from contacts and per-user invite links issued by the bot (`/mening`).
- Hard to cheat: each person is counted once per season, re-joining through another link keeps the original inviter, leavers are subtracted, self-invites and bots are ignored.
- Removes links (t.me, websites, hidden text links, button URLs) and @mentions of channels, groups and bots; mentions of ordinary users and messages from admins are left alone. Domain and username allow-lists are supported.
- Seasons (`/tozalash ha`) reset the scoreboard after taking a backup; history is never deleted.
- Works in exactly one group and leaves any other group it is added to.

Stack: Python ≥ 3.10, aiogram 3, SQLite. Bot messages are in Uzbek (Latin).

```bash
pip install -r requirements.txt
cp .env.example .env     # set BOT_TOKEN, and GROUP_ID once you know it
python bot.py
python -m unittest -v test_sanoqchi
```

The bot must be a group admin with *Delete messages* and *Invite users* rights. Set `GROUP_ID` — otherwise the bot binds to the first group it is added to. Deployment examples (systemd unit, nightly backup timer) are in `deploy/`.

Licensed under the [MIT License](LICENSE).
