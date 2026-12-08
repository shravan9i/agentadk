import asyncio
from pathlib import Path

from dotenv import load_dotenv

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from cafe_agent.cafe_agent_p import root_agent

APP_NAME = "cafe_agent"
USER_ID = "guest"

cafe_dir = Path(__file__).resolve().parent
env_file = cafe_dir / ".env"
if not env_file.is_file():
    env_file = cafe_dir.parent / "state_agent" / ".env"
load_dotenv(env_file)

session_service = InMemorySessionService()
runner = Runner(
    agent=root_agent,
    app_name=APP_NAME,
    session_service=session_service,
)


def create_session():
    session = asyncio.run(
        session_service.create_session(
            app_name=APP_NAME,
            user_id=USER_ID,
            state={"cart": {}},
        )
    )
    print(f"STATE at creation: {session.state}")
    return session


def ask(session_id: str, text: str):
    print(f"User: {text}", flush=True)
    message = types.Content(role="user", parts=[types.Part(text=text)])

    for event in runner.run(
        user_id=USER_ID,
        session_id=session_id,
        new_message=message,
    ):
        if event.error_message:
            print(f"Agent error: {event.error_message}", flush=True)
        elif event.is_final_response() and event.content:
            for part in event.content.parts or []:
                if part.text:
                    print(f"Agent: {part.text}\n", flush=True)


def show_state(session_id: str):
    session = asyncio.run(
        session_service.get_session(
            app_name=APP_NAME, user_id=USER_ID, session_id=session_id
        )
    )
    print(f"STATE: {session.state}\n")


if __name__ == "__main__":
    chat_1 = create_session()

    ask(chat_1.id, "Show me the café menu.")
    ask(chat_1.id, "Add a chicken sandwich to my order.")
    ask(chat_1.id, "Show me my current order.")
    show_state(chat_1.id)
