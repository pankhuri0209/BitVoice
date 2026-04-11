#!/usr/bin/env python3
"""
Seed the database with pre-created demo wallets for the hackathon pitch.

Run AFTER:
  bash scripts/setup_demo_wallets.sh
  (accept Nunchuk invites in the mobile app)
  nunchuk sandbox finalize <SANDBOX_ID> --json   ← for each user

Usage:
    python scripts/seed_db.py
"""

import asyncio
import hashlib
import os
import sys

# Allow imports from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import bcrypt
from dotenv import load_dotenv

load_dotenv()

# ── Fill these in after running setup_demo_wallets.sh ────────────────────────

DEMO_USERS = [
    {
        "phone": "+1XXXXXXXXXX",           # Alice's demo phone number
        "pin": "123456",
        "wallet_id": "ALICE_WALLET_ID",    # output of: nunchuk sandbox finalize <sandbox>
        "sandbox_id": "ALICE_SANDBOX_ID",
        "agent_xfp": "ALICE_XFP",
        "email": "alice@example.com",
        "name": "Alice",
    },
    {
        "phone": "+1YYYYYYYYYY",           # Bob's demo phone number
        "pin": "654321",
        "wallet_id": "BOB_WALLET_ID",
        "sandbox_id": "BOB_SANDBOX_ID",
        "agent_xfp": "BOB_XFP",
        "email": "bob@example.com",
        "name": "Bob",
    },
]

# ─────────────────────────────────────────────────────────────────────────────


async def seed() -> None:
    from database import Base, async_session, engine
    from models import Contact, User
    from sqlalchemy import select

    # Ensure tables exist
    async with engine.begin() as conn:
        import models  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as db:
        # ── Users ──────────────────────────────────────────────────────────────
        user_ids: dict[str, int] = {}
        for u in DEMO_USERS:
            phone_hash = hashlib.sha256(u["phone"].encode()).hexdigest()
            existing = await db.execute(select(User).where(User.phone_hash == phone_hash))
            if existing.scalar_one_or_none():
                print(f"  User {u['email']} already exists — skipping.")
                # Still need the ID for contacts
                r = await db.execute(select(User).where(User.phone_hash == phone_hash))
                user_ids[u["name"]] = r.scalar_one().id
                continue

            pin_hash = bcrypt.hashpw(u["pin"].encode(), bcrypt.gensalt()).decode()
            user = User(
                phone_hash=phone_hash,
                pin_hash=pin_hash,
                nunchuk_wallet_id=u["wallet_id"],
                nunchuk_sandbox_id=u["sandbox_id"],
                agent_key_xfp=u["agent_xfp"],
                email=u["email"],
                wallet_status="active",
            )
            db.add(user)
            await db.flush()        # get auto-generated id
            user_ids[u["name"]] = user.id
            print(f"  Added user: {u['email']} (id={user.id})")

        await db.commit()

        # ── Cross-contacts: Alice knows Bob, Bob knows Alice ───────────────────
        alice_id = user_ids.get("Alice")
        bob_id = user_ids.get("Bob")

        bob_wallet = next((u["wallet_id"] for u in DEMO_USERS if u["name"] == "Bob"), "")
        alice_wallet = next((u["wallet_id"] for u in DEMO_USERS if u["name"] == "Alice"), "")
        bob_phone = next((u["phone"] for u in DEMO_USERS if u["name"] == "Bob"), "")
        alice_phone = next((u["phone"] for u in DEMO_USERS if u["name"] == "Alice"), "")

        contacts_to_add = [
            Contact(
                owner_user_id=alice_id,
                name="bob",
                contact_wallet_id=bob_wallet,
                phone_hash=hashlib.sha256(bob_phone.encode()).hexdigest(),
            ),
            Contact(
                owner_user_id=bob_id,
                name="alice",
                contact_wallet_id=alice_wallet,
                phone_hash=hashlib.sha256(alice_phone.encode()).hexdigest(),
            ),
        ]

        for contact in contacts_to_add:
            db.add(contact)
            print(f"  Added contact: {contact.name!r} for user_id={contact.owner_user_id}")

        await db.commit()

    print("\nSeed complete! Ready for demo.")


if __name__ == "__main__":
    asyncio.run(seed())
