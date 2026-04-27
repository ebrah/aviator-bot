"""
Aviator Real-Time Prediction Bot
=================================
Connects to your Chrome browser via CDP (Chrome DevTools Protocol),
reads the game history ribbon in real-time, and shows predictions
in a floating overlay window.

Usage:
  1. Run start_chrome.bat (launches Chrome with debugging enabled)
  2. Navigate to SportyBet Aviator game in Chrome
  3. Run: python bot.py
"""

import asyncio
import threading
import tkinter as tk
import statistics
import os
import json
import queue
from datetime import datetime

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("\n  ERROR: playwright not installed!")
    print("  Run these commands:")
    print("    pip install playwright")
    print("    python -m playwright install chromium\n")
    exit(1)


# ===== MATH: AVIATOR PROBABILITY MODEL =====
# Aviator uses P(crash > x) ≈ (1 - house_edge) / x for x >= 1
# House edge is typically ~3% (0.97 factor)
HOUSE_EDGE = 0.03
SURVIVAL_FACTOR = 1.0 - HOUSE_EDGE  # 0.97

def prob_survives(target):
    """Probability that a round reaches at least 'target' multiplier."""
    if target <= 1.0:
        return 1.0
    return min(SURVIVAL_FACTOR / target, 1.0)

def expected_value(target, bet=100):
    """Expected value of betting 'bet' with cash-out at 'target'."""
    p = prob_survives(target)
    # Win: gain = bet * (target - 1), Lose: loss = bet
    return p * bet * (target - 1) - (1 - p) * bet

def optimal_conservative_target(history):
    """
    Suggest a cash-out target based on recent observed distribution.
    Uses the median of recent rounds as a safer target reference.
    """
    if len(history) < 5:
        return 1.50
    recent = history[:20] if len(history) >= 20 else history
    med = statistics.median(recent)
    # Target slightly below median for higher hit rate
    target = max(1.20, round(med * 0.8, 2))
    return min(target, 3.0)

def detect_volatility_regime(history):
    """
    Classify current market regime using robust statistics (median/IQR),
    since StDev is heavily skewed by normal Aviator outliers (e.g., 100x).
    Returns: 'low', 'normal', 'high', 'extreme'
    """
    if len(history) < 10:
        return 'normal', 0
    recent = history[:10]
    
    # Calculate robust spread (difference between 75th and 25th percentile)
    # Using simple sorting for small sample size
    sorted_recent = sorted(recent)
    q1 = sorted_recent[2] # 25th percentile approx
    q3 = sorted_recent[7] # 75th percentile approx
    iqr = q3 - q1
    
    # Use IQR to define volatility, ignoring extreme outliers
    if iqr < 0.5:
        return 'low', iqr
    elif iqr < 3.0:
        return 'normal', iqr
    elif iqr < 10.0:
        return 'high', iqr
    else:
        return 'extreme', iqr

def calculate_streak_info(history):
    """Analyze various streak patterns in the data."""
    # Consecutive rounds below 2x
    low_streak = 0
    for v in history:
        if v < 2.0:
            low_streak += 1
        else:
            break

    # Consecutive rounds below 1.5x (crash zone)
    crash_streak = 0
    for v in history:
        if v < 1.5:
            crash_streak += 1
        else:
            break

    # Rounds since last big win (5x+)
    rounds_since_big = 0
    for v in history:
        if v >= 5.0:
            break
        rounds_since_big += 1

    # Rounds since last pink (10x+)
    rounds_since_pink = 0
    for v in history:
        if v >= 10.0:
            break
        rounds_since_pink += 1

    return {
        'low_streak': low_streak,
        'crash_streak': crash_streak,
        'rounds_since_big': rounds_since_big,
        'rounds_since_pink': rounds_since_pink,
    }

def distribution_health(history):
    """
    Compare observed distribution against theoretical.
    Returns a score: positive = more highs than expected, negative = fewer.
    """
    if len(history) < 20:
        return 0, "Insufficient data"
    sample = history[:50] if len(history) >= 50 else history
    n = len(sample)

    # Expected vs observed rates
    expected_below_2 = 0.515   # ~51.5% of rounds crash below 2x
    expected_above_5 = 0.194   # ~19.4% reach 5x+
    expected_above_10 = 0.097  # ~9.7% reach 10x+

    obs_below_2 = sum(1 for v in sample if v < 2.0) / n
    obs_above_5 = sum(1 for v in sample if v >= 5.0) / n
    obs_above_10 = sum(1 for v in sample if v >= 10.0) / n

    # Deviation score (positive = "hotter" than expected)
    score = ((obs_above_5 - expected_above_5) * 100
             + (obs_above_10 - expected_above_10) * 200
             - (obs_below_2 - expected_below_2) * 50)

    if score > 10:
        label = "Running HOT (more highs than expected)"
    elif score < -10:
        label = "Running COLD (more lows than expected)"
    else:
        label = "Normal distribution"

    return round(score, 1), label


