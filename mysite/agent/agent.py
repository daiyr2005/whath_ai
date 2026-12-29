"""Голосовой агент LiveKit: отвечает на звонки по той же базе знаний."""
import asyncio
import os

from dotenv import load_dotenv
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, cli, function_tool
from livekit.plugins import google

from mysite.beck import rag

load_dotenv()
server = AgentServer()


class Assistant(Agent):
    def __init__(self):
        super().__init__(instructions=(
            "Ты голосовой помощник компании. Говори кратко, на языке звонящего. "
            "Перед ответом на любой вопрос о компании вызывай search_knowledge "
            "и отвечай только по найденному. Если ответа нет, так и скажи."))

    @function_tool
    async def search_knowledge(self, question: str) -> str:
        """Найти информацию в базе знаний компании.

        Args:
            question: вопрос клиента
        """
        return await asyncio.to_thread(rag.search, question)


@server.rtc_session(agent_name="whatsapp-agent")
async def entrypoint(ctx: JobContext):
    session = AgentSession(llm=google.realtime.RealtimeModel(
        model=os.getenv("LIVE_MODEL", "gemini-3.8-live"), voice="Charon"))
    await session.start(room=ctx.room, agent=Assistant())
    await session.generate_reply(instructions="Поздоровайся и спроси, чем помочь.")


if __name__ == "__main__":
    cli.run_app(server)
