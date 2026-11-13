from typing import TypedDict

MIN_STAGE_QUESTIONS = 2
MAX_STAGE_QUESTIONS = 4
MAX_TOTAL_QUESTIONS = 12


class BoardroomState(TypedDict):
    founder_pitch: str
    conversation: list
    current_agent: str
    questions_asked: int
    stage: str
    completed: bool
    evaluation: dict
    pressure_level: int
    current_issue: str
    unresolved_issues: list
    resolved_issues: list
    total_turns: int


def create_initial_state(founder_pitch: str):
    return {
        "founder_pitch": founder_pitch,
        "conversation": [
            {
                "role": "founder",
                "content": founder_pitch
            }
        ],
        "current_agent": "moderator",
        "questions_asked": 0,
        "stage": "moderator",
        "completed": False,
        "evaluation": {},
        "pressure_level": 1,
        "current_issue": "",
        "unresolved_issues": [],
        "resolved_issues": [],
        "total_turns": 0
    }


def get_next_stage(current_stage: str):
    if current_stage == "moderator":
        return "investor"

    if current_stage == "investor":
        return "cto"

    if current_stage == "cto":
        return "complete"

    return "complete"


def should_force_stage_transition(state):
    return state["questions_asked"] >= MAX_STAGE_QUESTIONS


def should_move_to_next_stage(state, agent_status=None):
    questions = state["questions_asked"]

    # Never leave before minimum coverage
    if questions < MIN_STAGE_QUESTIONS:
        return False

    # Always leave at maximum
    if questions >= MAX_STAGE_QUESTIONS:
        return True

    # Leave early only when the previous answer has
    # sufficiently resolved the current area
    if agent_status == "resolved":
        return True

    return False


def move_to_next_stage(state):
    next_stage = get_next_stage(state["stage"])

    if next_stage == "complete":
        state["completed"] = True
        state["stage"] = "complete"
        state["current_agent"] = "moderator"
        state["questions_asked"] = 0
        state["pressure_level"] = 1
        state["current_issue"] = ""

    else:
        state["stage"] = next_stage
        state["current_agent"] = next_stage
        state["questions_asked"] = 0
        state["pressure_level"] = 1
        state["current_issue"] = ""

    return state