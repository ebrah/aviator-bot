let socket = null;
let gameDetected = false;
let reconnectAttempts = 0;
const MAX_RECONNECT_ATTEMPTS = 10;

console.log("[Aviator] Content script loaded in frame:", window.location.href.substring(0, 100));

// ===== HUD =====
function createHUD() {
    let hud = document.getElementById('aviator-hud');
    if (!hud) {
        hud = document.createElement('div');
        hud.id = 'aviator-hud';
        hud.innerHTML = `<div id="hud-status">🟡 CONNECTING...</div><div id="hud-msg" class="hud-target">Waiting for server...</div>`;
        document.body.appendChild(hud);
        console.log("[Aviator] HUD injected.");
    }
    return hud;
}

function updateUI(action, message) {
    let hud = document.getElementById('aviator-hud') || createHUD();
    let statusEl = document.getElementById('hud-status');
    let msgEl = document.getElementById('hud-msg');
    
    if (action === "BET") {
        hud.style.backgroundColor = "rgba(0, 200, 0, 0.9)";
        statusEl.innerText = "🟢 BET NOW";
    } else if (action === "WAIT") {
        hud.style.backgroundColor = "rgba(200, 0, 0, 0.9)";
        statusEl.innerText = "🔴 HIGH RISK (WAIT)";
    } else {
        hud.style.backgroundColor = "rgba(100, 100, 100, 0.9)";
        statusEl.innerText = "🟡 ANALYZING...";
    }
    msgEl.innerText = message;
}

// ===== WebSocket =====
function connectWebSocket() {
    if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
        console.log("[Aviator] Max reconnect attempts. Run 'python server.py' and refresh.");
        updateUI("ERROR", "Server offline. Run: python server.py");
        return;
    }
    
    socket = new WebSocket('ws://127.0.0.1:8765');
    
    socket.onopen = () => {
        console.log("[Aviator] ✅ Connected to Python AI Server!");
        reconnectAttempts = 0;
        updateUI("CONNECTED", "Server connected! Waiting for round...");
        
        let history = getLatestHistory();
        if (history && history.length > 0) {
            console.log("[Aviator] Sending initial history:", history.length, "values");
            socket.send(JSON.stringify({ type: 'history_update', data: history }));
        }
    };
    
    socket.onmessage = (event) => {
        const data = JSON.parse(event.data);
        console.log("[Aviator] Prediction:", data.action, "-", data.message);
        updateUI(data.action, data.message);
    };
    
    socket.onerror = () => {
        if (reconnectAttempts === 0) {
            console.warn("[Aviator] Cannot connect to server. Is 'python server.py' running?");
        }
    };
    
    socket.onclose = () => {
        if (gameDetected) {
            reconnectAttempts++;
            let delay = Math.min(3000 * reconnectAttempts, 15000);
            updateUI("DISCONNECTED", `Reconnecting (${reconnectAttempts}/${MAX_RECONNECT_ATTEMPTS})...`);
            setTimeout(connectWebSocket, delay);
        }
    };
}

// ===== Data Extraction =====
function getLatestHistory() {
    let elements = document.querySelectorAll('.payouts-block .payout');
    if (elements.length === 0) return null;
    
    return Array.from(elements).map(el => {
        let text = (el.innerText || el.textContent || '').trim();
        // Handle commas in large numbers like "2,335.15x"
        let num = parseFloat(text.replace('x', '').replace(/,/g, '').trim());
        return isNaN(num) ? null : num;
    }).filter(v => v !== null && v > 0);
}

// ===== Game Detection using MutationObserver =====
// This watches the entire document for the game to appear, no matter when it loads
function startGameDetection() {
    // First, check if game is already present
    let container = document.querySelector('.payouts-wrapper');
    if (container) {
        onGameFound(container);
        return;
    }
    
    // If not yet present, watch the document for it to appear
    console.log("[Aviator] Watching for game to appear in this frame...");
    
    const bodyObserver = new MutationObserver((mutations, observer) => {
        let container = document.querySelector('.payouts-wrapper');
        if (container) {
            observer.disconnect(); // Stop watching
            onGameFound(container);
        }
    });
    
    // Watch the entire document body for changes
    if (document.body) {
        bodyObserver.observe(document.body, { childList: true, subtree: true });
    } else {
        // Body not ready yet, wait for it
        document.addEventListener('DOMContentLoaded', () => {
            bodyObserver.observe(document.body, { childList: true, subtree: true });
        });
    }
    
    // Also keep polling as a fallback (some mutations might be missed)
    let pollCount = 0;
    let pollInterval = setInterval(() => {
        pollCount++;
        let container = document.querySelector('.payouts-wrapper');
        if (container) {
            clearInterval(pollInterval);
            bodyObserver.disconnect();
            onGameFound(container);
        }
        // Keep polling for 2 minutes (120 checks at 1s)
        if (pollCount >= 120) {
            clearInterval(pollInterval);
            bodyObserver.disconnect();
        }
    }, 1000);
}

function onGameFound(container) {
    if (gameDetected) return; // Prevent double-init
    gameDetected = true;
    
    console.log("[Aviator] ✅ GAME FOUND in:", window.location.href);
    console.log("[Aviator] Payouts container:", container.className);
    
    // Read initial data
    let history = getLatestHistory();
    console.log("[Aviator] Initial history:", history ? history.length + " values" : "none");
    if (history) console.log("[Aviator] First 5:", history.slice(0, 5));
    
    // Show HUD
    createHUD();
    
    // Connect to Python server
    connectWebSocket();
    
    // Watch for new rounds (payout updates)
    const gameObserver = new MutationObserver(() => {
        let history = getLatestHistory();
        if (history && socket && socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ type: 'history_update', data: history }));
        }
    });
    
    gameObserver.observe(container, { childList: true, subtree: true });
    console.log("[Aviator] MutationObserver active. Watching for new rounds...");
}

// Start detection
startGameDetection();
