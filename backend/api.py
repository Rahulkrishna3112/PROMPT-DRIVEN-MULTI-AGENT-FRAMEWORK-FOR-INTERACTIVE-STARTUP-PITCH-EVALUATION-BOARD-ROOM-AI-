from dotenv import load_dotenv
import json
import uuid
import os
import sys

os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"



# Always load the backend/.env file explicitly.
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

from openai import OpenAI
from fastapi import Depends, FastAPI, HTTPException, Request as FastAPIRequest
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, Response
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel

from google_auth_oauthlib.flow import Flow
from google.oauth2 import id_token
from google.auth.transport.requests import Request as GoogleRequest


# =========================================================
# PROJECT ROOT
# =========================================================

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


# =========================================================
# AGENTS
# =========================================================

from agents.moderator import moderator_agent
from agents.investor import investor_agent
from agents.cto import cto_agent


# =========================================================
# WORKFLOW
# =========================================================

from workflows.workflow import (
    create_initial_state,
    should_move_to_next_stage,
    should_force_stage_transition,
    move_to_next_stage,
    MAX_TOTAL_QUESTIONS
)


# =========================================================
# APP
# =========================================================

app = FastAPI(
    title="Boardroom AI API"
)
# =========================================================
# GOOGLE AUTHENTICATION
# =========================================================

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv(
    "GOOGLE_REDIRECT_URI",
    "http://localhost:8000/auth/google/callback"
)
FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    "http://localhost:5174"
)
SESSION_SECRET = os.getenv(
    "SESSION_SECRET",
    "boardroom-ai-development-secret-change-this"
)

app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    same_site="lax",
    https_only=False
)

GOOGLE_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile"
]


def google_client_config():

    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=500,
            detail=(
                "Google OAuth is not configured. Set "
                "GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET "
                "in the backend environment."
            )
        )

    return {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [GOOGLE_REDIRECT_URI]
        }
    }


def create_google_flow(state=None):

    flow = Flow.from_client_config(
        google_client_config(),
        scopes=GOOGLE_SCOPES,
        state=state
    )

    flow.redirect_uri = GOOGLE_REDIRECT_URI
    return flow


# =========================================================
# CORS
# =========================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5174",
        "http://127.0.0.1:5174"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# =========================================================
# SESSION STORAGE
# =========================================================

SESSION_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "sessions.json"
)


def load_sessions():

    if not os.path.exists(SESSION_FILE):
        return {}

    try:

        with open(
            SESSION_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        if isinstance(data, dict):
            return data

        return {}

    except (json.JSONDecodeError, OSError):

        return {}


def save_sessions():

    temp_file = SESSION_FILE + ".tmp"

    try:

        with open(
            temp_file,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                sessions,
                file,
                ensure_ascii=False,
                indent=2
            )

        os.replace(
            temp_file,
            SESSION_FILE
        )

    except OSError:

        if os.path.exists(temp_file):

            try:
                os.remove(temp_file)

            except OSError:
                pass

        raise


sessions = load_sessions()


# =========================================================
# OPENAI CLIENT
# =========================================================

client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY")
)


# =========================================================
# REQUEST MODELS
# =========================================================

class StartRequest(BaseModel):
    founder_message: str


class ResponseRequest(BaseModel):
    session_id: str
    founder_message: str


class EvaluationRequest(BaseModel):
    session_id: str


# =========================================================
# CONVERSATION HELPER
# =========================================================

def build_conversation_text(conversation):

    text = ""

    for message in conversation:

        role = message["role"].upper()

        text += (
            f"{role}: {message['content']}\n\n"
        )

    return text


# =========================================================
# PARSE AGENT RESPONSE
# =========================================================

