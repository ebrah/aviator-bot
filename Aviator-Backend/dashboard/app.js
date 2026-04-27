// ===== AVIATOR AI DASHBOARD - app.js =====
let socket = null;
let reconnectTimer = null;

const $ = id => document.getElementById(id);

// ===== WebSocket =====
function connect() {
    socket = new WebSocket('ws://127.0.0.1:8765');

    socket.onopen = () => {
        $('connBadge').className = 'connection-badge connected';
        $('connBadge').innerHTML = '<span class="dot"></span> Connected';
    };

    socket.onmessage = (e) => {
        const data = JSON.parse(e.data);
        if (data.type === 'init' || data.type === 'update') {
            renderHistory(data.history || []);
            renderStats(data.stats || {});
            renderSignal(data.prediction || {});
        }
    };

    socket.onclose = () => {
        $('connBadge').className = 'connection-badge error';
        $('connBadge').innerHTML = '<span class="dot"></span> Disconnected';
        clearTimeout(reconnectTimer);
        reconnectTimer = setTimeout(connect, 3000);
    };

    socket.onerror = () => {};
}

// ===== Send data =====
function sendValue() {
    const input = $('valueInput');
    let raw = input.value.trim().replace(/x$/i, '').replace(/,/g, '');
    let val = parseFloat(raw);
    if (isNaN(val) || val <= 0) { input.classList.add('shake'); setTimeout(() => input.classList.remove('shake'), 400); return; }
    if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: 'add_value', value: val }));
    }
    input.value = '';
    input.focus();
}

function sendUndo() {
    if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: 'undo' }));
    }
}

function sendClear() {
    if (confirm('Clear all history?')) {
        if (socket && socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ type: 'clear' }));
        }
    }
}

// ===== Render Signal =====
function renderSignal(pred) {
    const card = $('signalCard');
    const icon = $('signalIcon');
    const action = $('signalAction');
    const msg = $('signalMessage');
    const confBar = $('confBar');
    const confFill = $('confFill');
    const confLabel = $('confLabel');

    card.className = 'signal-card';
    if (pred.action === 'BET') {
        card.classList.add('bet');
        icon.textContent = '🟢';
        action.textContent = 'BET NOW';
        action.style.color = '#00e676';
    } else if (pred.action === 'WAIT') {
        card.classList.add('wait');
        icon.textContent = '🔴';
        action.textContent = 'WAIT';
        action.style.color = '#ff4757';
    } else {
        card.classList.add('analyzing');
        icon.textContent = '⏳';
        action.textContent = 'ANALYZING';
        action.style.color = '#ffd93d';
    }

    msg.textContent = pred.message || '';

    if (pred.confidence) {
        confBar.style.display = 'block';
        confFill.style.width = pred.confidence + '%';
        confFill.style.background = pred.action === 'BET' ? '#00e676' : pred.action === 'WAIT' ? '#ff4757' : '#ffd93d';
        confLabel.textContent = pred.confidence + '% confidence';
    } else {
        confBar.style.display = 'none';
    }
}

// ===== Render History Bubbles =====
function renderHistory(history) {
    const container = $('historyBubbles');
    $('histCount').textContent = history.length;

    if (history.length === 0) {
        container.innerHTML = '<div class="empty-state">No entries yet. Start adding multipliers!</div>';
        return;
    }

    // Show most recent first
    const reversed = [...history].reverse();
    container.innerHTML = reversed.map((v, i) => {
        let cls = 'bubble';
        if (v >= 10) cls += ' pink';
        else if (v >= 5) cls += ' high';
        else if (v >= 2) cls += ' mid';
        else cls += ' low';
        if (i === 0) cls += ' latest';
        return `<span class="${cls}">${v.toFixed(2)}x</span>`;
    }).join('');
}

// ===== Render Stats =====
function renderStats(s) {
    $('statTotal').textContent = s.total || 0;
    $('statAvg').textContent = (s.avg || 0).toFixed(2) + 'x';
    $('statMedian').textContent = (s.median || 0).toFixed(2) + 'x';
    $('statStdev').textContent = (s.stdev || 0).toFixed(2);
    $('statBelow2').textContent = s.below_2x || 0;
    $('statAbove5').textContent = s.above_5x || 0;
    $('statAbove10').textContent = s.above_10x || 0;
    $('statRange').textContent = s.total > 0 ? `${s.min} / ${s.max}` : '-';
}

// ===== Event Listeners =====
$('addBtn').addEventListener('click', sendValue);
$('undoBtn').addEventListener('click', sendUndo);
$('clearBtn').addEventListener('click', sendClear);
$('valueInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') sendValue();
});

// Start
connect();
