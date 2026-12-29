"""FastAPI: вебхук WhatsApp для сообщений и звонков."""
import asyncio
import hashlib
import hmac
import json
import logging
import os
from collections import deque

import httpx
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from livekit import api
from livekit.protocol.agent_dispatch import RoomAgentDispatch
from livekit.protocol.rtc import SessionDescription

from mysite.beck import rag, db

load_dotenv()
log = logging.getLogger("uvicorn.error")
app = FastAPI()
TOKEN = os.environ["WHATSAPP_TOKEN"]
PHONE_ID = os.environ["PHONE_NUMBER_ID"]
VERSION = os.getenv("API_VERSION", "25.0")
SECRET = os.environ["APP_SECRET"].encode()
seen: deque[str] = deque(maxlen=1000)  # защита от повторных вебхуков


async def send_text(to: str, text: str):
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(
            f"https://graph.facebook.com/v{VERSION}/{PHONE_ID}/messages",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"messaging_product": "whatsapp", "to": to,
                  "type": "text", "text": {"body": text[:4096]}})
        if r.is_error:
            log.error("WhatsApp: %s", r.text)
        return r.is_success


async def handle_message(msg: dict):
    status = "human"
    if msg.get("type") != "text":
        reply = "Пока я понимаю только текст. Напишите вопрос или позвоните."
    else:
        try:
            reply = await asyncio.to_thread(rag.answer, msg["text"]["body"])
            if "[HUMAN]" not in reply:
                status = "answered"
            reply = reply.replace("[HUMAN]", "").strip()
        except Exception:
            log.exception("Ошибка ИИ")
            reply = "Сейчас не могу ответить, сотрудник свяжется с вами."
    if not await send_text(msg["from"], reply):
        reply, status = None, "human"
    db.set_reply(msg["id"], reply, status)


async def handle_call(call: dict):
    try:
        async with api.LiveKitAPI() as lk:
            if call["event"] == "connect":
                await lk.connector.accept_whatsapp_call(api.AcceptWhatsAppCallRequest(
                    whatsapp_phone_number_id=PHONE_ID,
                    whatsapp_api_key=TOKEN,
                    whatsapp_cloud_api_version=VERSION,
                    whatsapp_call_id=call["id"],
                    sdp=SessionDescription(type="offer", sdp=call["session"]["sdp"]),
                    room_name=f"wa-{call['id'][-24:]}",
                    agents=[RoomAgentDispatch(agent_name="whatsapp-agent")]))
            elif call["event"] == "terminate":
                await lk.connector.disconnect_whatsapp_call(api.DisconnectWhatsAppCallRequest(
                    whatsapp_call_id=call["id"],
                    disconnect_reason=api.DisconnectWhatsAppCallRequest.USER_INITIATED))
    except Exception:
        log.exception("Ошибка звонка")


@app.get("/webhook")
def verify(request: Request):
    q = request.query_params
    if q.get("hub.verify_token") == os.environ["VERIFY_TOKEN"]:
        return Response(q.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(403)


@app.post("/webhook")
async def webhook(request: Request, tasks: BackgroundTasks):
    body = await request.body()
    sign = "sha256=" + hmac.new(SECRET, body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sign.encode(), request.headers.get("x-hub-signature-256", "").encode()):
        raise HTTPException(403)
    for entry in json.loads(body).get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for msg in value.get("messages", []):
                if msg["id"] not in seen:
                    seen.append(msg["id"])
                    db.add_message(msg["id"], msg["from"], msg.get("text", {}).get("body") or f"[{msg.get('type')}]")
                    tasks.add_task(handle_message, msg)
            for call in value.get("calls", []):
                key = f"{call['id']}:{call.get('event')}"
                if key not in seen:
                    seen.append(key)
                    if call.get("event") == "connect":
                        db.add_call(call["id"], call.get("from", "неизвестно"))
                    tasks.add_task(handle_call, call)
    return {"ok": True}