def parse_agent_response(raw_response):

    if not raw_response:

        return {
            "question": "",
            "pressure_level": 1,
            "status": "continue",
            "issue": ""
        }

    text = raw_response.strip()

    # -----------------------------------------------------
    # Remove Markdown JSON fences
    # -----------------------------------------------------

    if text.startswith("```json"):
        text = text[7:]

    elif text.startswith("```"):
        text = text[3:]

    if text.endswith("```"):
        text = text[:-3]

    text = text.strip()

    try:

        data = json.loads(text)

        question = data.get(
            "question",
            ""
        )

        pressure_level = data.get(
            "pressure_level",
            1
        )

        status = data.get(
            "status",
            "continue"
        )

        issue = data.get(
            "issue",
            ""
        )

        if status not in [
            "continue",
            "resolved"
        ]:
            status = "continue"

        return {
            "question": question,
            "pressure_level": pressure_level,
            "status": status,
            "issue": issue
        }

    except Exception:

        # -------------------------------------------------
        # Backward compatibility
        # -------------------------------------------------

        return {
            "question": raw_response,
            "pressure_level": 1,
            "status": "continue",
            "issue": ""
        }


# =========================================================
# ASK CURRENT BOARD AGENT
# =========================================================

# =========================================================
# ASK CURRENT BOARD AGENT
# =========================================================

from rag.retriever import retrieve_knowledge


def ask_agent(state):

    # -----------------------------------------------------
    # LIMIT CONVERSATION CONTEXT
    # -----------------------------------------------------

    conversation = state["conversation"]

    # Preserve the original founder pitch separately.
    founder_pitch = state.get("founder_pitch", "")

    # Only send the latest 6 messages to the agent.
    recent_conversation = conversation[-6:]

    conversation_text = build_conversation_text(
        recent_conversation
    )

    # Limit the pitch and conversation size.
    founder_pitch = founder_pitch[:4000]
    conversation_text = conversation_text[:10000]

    # -----------------------------------------------------
    # RAG RETRIEVAL
    # -----------------------------------------------------

    rag_query = (
        founder_pitch
        + "\n"
        + conversation_text
    )

    retrieved_results = retrieve_knowledge(
        rag_query,
        agent_role=state["current_agent"],
        top_k=2
    )

    print("\nRAG RESULTS:")

    retrieved_context = ""

    for result in retrieved_results:
        print(result["source"])

        retrieved_context += (
            f"\nSource: {result['source']}\n"
            f"{result['content'][:1500]}\n"
        )

    # -----------------------------------------------------
    # FINAL AGENT INPUT
    # -----------------------------------------------------

    agent_input = f"""
ORIGINAL FOUNDER PITCH:
{founder_pitch}

RECENT BOARDROOM CONVERSATION:
{conversation_text}

CURRENT AGENT:
{state["current_agent"]}

CURRENT ISSUE:
{state.get("current_issue", "")}

PRESSURE LEVEL:
{state.get("pressure_level", 1)}

RETRIEVED KNOWLEDGE:
{retrieved_context}

Continue the startup evaluation.
Do not repeat questions already answered.
Challenge unsupported claims.
Ask one relevant follow-up question.
"""
    # -----------------------------------------------------
    # SELECT CURRENT AGENT
    # -----------------------------------------------------

    if state["current_agent"] == "moderator":

        raw_response = moderator_agent(
            agent_input
        )

    elif state["current_agent"] == "investor":

        raw_response = investor_agent(
            agent_input
        )

    elif state["current_agent"] == "cto":

        raw_response = cto_agent(
            agent_input
        )

    else:

        raw_response = (
            "The Boardroom evaluation is complete."
        )

    parsed = parse_agent_response(
        raw_response
    )

    return parsed

# =========================================================
# FINAL EVALUATION
# =========================================================

