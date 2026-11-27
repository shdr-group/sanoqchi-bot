"""SQLite database: who invited whom, personal invite links, seasons, log of deleted messages."""
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS setting (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS user (
    user_id INTEGER PRIMARY KEY, name TEXT, username TEXT, updated_at INTEGER);
CREATE TABLE IF NOT EXISTS invite_link (
    chat_id INTEGER, user_id INTEGER, link TEXT UNIQUE, created_at INTEGER,
    PRIMARY KEY (chat_id, user_id));
-- Current state of every member: one person is counted only once per season
CREATE TABLE IF NOT EXISTS member (
    chat_id INTEGER, member_id INTEGER, inviter_id INTEGER, method TEXT,
    season INTEGER, joined_at INTEGER, left_at INTEGER, active INTEGER,
    PRIMARY KEY (chat_id, member_id));
CREATE INDEX IF NOT EXISTS member_inviter ON member (chat_id, season, active, inviter_id);
-- History (never deleted, not even by /reset)
CREATE TABLE IF NOT EXISTS event (
    id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, member_id INTEGER,
    inviter_id INTEGER, kind TEXT, method TEXT, created_at INTEGER);
CREATE TABLE IF NOT EXISTS deleted_message (
    id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, user_id INTEGER,
    reason TEXT, created_at INTEGER);
"""


class Database:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(path)
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.executescript(SCHEMA)
        self.c.commit()

    # --- settings ---
    def get(self, key: str, default: str | None = None) -> str | None:
        r = self.c.execute("SELECT value FROM setting WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def set(self, key: str, value) -> None:
        self.c.execute("INSERT INTO setting VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (key, str(value)))
        self.c.commit()

    def group(self) -> int | None:
        g = self.get("group_id")
        return int(g) if g else None

    def season(self) -> int:
        return int(self.get("season", "1"))

    # --- users ---
    def save_user(self, user_id: int, name: str, username: str | None) -> None:
        self.c.execute(
            "INSERT INTO user VALUES (?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "name=excluded.name, username=excluded.username, updated_at=excluded.updated_at",
            (user_id, name, username, int(time.time())))
        self.c.commit()

    def name(self, user_id: int) -> str:
        r = self.c.execute("SELECT name FROM user WHERE user_id=?", (user_id,)).fetchone()
        return (r[0] if r and r[0] else f"ID {user_id}")

    # --- personal invite links ---
    def get_link(self, chat_id: int, user_id: int) -> str | None:
        r = self.c.execute("SELECT link FROM invite_link WHERE chat_id=? AND user_id=?",
                           (chat_id, user_id)).fetchone()
        return r[0] if r else None

    def save_link(self, chat_id: int, user_id: int, link: str) -> None:
        self.c.execute("INSERT OR REPLACE INTO invite_link VALUES (?,?,?,?)",
                       (chat_id, user_id, link, int(time.time())))
        self.c.commit()

    def link_owner(self, chat_id: int, link: str) -> int | None:
        r = self.c.execute("SELECT user_id FROM invite_link WHERE chat_id=? AND link=?", (chat_id, link)).fetchone()
        return r[0] if r else None

    # --- joins / leaves ---
    def joined(self, chat_id: int, member_id: int, inviter_id: int | None, method: str) -> bool:
        """Records a new person and returns True. If a person seen before joins again, they are
        only made active: the inviter and the season do not change (the count cannot be gamed)."""
        if inviter_id == member_id:
            inviter_id = None
        now = int(time.time())
        exists = self.c.execute("SELECT 1 FROM member WHERE chat_id=? AND member_id=?",
                                (chat_id, member_id)).fetchone()
        if exists:
            self.c.execute("UPDATE member SET active=1, left_at=NULL WHERE chat_id=? AND member_id=?",
                           (chat_id, member_id))
            method = "rejoin:" + method
        else:
            self.c.execute("INSERT INTO member VALUES (?,?,?,?,?,?,NULL,1)",
                           (chat_id, member_id, inviter_id, method, self.season(), now))
        self.c.execute("INSERT INTO event (chat_id, member_id, inviter_id, kind, method, created_at) "
                       "VALUES (?,?,?,?,?,?)",
                       (chat_id, member_id, inviter_id, "joined", method, now))
        self.c.commit()
        return not exists

    def left(self, chat_id: int, member_id: int, method: str) -> int | None:
        """Marks the member as inactive; returns the ID of whoever invited them."""
        r = self.c.execute("SELECT inviter_id FROM member WHERE chat_id=? AND member_id=? AND active=1",
                           (chat_id, member_id)).fetchone()
        now = int(time.time())
        # a member who joined before the bot (not in the database) is remembered as "pre-existing",
        # so if they come back later they are not credited to anyone
        self.c.execute("INSERT OR IGNORE INTO member VALUES (?,?,NULL,'pre-existing',0,0,NULL,0)",
                       (chat_id, member_id))
        self.c.execute("UPDATE member SET active=0, left_at=? WHERE chat_id=? AND member_id=?",
                       (now, chat_id, member_id))
        self.c.execute("INSERT INTO event (chat_id, member_id, inviter_id, kind, method, created_at) "
                       "VALUES (?,?,?,?,?,?)",
                       (chat_id, member_id, r[0] if r else None, "left", method, now))
        self.c.commit()
        return r[0] if r else None

    # --- counts ---
    def my_count(self, chat_id: int, user_id: int) -> tuple[int, int]:
        """(still in the group, invited but left since) — current season."""
        s = self.season()
        r = self.c.execute(
            "SELECT COALESCE(SUM(active),0), COALESCE(SUM(1-active),0) FROM member "
            "WHERE chat_id=? AND season=? AND inviter_id=?", (chat_id, s, user_id)).fetchone()
        return int(r[0]), int(r[1])

    def top(self, chat_id: int, n: int = 10) -> list[tuple[int, int]]:
        return self.c.execute(
            "SELECT inviter_id, COUNT(*) k FROM member WHERE chat_id=? AND season=? AND active=1 "
            "AND inviter_id IS NOT NULL GROUP BY inviter_id ORDER BY k DESC, MIN(joined_at) ASC LIMIT ?",
            (chat_id, self.season(), n)).fetchall()

    def stats(self, chat_id: int) -> dict:
        s = self.season()
        q = lambda sql: self.c.execute(sql, (chat_id, s)).fetchone()[0] or 0
        return {
            "present": q("SELECT COUNT(*) FROM member WHERE chat_id=? AND season=? AND active=1"),
            "invited": q("SELECT COUNT(*) FROM member WHERE chat_id=? AND season=? AND active=1 "
                         "AND inviter_id IS NOT NULL"),
            "self": q("SELECT COUNT(*) FROM member WHERE chat_id=? AND season=? AND active=1 "
                      "AND inviter_id IS NULL"),
            "left": q("SELECT COUNT(*) FROM member WHERE chat_id=? AND season=? AND active=0"),
            "inviters": q("SELECT COUNT(DISTINCT inviter_id) FROM member WHERE chat_id=? AND season=? AND active=1"),
        }

    def message_deleted(self, chat_id: int, user_id: int, reason: str) -> None:
        self.c.execute("INSERT INTO deleted_message (chat_id, user_id, reason, created_at) VALUES (?,?,?,?)",
                       (chat_id, user_id, reason, int(time.time())))
        self.c.commit()

    def new_season(self, backup_dir: str) -> tuple[int, str]:
        """Copies the database to the backup folder and starts a new season (old rows are kept)."""
        Path(backup_dir).mkdir(parents=True, exist_ok=True)
        copy = str(Path(backup_dir) / f"season-{time.strftime('%Y%m%d-%H%M%S')}.db")
        self.c.commit()
        with sqlite3.connect(copy) as d:
            self.c.backup(d)
        new = self.season() + 1
        self.set("season", new)
        self.set(f"season_{new}_started_at", int(time.time()))
        return new, copy

    def group_migrated(self, old: int, new: int) -> None:
        """When a basic group is upgraded to a supergroup its chat_id changes."""
        for table in ("invite_link", "member", "event", "deleted_message"):
            self.c.execute(f"UPDATE OR IGNORE {table} SET chat_id=? WHERE chat_id=?", (new, old))
        self.c.commit()
        if self.group() == old:
            self.set("group_id", new)
