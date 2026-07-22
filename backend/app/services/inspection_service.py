"""
EchoScan Edge – Inspection Session Service
Manages in-memory inspection sessions.  Each session is created via
POST /start-inspection and referenced during POST /analyze.

In production, replace the dict store with a Redis or database backend.
"""

import uuid
from datetime import datetime, timedelta
from typing import Dict, Optional

from app.config import Settings
from app.models.response_models import InspectionSession
from app.utils.logger import logger


class InspectionService:
    """
    Lightweight in-memory session store.
    Thread-safety note: FastAPI runs async on a single event loop thread
    so a plain dict is safe here for an MVP.  Use asyncio.Lock for
    concurrent worker deployments.
    """

    def __init__(self, settings: Settings):
        self._sessions: Dict[str, InspectionSession] = {}
        self._ttl = timedelta(seconds=settings.SESSION_TTL_SECONDS)

    # ─────────────────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────────────────

    def create_session(
        self,
        material: str,
        grid_location: str,
        inspector_id: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> InspectionSession:
        """
        Create and store a new inspection session.

        Returns:
            InspectionSession with a fresh UUID.
        """
        session_id = str(uuid.uuid4())
        session = InspectionSession(
            session_id=session_id,
            material=material,
            grid_location=grid_location,
            status="ready",
            created_at=datetime.utcnow(),
            inspector_id=inspector_id,
            notes=notes,
        )
        self._sessions[session_id] = session
        logger.info(
            "Session created | id=%s | material=%s | grid=%s",
            session_id, material, grid_location,
        )
        return session

    def get_session(self, session_id: str) -> Optional[InspectionSession]:
        """
        Retrieve a session by ID.  Returns None if not found or expired.
        """
        self._evict_expired()
        return self._sessions.get(session_id)

    def update_status(self, session_id: str, status: str) -> None:
        """Update the status field of an existing session."""
        session = self._sessions.get(session_id)
        if session:
            self._sessions[session_id] = session.model_copy(update={"status": status})
            logger.debug("Session %s → status=%s", session_id, status)

    def list_sessions(self) -> list[InspectionSession]:
        """Return all active (non-expired) sessions."""
        self._evict_expired()
        return list(self._sessions.values())

    def session_count(self) -> int:
        self._evict_expired()
        return len(self._sessions)

    # ─────────────────────────────────────────────────────────────────────────
    # Private helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _evict_expired(self) -> None:
        """Remove sessions older than SESSION_TTL_SECONDS."""
        now = datetime.utcnow()
        expired = [
            sid for sid, s in self._sessions.items()
            if now - s.created_at > self._ttl
        ]
        for sid in expired:
            del self._sessions[sid]
            logger.debug("Session expired + evicted: %s", sid)