def generate_final_evaluation(state):
    conversation_text = build_conversation_text(
        state["conversation"][-12:]
    )

    prompt = f"""
You are the final evaluation board for a startup.

Evaluate the startup using ONLY:
1. The founder's original pitch
2. The complete Boardroom AI discussion

Do not invent facts.
Do not treat unsupported founder claims as verified evidence.
Do not assume information that was not discussed.

BOARDROOM DISCUSSION:
{conversation_text}

Evaluate these eight parameters from 0 to 100:

1. Market Potential
   Consider market opportunity, target customer, market need and growth potential.

2. Customer Validation
   Consider customer interviews, pilots, paying customers, LOIs, traction and willingness to pay.

3. Business Model Strength
   Consider revenue model, pricing, unit economics, scalability and sustainability.

4. Competitive Position
   Consider competitors, differentiation, competitive advantage and barriers to entry.

5. Technical Feasibility
   Consider required technology, architecture, implementation complexity and technical maturity.

6. Scalability
   Consider ability to handle increasing users/data, infrastructure, performance and expansion.

7. Technical Risk Management
   Higher score means better identification, mitigation and control of technical risks.

8. Evidence Strength
   Consider how strongly the founder's claims are supported by evidence and how many important evidence gaps remain.

For EACH parameter provide:
- score from 0 to 100
- confidence: HIGH, MEDIUM, or LOW
- 2-5 supporting evidence points
- 1-5 missing evidence points

Do not calculate Investment Readiness yourself. It will be calculated deterministically by the application using predefined weights.

Also provide:
- exactly 3 strengths
- exactly 3 risks
- exactly 3 recommendations
- a concise final verdict explaining the investment-readiness outcome

Return ONLY valid JSON using exactly this structure:

{{
    "market_potential": {{
        "score": 0,
        "confidence": "MEDIUM",
        "supporting_evidence": [],
        "missing_evidence": []
    }},
    "customer_validation": {{
        "score": 0,
        "confidence": "MEDIUM",
        "supporting_evidence": [],
        "missing_evidence": []
    }},
    "business_model_strength": {{
        "score": 0,
        "confidence": "MEDIUM",
        "supporting_evidence": [],
        "missing_evidence": []
    }},
    "competitive_position": {{
        "score": 0,
        "confidence": "MEDIUM",
        "supporting_evidence": [],
        "missing_evidence": []
    }},
    "technical_feasibility": {{
        "score": 0,
        "confidence": "MEDIUM",
        "supporting_evidence": [],
        "missing_evidence": []
    }},
    "scalability": {{
        "score": 0,
        "confidence": "MEDIUM",
        "supporting_evidence": [],
        "missing_evidence": []
    }},
    "technical_risk_management": {{
        "score": 0,
        "confidence": "MEDIUM",
        "supporting_evidence": [],
        "missing_evidence": []
    }},
    "evidence_strength": {{
        "score": 0,
        "confidence": "MEDIUM",
        "supporting_evidence": [],
        "missing_evidence": []
    }},
    "strengths": [],
    "risks": [],
    "recommendations": [],
    "final_verdict": ""
}}
"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a professional startup evaluation board. "
                        "Your evaluation must be evidence-based and limited "
                        "to information present in the Boardroom discussion."
                    )
                },
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )

        result = response.choices[0].message.content
        if not result:
            raise ValueError("The AI returned an empty evaluation.")

        result = result.strip()
        if result.startswith("```json"):
            result = result[7:]
        elif result.startswith("```"):
            result = result[3:]
        if result.endswith("```"):
            result = result[:-3]

        evaluation = json.loads(result.strip())

        parameters = {
            "market_potential": 0.15,
            "customer_validation": 0.15,
            "business_model_strength": 0.15,
            "competitive_position": 0.10,
            "technical_feasibility": 0.15,
            "scalability": 0.10,
            "technical_risk_management": 0.10,
            "evidence_strength": 0.10,
        }

        for key in parameters:
            if key not in evaluation:
                raise ValueError(f"Missing evaluation field: {key}")

            data = evaluation[key]
            for field in ["score", "confidence", "supporting_evidence", "missing_evidence"]:
                if field not in data:
                    raise ValueError(f"Missing {field} in {key}")

            try:
                score = float(data["score"])
            except (TypeError, ValueError):
                raise ValueError(f"Invalid score in {key}")

            if not 0 <= score <= 100:
                raise ValueError(f"Score outside 0-100 range in {key}")

            data["score"] = round(score, 2)

            if data["confidence"] not in ["HIGH", "MEDIUM", "LOW"]:
                raise ValueError(f"Invalid confidence in {key}")

            if not isinstance(data["supporting_evidence"], list):
                raise ValueError(f"supporting_evidence must be a list in {key}")
            if not isinstance(data["missing_evidence"], list):
                raise ValueError(f"missing_evidence must be a list in {key}")

        for field in ["strengths", "risks", "recommendations", "final_verdict"]:
            if field not in evaluation:
                raise ValueError(f"Missing evaluation field: {field}")

        if not isinstance(evaluation["strengths"], list):
            raise ValueError("strengths must be a list")
        if not isinstance(evaluation["risks"], list):
            raise ValueError("risks must be a list")
        if not isinstance(evaluation["recommendations"], list):
            raise ValueError("recommendations must be a list")

        # Deterministic Investment Readiness calculation.
        investment_readiness = sum(
            evaluation[key]["score"] * weight
            for key, weight in parameters.items()
        )
        investment_readiness = round(investment_readiness, 2)

        if investment_readiness >= 70:
            decision = "INVEST"
        elif investment_readiness >= 50:
            decision = "NEEDS FURTHER VALIDATION"
        else:
            decision = "NOT INVEST"

        evaluation["investment_readiness"] = investment_readiness
        evaluation["investment_decision"] = decision
        evaluation["parameter_weights"] = {
            key: int(weight * 100) for key, weight in parameters.items()
        }

        return evaluation

    except json.JSONDecodeError:
        raise HTTPException(
            status_code=500,
            detail="The AI returned an invalid evaluation format."
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Evaluation generation failed: {str(e)}"
        )


# =========================================================
# GOOGLE AUTH ROUTES
# =========================================================

@app.get("/auth/google")
def google_login(request: FastAPIRequest):

    flow = create_google_flow()

    authorization_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="select_account"
    )

    request.session["google_oauth_state"] = state
    request.session["google_code_verifier"] = flow.code_verifier

    return RedirectResponse(authorization_url)


@app.get("/auth/google/callback")
def google_callback(request: FastAPIRequest):

    if "error" in request.query_params:
        error = request.query_params.get("error", "Google authentication failed")
        return RedirectResponse(
            f"{FRONTEND_URL}/?auth_error={error}"
        )

    state = request.session.get("google_oauth_state")
    code_verifier = request.session.get("google_code_verifier")

    if not state:
        raise HTTPException(
            status_code=400,
            detail="Google OAuth session state is missing. Please try again."
        )

    if not code_verifier:
        raise HTTPException(
            status_code=400,
            detail="Google OAuth code verifier is missing. Please try again."
        )

    try:
        flow = create_google_flow(state=state)
        flow.code_verifier = code_verifier
        authorization_response = str(request.url)
        flow.fetch_token(authorization_response=authorization_response)

        credentials = flow.credentials

        if not credentials.id_token:
            raise ValueError("Google did not return an ID token.")

        user_info = id_token.verify_oauth2_token(
            credentials.id_token,
            GoogleRequest(),
            GOOGLE_CLIENT_ID,
            clock_skew_in_seconds=10
        )

        request.session["user"] = {
            "id": user_info.get("sub"),
            "email": user_info.get("email"),
            "name": user_info.get("name"),
            "picture": user_info.get("picture")
        }

        request.session.pop("google_oauth_state", None)
        request.session.pop("google_code_verifier", None)

        return RedirectResponse(
            f"{FRONTEND_URL}/?auth=success"
        )

    except Exception as exc:
        print("GOOGLE AUTH ERROR:", exc)
        return RedirectResponse(
            f"{FRONTEND_URL}/?auth_error=Google%20authentication%20failed"
        )


@app.get("/auth/me")
def current_user(request: FastAPIRequest):

    user = request.session.get("user")

    if not user:
        return {
            "authenticated": False,
            "user": None
        }

    return {
        "authenticated": True,
        "user": user
    }


@app.post("/auth/logout")
def google_logout(request: FastAPIRequest):

    request.session.pop("user", None)
    request.session.pop("google_oauth_state", None)
    request.session.pop("google_code_verifier", None)

    return {
        "success": True
    }


def require_auth(request: FastAPIRequest):

    user = request.session.get("user")

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Please sign in with Google before using Boardroom AI."
        )

    return user


# =========================================================
# HOME
# =========================================================

@app.get("/")
def home():

    return {
        "message": "Boardroom AI API is running"
    }


# =========================================================
# START BOARDROOM
# =========================================================

@app.post("/api/boardroom/start")
def start_boardroom(
    request: StartRequest,
    user: dict = Depends(require_auth)
):

    session_id = str(
        uuid.uuid4()
    )

    state = create_initial_state(
        request.founder_message
    )

    # -----------------------------------------------------
    # MODERATOR STARTS THE SESSION
    # -----------------------------------------------------

    agent_result = ask_agent(
        state
    )

    question = agent_result["question"]

    state["pressure_level"] = (
        agent_result["pressure_level"]
    )

    state["current_issue"] = (
        agent_result["issue"]
    )

    state["conversation"].append(
        {
            "role": "moderator",
            "content": question
        }
    )

    state["questions_asked"] += 1
    state["total_turns"] += 1

    sessions[session_id] = state

    save_sessions()

    return {
        "session_id": session_id,
        "agent": "moderator",
        "response": question,
        "stage": "moderator",
        "completed": False
    }


# =========================================================
# FOUNDER RESPONSE
# =========================================================

@app.post("/api/boardroom/respond")
def respond_to_boardroom(
    request: ResponseRequest,
    user: dict = Depends(require_auth)
):

    # -----------------------------------------------------
    # CHECK SESSION
    # -----------------------------------------------------

    if request.session_id not in sessions:

        raise HTTPException(
            status_code=404,
            detail="Boardroom session not found"
        )

    state = sessions[
        request.session_id
    ]

    # -----------------------------------------------------
    # PREVENT RESPONDING TO COMPLETED SESSION
    # -----------------------------------------------------

    if state["completed"]:

        return {
            "session_id": request.session_id,
            "agent": "complete",
            "response": (
                "The Boardroom discussion is already complete. "
                "Your final startup evaluation is ready."
            ),
            "stage": "complete",
            "completed": True,
            "evaluation": state.get(
                "evaluation",
                {}
            )
        }

    # =====================================================
    # STORE FOUNDER ANSWER
    # =====================================================

    state["conversation"].append(
        {
            "role": "founder",
            "content": request.founder_message
        }
    )

    # =====================================================
    # GLOBAL SAFETY LIMIT
    # =====================================================

    # If 12 board questions have already been asked,
    # this founder response completes the Boardroom.
    #
    # IMPORTANT:
    # Do NOT make another agent API call here.

    if (
        state["total_turns"]
        >= MAX_TOTAL_QUESTIONS
    ):

        state["completed"] = True
        state["stage"] = "complete"

        evaluation = generate_final_evaluation(
            state
        )

        state["evaluation"] = evaluation

        sessions[
            request.session_id
        ] = state

        save_sessions()

        return {
            "session_id": request.session_id,
            "agent": "complete",
            "response": (
                "The Boardroom discussion is complete. "
                "Your final startup evaluation is ready."
            ),
            "stage": "complete",
            "completed": True,
            "evaluation": evaluation
        }

    # =====================================================
    # CHECK CURRENT STAGE MAXIMUM
    # =====================================================

    # Example:
    #
    # Moderator asked 4 questions.
    # Founder answered question 4.
    #
    # Do NOT call Moderator again.
    # Move directly to Investor.
    #
    # Same logic:
    #
    # Investor 4 -> CTO
    # CTO 4 -> Complete
    #
    # This is backend-controlled.

    if should_force_stage_transition(state):

        move_to_next_stage(state)

        # -------------------------------------------------
        # ALL AGENTS COMPLETE
        # -------------------------------------------------

        if state["completed"]:

            evaluation = generate_final_evaluation(
                state
            )

            state["evaluation"] = evaluation

            sessions[
                request.session_id
            ] = state

            save_sessions()

            return {
                "session_id": request.session_id,
                "agent": "complete",
                "response": (
                    "The Boardroom discussion is complete. "
                    "Your final startup evaluation is ready."
                ),
                "stage": "complete",
                "completed": True,
                "evaluation": evaluation
            }

        # -------------------------------------------------
        # NEXT AGENT SPEAKS
        # -------------------------------------------------

        agent_result = ask_agent(
            state
        )

        question = agent_result[
            "question"
        ]

        state["pressure_level"] = (
            agent_result["pressure_level"]
        )

        state["current_issue"] = (
            agent_result["issue"]
        )

        state["conversation"].append(
            {
                "role": state["current_agent"],
                "content": question
            }
        )

        state["questions_asked"] += 1
        state["total_turns"] += 1

        sessions[
            request.session_id
        ] = state

        save_sessions()

        return {
            "session_id": request.session_id,
            "agent": state["current_agent"],
            "response": question,
            "stage": state["stage"],
            "completed": False
        }

    # =====================================================
    # CURRENT AGENT CONTINUES
    # =====================================================

    agent_result = ask_agent(
        state
    )

    question = agent_result[
        "question"
    ]

    status = agent_result[
        "status"
    ]

    state["pressure_level"] = (
        agent_result["pressure_level"]
    )

    state["current_issue"] = (
        agent_result["issue"]
    )

    # =====================================================
    # OPTIONAL EARLY STAGE TRANSITION
    # =====================================================

    # The current founder answer is evaluated by the
    # current agent.
    #
    # Early transition is possible ONLY after the
    # minimum 2 questions have already been asked.
    #
    # If status == "resolved":
    #     move to next agent.
    #
    # Otherwise:
    #     continue with current agent.

    if should_move_to_next_stage(
        state,
        status
    ):

        move_to_next_stage(
            state
        )

        # -------------------------------------------------
        # ALL STAGES COMPLETE
        # -------------------------------------------------

        if state["completed"]:

            evaluation = generate_final_evaluation(
                state
            )

            state["evaluation"] = evaluation

            sessions[
                request.session_id
            ] = state

            save_sessions()

            return {
                "session_id": request.session_id,
                "agent": "complete",
                "response": (
                    "The Boardroom discussion is complete. "
                    "Your final startup evaluation is ready."
                ),
                "stage": "complete",
                "completed": True,
                "evaluation": evaluation
            }

        # -------------------------------------------------
        # NEXT AGENT
        # -------------------------------------------------

        next_agent_result = ask_agent(
            state
        )

        next_question = (
            next_agent_result["question"]
        )

        state["pressure_level"] = (
            next_agent_result["pressure_level"]
        )

        state["current_issue"] = (
            next_agent_result["issue"]
        )

        state["conversation"].append(
            {
                "role": state["current_agent"],
                "content": next_question
            }
        )

        state["questions_asked"] += 1
        state["total_turns"] += 1

        sessions[
            request.session_id
        ] = state

        save_sessions()

        return {
            "session_id": request.session_id,
            "agent": state["current_agent"],
            "response": next_question,
            "stage": state["stage"],
            "completed": False
        }

    # =====================================================
    # SAME AGENT CONTINUES
    # =====================================================

    state["conversation"].append(
        {
            "role": state["current_agent"],
            "content": question
        }
    )

    state["questions_asked"] += 1
    state["total_turns"] += 1

    sessions[
        request.session_id
    ] = state

    # IMPORTANT:
    # This was missing in the previous version.
    # Persist every new question immediately.

    save_sessions()

    return {
        "session_id": request.session_id,
        "agent": state["current_agent"],
        "response": question,
        "stage": state["stage"],
        "completed": False
    }



# =========================================================
# DOWNLOAD BOARDROOM REPORT
# =========================================================

@app.get("/api/boardroom/report/{session_id}")
def download_boardroom_report(
    session_id: str,
    user: dict = Depends(require_auth)
):
    if session_id not in sessions:
        raise HTTPException(
            status_code=404,
            detail="Boardroom session not found"
        )

    state = sessions[session_id]
    evaluation = state.get("evaluation") or {}
    conversation = state.get("conversation") or []

    try:
        from html import escape
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            SimpleDocTemplate,
            Paragraph,
            Spacer,
            Table,
            TableStyle,
            PageBreak
        )
    except ImportError:
        raise HTTPException(
            status_code=500,
            detail="PDF report support is not installed. Run: pip install reportlab"
        )

    from io import BytesIO
    from datetime import datetime

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        fontSize=22,
        leading=26,
        spaceAfter=6
    )

    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        alignment=TA_CENTER,
        fontSize=10,
        textColor=colors.HexColor("#667085"),
        spaceAfter=18
    )

    heading_style = ParagraphStyle(
        "ReportHeading",
        parent=styles["Heading2"],
        fontSize=14,
        leading=18,
        spaceBefore=10,
        spaceAfter=8
    )

    body_style = ParagraphStyle(
        "ReportBody",
        parent=styles["BodyText"],
        fontSize=9.5,
        leading=14,
        spaceAfter=6
    )

    small_style = ParagraphStyle(
        "ReportSmall",
        parent=styles["BodyText"],
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#667085")
    )

    story = []

    story.append(Paragraph("BOARDROOM AI", title_style))
    story.append(Paragraph("Startup Evaluation Report", subtitle_style))

    story.append(Paragraph("Session Overview", heading_style))

    founder_pitch = ""
    if conversation:
        for message in conversation:
            if message.get("role") == "founder":
                founder_pitch = message.get("content", "")
                break

    overview_data = [
        ["Session ID", session_id],
        ["Founder", user.get("name") or user.get("email") or "Founder"],
        ["Email", user.get("email") or "—"],
        ["Generated", datetime.now().strftime("%d %b %Y, %I:%M %p")],
    ]

    overview_table = Table(
        [[Paragraph(escape(str(k)), body_style),
          Paragraph(escape(str(v)), body_style)]
         for k, v in overview_data],
        colWidths=[38 * mm, 130 * mm]
    )

    overview_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D0D5DD")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F2F4F7")),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    story.append(overview_table)

    story.append(Paragraph("Founder Pitch", heading_style))
    story.append(Paragraph(
        escape(founder_pitch or "No founder pitch recorded."),
        body_style
    ))

    story.append(PageBreak())
    story.append(Paragraph("Complete Boardroom Conversation", heading_style))

    for index, message in enumerate(conversation, start=1):
        role = str(message.get("role", "board member")).upper()
        content = escape(str(message.get("content", "")))

        story.append(
            Paragraph(
                f"<b>{index}. {escape(role)}</b>",
                body_style
            )
        )
        story.append(Paragraph(content, body_style))
        story.append(Spacer(1, 3))

    story.append(PageBreak())
    story.append(Paragraph("Final Evaluation", heading_style))

    score_rows = [
        ["Parameter", "Score", "Confidence", "Weight"],
        [
            "Investment Readiness",
            str(evaluation.get("investment_readiness", "—")),
            "—",
            "100%",
        ],
    ]

    categories = [
        ("Market Potential", "market_potential"),
        ("Customer Validation", "customer_validation"),
        ("Business Model Strength", "business_model_strength"),
        ("Competitive Position", "competitive_position"),
        ("Technical Feasibility", "technical_feasibility"),
        ("Scalability", "scalability"),
        ("Technical Risk Management", "technical_risk_management"),
        ("Evidence Strength", "evidence_strength"),
    ]

    for label, key in categories:
        data = evaluation.get(key) or {}
        weights = evaluation.get("parameter_weights") or {}
        score_rows.append([
            label,
            str(data.get("score", "—")),
            str(data.get("confidence", "—")).upper(),
            f"{weights.get(key, '—')}%"
        ])

    score_table = Table(
        [[Paragraph(escape(str(cell)), body_style) for cell in row]
         for row in score_rows],
        colWidths=[70 * mm, 28 * mm, 40 * mm, 25 * mm]
    )

    score_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D0D5DD")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2F4F7")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(score_table)

    for label, key in categories:
        data = evaluation.get(key) or {}

        story.append(Paragraph(label, heading_style))

        story.append(Paragraph(
            "<b>Supporting Evidence</b>",
            body_style
        ))

        evidence = data.get("supporting_evidence") or []
        for item in evidence:
            story.append(
                Paragraph(
                    "• " + escape(str(item)),
                    body_style
                )
            )

        story.append(Paragraph(
            "<b>Missing Evidence</b>",
            body_style
        ))

        missing = data.get("missing_evidence") or []
        for item in missing:
            story.append(
                Paragraph(
                    "• " + escape(str(item)),
                    body_style
                )
            )

    sections = [
        ("Key Strengths", evaluation.get("strengths") or []),
        ("Key Risks", evaluation.get("risks") or []),
        ("Recommendations", evaluation.get("recommendations") or []),
    ]

    for heading, items in sections:
        story.append(Paragraph(heading, heading_style))
        for item in items:
            story.append(
                Paragraph(
                    "• " + escape(str(item)),
                    body_style
                )
            )

    story.append(Paragraph("Investment Decision", heading_style))
    story.append(Paragraph(
        f"<b>{escape(str(evaluation.get('investment_decision', '—')))}</b>",
        body_style
    ))

    story.append(Paragraph("Final Verdict", heading_style))
    story.append(Paragraph(
        escape(str(evaluation.get("final_verdict", "No final verdict returned."))),
        body_style
    ))

    story.append(Spacer(1, 18))
    story.append(Paragraph(
        "Generated by Boardroom AI — AI-powered multi-agent startup evaluation.",
        small_style
    ))

    doc.build(story)

    pdf_bytes = buffer.getvalue()
    filename = f"Boardroom_AI_Report_{session_id[:8]}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


# =========================================================
# FINAL EVALUATION ENDPOINT
# =========================================================

@app.post("/api/boardroom/evaluate")
def evaluate_boardroom(
    request: EvaluationRequest,
    user: dict = Depends(require_auth)
):

    # -----------------------------------------------------
    # CHECK SESSION
    # -----------------------------------------------------

    if request.session_id not in sessions:

        raise HTTPException(
            status_code=404,
            detail="Boardroom session not found"
        )

    state = sessions[
        request.session_id
    ]

    # -----------------------------------------------------
    # CHECK COMPLETION
    # -----------------------------------------------------

    if not state["completed"]:

        raise HTTPException(
            status_code=400,
            detail=(
                "Boardroom discussion "
                "is not complete yet."
            )
        )

    # -----------------------------------------------------
    # RETURN EXISTING EVALUATION
    # -----------------------------------------------------

    if state.get("evaluation"):

        return {
            "session_id": request.session_id,
            "evaluation": state["evaluation"]
        }

    # -----------------------------------------------------
    # GENERATE IF NECESSARY
    # -----------------------------------------------------

    evaluation = generate_final_evaluation(
        state
    )

    state["evaluation"] = evaluation

    sessions[
        request.session_id
    ] = state

    save_sessions()

    return {
        "session_id": request.session_id,
        "evaluation": evaluation
    }




