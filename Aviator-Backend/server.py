import asyncio
import websockets
import json
import statistics
import logging
import http.server
import threading
import os
from datetime import datetime

# Fully suppress websocket handshake error tracebacks (they are harmless)
ws_logger = logging.getLogger('websockets')
ws_logger.setLevel(logging.CRITICAL + 1)
ws_logger.addHandler(logging.NullHandler())
ws_logger.propagate = False

# ===== PERSISTENT DATA STORE =====
all_history = []          # All multipliers entered in this session
csv_file = "aviator_data.csv"

def save_to_csv(value, prediction):
    """Append each entry to a CSV file for future ML training."""
    file_exists = os.path.exists(csv_file)
    with open(csv_file, 'a') as f:
        if not file_exists:
            f.write("timestamp,multiplier,action,message,history_length\n")
        f.write(f"{datetime.now().isoformat()},{value},{prediction['action']},{prediction['message']},{len(all_history)}\n")

# ===== PREDICTION ENGINE =====
def analyze_data(history):
    """Core analysis engine. Replace with ML model later."""
    if len(history) < 5:
        return {"action": "ANALYZING", "message": f"Need {5 - len(history)} more entries..."}
    
    recent_5 = history[-5:]
    recent_10 = history[-10:] if len(history) >= 10 else history
    avg_5 = sum(recent_5) / len(recent_5)
    avg_10 = sum(recent_10) / len(recent_10)
    median_10 = statistics.median(recent_10)
    
    # Calculate volatility (standard deviation)
    if len(recent_10) >= 3:
        stdev = statistics.stdev(recent_10)
    else:
        stdev = 0
    
    # Count streaks
    low_streak = 0
    for v in reversed(history):
        if v < 1.5:
            low_streak += 1
        else:
            break
    
    high_count = sum(1 for v in recent_10 if v >= 5.0)
    pink_count = sum(1 for v in recent_10 if v >= 10.0)
    
    print(f"\n{'='*50}", flush=True)
    print(f"  Total entries: {len(history)}", flush=True)
    print(f"  Last 5: {recent_5}", flush=True)
    print(f"  Avg(5): {avg_5:.2f}x | Avg(10): {avg_10:.2f}x | Median(10): {median_10:.2f}x", flush=True)
    print(f"  StDev: {stdev:.2f} | Low streak: {low_streak} | High(5x+): {high_count} | Pink(10x+): {pink_count}", flush=True)
    print(f"{'='*50}", flush=True)
    
    # ===== STRATEGY RULES =====
    
    # Rule 1: Cold streak bounce - 3+ rounds below 1.5x suggests a bounce
    if low_streak >= 3:
        confidence = min(65 + (low_streak * 5), 85)
        return {
            "action": "BET", 
            "message": f"🔥 Cold streak ({low_streak} rounds < 1.5x). Bounce likely. Target: 1.80x",
            "confidence": confidence,
            "target": 1.80
        }
    
    # Rule 2: After a massive payout (10x+), usually follows lower rounds
    if history[-1] > 10.0:
        return {
            "action": "WAIT", 
            "message": f"⚡ Last round was {history[-1]:.2f}x. Market cooling down.",
            "confidence": 70
        }
    
    # Rule 3: Very stable mid-range - good conditions for conservative bet
    if 1.5 <= avg_5 <= 3.0 and stdev < 1.5 and low_streak == 0:
        return {
            "action": "BET",
            "message": f"✅ Stable market (Avg: {avg_5:.2f}x, StDev: {stdev:.2f}). Target: 1.50x",
            "confidence": 60,
            "target": 1.50
        }
    
    # Rule 4: High volatility - too unpredictable
    if stdev > 5.0:
        return {
            "action": "WAIT",
            "message": f"🌊 High volatility (StDev: {stdev:.2f}). Too unpredictable.",
            "confidence": 55
        }
    
    # Rule 5: Trending up after low period
    if len(history) >= 5 and avg_5 > avg_10 * 1.3 and avg_5 > 2.0:
        return {
            "action": "BET",
            "message": f"📈 Upward trend (5avg: {avg_5:.2f}x vs 10avg: {avg_10:.2f}x). Target: 2.00x",
            "confidence": 55,
            "target": 2.00
        }
    
    # Default: WAIT
    return {
        "action": "WAIT", 
        "message": f"⏳ Normal conditions (Avg: {avg_5:.2f}x). Watching...",
        "confidence": 50
    }

