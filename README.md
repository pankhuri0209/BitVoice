# BitVoice — Bitcoin by Phone

A voice-first Bitcoin wallet controlled entirely via phone call.  
Users call a Twilio number, authenticate with a PIN, and use natural speech to check balances, send Bitcoin, receive Bitcoin, and view transaction history.

Built for the **MIT Bitcoin Hackathon 2026**.

---

## How It Works

```
Caller dials Twilio number
  → FastAPI webhook receives call
  → User authenticates with 6-digit PIN (DTMF)
  → User speaks a command (recorded)
  → Whisper transcribes the audio
  → GPT-4o-mini parses the intent
  → Nunchuk CLI executes the Bitcoin operation
  → TwiML speaks the result back to the caller
```

**Wallet layer:** 2-of-3 multisig via Nunchuk hosted API — no local node, no Lightning.  
**Spending policy:** Transactions under $50/day auto-broadcast; larger amounts require Nunchuk app co-sign.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.11+, FastAPI, Uvicorn |
| Database | SQLite via SQLAlchemy (async + aiosqlite) |
| Voice | Twilio Programmable Voice (TwiML) |
| SMS | Twilio Messages API |
| Speech-to-Text | OpenAI Whisper API |
| Intent Parsing | OpenAI GPT-4o-mini |
| Wallet | Nunchuk CLI (`nunchuk-cli` npm package) |
| Auth | bcrypt PIN hashing |
| Tunnel | ngrok |

---

## Prerequisites

1. **Python 3.11+** and **pip**
2. **Node.js 18+** and **npm**
3. **Nunchuk CLI** installed and authenticated:
   ```bash
   npm install -g nunchuk-cli
   nunchuk auth login
   ```
4. **ngrok** for local tunnel: [download](https://ngrok.com/download)
5. A **Twilio account** with a voice-capable phone number
6. An **OpenAI API key** with access to Whisper and GPT-4o-mini

---

## Setup

### 1. Clone and install dependencies

```bash
git clone https://github.com/your-org/bitvoice.git
cd bitvoice
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and fill in all values:

```
TWILIO_ACCOUNT_SID=ACxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxx
TWILIO_PHONE_NUMBER=+1XXXXXXXXXX
OPENAI_API_KEY=sk-xxxxxxxxxx
NUNCHUK_AGENT_XFP=a1b2c3d4        # leave blank for now; set per-user in DB
DATABASE_URL=sqlite+aiosqlite:///./bitvoice.db
SECRET_KEY=<random string>
BASE_URL=https://xxxx.ngrok-free.app
SKIP_TWILIO_VALIDATION=true        # set false in production
```

### 3. Start the server

```bash
uvicorn main:app --reload --port 8000
```

The database tables are created automatically on first startup.

### 4. Start the ngrok tunnel

```bash
ngrok http 8000
```

Copy the `https://xxxx.ngrok-free.app` URL into your `.env` as `BASE_URL`.

### 5. Configure Twilio

In the [Twilio Console](https://console.twilio.com/):

1. Go to **Phone Numbers → Manage → Active Numbers**
2. Click your BitVoice number
3. Under **Voice & Fax → A Call Comes In**, set:
   - **Webhook:** `https://xxxx.ngrok-free.app/voice/incoming`
   - **HTTP Method:** `POST`
4. Save.

---

## Hackathon Demo Setup

For a live demo without going through the full registration flow:

### Step 1 — Pre-create wallets

```bash
bash scripts/setup_demo_wallets.sh alice@example.com bob@example.com
```

This prints sandbox IDs and XFPs. Accept both wallet invites in the Nunchuk app, then finalize:

```bash
nunchuk sandbox finalize <ALICE_SANDBOX_ID> --json
nunchuk sandbox finalize <BOB_SANDBOX_ID> --json
```

### Step 2 — Fund Alice's wallet

Use the testnet faucet: https://testnet-faucet.mempool.co/

### Step 3 — Seed the database

Edit `scripts/seed_db.py` and fill in the `DEMO_USERS` array with:
- Phone numbers for Alice and Bob
- The wallet IDs from the finalize step above
- The XFPs from the setup script output

Then run:

```bash
python scripts/seed_db.py
```

### Step 4 — Call the number

- Call the Twilio number from Alice's phone
- Enter PIN `123456`
- Say "Send 5 dollars to Bob" or "Check balance"

---

## Project Structure

```
bitvoice/
├── main.py                     # FastAPI app entry point
├── config.py                   # Settings from .env
├── database.py                 # SQLAlchemy async engine
├── models.py                   # User, Contact, TransactionLog
├── session_store.py            # In-memory call session dict
├── utils.py                    # TwiML response helper
├── routes/
│   ├── incoming_call.py        # POST /voice/incoming
│   ├── auth.py                 # POST /voice/gather-pin, /verify-pin
│   ├── registration.py         # POST /voice/register-*
│   ├── menu.py                 # POST /voice/main-menu, /process-command
│   ├── callbacks.py            # POST /voice/confirm-send, /execute-send
│   └── commands/
│       ├── balance.py          # "check balance" handler
│       ├── send.py             # send helpers (resolve contact, log tx)
│       ├── receive.py          # "receive money" handler
│       └── history.py          # "transaction history" handler
├── services/
│   ├── nunchuk.py              # NunchukService + wallet lifecycle
│   ├── voice_nlu.py            # Whisper + GPT-4o-mini intent parsing
│   ├── sms.py                  # Twilio SMS wrapper
│   └── price.py                # Currency conversion convenience wrapper
├── security/
│   ├── pin.py                  # bcrypt PIN hashing + lockout logic
│   └── twilio_validator.py     # X-Twilio-Signature validation
└── scripts/
    ├── setup_demo_wallets.sh   # Pre-create testnet wallets (bash/macOS/Linux)
    └── seed_db.py              # Seed demo users into SQLite
```

---

## Voice Commands

| Say | Action |
|-----|--------|
| "Check my balance" | Speaks balance in sats and USD |
| "Send 10 dollars to Alice" | Initiates send flow with confirmation |
| "I want to receive money" | Texts your receive address to your phone |
| "Show my transaction history" | Reads last 5 transactions |

---

## Security Notes

- Phone numbers are stored as SHA-256 hashes only — never in plaintext
- PINs are bcrypt-hashed with a random salt
- 3 wrong PIN attempts locks the account for 30 minutes
- All Twilio webhooks validated via `X-Twilio-Signature` (disable with `SKIP_TWILIO_VALIDATION=true` in dev)
- Transactions over $50/day require manual co-sign in the Nunchuk app

---

## License

MIT
