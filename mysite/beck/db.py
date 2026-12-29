"""История сообщений и звонков (SQLite)."""
import sqlite3
import time
from contextlib import closing
from pathlib import Path

PATH = Path(__file__).parent / "data" / "bot.db"
PATH.parent.mkdir(exist_ok=True)


def run(sql: str, args: tuple = ()) -> list[dict]:
    with closing(sqlite3.connect(PATH, timeout=10)) as con, con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, args).fetchall()]


run("""CREATE TABLE IF NOT EXISTS messages(
    id TEXT PRIMARY KEY, phone TEXT, text TEXT, reply TEXT,
    status TEXT DEFAULT 'waiting', ts REAL)""")
run("CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY, phone TEXT, ts REAL)")


def add_message(id: str, phone: str, text: str):
    run("INSERT OR IGNORE INTO messages(id, phone, text, ts) VALUES(?,?,?,?)",
        (id, phone, text, time.time()))


def set_reply(id: str, reply: str | None, status: str):
    run("UPDATE messages SET reply=?, status=? WHERE id=?", (reply, status, id))


def add_call(id: str, phone: str):
    run("INSERT OR IGNORE INTO calls VALUES(?,?,?)", (id, phone, time.time()))
