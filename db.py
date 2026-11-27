"""SQLite baza: kim kimni qo'shgani, shaxsiy havolalar, mavsumlar, o'chirilgan xabarlar jurnali."""
import sqlite3
import time
from pathlib import Path

SXEMA = """
CREATE TABLE IF NOT EXISTS sozlama (kalit TEXT PRIMARY KEY, qiymat TEXT);
CREATE TABLE IF NOT EXISTS foydalanuvchi (
    user_id INTEGER PRIMARY KEY, ism TEXT, username TEXT, yangilangan INTEGER);
CREATE TABLE IF NOT EXISTS havola (
    chat_id INTEGER, user_id INTEGER, havola TEXT UNIQUE, yaratilgan INTEGER,
    PRIMARY KEY (chat_id, user_id));
-- Har a'zoning hozirgi holati: bitta odam bir mavsumda faqat bir marta sanaladi
CREATE TABLE IF NOT EXISTS azo (
    chat_id INTEGER, member_id INTEGER, inviter_id INTEGER, usul TEXT,
    mavsum INTEGER, kirgan INTEGER, chiqqan INTEGER, faol INTEGER,
    PRIMARY KEY (chat_id, member_id));
CREATE INDEX IF NOT EXISTS azo_inviter ON azo (chat_id, mavsum, faol, inviter_id);
-- Tarix (o'chirilmaydi, /tozalash'dan keyin ham)
CREATE TABLE IF NOT EXISTS hodisa (
    id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, member_id INTEGER,
    inviter_id INTEGER, tur TEXT, usul TEXT, vaqt INTEGER);
CREATE TABLE IF NOT EXISTS ochirilgan (
    id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, user_id INTEGER,
    sabab TEXT, vaqt INTEGER);
"""


