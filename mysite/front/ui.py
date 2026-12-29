"""Панель разработчика: загрузка PDF и проверка ответов."""
import os
from pathlib import Path

import httpx
import streamlit as st

from mysite.beck import rag, db
from mysite.agent.agent import voice

st.set_page_config(page_title="WhatsApp-бот", page_icon="💬", layout="wide")
st.title("WhatsApp-бот")
password = os.getenv("ADMIN_PASSWORD")
if not password:
    st.error("Задайте ADMIN_PASSWORD в файле .env")
    st.stop()
if st.text_input("Пароль", type="password") != password:
    st.stop()

stats_tab, kb_tab = st.tabs(["Клиенты", "База знаний"])

with stats_tab:
    st.button("Обновить")
    total = db.run("""SELECT COALESCE(SUM(text<>''),0)          AS n,
                             COALESCE(SUM(status='answered'),0) AS bot,
                             COALESCE(SUM(status='waiting'),0)  AS waiting,
                             COALESCE(SUM(status='human'),0)    AS human FROM messages""")[0]
    calls = db.run("SELECT COUNT(*) AS n FROM calls")[0]["n"]
    values = [("Всего сообщений", total["n"]), ("Ответил бот", total["bot"]),
              ("В обработке", total["waiting"]), ("Ответить вам", total["human"]),
              ("Звонков", calls)]
    for col, (label, value) in zip(st.columns(5), values):
        col.metric(label, value, border=True)

    clients = db.run("""SELECT phone      AS "Клиент",
                               SUM(msg)   AS "Сообщений",SUM(bot) AS "Ответил бот",
                               SUM(human) AS "Ответить вам",SUM(call) AS "Звонков" FROM (
          SELECT phone, ts, text<>'' AS msg, status='answered' AS bot,
                 status='human' AS human, 0 AS call FROM messages
          UNION ALL SELECT phone, ts, 0, 0, 0, 1 FROM calls)
                        GROUP BY phone ORDER BY MAX(ts) DESC""")
    if not clients:
        st.info("Пока нет сообщений и звонков.")
    else:
        st.caption("Отметьте клиента слева в таблице, чтобы открыть переписку.")
        picked = st.dataframe(
            [{**c, "Клиент": f"https://wa.me/{c['Клиент']}"} for c in clients],
            column_config={"Клиент": st.column_config.LinkColumn(display_text=r"https://wa\.me/(.*)")},
            hide_index=True, width="stretch",
                              on_select="rerun", selection_mode="single-row")
        if picked.selection.rows:
            phone = clients[picked.selection.rows[0]]["Клиент"]
            st.subheader(phone)
            st.link_button("Открыть в WhatsApp", f"https://wa.me/{phone}")
            with st.form("reply", clear_on_submit=True):
                text = st.text_area("Ответ с номера бота")
                if st.form_submit_button("Отправить") and text.strip():
                    r = httpx.post(
                        f"https://graph.facebook.com/v{os.getenv('API_VERSION', '25.0')}/{os.getenv('PHONE_NUMBER_ID')}/messages",
                        headers={"Authorization": f"Bearer {os.getenv('WHATSAPP_TOKEN')}"},
                        json={"messaging_product": "whatsapp", "to": phone,
                              "type": "text", "text": {"body": text[:4096]}}, timeout=20)
                    if r.is_success:
                        db.run("UPDATE messages SET status='done' WHERE phone=? AND status='human'", (phone,))
                        db.run("INSERT INTO messages VALUES(?,?,?,?,'done',strftime('%s','now'))",
                               (r.json()["messages"][0]["id"], phone, "", text))
                        st.success("Отправлено")
                    else:
                        st.error(f"Не отправлено: {r.text}")
            history = db.run("""SELECT *, strftime('%d.%m %H:%M', ts, 'unixepoch', 'localtime') AS at
                                FROM messages WHERE phone=?ORDER BY ts""", (phone,))
            for m in history:
                if m["text"]:
                    with st.chat_message("user"):
                        st.text(m["text"])
                        st.caption(m["at"])
                if m["reply"]:
                    with st.chat_message("assistant"):
                        st.text(m["reply"])
                if m["status"] == "human":
                    st.warning("Этому клиенту нужно ответить вам.")
                    if st.button("Я ответил", key=m["id"]):
                        db.run("UPDATE messages SET status='done' WHERE id=?", (m["id"],))
                        st.rerun()

with kb_tab:
    files = st.file_uploader("PDF с информацией для ответов", type="pdf", accept_multiple_files=True)
    if st.button("Сохранить и обновить базу"):
        for f in files or []:
            (rag.PDFS / Path(f.name).with_suffix(".pdf").name).write_bytes(f.getvalue())
        with st.spinner("Читаю документы…"):
            count = rag.build_index()
        if count:
            st.success(f"База обновлена, фрагментов: {count}")
        else:
            st.warning("Текст не найден. Нужен PDF с текстом, а не скан.")

    for pdf in sorted(rag.PDFS.glob("*.pdf")):
        left, right = st.columns([4, 1])
        left.write(pdf.name)
        if right.button("Удалить", key=pdf.name):
            pdf.unlink()
            rag.build_index()
            st.rerun()

    question = st.text_input("Проверьте ответ бота")
    if question:
        st.chat_message("user").write(question)
        st.chat_message("assistant").write(rag.answer(question).replace("[HUMAN]", "").strip())

    voice.panel()
