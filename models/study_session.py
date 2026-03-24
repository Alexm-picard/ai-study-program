"""Study session model."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Column, Integer, Float, DateTime, ForeignKey, ARRAY, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from models.database import Base


class StudySession(Base):
    """Study session model for tracking learning activities."""

    __tablename__ = "study_sessions"

    session_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=False, index=True)
    start_time = Column(DateTime, nullable=False, default=datetime.utcnow)
    end_time = Column(DateTime, nullable=True)
    questions_asked = Column(Integer, nullable=False, default=0)
    flashcards_reviewed = Column(Integer, nullable=False, default=0)
    average_confidence = Column(Float, nullable=False, default=0.0)
    topics_discussed = Column(ARRAY(String), nullable=True)

    # Relationships
    user = relationship("User", back_populates="study_sessions")

    def __repr__(self):
        return f"<StudySession(session_id={self.session_id}, user_id={self.user_id}, start={self.start_time})>"
