from google.adk.agents.llm_agent import Agent
from google.adk.tools.tool_context import ToolContext


def update_student_name(name: str, tool_context: ToolContext) -> dict:
    """Update the student's name in the current conversation."""
    name = name.strip()
    if not name:
        return {"status": "error", "message": "Name cannot be empty."}

    tool_context.state["student_name"] = name
    return {"status": "success", "student_name": name}


def update_course_name(course_name: str, tool_context: ToolContext) -> dict:
    """Save a new course name for the current conversation."""
    course_name = course_name.strip()
    if not course_name:
        return {"status": "error", "message": "Course name cannot be empty."}

    tool_context.state["course_name"] = course_name
    return {"status": "success", "course_name": course_name}


root_agent = Agent(
    model="gemini-3.5-flash-lite",
    name="root_agent",
    description="A helpful assistant for user questions.",
    instruction="""You are a helpful assistant. Greet the student by name when available.
    Student name: {student_name?}
    Course name: {course_name?}
    When the student explicitly asks to set or change the course name, call
    update_course_name with the requested name. Confirm the update after it succeeds.
    If the student omits the new course name, ask for it.
    When the student explicitly asks to change their own name, call
    update_student_name with the requested name. Confirm after it succeeds.
    If the student omits the new name, ask for it.
    """,
    tools=[update_course_name, update_student_name],
)