# ===== PREDICTION ENGINE =====
def analyze_data(history):
    """
    Smart risk management engine.
    Instead of "predicting" the unpredictable, it recommends
    optimal strategy based on probability math and session context.
    History is ordered newest-first (as read from the ribbon).
    """
    if len(history) < 5:
        return {
            "action": "ANALYZING",
            "message": f"Collecting data... ({len(history)}/5 rounds)",
            "confidence": 0,
            "prediction": None
        }

    last = history[0]
    recent_5 = history[:5]
    recent_10 = history[:10] if len(history) >= 10 else history
    recent_20 = history[:20] if len(history) >= 20 else history

    avg_5 = sum(recent_5) / len(recent_5)
    avg_10 = sum(recent_10) / len(recent_10)
    median_5 = statistics.median(recent_5)
    median_10 = statistics.median(recent_10)

    # Core analysis
    regime, volatility = detect_volatility_regime(history)
    streaks = calculate_streak_info(history)
    dist_score, dist_label = distribution_health(history)
    safe_target = optimal_conservative_target(history)

    # Probability of reaching key targets
    p_1_5 = prob_survives(1.5)
    p_2_0 = prob_survives(2.0)
    p_safe = prob_survives(safe_target)

    # ===== STRATEGY DECISION =====

    # Scenario 1: EXTREME volatility — step back
    if regime == 'extreme':
        return {
            "action": "WAIT",
            "message": f"Extreme volatility ({volatility:.1f}). Skip this phase.",
            "confidence": 70,
            "prediction": f"Unpredictable. If betting: 1.30x ({prob_survives(1.3)*100:.0f}%)",
        }

    # Scenario 2: Crash streak (3+ rounds below 1.5x)
    # Each round is independent, but this helps manage psychology
    if streaks['crash_streak'] >= 3:
        # After many crashes, suggest conservative target
        target = 1.50
        p = prob_survives(target)
        return {
            "action": "BET",
            "message": f"{streaks['crash_streak']} crashes in a row. Safe entry point.",
            "confidence": int(p * 100),
            "prediction": f"Target {target:.2f}x ({p*100:.0f}% survival rate)",
        }

    # Scenario 3: After a massive payout (10x+)
    if last > 10.0:
        # Statistically independent, but good for emotional control
        target = 1.30
        p = prob_survives(target)
        return {
            "action": "BET",
            "message": f"Post-spike. Play safe with low target.",
            "confidence": int(p * 100),
            "prediction": f"Conservative: {target:.2f}x ({p*100:.0f}% hit rate)",
        }

    # Scenario 4: Low volatility regime — stable period, good for consistent small wins
    if regime == 'low':
        target = safe_target
        p = prob_survives(target)
        return {
            "action": "BET",
            "message": f"Low volatility = consistent. Target median zone.",
            "confidence": int(p * 100),
            "prediction": f"Target {target:.2f}x ({p*100:.0f}% hit rate)",
        }

    # Scenario 5: Distribution running cold — more lows than expected
    if dist_score < -10 and len(history) >= 20:
        target = 1.50
        p = prob_survives(target)
        return {
            "action": "BET",
            "message": f"Session cold ({dist_label}). Play conservative.",
            "confidence": int(p * 100),
            "prediction": f"Target {target:.2f}x ({p*100:.0f}% survival rate)",
        }

    # Scenario 6: Distribution running hot — higher multipliers appearing more
    if dist_score > 10 and len(history) >= 20:
        target = 2.00
        p = prob_survives(target)
        return {
            "action": "BET",
            "message": f"Session hot ({dist_label}). Slightly aggressive.",
            "confidence": int(p * 100),
            "prediction": f"Target {target:.2f}x ({p*100:.0f}% hit rate)",
        }

    # Scenario 7: High volatility — mixed signals
    if regime == 'high':
        target = 1.40
        p = prob_survives(target)
        return {
            "action": "WAIT",
            "message": f"High variance (StDev: {volatility:.1f}). Risky zone.",
            "confidence": int(p * 100),
            "prediction": f"If betting: {target:.2f}x max ({p*100:.0f}%)",
        }

    # Scenario 8: Normal conditions — use adaptive target
    target = safe_target
    p = prob_survives(target)
    since_big = streaks['rounds_since_big']

    msg_extra = ""
    if since_big > 15:
        msg_extra = f" | {since_big} rounds since 5x+"
    elif since_big == 0:
        msg_extra = " | Just had a big round"

    return {
        "action": "BET",
        "message": f"Normal market. Median: {median_10:.2f}x.{msg_extra}",
        "confidence": int(p * 100),
        "prediction": f"Target {target:.2f}x ({p*100:.0f}% hit rate)",
    }