class Baza:
    def __init__(self, yol: str):
        self.yol = yol
        Path(yol).parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(yol)
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.executescript(SXEMA)
        self.c.commit()

    # --- sozlamalar ---
    def ol(self, kalit: str, standart: str | None = None) -> str | None:
        r = self.c.execute("SELECT qiymat FROM sozlama WHERE kalit=?", (kalit,)).fetchone()
        return r[0] if r else standart

    def qoy(self, kalit: str, qiymat) -> None:
        self.c.execute("INSERT INTO sozlama VALUES (?,?) ON CONFLICT(kalit) DO UPDATE SET qiymat=excluded.qiymat",
                       (kalit, str(qiymat)))
        self.c.commit()

    def guruh(self) -> int | None:
        g = self.ol("guruh_id")
        return int(g) if g else None

    def mavsum(self) -> int:
        return int(self.ol("mavsum", "1"))

    # --- foydalanuvchilar ---
    def odam(self, user_id: int, ism: str, username: str | None) -> None:
        self.c.execute(
            "INSERT INTO foydalanuvchi VALUES (?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "ism=excluded.ism, username=excluded.username, yangilangan=excluded.yangilangan",
            (user_id, ism, username, int(time.time())))
        self.c.commit()

    def ism(self, user_id: int) -> str:
        r = self.c.execute("SELECT ism FROM foydalanuvchi WHERE user_id=?", (user_id,)).fetchone()
        return (r[0] if r and r[0] else f"ID {user_id}")

    # --- shaxsiy havolalar ---
    def havola_ol(self, chat_id: int, user_id: int) -> str | None:
        r = self.c.execute("SELECT havola FROM havola WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone()
        return r[0] if r else None

    def havola_saqla(self, chat_id: int, user_id: int, havola: str) -> None:
        self.c.execute("INSERT OR REPLACE INTO havola VALUES (?,?,?,?)", (chat_id, user_id, havola, int(time.time())))
        self.c.commit()

    def havola_egasi(self, chat_id: int, havola: str) -> int | None:
        r = self.c.execute("SELECT user_id FROM havola WHERE chat_id=? AND havola=?", (chat_id, havola)).fetchone()
        return r[0] if r else None

    # --- kirish / chiqish ---
    def kirdi(self, chat_id: int, member_id: int, inviter_id: int | None, usul: str) -> bool:
        """Yangi odam bo'lsa yozadi va True qaytaradi. Avval ko'rilgan odam qayta kirsa —
        faqat faol qilinadi: kim qo'shgani va mavsumi o'zgarmaydi (hisobni aldab bo'lmaydi)."""
        if inviter_id == member_id:
            inviter_id = None
        v = int(time.time())
        bor = self.c.execute("SELECT 1 FROM azo WHERE chat_id=? AND member_id=?", (chat_id, member_id)).fetchone()
        if bor:
            self.c.execute("UPDATE azo SET faol=1, chiqqan=NULL WHERE chat_id=? AND member_id=?", (chat_id, member_id))
            usul = "qayta:" + usul
        else:
            self.c.execute("INSERT INTO azo VALUES (?,?,?,?,?,?,NULL,1)",
                           (chat_id, member_id, inviter_id, usul, self.mavsum(), v))
        self.c.execute("INSERT INTO hodisa (chat_id, member_id, inviter_id, tur, usul, vaqt) VALUES (?,?,?,?,?,?)",
                       (chat_id, member_id, inviter_id, "kirdi", usul, v))
        self.c.commit()
        return not bor

    def chiqdi(self, chat_id: int, member_id: int, usul: str) -> int | None:
        """Chiqqan odamni nofaol qiladi; uni qo'shgan kishining ID'sini qaytaradi."""
        r = self.c.execute("SELECT inviter_id FROM azo WHERE chat_id=? AND member_id=? AND faol=1",
                           (chat_id, member_id)).fetchone()
        v = int(time.time())
        # botdan oldin kirgan (bazada yo'q) odam — "eski" deb eslab qolinadi, qayta kirsa hech kimga yozilmaydi
        self.c.execute("INSERT OR IGNORE INTO azo VALUES (?,?,NULL,'eski',0,0,NULL,0)", (chat_id, member_id))
        self.c.execute("UPDATE azo SET faol=0, chiqqan=? WHERE chat_id=? AND member_id=?", (v, chat_id, member_id))
        self.c.execute("INSERT INTO hodisa (chat_id, member_id, inviter_id, tur, usul, vaqt) VALUES (?,?,?,?,?,?)",
                       (chat_id, member_id, r[0] if r else None, "chiqdi", usul, v))
        self.c.commit()
        return r[0] if r else None

    # --- hisob ---
    def mening(self, chat_id: int, user_id: int) -> tuple[int, int]:
        """(hozir guruhda turganlar, qo'shib keyin chiqib ketganlar) — joriy mavsum."""
        m = self.mavsum()
        r = self.c.execute(
            "SELECT COALESCE(SUM(faol),0), COALESCE(SUM(1-faol),0) FROM azo "
            "WHERE chat_id=? AND mavsum=? AND inviter_id=?", (chat_id, m, user_id)).fetchone()
        return int(r[0]), int(r[1])

    def top(self, chat_id: int, n: int = 10) -> list[tuple[int, int]]:
        return self.c.execute(
            "SELECT inviter_id, COUNT(*) k FROM azo WHERE chat_id=? AND mavsum=? AND faol=1 "
            "AND inviter_id IS NOT NULL GROUP BY inviter_id ORDER BY k DESC, MIN(kirgan) ASC LIMIT ?",
            (chat_id, self.mavsum(), n)).fetchall()

    def umumiy(self, chat_id: int) -> dict:
        m = self.mavsum()
        q = lambda sql: self.c.execute(sql, (chat_id, m)).fetchone()[0] or 0
        return {
            "turibdi": q("SELECT COUNT(*) FROM azo WHERE chat_id=? AND mavsum=? AND faol=1"),
            "qoshilgan": q("SELECT COUNT(*) FROM azo WHERE chat_id=? AND mavsum=? AND faol=1 AND inviter_id IS NOT NULL"),
            "ozi": q("SELECT COUNT(*) FROM azo WHERE chat_id=? AND mavsum=? AND faol=1 AND inviter_id IS NULL"),
            "chiqqan": q("SELECT COUNT(*) FROM azo WHERE chat_id=? AND mavsum=? AND faol=0"),
            "qoshuvchilar": q("SELECT COUNT(DISTINCT inviter_id) FROM azo WHERE chat_id=? AND mavsum=? AND faol=1"),
        }

    def ochirildi(self, chat_id: int, user_id: int, sabab: str) -> None:
        self.c.execute("INSERT INTO ochirilgan (chat_id, user_id, sabab, vaqt) VALUES (?,?,?,?)",
                       (chat_id, user_id, sabab, int(time.time())))
        self.c.commit()

    def yangi_mavsum(self, zaxira_papka: str) -> tuple[int, str]:
        """Bazani zaxiraga ko'chiradi va yangi mavsum boshlaydi (eski yozuvlar o'chirilmaydi)."""
        Path(zaxira_papka).mkdir(parents=True, exist_ok=True)
        nusxa = str(Path(zaxira_papka) / f"sanoqchi-{time.strftime('%Y%m%d-%H%M%S')}.db")
        self.c.commit()
        with sqlite3.connect(nusxa) as d:
            self.c.backup(d)
        yangi = self.mavsum() + 1
        self.qoy("mavsum", yangi)
        self.qoy(f"mavsum_{yangi}_boshi", int(time.time()))
        return yangi, nusxa

    def guruh_kochdi(self, eski: int, yangi: int) -> None:
        """Oddiy guruh supergruppaga aylanganda chat_id o'zgaradi."""
        for jadval in ("havola", "azo", "hodisa", "ochirilgan"):
            self.c.execute(f"UPDATE OR IGNORE {jadval} SET chat_id=? WHERE chat_id=?", (yangi, eski))
        self.c.commit()
        if self.guruh() == eski:
            self.qoy("guruh_id", yangi)

