from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
import logging
from datetime import datetime
from typing import Dict

# ─────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("IntegratedSystem")

# ─────────────────────────────────────────────
# Safe Imports (avoid crashes if modules missing)
# ─────────────────────────────────────────────
ProctorSystem = None
SessionLocal = None
InterviewSession = None
AnswerEvaluation = None
AudioTranscript = None
FacePoseEvent = None
ObjectDetectionEvent = None
LLMEvaluator = None

try:
    from database_integration import (
        SessionLocal,
        InterviewSession,
        ObjectDetectionEvent,
        FacePoseEvent,
        AudioTranscript,
        AnswerEvaluation
    )
    logger.info("Database modules loaded")
except Exception as e:
    logger.warning(f"Database module missing: {e}")

try:
    from integrated_proctor import ProctorSystem
except Exception as e:
    logger.warning(f"Proctor module missing: {e}")

try:
    from app.services.llm_evaluator import LLMEvaluator
except Exception as e:
    logger.warning(f"LLM evaluator missing: {e}")

# ─────────────────────────────────────────────
# FastAPI App
# ─────────────────────────────────────────────
app = FastAPI(
    title="Integrated AI Interview System",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────
# Services
# ─────────────────────────────────────────────
try:
    evaluator = LLMEvaluator() if LLMEvaluator else None
except Exception as e:
    logger.warning(f"Evaluator initialization failed: {e}")
    evaluator = None

_session_risk: Dict[int, dict] = {}

# ─────────────────────────────────────────────
# DB Dependency
# ─────────────────────────────────────────────
def get_db():
    if SessionLocal is None:
        raise HTTPException(
            status_code=500,
            detail="Database module not available"
        )

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ─────────────────────────────────────────────
# Health Endpoint
# ─────────────────────────────────────────────
@app.get("/")
async def root():
    return {
        "message": "AI Interview System Running",
        "version": "1.0.0",
        "docs": "/docs"
    }

# ─────────────────────────────────────────────
# Start Session
# ─────────────────────────────────────────────
@app.post("/session/start")
async def start_session(user_id: int, db: Session = Depends(get_db)):

    if InterviewSession is None:
        raise HTTPException(status_code=500, detail="DB model missing")

    new_session = InterviewSession(
        user_id=user_id,
        status="IN_PROGRESS"
    )

    db.add(new_session)
    db.commit()
    db.refresh(new_session)

    _session_risk[new_session.id] = {"risk": 0}

    return {
        "session_id": new_session.id,
        "status": "started"
    }

# ─────────────────────────────────────────────
# WebSocket Proctor
# ─────────────────────────────────────────────
@app.websocket("/ws/proctor/{session_id}")
async def proctor_ws(websocket: WebSocket, session_id: int):

    await websocket.accept()
    logger.info(f"Proctor connected for session {session_id}")

    if session_id not in _session_risk:
        _session_risk[session_id] = {"risk": 0}

    try:
        while True:

            data = await websocket.receive_text()

            risk = _session_risk.get(session_id, {}).get("risk", 0)

            await websocket.send_json({
                "risk_score": risk,
                "status": "active"
            })

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for session {session_id}")

# ─────────────────────────────────────────────
# Evaluate Answer
# ─────────────────────────────────────────────
@app.post("/session/{session_id}/evaluate")
async def evaluate_answer(
    session_id: int,
    question_id: str,
    answer_text: str,
    db: Session = Depends(get_db)
):

    score = 0
    feedback = "Evaluation module not available"

    if evaluator:
        try:
            result = evaluator.evaluate_answer(answer_text)
            score = result.score
            feedback = result.feedback
        except Exception as e:
            logger.error(f"Evaluation error: {e}")

    if AnswerEvaluation:

        db_eval = AnswerEvaluation(
            session_id=session_id,
            question_id=question_id,
            candidate_answer=answer_text,
            ai_relevance_score=score,
            ai_feedback=feedback
        )

        db.add(db_eval)
        db.commit()

    return {
        "score": score,
        "feedback": feedback
    }

# ─────────────────────────────────────────────
# End Session
# ─────────────────────────────────────────────
@app.post("/session/{session_id}/end")
async def end_session(session_id: int, db: Session = Depends(get_db)):

    if InterviewSession is None:
        raise HTTPException(status_code=500, detail="DB model missing")

    session = db.query(InterviewSession).filter(
        InterviewSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session.status = "COMPLETED"
    session.end_time = datetime.now()

    db.commit()

    return {
        "session_id": session_id,
        "status": "completed"
    }

# ─────────────────────────────────────────────
# Run Server
# ─────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)