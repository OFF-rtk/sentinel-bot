# Bot Attack Demo

Playwright bot that demonstrates Sentinel's behavioral security by attempting to login with robotic typing patterns.

## Setup

```bash
cd Bot
python -m venv venv
source venv/bin/activate # Windows: venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

## Run

```bash
python bot.py
```

The bot launches a visible browser window — see how the system blocks the bot.

## What It Does

1. **Logs in** to vault-treasury.vercel.app
2. **Types verification text** with uniform 50ms timing (zero human jitter)
3. **Challenge escalation** due to suspicous behavior types verification text again.
4. **Gets blocked** — Sentinel detects the robotic behavior and terminates the session.

## Why Sentinel Catches It

| Signal | Bot | Human |
|--------|-----|-------|
| Keystroke timing | Constant 50ms | Gaussian ±30ms |
| Mouse movement | Instant teleportation | Smooth curves |
| Typing accuracy | 100%, zero corrections | Occasional typos |
