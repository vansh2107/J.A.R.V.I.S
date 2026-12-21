// J.A.R.V.I.S Terminal Frontend Controller

let ws = null;
let reconnectInterval = 3000;
let commandHistory = [];
let historyIndex = -1;
let currentFilter = 'all';
let searchQuery = '';

// DOM Elements
const tabBtns = document.querySelectorAll('.tab-btn');
const panels = document.querySelectorAll('.panel-view');
const statusDot = document.getElementById('status-dot');
const coreStatus = document.getElementById('core-status');
const uptimeVal = document.getElementById('uptime-val');
const websocketVal = document.getElementById('websocket-val');
const terminalShell = document.getElementById('terminal-shell');
const cmdInput = document.getElementById('cmd-input');
const logsStream = document.getElementById('logs-stream');
const searchInput = document.getElementById('search-input');
const autoscrollCb = document.getElementById('autoscroll-cb');
const systemStateVal = document.getElementById('system-state-val');

// Custom Cursor management
const cursor = document.getElementById('terminal-cursor');
cmdInput.addEventListener('input', () => {
    // We position the custom cursor right after the text
    // The browser caret is hidden, custom cursor follows the input
});

// Focus input on console click
document.getElementById('conversation-panel').addEventListener('click', () => {
    cmdInput.focus();
});

// Setup Tab Navigation
tabBtns.forEach(btn => {
    btn.addEventListener('click', () => {
        const tabName = btn.getAttribute('data-tab');
        
        tabBtns.forEach(b => {
            b.classList.remove('active');
            b.setAttribute('aria-selected', 'false');
        });
        panels.forEach(p => p.classList.remove('active'));
        
        btn.classList.add('active');
        btn.setAttribute('aria-selected', 'true');
        document.getElementById(`${tabName}-panel`).classList.add('active');
        
        if (tabName === 'conversation') {
            cmdInput.focus();
        }
    });
});

// WebSocket Setup
function connectWebSocket() {
    websocketVal.innerText = "CONNECTING";
    websocketVal.className = "telemetry-value";
    
    // Dynamically derive ws address from page location (router prefix is /dashboard)
    const wsProto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsHost = window.location.host;
    ws = new WebSocket(`${wsProto}//${wsHost}/dashboard/ws`);
    
    ws.onopen = () => {
        console.log("WebSocket connection established.");
        websocketVal.innerText = "CONNECTED";
        websocketVal.className = "telemetry-value cyan-text";
        statusDot.className = "status-dot active";
        coreStatus.innerText = "CORE STATUS: ACTIVE";
        
        // Add boot success/connect notification to terminal
        appendSystemNotice("Ecosystem connection established. Terminal interface active.");
    };
    
    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            handleIncomingMessage(data);
        } catch (e) {
            console.error("Error parsing websocket message:", e);
        }
    };
    
    ws.onclose = () => {
        console.warn("WebSocket disconnected. Attempting reconnection...");
        websocketVal.innerText = "DISCONNECTED";
        websocketVal.className = "telemetry-value";
        statusDot.className = "status-dot";
        coreStatus.innerText = "CORE STATUS: DISCONNECTED";
        
        setTimeout(connectWebSocket, reconnectInterval);
    };
    
    ws.onerror = (err) => {
        console.error("WebSocket error:", err);
        ws.close();
    };
}

// Handle Incoming Stream Messages
function handleIncomingMessage(msg) {
    if (msg.type === "telemetry") {
        updateTelemetry(msg.data);
        return;
    }
    
    const timestampStr = formatTimestamp(msg.timestamp);
    
    if (msg.type === "jarvis" || msg.type === "veronica" || msg.type === "user" || msg.type === "system") {
        // Output to CONVERSATION SHELL
        appendConversationLine(timestampStr, msg.type, msg.content);
    } else if (msg.type === "log") {
        // Output to LOGS STREAM
        appendLogEntry(timestampStr, msg.level, msg.content);
    }
}

// Format timestamp: [HH:MM:SS]
function formatTimestamp(epoch) {
    const d = epoch ? new Date(epoch * 1000) : new Date();
    return d.toLocaleTimeString([], { hour12: false });
}

// Append Line to Conversation Shell
function appendConversationLine(timestamp, type, content) {
    const line = document.createElement('div');
    line.className = 'terminal-line';
    
    let tag = "";
    if (type === "user") tag = "USER >";
    else if (type === "jarvis") tag = "JARVIS >";
    else if (type === "veronica") tag = "VERONICA >";
    else if (type === "system") tag = "SYSTEM >";
    
    const timeSpan = document.createElement('span');
    timeSpan.className = 'line-timestamp';
    timeSpan.innerText = `[${timestamp}]`;
    
    const tagSpan = document.createElement('span');
    tagSpan.className = `line-tag tag-${type}`;
    tagSpan.innerText = tag;
    
    const contentSpan = document.createElement('span');
    contentSpan.className = 'line-content';
    contentSpan.innerText = content;
    
    line.appendChild(timeSpan);
    if (tag) line.appendChild(tagSpan);
    line.appendChild(contentSpan);
    
    // Insert before prompt input area
    terminalShell.appendChild(line);
    
    // Prune DOM tree to max 1000 nodes to prevent memory degradation
    const MAX_SHELL_LINES = 1000;
    while (terminalShell.children.length > MAX_SHELL_LINES) {
        terminalShell.removeChild(terminalShell.firstChild);
    }
    
    // Auto-scroll
    terminalShell.scrollTop = terminalShell.scrollHeight;
}

// Append System Notice helper
function appendSystemNotice(content) {
    appendConversationLine(formatTimestamp(), "system", content);
}

