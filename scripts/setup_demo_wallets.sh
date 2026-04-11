#!/bin/bash
# Pre-create two funded testnet wallets for the hackathon demo.
# Run this BEFORE the pitch and update seed_db.py with the output values.
#
# Prerequisites:
#   npm install -g nunchuk-cli
#   nunchuk auth login
#
# Usage:
#   bash scripts/setup_demo_wallets.sh alice@example.com bob@example.com

set -e

ALICE_EMAIL=${1:-"alice@example.com"}
BOB_EMAIL=${2:-"bob@example.com"}

echo "=== BitVoice demo wallet setup ==="
echo "Alice: $ALICE_EMAIL"
echo "Bob:   $BOB_EMAIL"
echo ""

echo "[1/8] Setting network to testnet..."
nunchuk network set testnet

# ── Alice ─────────────────────────────────────────────────────────────────────

echo "[2/8] Generating agent key for Alice..."
nunchuk key generate --name "demo-agent-A" --json > /tmp/key_a.json
XFP_A=$(python3 -c "import sys,json; d=json.load(open('/tmp/key_a.json')); print(d.get('masterFingerprint') or d.get('xfp',''))")
echo "  Alice agent XFP: $XFP_A"

echo "[3/8] Creating Alice's sandbox (2-of-3 multisig)..."
nunchuk sandbox create --name "Demo-Alice" --m 2 --n 3 --json > /tmp/sandbox_a.json
SANDBOX_A=$(python3 -c "import sys,json; d=json.load(open('/tmp/sandbox_a.json')); print(d.get('id') or d.get('sandboxId',''))")
echo "  Alice sandbox ID: $SANDBOX_A"

echo "[4/8] Configuring Alice's platform key & spending policy..."
nunchuk sandbox platform-key enable "$SANDBOX_A" --json > /dev/null
nunchuk sandbox add-key "$SANDBOX_A" --slot 0 --fingerprint "$XFP_A" --json > /dev/null
nunchuk sandbox platform-key set-policy "$SANDBOX_A" \
  --auto-broadcast --limit-amount 50 --limit-currency USD --limit-interval DAILY --json > /dev/null

# ── Bob ───────────────────────────────────────────────────────────────────────

echo "[5/8] Generating agent key for Bob..."
nunchuk key generate --name "demo-agent-B" --json > /tmp/key_b.json
XFP_B=$(python3 -c "import sys,json; d=json.load(open('/tmp/key_b.json')); print(d.get('masterFingerprint') or d.get('xfp',''))")
echo "  Bob agent XFP: $XFP_B"

echo "[6/8] Creating Bob's sandbox (2-of-3 multisig)..."
nunchuk sandbox create --name "Demo-Bob" --m 2 --n 3 --json > /tmp/sandbox_b.json
SANDBOX_B=$(python3 -c "import sys,json; d=json.load(open('/tmp/sandbox_b.json')); print(d.get('id') or d.get('sandboxId',''))")
echo "  Bob sandbox ID: $SANDBOX_B"

echo "[7/8] Configuring Bob's platform key & spending policy..."
nunchuk sandbox platform-key enable "$SANDBOX_B" --json > /dev/null
nunchuk sandbox add-key "$SANDBOX_B" --slot 0 --fingerprint "$XFP_B" --json > /dev/null
nunchuk sandbox platform-key set-policy "$SANDBOX_B" \
  --auto-broadcast --limit-amount 50 --limit-currency USD --limit-interval DAILY --json > /dev/null

echo "[8/8] Sending wallet invitations..."
nunchuk invitation send "$SANDBOX_A" "$ALICE_EMAIL" --json > /dev/null
nunchuk invitation send "$SANDBOX_B" "$BOB_EMAIL"   --json > /dev/null

# ── Summary ───────────────────────────────────────────────────────────────────

echo ""
echo "=========================================================="
echo "  SETUP COMPLETE — SAVE THESE VALUES FOR seed_db.py"
echo "=========================================================="
echo ""
echo "ALICE_SANDBOX=$SANDBOX_A"
echo "ALICE_XFP=$XFP_A"
echo ""
echo "BOB_SANDBOX=$SANDBOX_B"
echo "BOB_XFP=$XFP_B"
echo ""
echo "NEXT STEPS:"
echo "  1. Both demo users: accept the Nunchuk app invitation from email"
echo "  2. Finalize Alice's wallet:"
echo "       nunchuk sandbox finalize $SANDBOX_A --json"
echo "  3. Finalize Bob's wallet:"
echo "       nunchuk sandbox finalize $SANDBOX_B --json"
echo "  4. Fund Alice's wallet from the testnet faucet:"
echo "       https://testnet-faucet.mempool.co/"
echo "  5. Update DEMO_USERS in scripts/seed_db.py with wallet IDs & XFPs"
echo "  6. Run:  python scripts/seed_db.py"
echo "=========================================================="
