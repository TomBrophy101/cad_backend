from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String, Text
from .database import Base


def utc_now():
    return datetime.now(timezone.utc)


class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True)
    password = Column(String)
    password_fingerprint = Column(String, default="")
    verdict = Column(String, default="AUTHENTIC")
    risk_score = Column(Integer, default=0)
    matched_username = Column(String, nullable=True)
    matched_account_id = Column(Integer, nullable=True)
    signals_json = Column(Text, default="{}")
    review_status = Column(String, default="AUTO")
    client_ip = Column(String, default="unknown")
    user_agent = Column(String, default="unknown")
    created_at = Column(DateTime, default=utc_now)