def get_stats():
    """Generate summary statistics for the dashboard."""
    if len(all_history) == 0:
        return {
            "total": 0, "avg": 0, "median": 0, "min": 0, "max": 0,
            "below_2x": 0, "above_5x": 0, "above_10x": 0, "stdev": 0
        }
    
    return {
        "total": len(all_history),
        "avg": round(sum(all_history) / len(all_history), 2),
        "median": round(statistics.median(all_history), 2),
        "min": round(min(all_history), 2),
        "max": round(max(all_history), 2),
        "below_2x": sum(1 for v in all_history if v < 2.0),
        "above_5x": sum(1 for v in all_history if v >= 5.0),
        "above_10x": sum(1 for v in all_history if v >= 10.0),
        "stdev": round(statistics.stdev(all_history), 2) if len(all_history) >= 2 else 0
    }

# ===== WEBSOCKET HANDLER =====
connected_clients = set()

async def handler(websocket):
    connected_clients.add(websocket)
    print(f"Dashboard connected! ({len(connected_clients)} active)", flush=True)
    
    # Send current state on connect
    await websocket.send(json.dumps({
        "type": "init",
        "history": all_history[-50:],  # Last 50 entries
        "stats": get_stats(),
        "prediction": analyze_data(all_history) if len(all_history) > 0 else {"action": "ANALYZING", "message": "Enter your first multiplier to begin..."}
    }))
    
    try:
        async for message in websocket:
            payload = json.loads(message)
            
            if payload.get('type') == 'add_value':
                value = float(payload.get('value', 0))
                if value > 0:
                    all_history.append(value)
                    prediction = analyze_data(all_history)
                    save_to_csv(value, prediction)
                    
                    # Broadcast to all connected clients
                    response = json.dumps({
                        "type": "update",
                        "value": value,
                        "history": all_history[-50:],
                        "stats": get_stats(),
                        "prediction": prediction
                    })
                    await asyncio.gather(*[
                        client.send(response) for client in connected_clients
                        if client.open
                    ])
            
            elif payload.get('type') == 'undo':
                if len(all_history) > 0:
                    removed = all_history.pop()
                    prediction = analyze_data(all_history) if len(all_history) > 0 else {"action": "ANALYZING", "message": "Enter your first multiplier to begin..."}
                    
                    response = json.dumps({
                        "type": "update",
                        "value": None,
                        "history": all_history[-50:],
                        "stats": get_stats(),
                        "prediction": prediction
                    })
                    await asyncio.gather(*[
                        client.send(response) for client in connected_clients
                        if client.open
                    ])
                    print(f"Undid last entry: {removed}x", flush=True)
            
            elif payload.get('type') == 'clear':
                all_history.clear()
                response = json.dumps({
                    "type": "update",
                    "value": None,
                    "history": [],
                    "stats": get_stats(),
                    "prediction": {"action": "ANALYZING", "message": "History cleared. Enter your first multiplier..."}
                })
                await asyncio.gather(*[
                    client.send(response) for client in connected_clients
                    if client.open
                ])
                print("History cleared!", flush=True)
            
            # Legacy support: Chrome extension history_update
            elif payload.get('type') == 'history_update':
                history = payload.get('data', [])
                prediction = analyze_data(history)
                await websocket.send(json.dumps(prediction))
                    
    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        connected_clients.discard(websocket)
        print(f"Dashboard disconnected. ({len(connected_clients)} active)", flush=True)

# ===== HTTP SERVER (serves the dashboard) =====
class DashboardHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        dashboard_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dashboard')
        super().__init__(*args, directory=dashboard_dir, **kwargs)
    
    def log_message(self, format, *args):
        pass  # Suppress HTTP logs

def start_http_server():
    server = http.server.HTTPServer(('127.0.0.1', 8080), DashboardHandler)
    print("Dashboard ready at: http://127.0.0.1:8080", flush=True)
    server.serve_forever()

# ===== MAIN =====
async def main():
    print("", flush=True)
    print("=" * 55, flush=True)
    print("   AVIATOR AI ASSISTANT - Manual Mode", flush=True)
    print("=" * 55, flush=True)
    print("", flush=True)
    print("  WebSocket server: ws://127.0.0.1:8765", flush=True)
    print("  Dashboard:        http://127.0.0.1:8080", flush=True)
    print("", flush=True)
    print("  Open the dashboard URL in your browser.", flush=True)
    print("  Place it next to the Aviator game window.", flush=True)
    print("  Enter each round's multiplier as it appears.", flush=True)
    print("", flush=True)
    print("=" * 55, flush=True)
    print("", flush=True)
    
    # Start HTTP server in a background thread
    http_thread = threading.Thread(target=start_http_server, daemon=True)
    http_thread.start()
    
    # Start WebSocket server
    async with websockets.serve(handler, "127.0.0.1", 8765):
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())
