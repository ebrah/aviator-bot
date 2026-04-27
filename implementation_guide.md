# Aviator AI Assistant: Implementation Guide (v2 — Real-Time Bot)

This document is your complete roadmap for running the real-time Aviator prediction bot.

## Architecture

The bot uses **Playwright CDP** (Chrome DevTools Protocol) to connect directly to your Chrome browser, bypassing the cross-origin iframe issue that blocked the Chrome Extension approach.

```
Your Chrome Browser (with CDP enabled)
  └── SportyBet Aviator game tab
      └── Game iframe (cross-origin — no problem for CDP!)
          └── History ribbon DOM elements

Python Bot (bot.py)
  ├── Connects to Chrome via Playwright CDP
  ├── Finds the Aviator game tab & iframe automatically
  ├── Reads history ribbon every 1.5 seconds
  ├── Detects new rounds (changed history)
  ├── Runs prediction engine (5 strategy rules)
  ├── Shows predictions in floating overlay window
  └── Logs every round to aviator_data.csv
```

---

## Quick Start (3 Steps)

### Step 1: Install Dependencies (one-time setup)
Open Command Prompt or PowerShell and run:

```bash
pip install playwright websockets
python -m playwright install chromium
```

### Step 2: Launch Chrome with Debugging
Close all Chrome windows, then **double-click** `start_chrome.bat` in the `Aviator-Backend` folder.

> **Important:** You must close ALL Chrome windows first. Chrome can only enable debugging when launched fresh.

This opens Chrome at `sportybet.com/tz/games`. Log in and navigate to the Aviator game.

### Step 3: Start the Bot
Open a terminal in the `Aviator-Backend` folder and run:

```bash
python bot.py
```

A floating overlay window will appear showing:
- **🟢 BET NOW** or **🔴 WAIT** signals
- Next round prediction (expected multiplier range)
- Confidence percentage
- Recent history of multipliers
- Running statistics

---

## How It Works

### Data Flow
1. You play the Aviator game normally in Chrome
2. The bot reads the history ribbon (colored multipliers at the top) every 1.5 seconds
3. When a new round ends (new multiplier appears), the bot detects it instantly
4. The prediction engine analyzes the full history and applies 7 strategy rules
5. The overlay updates with BET/WAIT signal and predicted range for the next round
6. Every round is logged to `aviator_data.csv` for future ML training

### Prediction Rules
| # | Condition | Signal | Prediction |
|---|-----------|--------|------------|
| 1 | 3+ rounds below 1.5x (cold streak) | BET | 2.0x - 5.0x bounce |
| 2 | Last round was 10x+ | WAIT | 1.0x - 2.0x cooldown |
| 3 | Two consecutive rounds 5x+ | WAIT | 1.0x - 1.5x correction |
| 4 | Stable avg 1.5-3.0x, low volatility | BET | ~avg expected |
| 5 | StDev > 5.0 (high volatility) | WAIT | Unpredictable |
| 6 | 60%+ of last 20 rounds < 2.0x | BET | 3.0x+ overdue |
| 7 | 5-round avg rising vs 10-round avg | BET | Upward trend |

---

## Files

| File | Purpose |
|------|---------|
| `bot.py` | Main bot — browser connection + prediction + overlay |
| `start_chrome.bat` | Launches Chrome with CDP debugging enabled |
| `server.py` | Dashboard server (optional, for manual mode) |
| `dashboard/` | Web dashboard UI (optional companion) |
| `aviator_data.csv` | Auto-generated data log for ML training |
| `requirements.txt` | Python dependencies |

---

## Troubleshooting

### "Cannot connect to Chrome on port 9222"
- Close ALL Chrome windows
- Run `start_chrome.bat` again
- Make sure no other program uses port 9222

### "No SportyBet tab found"
- Navigate to the Aviator game in Chrome BEFORE running `python bot.py`
- The URL should contain `sportybet.com`

### "Searching..." stays for a long time
- The bot tries 4 different DOM selector strategies automatically
- It also cycles through iframes to find the game
- If it still can't find data, the game's DOM structure may have changed

### Overlay is in the way
- Click and drag the overlay to any position on screen
- Click ✕ to close (this also stops the bot)

---

## Phase 2: Making the AI Smarter (Future)

Once the bot is running and collecting data:

1. **Collect Data:** Leave the bot running during play sessions. Each round is saved to `aviator_data.csv`.
2. **Train ML Model:** After 10,000+ rounds, use Python's `scikit-learn` or `TensorFlow`.
3. **Replace Rules:** Swap the `analyze_data()` function with your ML model's predictions.
4. **Advanced Features:** Add time-based patterns, session analysis, and bankroll management.
