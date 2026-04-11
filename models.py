from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, String

from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    phone_hash = Column(String, unique=True, nullable=False)
    pin_hash = Column(String, nullable=False)
    nunchuk_wallet_id = Column(String, nullable=True)
    nunchuk_sandbox_id = Column(String, nullable=True)
    agent_key_xfp = Column(String, nullable=True)
    email = Column(String, nullable=True)
    # "pending_invite" | "pending_finalize" | "active"
    wallet_status = Column(String, nullable=False, default="pending_invite")
    failed_pin_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (Index("ix_users_phone_hash", "phone_hash"),)


class Contact(Base):
    __tablename__ = "contacts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String, nullable=False)            # lowercased for matching
    phone_hash = Column(String, nullable=True)        # if contact is also a BitVoice user
    btc_address = Column(String, nullable=True)       # raw Bitcoin address
    contact_wallet_id = Column(String, nullable=True) # Nunchuk wallet ID
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class TransactionLog(Base):
    __tablename__ = "transaction_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    tx_type = Column(String, nullable=False)          # "send" | "receive"
    amount_sats = Column(Integer, nullable=False)
    amount_usd = Column(Float, nullable=False)
    recipient_name = Column(String, nullable=True)
    recipient_address = Column(String, nullable=True)
    nunchuk_tx_id = Column(String, nullable=True)
    status = Column(String, nullable=False)           # "broadcast" | "pending_approval" | "failed"
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
