import logging
import os
import sys
from pathlib import Path
from typing import Literal
from uuid import UUID

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.sessions.state import State
from google.genai import types
from pydantic import BaseModel, Field

FRONTEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = FRONTEND_DIR.parent
sys.path.insert(0, str(ROOT_DIR))
load_dotenv(ROOT_DIR / "cafe" / ".env")
load_dotenv(ROOT_DIR / "state_agent" / ".env")

from cafe.cafe_agent.cafe_agent_p import root_agent as cafe_agent
from state_agent.agent import root_agent as state_agent

app = FastAPI()
sessions = InMemorySessionService()
sessions.app_state["cafe"] = {"currency": "INR"}
runners = {
    name: Runner(agent=agent, app_name=name, session_service=sessions)
    for name, agent in {"cafe": cafe_agent, "state": state_agent}.items()
}


AgentName = Literal["cafe", "state"]


class ChatRequest(BaseModel):
    agent: AgentName
    user_id: UUID
    session_id: str | None = None
    text: str = Field(min_length=1, max_length=8000)


@app.get("/")
async def home():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/state")
async def inspect_state(agent: AgentName, user_id: UUID, session_id: str | None = None):
    user = str(user_id)
    session_state = {}
    if session_id:
        session = await sessions.get_session(
            app_name=agent, user_id=user, session_id=session_id
        )
        if session is None:
            raise HTTPException(404, "This chat has expired. Start a new chat.")
        prefixes = (State.APP_PREFIX, State.USER_PREFIX, State.TEMP_PREFIX)
        session_state = {
            key: value for key, value in session.state.items()
            if not key.startswith(prefixes)
        }

    return {
        "app": dict(sessions.app_state.get(agent, {})),
        "user": await sessions.get_user_state(app_name=agent, user_id=user),
        "session": session_state,
    }


@app.post("/api/chat")
async def chat(request: ChatRequest):
    agent = request.agent
    user_id = str(request.user_id)
    message = request.text.strip()
    if not message:
        raise HTTPException(422, "Enter a message.")

    if request.session_id:
        session = await sessions.get_session(
            app_name=agent, user_id=user_id, session_id=request.session_id
        )
        if session is None:
            raise HTTPException(404, "This chat has expired. Start a new chat.")
    else:
        initial_state = {"cart": {}} if agent == "cafe" else {}
        session = await sessions.create_session(
            app_name=agent, user_id=user_id, state=initial_state
        )

    reply = []
    try:
        async for event in runners[agent].run_async(
            user_id=user_id,
            session_id=session.id,
            new_message=types.Content(role="user", parts=[types.Part(text=message)]),
        ):
            if event.error_message:
                raise RuntimeError(event.error_message)
            if event.is_final_response() and event.content:
                reply.extend(part.text for part in event.content.parts or [] if part.text)
        if not reply:
            raise RuntimeError("The agent returned no message.")
    except Exception as error:
        logging.getLogger(__name__).warning("Agent request failed (%s)", type(error).__name__)
        raise HTTPException(502, "The agent could not reply. Check your model and API configuration, then try again.") from error

    return {"session_id": session.id, "reply": "\n".join(reply)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PORT", "8000")))
