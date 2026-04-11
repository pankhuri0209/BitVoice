"""
NunchukService — wraps the Nunchuk CLI (nunchuk-cli npm package) via subprocess.

Every CLI call uses --json so output is machine-parseable.
Blocking subprocess.run() calls are dispatched to a thread pool via asyncio.to_thread()
so they don't block the FastAPI event loop.
"""

import asyncio
import json
import logging
import random
import string
import subprocess

logger = logging.getLogger(__name__)


class NunchukError(Exception):
    """Raised when the Nunchuk CLI exits non-zero."""


# ---------------------------------------------------------------------------
# Low-level CLI runner
# ---------------------------------------------------------------------------

async def _run_cli(args: list[str]) -> dict:
    """Run a nunchuk CLI command with --json and return parsed output."""
    cmd = ["nunchuk", *args, "--json"]
    logger.debug("nunchuk cmd: %s", " ".join(cmd))

    result = await asyncio.to_thread(
        subprocess.run,
        cmd,
        capture_output=True,
        text=True,
        timeout=30,
    )

    if result.returncode != 0:
        raise NunchukError(result.stderr.strip() or f"nunchuk exited {result.returncode}")

    if not result.stdout.strip():
        return {}

    return json.loads(result.stdout)


# ---------------------------------------------------------------------------
# NunchukService — per-wallet operations
# ---------------------------------------------------------------------------

class NunchukService:
    def __init__(self, wallet_id: str, agent_xfp: str):
        self.wallet_id = wallet_id
        self.agent_xfp = agent_xfp

    async def get_balance(self) -> dict:
        """Return confirmed and unconfirmed balances in satoshis."""
        data = await _run_cli(["wallet", "get", self.wallet_id])
        return {
            "confirmed_sats": int(data.get("confirmedBalance", data.get("confirmed_sats", 0))),
            "unconfirmed_sats": int(data.get("unconfirmedBalance", data.get("unconfirmed_sats", 0))),
        }

    async def get_receive_address(self) -> str:
        """Return a fresh Bitcoin receive address for this wallet."""
        data = await _run_cli(["wallet", "address", "get", self.wallet_id])
        return data.get("address", data.get("addr", ""))

    async def convert_currency(self, amount: float, from_cur: str, to_cur: str) -> float:
        """Convert between currencies using Nunchuk's built-in price feed.

        Examples:
            await svc.convert_currency(10.0, "USD", "sat")  → 15432.0
            await svc.convert_currency(15432, "sat", "USD") → 10.0
        """
        data = await _run_cli(["currency", "convert", str(amount), from_cur, to_cur])
        return float(data.get("amount", data.get("result", 0.0)))

    async def send_bitcoin(self, to_address: str, amount_sats: int) -> dict:
        """
        Execute a 3-step send: create → sign → broadcast.

        Returns:
            {"status": "sent", "tx_id": str, "fee_sats": int}
          or:
            {"status": "needs_approval", "tx_id": str, "message": str}
        """
        tx_id = ""
        try:
            # Step 1 — create the unsigned PSBT
            create_data = await _run_cli([
                "tx", "create",
                "--wallet", self.wallet_id,
                "--to", to_address,
                "--amount", str(amount_sats),
            ])
            tx_id = create_data.get("txId", create_data.get("id", ""))

            # Step 2 — sign with the agent key
            await _run_cli([
                "tx", "sign",
                "--wallet", self.wallet_id,
                "--tx-id", tx_id,
                "--fingerprint", self.agent_xfp,
            ])

            # Step 3 — broadcast to the network
            broadcast_data = await _run_cli([
                "tx", "broadcast",
                "--wallet", self.wallet_id,
                "--tx-id", tx_id,
            ])

            return {
                "status": "sent",
                "tx_id": tx_id,
                "fee_sats": int(broadcast_data.get("fee", broadcast_data.get("fee_sats", 0))),
            }

        except NunchukError as exc:
            error_lower = str(exc).lower()
            if "pending" in error_lower or "signature" in error_lower:
                # Transaction is over the auto-broadcast policy limit; needs manual co-sign
                return {
                    "status": "needs_approval",
                    "tx_id": tx_id,
                    "message": "Transaction requires co-signer approval in the Nunchuk app.",
                }
            raise

    async def list_transactions(self, limit: int = 5) -> list:
        """Return the most recent `limit` transactions from the wallet."""
        data = await _run_cli(["tx", "list", "--wallet", self.wallet_id])
        txns = data if isinstance(data, list) else data.get("transactions", [])
        return txns[:limit]


# ---------------------------------------------------------------------------
# Wallet lifecycle — module-level (no wallet_id yet during registration)
# ---------------------------------------------------------------------------

async def create_user_wallet(user_email: str) -> dict:
    """
    Provision a new 2-of-3 multisig sandbox wallet for a new user.

    Steps:
      1. Generate a unique agent key
      2. Create a sandbox (2-of-3 multisig template)
      3. Enable the Nunchuk platform key as the third co-signer
      4. Add the agent key to slot 0
      5. Set a $50/day auto-broadcast spending policy
      6. Send an invitation to the user's email

    Returns {"sandbox_id": str, "agent_xfp": str, "status": "awaiting_user_join"}
    """
    suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=6))

    # 1. Generate agent signing key
    key_data = await _run_cli(["key", "generate", "--name", f"bitvoice-agent-{suffix}"])
    agent_xfp = key_data.get("masterFingerprint", key_data.get("xfp", ""))

    # 2. Create sandbox (multisig template)
    sandbox_data = await _run_cli([
        "sandbox", "create",
        "--name", "BitVoice Wallet",
        "--m", "2",
        "--n", "3",
    ])
    sandbox_id = sandbox_data.get("id", sandbox_data.get("sandboxId", ""))

    # 3. Enable the Nunchuk platform key as a co-signer
    await _run_cli(["sandbox", "platform-key", "enable", sandbox_id])

    # 4. Slot 0 = agent key (signs automatically within policy)
    await _run_cli([
        "sandbox", "add-key", sandbox_id,
        "--slot", "0",
        "--fingerprint", agent_xfp,
    ])

    # 5. Auto-broadcast up to $50 USD per day; larger txs need Nunchuk app approval
    await _run_cli([
        "sandbox", "platform-key", "set-policy", sandbox_id,
        "--auto-broadcast",
        "--limit-amount", "50",
        "--limit-currency", "USD",
        "--limit-interval", "DAILY",
    ])

    # 6. Invite user by email (they accept in the Nunchuk mobile app)
    await _run_cli(["invitation", "send", sandbox_id, user_email])

    return {
        "sandbox_id": sandbox_id,
        "agent_xfp": agent_xfp,
        "status": "awaiting_user_join",
    }


async def check_sandbox_ready(sandbox_id: str) -> bool:
    """Return True when all key slots in the sandbox are filled (user accepted invite)."""
    try:
        data = await _run_cli(["sandbox", "get", sandbox_id])
        keys = data.get("keys", [])
        total_slots = int(data.get("n", 3))
        filled = sum(1 for k in keys if k.get("fingerprint") or k.get("xfp"))
        return filled >= total_slots
    except NunchukError:
        return False


async def finalize_wallet(sandbox_id: str) -> str:
    """Finalize the sandbox into a live wallet. Returns the wallet_id."""
    data = await _run_cli(["sandbox", "finalize", sandbox_id])
    return data.get("id", data.get("walletId", ""))