// Append Log Entry
function appendLogEntry(timestamp, level, message) {
    const entry = document.createElement('div');
    entry.className = `log-entry level-${level}`;
    entry.setAttribute('data-level', level);
    
    const timeSpan = document.createElement('span');
    timeSpan.className = 'log-time';
    timeSpan.innerText = `[${timestamp}]`;
    
    const levelSpan = document.createElement('span');
    levelSpan.className = 'log-level';
    levelSpan.innerText = `[${level.toUpperCase()}]`;
    
    const msgSpan = document.createElement('span');
    msgSpan.className = 'log-message';
    msgSpan.innerText = message;
    
    entry.appendChild(timeSpan);
    entry.appendChild(levelSpan);
    entry.appendChild(msgSpan);
    
    logsStream.appendChild(entry);
    
    // Prune DOM tree to max 1000 nodes to prevent memory degradation
    const MAX_LOG_LINES = 1000;
    while (logsStream.children.length > MAX_LOG_LINES) {
        logsStream.removeChild(logsStream.firstChild);
    }
    
    // Filter visibility based on active filter and search text
    applySingleFilter(entry);
    
    // Auto-scroll lock logic
    if (autoscrollCb.checked) {
        logsStream.scrollTop = logsStream.scrollHeight;
    }
}

// Update Telemetry Panel
function updateTelemetry(data) {
    if (data.uptime) {
        uptimeVal.innerText = formatDuration(data.uptime);
    }
    if (data.status) {
        systemStateVal.innerText = data.status.toUpperCase();
        if (data.status === "active") {
            statusDot.className = "status-dot active";
            coreStatus.innerText = "CORE STATUS: ACTIVE";
        } else if (data.status === "starting") {
            statusDot.className = "status-dot starting";
            coreStatus.innerText = "CORE STATUS: INITIALIZING";
        } else {
            statusDot.className = "status-dot";
            coreStatus.innerText = "CORE STATUS: OFFLINE";
        }
    }
}

// Convert seconds to HH:MM:SS
function formatDuration(sec) {
    const h = Math.floor(sec / 3600).toString().padStart(2, '0');
    const m = Math.floor((sec % 3600) / 60).toString().padStart(2, '0');
    const s = Math.floor(sec % 60).toString().padStart(2, '0');
    return `${h}:${m}:${s}`;
}

// Command Input logic
cmdInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
        const value = cmdInput.value.trim();
        if (!value) return;
        
        // Save to command history
        commandHistory.push(value);
        historyIndex = commandHistory.length;
        
        // Echo user command on screen
        appendConversationLine(formatTimestamp(), "user", value);
        
        // Send command through WS
        sendCommand(value);
        
        // Clear input
        cmdInput.value = "";
    } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (commandHistory.length === 0) return;
        if (historyIndex > 0) {
            historyIndex--;
            cmdInput.value = commandHistory[historyIndex];
        }
    } else if (e.key === 'ArrowDown') {
        e.preventDefault();
        if (historyIndex < commandHistory.length - 1) {
            historyIndex++;
            cmdInput.value = commandHistory[historyIndex];
        } else {
            historyIndex = commandHistory.length;
            cmdInput.value = "";
        }
    } else if (e.key === 'Escape') {
        cmdInput.value = "";
    }
});

// Send Command via WebSocket
function sendCommand(cmd) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({
            action: "command",
            data: cmd
        }));
    } else {
        appendConversationLine(formatTimestamp(), "system", "Error: Backend process offline. Command not delivered.");
    }
}

// Logs Filtering
const filterBtns = document.querySelectorAll('.filter-btn');
filterBtns.forEach(btn => {
    btn.addEventListener('click', () => {
        filterBtns.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        currentFilter = btn.getAttribute('data-filter');
        applyLogFiltering();
    });
});

searchInput.addEventListener('input', () => {
    searchQuery = searchInput.value.toLowerCase();
    applyLogFiltering();
});

function applyLogFiltering() {
    const entries = logsStream.querySelectorAll('.log-entry');
    entries.forEach(entry => applySingleFilter(entry));
}

function applySingleFilter(entry) {
    const level = entry.getAttribute('data-level');
    const msgText = entry.innerText.toLowerCase();
    
    // Filter by Severity level
    let matchesFilter = false;
    if (currentFilter === 'all') {
        matchesFilter = true;
    } else if (currentFilter === 'sandbox') {
        matchesFilter = msgText.includes('[sandbox]');
    } else {
        matchesFilter = (level === currentFilter);
    }
    
    // Filter by Search Query
    let matchesSearch = true;
    if (searchQuery) {
        matchesSearch = msgText.includes(searchQuery);
    }
    
    if (matchesFilter && matchesSearch) {
        entry.style.display = 'flex';
    } else {
        entry.style.display = 'none';
    }
}

// System Operations Buttons
document.getElementById('start-btn').addEventListener('click', () => {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ action: "start" }));
    }
});

document.getElementById('stop-btn').addEventListener('click', () => {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ action: "stop" }));
    }
});

// Keyboard Shortcuts
document.addEventListener('keydown', (e) => {
    // Ctrl + L: Clear conversation console
    if (e.ctrlKey && e.key.toLowerCase() === 'l') {
        e.preventDefault();
        terminalShell.innerHTML = '';
        appendSystemNotice("Shell output cleared.");
    }
    // Ctrl + K: Clear logs console
    if (e.ctrlKey && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        logsStream.innerHTML = '';
    }
    // Ctrl + Shift + T: Toggle Tabs
    if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 't') {
        e.preventDefault();
        const activeTab = document.querySelector('.tab-btn.active');
        const nextTab = activeTab.nextElementSibling || document.querySelector('.tab-btn');
        nextTab.click();
    }
});

// Initial boot
window.addEventListener('load', () => {
    connectWebSocket();
    cmdInput.focus();
});
