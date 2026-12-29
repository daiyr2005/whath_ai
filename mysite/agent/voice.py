"""Голосовая проверка бота в панели: вопрос голосом -> ответ голосом."""
import base64
import hashlib
import io
import os
import streamlit as st
from gtts import gTTS
from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from mysite.beck import rag

ORB = """
<style>
body{margin:0;display:flex;flex-direction:column;align-items:center;gap:20px}
#w{display:flex;align-items:center;gap:7px;height:160px}
#w i{width:12px;height:16px;border-radius:6px;background:#0B6E5F}
#w.talk i{animation:wave .7s ease-in-out infinite alternate}
#w i:nth-child(2n){animation-delay:-.2s!important}
#w i:nth-child(3n){animation-delay:-.45s!important}
#w i:nth-child(5n){animation-delay:-.6s!important}
@keyframes wave{to{height:120px;background:#3FBFA3}}
</style>
<div id="w"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
<audio id="a" controls autoplay src="data:audio/mp3;base64,__AUDIO__"></audio>
<script>
const a=document.getElementById("a"),w=document.getElementById("w");
a.onplaying=()=>w.classList.add("talk");
a.onpause=a.onended=a.onwaiting=()=>w.classList.remove("talk");
</script>
"""

def transcribe(wav: bytes) -> str:
    llm = ChatGoogleGenerativeAI(model=os.getenv("CHAT_MODEL", "gemini-3.8-flash"), temperature=0)
    msg = HumanMessage(content=[
        {"type": "text", "text": "Запиши дословно, что сказано. Верни только текст."},
        {"type": "media", "mime_type": "audio/wav", "data": wav}])
    return str(llm.invoke([msg]).text).strip()


def panel():
    st.subheader("Голосовая проверка")
    audio = st.audio_input("Нажмите на микрофон, задайте вопрос и остановите запись")
    if not audio:
        return
    wav = audio.getvalue()
    key = hashlib.md5(wav).hexdigest()
    if st.session_state.get("voice_key") != key:
        try:
            with st.spinner("Слушаю и готовлю ответ…"):
                question = transcribe(wav)
                reply = rag.answer(question).replace("[HUMAN]", "").strip()
                mp3 = io.BytesIO()
                gTTS(reply, lang="ru").write_to_fp(mp3)
        except Exception as e:
            st.error(f"Не получилось обработать запись: {e}")
            return
        st.session_state.voice_key = key
        st.session_state.voice = (question, reply, base64.b64encode(mp3.getvalue()).decode())
    question, reply, sound = st.session_state.voice
    st.chat_message("user").write(question)
    st.chat_message("assistant").write(reply)
    st.iframe(ORB.replace("__AUDIO__", sound), height=280)