# ===== CSV LOGGER =====
csv_file = "aviator_data.csv"

def save_to_csv(value, prediction, history_len):
    """Log each new round to CSV for future ML training."""
    file_exists = os.path.exists(csv_file)
    with open(csv_file, 'a') as f:
        if not file_exists:
            f.write("timestamp,multiplier,action,confidence,message,history_length\n")
        msg = prediction.get('message', '').replace(',', ';')
        f.write(f"{datetime.now().isoformat()},{value},{prediction['action']},{prediction.get('confidence',0)},{msg},{history_len}\n")


# ===== OVERLAY WINDOW =====
class PredictionOverlay:
    """Floating always-on-top window showing real-time predictions."""

    def __init__(self, update_queue):
        self.queue = update_queue
        self.root = tk.Tk()
        self.root.title("Aviator Bot")
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        self.root.attributes('-alpha', 0.92)
        self.root.configure(bg='#0d0d14')
        self.root.geometry('320x280+30+30')

        # Make window draggable
        self._drag_x = 0
        self._drag_y = 0
        self.root.bind('<Button-1>', self._start_drag)
        self.root.bind('<B1-Motion>', self._do_drag)

        self._build_ui()
        self._poll_queue()

    def _start_drag(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def _do_drag(self, event):
        x = self.root.winfo_x() + event.x - self._drag_x
        y = self.root.winfo_y() + event.y - self._drag_y
        self.root.geometry(f"+{x}+{y}")

    def _build_ui(self):
        bg = '#0d0d14'
        card_bg = '#16161f'

        # Header
        header = tk.Frame(self.root, bg='#1a1a28', padx=10, pady=6)
        header.pack(fill='x')
        tk.Label(header, text="AVIATOR BOT", font=("Segoe UI", 11, "bold"),
                 bg='#1a1a28', fg='#e0e0f0').pack(side='left')
        self.status_label = tk.Label(header, text="Starting...", font=("Segoe UI", 9),
                                     bg='#1a1a28', fg='#ffd93d')
        self.status_label.pack(side='right')

        # Close button
        close_btn = tk.Label(header, text="X", font=("Segoe UI", 10, "bold"),
                            bg='#1a1a28', fg='#666680', cursor='hand2')
        close_btn.pack(side='right', padx=(0, 8))
        close_btn.bind('<Button-1>', lambda e: self.root.destroy())

        # Signal card
        self.signal_frame = tk.Frame(self.root, bg=card_bg, padx=12, pady=10)
        self.signal_frame.pack(fill='x', padx=8, pady=(8, 4))

        self.action_label = tk.Label(self.signal_frame, text="WAITING",
                                      font=("Segoe UI", 20, "bold"), bg=card_bg, fg='#ffd93d')
        self.action_label.pack()

        self.message_label = tk.Label(self.signal_frame, text="Connecting to game...",
                                       font=("Segoe UI", 10), bg=card_bg, fg='#8888aa',
                                       wraplength=280, justify='center')
        self.message_label.pack(pady=(2, 0))

        # Prediction card
        self.pred_frame = tk.Frame(self.root, bg='#1a1a28', padx=12, pady=8)
        self.pred_frame.pack(fill='x', padx=8, pady=4)

        tk.Label(self.pred_frame, text="NEXT ROUND PREDICTION",
                 font=("Segoe UI", 8, "bold"), bg='#1a1a28', fg='#666680').pack()
        self.prediction_label = tk.Label(self.pred_frame, text="---",
                                          font=("Consolas", 14, "bold"), bg='#1a1a28', fg='#4f8fff')
        self.prediction_label.pack()

        self.confidence_label = tk.Label(self.pred_frame, text="",
                                          font=("Segoe UI", 9), bg='#1a1a28', fg='#666680')
        self.confidence_label.pack()

        # History bar
        hist_frame = tk.Frame(self.root, bg=bg, padx=10, pady=4)
        hist_frame.pack(fill='x')

        tk.Label(hist_frame, text="RECENT:", font=("Segoe UI", 8, "bold"),
                 bg=bg, fg='#555570').pack(side='left')
        self.history_label = tk.Label(hist_frame, text="---",
                                       font=("Consolas", 9), bg=bg, fg='#8888aa')
        self.history_label.pack(side='left', padx=(4, 0))

        # Stats bar
        stats_frame = tk.Frame(self.root, bg=bg, padx=10, pady=2)
        stats_frame.pack(fill='x')
        self.stats_label = tk.Label(stats_frame, text="Rounds: 0 | Avg: --",
                                     font=("Segoe UI", 9), bg=bg, fg='#555570')
        self.stats_label.pack(side='left')

    def _poll_queue(self):
        """Check for updates from the bot thread."""
        try:
            while True:
                msg = self.queue.get_nowait()
                self._handle_update(msg)
        except queue.Empty:
            pass
        self.root.after(200, self._poll_queue)

    def _handle_update(self, msg):
        msg_type = msg.get("type", "")

        if msg_type == "status":
            text = msg["text"]
            color = msg.get("color", "#ffd93d")
            self.status_label.config(text=f"{text}", fg=color)

        elif msg_type == "prediction":
            pred = msg["prediction"]
            history = msg.get("history", [])

            action = pred["action"]
            if action == "BET":
                self.action_label.config(text="BET NOW", fg='#00e676')
                self.signal_frame.config(bg='#0a1f0a')
                self.action_label.config(bg='#0a1f0a')
                self.message_label.config(bg='#0a1f0a')
            elif action == "WAIT":
                self.action_label.config(text="WAIT", fg='#ff4757')
                self.signal_frame.config(bg='#1f0a0a')
                self.action_label.config(bg='#1f0a0a')
                self.message_label.config(bg='#1f0a0a')
            else:
                self.action_label.config(text="ANALYZING", fg='#ffd93d')
                self.signal_frame.config(bg='#16161f')
                self.action_label.config(bg='#16161f')
                self.message_label.config(bg='#16161f')

            self.message_label.config(text=pred.get("message", ""))

            # Prediction display
            pred_text = pred.get("prediction", "---") or "---"
            self.prediction_label.config(text=pred_text)

            conf = pred.get("confidence", 0)
            if conf > 0:
                self.confidence_label.config(text=f"Confidence: {conf}%")
            else:
                self.confidence_label.config(text="")

            # History display (last 8 values)
            if history:
                hist_strs = [f"{v:.2f}x" for v in history[:8]]
                self.history_label.config(text=" ".join(hist_strs))

                avg = sum(history) / len(history)
                self.stats_label.config(text=f"Rounds: {len(history)} | Avg: {avg:.2f}x")

    def run(self):
        self.root.mainloop()


# ===== JAVASCRIPT FOR EXTRACTING MULTIPLIERS =====
# NOTE: This is a raw string to avoid Python escaping issues with regex backslashes
EXTRACT_JS = r"""() => {
    // Strategy 1: Standard Aviator/Spribe selectors
    let els = document.querySelectorAll('.payouts-block .payout');
    if (els.length > 0) {
        return { selector: "payouts-block", values: Array.from(els).map(el => {
            let t = (el.innerText || el.textContent || '').trim();
            let n = parseFloat(t.replace('x','').replace(/,/g,''));
            return isNaN(n) ? null : n;
        }).filter(v => v !== null && v > 0) };
    }

    // Strategy 2: Any element with "payout" in class name
    els = document.querySelectorAll('[class*="payout"]');
    let payoutVals = [];
    els.forEach(el => {
        let t = (el.innerText || '').trim();
        if (/^\d+[,.]?\d*x$/i.test(t)) {
            payoutVals.push(parseFloat(t.replace('x','').replace(/,/g,'')));
        }
    });
    if (payoutVals.length >= 3) {
        return { selector: "payout-wildcard", values: payoutVals };
    }

    // Strategy 3: Common game UI class patterns
    let classPatterns = ['bubble', 'history', 'result', 'bet-stat', 'coefficient', 'multiplier', 'odds'];
    for (let cls of classPatterns) {
        els = document.querySelectorAll('[class*="' + cls + '"]');
        let vals = [];
        els.forEach(el => {
            let t = (el.innerText || '').trim();
            if (/^\d+[,.]?\d*x$/i.test(t)) {
                vals.push(parseFloat(t.replace('x','').replace(/,/g,'')));
            }
        });
        if (vals.length >= 3) return { selector: cls, values: vals };
    }

    // Strategy 4: Brute force - find ANY leaf element with "NNx" or "NN.NNx" text
    let results = [];
    document.querySelectorAll('span, div, a, p, button, li, td, label').forEach(el => {
        // Only check leaf or near-leaf elements
        if (el.children.length <= 2) {
            let t = (el.textContent || '').trim();
            // Match patterns like "1.24x", "178.65x", "2,335.15x"
            if (/^\d[\d,]*\.?\d*x$/i.test(t)) {
                let num = parseFloat(t.replace('x','').replace(/,/g,''));
                if (num > 0 && num < 100000) results.push(num);
            }
        }
    });
    if (results.length >= 3) {
        return { selector: "brute-force", values: results };
    }

    // Strategy 5: Look for the history ribbon container by structure
    // The ribbon has many small colored elements in a row
    let containers = document.querySelectorAll('div, section, nav, ul');
    for (let container of containers) {
        let kids = container.children;
        if (kids.length >= 5 && kids.length <= 100) {
            let vals = [];
            for (let kid of kids) {
                let t = (kid.textContent || '').trim();
                if (/^\d[\d,]*\.?\d*x$/i.test(t)) {
                    vals.push(parseFloat(t.replace('x','').replace(/,/g,'')));
                }
            }
            if (vals.length >= 5) {
                return { selector: "ribbon-scan", values: vals };
            }
        }
    }

    return { selector: null, values: [], debug: document.title + " | elements: " + document.querySelectorAll('*').length };
}"""


# ===== BROWSER WATCHER =====
async def try_extract_from_frame(frame):
    """Try to extract multiplier data from a single frame."""
    try:
        result = await frame.evaluate(EXTRACT_JS)
        return result
    except Exception as e:
        return {"selector": None, "values": [], "error": str(e)[:80]}


async def watch_game(update_queue, stop_event):
    """Connect to Chrome via CDP and watch the Aviator game in real-time."""

    update_queue.put({"type": "status", "text": "Connecting...", "color": "#ffd93d"})

    async with async_playwright() as p:
        # Step 1: Connect to Chrome
        try:
            browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        except Exception as e:
            update_queue.put({
                "type": "status", "text": "Chrome not found!", "color": "#ff4757"
            })
            update_queue.put({
                "type": "prediction",
                "prediction": {
                    "action": "ERROR",
                    "message": "Run start_chrome.bat first, then open the Aviator game.",
                    "confidence": 0, "prediction": "Cannot connect"
                },
                "history": []
            })
            print("\n  ERROR: Cannot connect to Chrome on port 9222.")
            print(f"  Details: {e}")
            print("  Run start_chrome.bat first!\n")
            return

        update_queue.put({"type": "status", "text": "Finding game...", "color": "#ffd93d"})
        print("[Bot] Connected to Chrome via CDP!")

        # Step 2: Find the SportyBet tab
        target_page = None
        all_pages = []
        for context in browser.contexts:
            for page in context.pages:
                all_pages.append(page)
                print(f"[Bot]   Tab: {page.url[:100]}")
                if 'sportybet' in page.url.lower() or 'aviator' in page.url.lower():
                    target_page = page

        if not target_page and all_pages:
            # If no sportybet tab, use first tab
            target_page = all_pages[0]
            print(f"[Bot] No SportyBet tab found, trying first tab: {target_page.url[:80]}")

        if not target_page:
            update_queue.put({
                "type": "status", "text": "No tabs!", "color": "#ff4757"
            })
            print("[Bot] No browser tabs found at all!")
            await asyncio.sleep(5)
            return await watch_game(update_queue, stop_event)

        print(f"[Bot] Using page: {target_page.url[:100]}")

        # Step 3: Discover ALL frames and log them
        await asyncio.sleep(3)  # Wait for iframes to load

        all_frames = target_page.frames
        print(f"\n[Bot] === FRAME DISCOVERY ({len(all_frames)} frames) ===")
        for i, frame in enumerate(all_frames):
            print(f"[Bot]   Frame {i}: {frame.url[:120]}")
        print(f"[Bot] === END FRAMES ===\n")

        # Step 4: Try each frame to find the one with game data
        working_frame = None
        update_queue.put({"type": "status", "text": "Scanning frames...", "color": "#ffd93d"})

        for i, frame in enumerate(all_frames):
            print(f"[Bot] Testing frame {i}: {frame.url[:80]}...")
            result = await try_extract_from_frame(frame)

            values = result.get("values", [])
            selector = result.get("selector")
            error = result.get("error", "")
            debug = result.get("debug", "")

            if values and len(values) >= 3:
                working_frame = frame
                print(f"[Bot] >>> FOUND DATA in frame {i}! Selector: '{selector}', {len(values)} values")
                print(f"[Bot]     First 5: {values[:5]}")
                break
            elif error:
                print(f"[Bot]   Frame {i}: error - {error}")
            else:
                print(f"[Bot]   Frame {i}: no data (debug: {debug})")

        if not working_frame:
            print("\n[Bot] Could not find game data in ANY frame!")
            print("[Bot] This likely means:")
            print("[Bot]   1. The Aviator game is not fully loaded yet")
            print("[Bot]   2. The game uses different DOM elements than expected")
            print("[Bot] Retrying in 5 seconds...\n")
            update_queue.put({"type": "status", "text": "No data found", "color": "#ff4757"})
            update_queue.put({
                "type": "prediction",
                "prediction": {
                    "action": "ERROR",
                    "message": "Cannot read game data. Make sure the Aviator game is fully loaded.",
                    "confidence": 0, "prediction": "Retrying..."
                },
                "history": []
            })
            await asyncio.sleep(5)
            return await watch_game(update_queue, stop_event)

        # Step 5: Real-time polling loop on the working frame
        update_queue.put({"type": "status", "text": "LIVE", "color": "#00e676"})
        print(f"\n[Bot] === LIVE MODE === Watching frame: {working_frame.url[:80]}")

        last_history_key = ""
        fail_count = 0

        while not stop_event.is_set():
            try:
                result = await try_extract_from_frame(working_frame)
                extracted = result.get("values", [])

                if not extracted or len(extracted) < 3:
                    fail_count += 1
                    if fail_count >= 10:
                        print("[Bot] Lost data source. Re-scanning frames...")
                        return await watch_game(update_queue, stop_event)
                    await asyncio.sleep(1.5)
                    continue

                fail_count = 0  # Reset on success

                # Check if history changed (new round detected)
                history_key = json.dumps(extracted[:3])
                if history_key != last_history_key:
                    last_history_key = history_key

                    prediction = analyze_data(extracted)

                    print(f"\n[Round] Latest: {extracted[0]:.2f}x | Total: {len(extracted)} rounds")
                    print(f"        Last 5: {[f'{v:.2f}x' for v in extracted[:5]]}")
                    print(f"[Pred]  {prediction['action']} - {prediction['message']}")
                    if prediction.get('prediction'):
                        print(f"[Pred]  Next: {prediction['prediction']}")

                    # Save to CSV
                    save_to_csv(extracted[0], prediction, len(extracted))

                    # Update overlay
                    update_queue.put({
                        "type": "prediction",
                        "prediction": prediction,
                        "history": extracted
                    })

            except Exception as e:
                err_str = str(e)
                if 'closed' in err_str.lower() or 'connection' in err_str.lower():
                    print(f"[Bot] Connection issue: {err_str[:80]}")
                    update_queue.put({"type": "status", "text": "Reconnecting...", "color": "#ffd93d"})
                    await asyncio.sleep(3)
                    return await watch_game(update_queue, stop_event)
                else:
                    print(f"[Bot] Error: {err_str[:100]}")

            await asyncio.sleep(1.5)


# ===== MAIN =====
def run_async_bot(update_queue, stop_event):
    """Run the async bot in a background thread."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(watch_game(update_queue, stop_event))
    except Exception as e:
        print(f"[Bot] Fatal error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        loop.close()


def main():
    print("")
    print("=" * 55)
    print("   AVIATOR REAL-TIME PREDICTION BOT")
    print("=" * 55)
    print("")
    print("  1. Run start_chrome.bat (if Chrome is not open)")
    print("  2. Navigate to SportyBet Aviator game")
    print("  3. This bot will auto-detect the game and predict!")
    print("")
    print("=" * 55)
    print("")

    update_queue = queue.Queue()
    stop_event = threading.Event()

    # Start bot in background thread
    bot_thread = threading.Thread(target=run_async_bot, args=(update_queue, stop_event), daemon=True)
    bot_thread.start()

    # Run overlay in main thread (tkinter requires main thread)
    try:
        overlay = PredictionOverlay(update_queue)
        overlay.run()
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        print("\n[Bot] Shutting down...")


if __name__ == "__main__":
    main()
