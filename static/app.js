// app.js
/**
 * Frontend client controller for LeaderSync.
 * Renders the circular node topology on HTML5 Canvas, animates network activity,
 * handles user events, and interfaces with the FastAPI backend.
 */

// Node layout mappings
let nodesData = {};
let particles = [];
let partitions = [];
const nodePositions = {}; // Stores { x, y } for node coordinates
let customNodeGroups = { 1: 'A', 2: 'A', 3: 'A', 4: 'A', 5: 'A' };

// Canvas initialization
const canvas = document.getElementById('topology-canvas');
const ctx = canvas.getContext('2d');
let animationFrameId;

// Theme parameters
const colors = {
    leader: 'hsl(180, 100%, 50%)',
    candidate: 'hsl(38, 100%, 55%)',
    follower: 'hsl(265, 100%, 70%)',
    crashed: 'hsl(0, 85%, 60%)',
    lineDefault: 'rgba(255, 255, 255, 0.08)',
    linePartitioned: 'rgba(255, 50, 50, 0.3)',
    textPrimary: '#f0f2f5',
    textSecondary: '#909bb0'
};

// WebSocket setup
let socket = null;

function connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws`;
    
    socket = new WebSocket(wsUrl);

    socket.onopen = () => {
        addSystemLog("Connected to LeaderSync server.");
    };

    socket.onmessage = (event) => {
        const message = JSON.parse(event.data);
        handleSocketMessage(message);
    };

    socket.onclose = () => {
        addSystemLog("Disconnected from server. Retrying connection in 3 seconds...", "error");
        setTimeout(connectWebSocket, 3000);
    };

    socket.onerror = (err) => {
        console.error("WebSocket error:", err);
    };
}

// Socket message router
function handleSocketMessage(msg) {
    if (msg.type === 'init') {
        msg.nodes.forEach(node => {
            nodesData[node.node_id] = node;
        });
        updateNodeActionCards();
        updateGlobalStats();
        updateKvTable();
    } 
    else if (msg.type === 'node_status') {
        nodesData[msg.node_id] = msg;
        updateNodeActionCards();
        updateGlobalStats();
        updateKvTable();
    } 
    else if (msg.type === 'log') {
        addNodeLog(msg.node_id, msg.message, msg.state);
    } 
    else if (msg.type === 'rpc_send') {
        triggerRpcParticle(msg.sender_id, msg.receiver_id, msg.rpc_type, msg.is_heartbeat);
    }
    else if (msg.type === 'rpc_broadcast') {
        msg.receivers.forEach(receiver_id => {
            triggerRpcParticle(msg.sender_id, receiver_id, msg.rpc_type, false);
        });
    }
    else if (msg.type === 'network_partition') {
        partitions = msg.partitions;
        const indicator = document.getElementById('partition-indicator');
        if (partitions.length > 0) {
            indicator.style.opacity = '1';
            indicator.innerText = `Partitions Active: ${partitions.map(p => `[${p.join(',')}]`).join(' | ')}`;
        } else {
            indicator.style.opacity = '0';
        }
        updatePartitionUIState();
    }
}

// Particle manager
function triggerRpcParticle(senderId, receiverId, rpcType, isHeartbeat) {
    // If receiver or sender coordinates are not ready, skip
    if (!nodePositions[senderId] || !nodePositions[receiverId]) return;
    
    // Crashed nodes don't transmit RPCs
    if (nodesData[senderId]?.is_crashed || nodesData[receiverId]?.is_crashed) return;

    let particleColor = colors.follower;
    let size = 3;
    let speed = 0.04;

    if (rpcType === 'RequestVote') {
        particleColor = colors.candidate;
        size = 4;
        speed = 0.03;
    } else if (rpcType === 'AppendEntries') {
        particleColor = isHeartbeat ? colors.leader : '#00ff80'; // Heartbeat cyan, logs green
        size = isHeartbeat ? 2 : 5;
        speed = isHeartbeat ? 0.06 : 0.035;
    }

    particles.push({
        from: senderId,
        to: receiverId,
        x: nodePositions[senderId].x,
        y: nodePositions[senderId].y,
        progress: 0,
        speed: speed,
        color: particleColor,
        size: size
    });
}

// Resize canvas
function resizeCanvas() {
    const rect = canvas.parentElement.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    canvas.style.width = `${rect.width}px`;
    canvas.style.height = `${rect.height}px`;
    ctx.scale(dpr, dpr);
}

// Calculate static coordinates for circular layout
function updateNodeCoordinates() {
    const width = canvas.width / (window.devicePixelRatio || 1);
    const height = canvas.height / (window.devicePixelRatio || 1);
    const centerX = width / 2;
    const centerY = height / 2;
    const radius = Math.min(width, height) * 0.35;

    const nodeIds = [1, 2, 3, 4, 5];
    nodeIds.forEach((id, idx) => {
        // Place nodes in a circle, node 1 at top
        const angle = (idx * 2 * Math.PI) / 5 - Math.PI / 2;
        nodePositions[id] = {
            x: centerX + radius * Math.cos(angle),
            y: centerY + radius * Math.sin(angle)
        };
    });
}

// Main 2D Canvas rendering loop
function drawTopology() {
    const width = canvas.width / (window.devicePixelRatio || 1);
    const height = canvas.height / (window.devicePixelRatio || 1);
    ctx.clearRect(0, 0, width, height);

    // 1. Draw Network Connection Lines
    const nodeIds = Object.keys(nodePositions).map(Number);
    for (let i = 0; i < nodeIds.length; i++) {
        for (let j = i + 1; j < nodeIds.length; j++) {
            const idA = nodeIds[i];
            const idB = nodeIds[j];
            const posA = nodePositions[idA];
            const posB = nodePositions[idB];

            // Check if connection is partitioned
            const isPartitioned = checkIsPartitioned(idA, idB);

            ctx.beginPath();
            ctx.moveTo(posA.x, posA.y);
            ctx.lineTo(posB.x, posB.y);
            
            if (isPartitioned) {
                ctx.strokeStyle = colors.linePartitioned;
                ctx.lineWidth = 1.5;
                ctx.setLineDash([4, 4]);
            } else {
                ctx.strokeStyle = colors.lineDefault;
                ctx.lineWidth = 1;
                ctx.setLineDash([]);
            }
            ctx.stroke();
        }
    }
    ctx.setLineDash([]); // Reset dash

    // 2. Draw active RPC particles
    for (let i = particles.length - 1; i >= 0; i--) {
        const p = particles[i];
        p.progress += p.speed;

        if (p.progress >= 1.0) {
            particles.splice(i, 1);
            continue;
        }

        const posA = nodePositions[p.from];
        const posB = nodePositions[p.to];

        if (posA && posB) {
            p.x = posA.x + (posB.x - posA.x) * p.progress;
            p.y = posA.y + (posB.y - posA.y) * p.progress;

            ctx.beginPath();
            ctx.arc(p.x, p.y, p.size, 0, 2 * Math.PI);
            ctx.fillStyle = p.color;
            ctx.shadowBlur = 10;
            ctx.shadowColor = p.color;
            ctx.fill();
            ctx.shadowBlur = 0; // Reset shadow
        }
    }

    // 3. Draw Nodes
    Object.keys(nodesData).forEach(nodeId => {
        const node = nodesData[nodeId];
        const pos = nodePositions[nodeId];
        if (!pos) return;

        // Custom Group Halos (if partitioned)
        if (partitions.length > 0 && !node.is_crashed) {
            let groupIdx = -1;
            for (let idx = 0; idx < partitions.length; idx++) {
                if (partitions[idx].includes(Number(nodeId))) {
                    groupIdx = idx;
                    break;
                }
            }
            if (groupIdx !== -1) {
                ctx.beginPath();
                ctx.arc(pos.x, pos.y, 48, 0, 2 * Math.PI);
                let haloColor = groupIdx === 0 ? 'rgba(138, 43, 226, 0.05)' : 'rgba(0, 255, 255, 0.05)';
                let strokeColor = groupIdx === 0 ? 'rgba(138, 43, 226, 0.25)' : 'rgba(0, 255, 255, 0.25)';
                ctx.fillStyle = haloColor;
                ctx.strokeStyle = strokeColor;
                ctx.lineWidth = 1.5;
                ctx.setLineDash([3, 3]);
                ctx.fill();
                ctx.stroke();
                ctx.setLineDash([]);
                
                // Group label floating above node
                ctx.font = 'bold 8px Outfit';
                ctx.fillStyle = groupIdx === 0 ? colors.follower : colors.leader;
                ctx.fillText(`NET ${groupIdx === 0 ? 'A' : 'B'}`, pos.x, pos.y - 44);
            }
        }

        let nodeColor = colors.follower;
        let shadowColor = 'rgba(138, 43, 226, 0.2)';
        
        if (node.is_crashed) {
            nodeColor = colors.crashed;
            shadowColor = 'rgba(255, 50, 50, 0.1)';
        } else if (node.state === 'leader') {
            nodeColor = colors.leader;
            shadowColor = 'rgba(0, 255, 255, 0.4)';
        } else if (node.state === 'candidate') {
            nodeColor = colors.candidate;
            shadowColor = 'rgba(255, 165, 0, 0.4)';
        }

        // Outer Glow Circle (for active states)
        if (!node.is_crashed && (node.state === 'leader' || node.state === 'candidate')) {
            ctx.beginPath();
            ctx.arc(pos.x, pos.y, 45, 0, 2 * Math.PI);
            ctx.fillStyle = node.state === 'leader' ? 'rgba(0, 255, 255, 0.05)' : 'rgba(255, 165, 0, 0.04)';
            ctx.fill();
        }

        // Inner Circle Background
        ctx.beginPath();
        ctx.arc(pos.x, pos.y, 34, 0, 2 * Math.PI);
        ctx.fillStyle = '#111520';
        ctx.strokeStyle = nodeColor;
        ctx.lineWidth = 3;
        ctx.shadowBlur = node.is_crashed ? 0 : 15;
        ctx.shadowColor = shadowColor;
        ctx.fill();
        ctx.stroke();
        ctx.shadowBlur = 0; // Reset shadow

        // Text labels inside Node
        ctx.font = 'bold 15px Outfit';
        ctx.fillStyle = colors.textPrimary;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(`N${nodeId}`, pos.x, pos.y - 6);

        ctx.font = '8px Outfit';
        ctx.fillStyle = node.is_crashed ? colors.crashed : colors.textSecondary;
        const stateText = node.is_crashed ? 'CRASHED' : node.state.toUpperCase();
        ctx.fillText(stateText, pos.x, pos.y + 12);

        // Term Badge floating above node
        if (!node.is_crashed) {
            ctx.beginPath();
            ctx.arc(pos.x + 24, pos.y - 24, 10, 0, 2 * Math.PI);
            ctx.fillStyle = 'rgba(0, 0, 0, 0.8)';
            ctx.strokeStyle = 'rgba(255, 255, 255, 0.15)';
            ctx.lineWidth = 1;
            ctx.fill();
            ctx.stroke();

            ctx.font = 'bold 8px Outfit';
            ctx.fillStyle = colors.textPrimary;
            ctx.fillText(`T${node.term}`, pos.x + 24, pos.y - 24);
        }
    });

    animationFrameId = requestAnimationFrame(drawTopology);
}

// Check partition boundaries
function checkIsPartitioned(a, b) {
    if (partitions.length === 0) return false;
    
    // Find which partition node 'a' is in
    let partA = null;
    for (let p of partitions) {
        if (p.includes(a)) {
            partA = p;
            break;
        }
    }
    
    // Find which partition node 'b' is in
    let partB = null;
    for (let p of partitions) {
        if (p.includes(b)) {
            partB = p;
            break;
        }
    }

    if (partA === null || partB === null) return false;
    return partA !== partB;
}

// Update left column administration view
function updateNodeActionCards() {
    const list = document.getElementById('node-action-cards');
    list.innerHTML = '';
 
    Object.keys(nodesData).sort().forEach(nodeId => {
        const node = nodesData[nodeId];
        const card = document.createElement('div');
        card.className = `node-action-card ${node.is_crashed ? 'crashed' : ''}`;
        
        let stateClass = node.is_crashed ? 'crashed' : node.state;
        let roleDisplay = node.is_crashed ? 'offline' : node.state;
        
        let btnText = node.is_crashed ? 'Revive' : 'Crash';
        let btnClass = node.is_crashed ? 'revive' : 'crash';
        let btnDisabled = '';
        
        if (node.is_transitioning) {
            btnText = node.is_crashed ? 'Crashing...' : 'Reviving...';
            btnDisabled = 'disabled';
        }
 
        card.innerHTML = `
            <div class="node-info-stub">
                <span class="node-bullet ${stateClass}"></span>
                <div>
                    <span class="node-name">Node ${nodeId}</span>
                    <span class="node-role-lbl">${roleDisplay}</span>
                    <div style="font-size: 10px; color: var(--text-secondary); margin-top: 2px;">
                        Last Term: ${node.term} | Commit Idx: ${node.commit_index}
                    </div>
                </div>
            </div>
            <button class="node-control-btn ${btnClass}" ${btnDisabled} onclick="toggleNodeState(${nodeId})">
                ${btnText}
            </button>
        `;
        list.appendChild(card);
    });
}

// Update general system indicators
function updateGlobalStats() {
    let leaderId = '-';
    let maxTerm = 0;
    let anyElecting = false;
    let anyLeader = false;

    Object.values(nodesData).forEach(node => {
        if (node.term > maxTerm) maxTerm = node.term;
        if (node.state === 'leader' && !node.is_crashed) {
            leaderId = `Node ${node.node_id}`;
            anyLeader = true;
        }
        if (node.state === 'candidate' && !node.is_crashed) {
            anyElecting = true;
        }
    });

    const stateValEl = document.getElementById('global-state-val');
    const leaderValEl = document.getElementById('global-leader-val');
    const termValEl = document.getElementById('global-term-val');

    termValEl.innerText = `Term ${maxTerm}`;
    leaderValEl.innerText = leaderId;

    if (anyLeader) {
        stateValEl.innerText = 'STABLE';
        stateValEl.className = 'value cyan-glow';
        leaderValEl.className = 'value cyan-glow';
    } else if (anyElecting) {
        stateValEl.innerText = 'ELECTION';
        stateValEl.className = 'value amber-glow';
        leaderValEl.className = 'value';
    } else {
        stateValEl.innerText = 'NO LEADER';
        stateValEl.className = 'value';
        leaderValEl.className = 'value';
    }
}

// Update database view
function updateKvTable() {
    const tbody = document.getElementById('kv-tbody');
    
    // Find leader store or take consolidated store from any active node
    let activeKv = {};
    let activeLeader = Object.values(nodesData).find(n => n.state === 'leader' && !n.is_crashed);
    
    if (activeLeader) {
        activeKv = activeLeader.kv_store;
    } else {
        // Fallback to highest applied index store
        let maxApplied = -1;
        Object.values(nodesData).forEach(node => {
            if (!node.is_crashed && node.last_applied > maxApplied) {
                maxApplied = node.last_applied;
                activeKv = node.kv_store;
            }
        });
    }

    const keys = Object.keys(activeKv);
    if (keys.length === 0) {
        tbody.innerHTML = `<tr><td colspan="3" class="empty-state">No metadata committed yet.</td></tr>`;
        return;
    }

    tbody.innerHTML = '';
    keys.sort().forEach(key => {
        const row = document.createElement('tr');
        row.innerHTML = `
            <td style="font-family: var(--font-mono); font-weight: 600;">${key}</td>
            <td style="color: #fff; font-family: var(--font-mono);">${activeKv[key]}</td>
            <td><span class="badge-commit">COMMITTED</span></td>
        `;
        tbody.appendChild(row);
    });
}

// Log view stream controllers
function addNodeLog(nodeId, message, state) {
    const container = document.getElementById('console-logs');
    const entry = document.createElement('div');
    entry.className = `log-entry node-${nodeId}`;
    
    const timeStr = new Date().toLocaleTimeString();
    entry.innerHTML = `<span class="log-time">[${timeStr}]</span> ${message}`;
    
    container.appendChild(entry);
    container.scrollTop = container.scrollHeight;
    
    // Limit console capacity
    while (container.childNodes.length > 150) {
        container.removeChild(container.firstChild);
    }
}

function addSystemLog(message, type = "info") {
    const container = document.getElementById('console-logs');
    const entry = document.createElement('div');
    entry.className = `log-entry`;
    entry.style.borderColor = type === "error" ? colors.crashed : colors.leader;
    
    const timeStr = new Date().toLocaleTimeString();
    entry.innerHTML = `<span class="log-time">[${timeStr}]</span> <strong style="color: #fff;">[SYSTEM] ${message}</strong>`;
    
    container.appendChild(entry);
    container.scrollTop = container.scrollHeight;
}

function clearConsole() {
    document.getElementById('console-logs').innerHTML = '';
}

// API Calls & Node Toggles
async function toggleNodeState(nodeId) {
    const node = nodesData[nodeId];
    if (!node) return;
    
    // Set transition state
    node.is_transitioning = true;
    const wasCrashed = node.is_crashed;
    node.is_crashed = !wasCrashed; // Optimistic crash state toggle
    node.state = wasCrashed ? 'follower' : 'crashed'; // Optimistic state
    
    // Re-render UI immediately
    updateNodeActionCards();
    
    const action = wasCrashed ? 'revive' : 'crash';
    try {
        const res = await fetch(`/api/nodes/${nodeId}/${action}`, { method: 'POST' });
        if (res.ok) {
            addSystemLog(`Command Success: Node ${nodeId} ${wasCrashed ? 'revived' : 'crashed'}.`);
        } else {
            console.error(`Failed to toggle Node ${nodeId}`);
            // Revert on failure
            node.is_crashed = wasCrashed;
            node.state = wasCrashed ? 'crashed' : 'follower';
        }
    } catch (e) {
        console.error(e);
        // Revert on network error
        node.is_crashed = wasCrashed;
        node.state = wasCrashed ? 'crashed' : 'follower';
    } finally {
        node.is_transitioning = false;
        updateNodeActionCards();
    }
}

async function applyPartitionPreset(type) {
    let payload = {};
    if (type === 1) {
        payload = { partitions: [[1, 2], [3, 4, 5]] };
    } else if (type === 2) {
        payload = { partitions: [[1, 2, 3, 4], [5]] };
    }
    
    try {
        const res = await fetch('/api/partition', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (res.ok) {
            addSystemLog(`Network partitioned: ${JSON.stringify(payload.partitions)}`);
        }
    } catch (e) {
        console.error(e);
    }
}

async function healPartitions() {
    try {
        const res = await fetch('/api/partition/heal', { method: 'POST' });
        if (res.ok) {
            addSystemLog("Network partition successfully healed.");
        }
    } catch (e) {
        console.error(e);
    }
}

// Form submissions for key-value store proposal
document.getElementById('propose-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const key = document.getElementById('prop-key').value.trim();
    const value = document.getElementById('prop-value').value.trim();
    const toast = document.getElementById('proposal-toast');

    if (!key || !value) return;

    try {
        toast.className = 'toast show';
        toast.innerText = 'Proposing transaction to cluster...';
        toast.style.background = 'rgba(255, 255, 255, 0.05)';
        toast.style.color = '#fff';

        const res = await fetch('/api/propose', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ key, value })
        });
        
        const data = await res.json();
        
        if (res.ok) {
            toast.className = 'toast show success';
            toast.innerText = `Success: Replicated via Leader Node ${data.leader_id}`;
            document.getElementById('prop-key').value = '';
            document.getElementById('prop-value').value = '';
        } else {
            toast.className = 'toast show error';
            const detail = data.detail || {};
            toast.innerText = `Failed: ${detail.message || 'Error occurred'}`;
        }
    } catch (err) {
        toast.className = 'toast show error';
        toast.innerText = 'Error: Cannot communicate with the cluster backend.';
    }

    setTimeout(() => {
        toast.className = 'toast';
    }, 4000);
});

// Interactive Custom Partition Builder Functions
function toggleCustomNodeGroup(nodeId) {
    const avatar = document.getElementById(`node-avatar-${nodeId}`);
    if (!avatar) return;
    
    if (customNodeGroups[nodeId] === 'A') {
        customNodeGroups[nodeId] = 'B';
        avatar.className = "node-selection-avatar group-b";
        avatar.querySelector('.avatar-group-tag').innerText = 'B';
    } else {
        customNodeGroups[nodeId] = 'A';
        avatar.className = "node-selection-avatar group-a";
        avatar.querySelector('.avatar-group-tag').innerText = 'A';
    }
}

async function applyCustomPartition() {
    let groupA = [];
    let groupB = [];
    for (let nid = 1; nid <= 5; nid++) {
        if (customNodeGroups[nid] === 'A') {
            groupA.push(nid);
        } else {
            groupB.push(nid);
        }
    }
    
    // If one group is empty, heal partitions
    if (groupA.length === 0 || groupB.length === 0) {
        await healPartitions();
        return;
    }
    
    const payload = { partitions: [groupA, groupB] };
    try {
        const res = await fetch('/api/partition', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (res.ok) {
            addSystemLog(`Custom partition applied: [${groupA.join(',')}] | [${groupB.join(',')}]`);
        }
    } catch (e) {
        console.error("Failed to apply custom partition:", e);
    }
}

function updatePartitionUIState() {
    const banner = document.getElementById('network-status-banner');
    const healBtn = document.getElementById('btn-heal');
    const card1 = document.getElementById('preset-card-1');
    const card2 = document.getElementById('preset-card-2');
    
    if (!banner || !healBtn) return;
    
    if (partitions.length > 0) {
        banner.className = "network-status-banner status-partitioned";
        banner.querySelector('.status-text').innerText = `Network State: Partitioned (${partitions.map(p => `[${p.join(',')}]`).join(' | ')})`;
        healBtn.classList.add('active-heal');
        
        const isPreset1 = matchesPartitionPreset(partitions, [[1, 2], [3, 4, 5]]);
        const isPreset2 = matchesPartitionPreset(partitions, [[1, 2, 3, 4], [5]]);
        
        if (isPreset1) {
            if (card1) card1.classList.add('active');
            if (card2) card2.classList.remove('active');
        } else if (isPreset2) {
            if (card1) card1.classList.remove('active');
            if (card2) card2.classList.add('active');
        } else {
            if (card1) card1.classList.remove('active');
            if (card2) card2.classList.remove('active');
        }

        // Sync Custom Builder selection UI with active partition
        if (partitions.length >= 2) {
            partitions[0].forEach(nid => {
                customNodeGroups[nid] = 'A';
                const avatar = document.getElementById(`node-avatar-${nid}`);
                if (avatar) {
                    avatar.className = "node-selection-avatar group-a";
                    avatar.querySelector('.avatar-group-tag').innerText = 'A';
                }
            });
            partitions[1].forEach(nid => {
                customNodeGroups[nid] = 'B';
                const avatar = document.getElementById(`node-avatar-${nid}`);
                if (avatar) {
                    avatar.className = "node-selection-avatar group-b";
                    avatar.querySelector('.avatar-group-tag').innerText = 'B';
                }
            });
        }
    } else {
        banner.className = "network-status-banner status-healthy";
        banner.querySelector('.status-text').innerText = "Network State: Healthy";
        healBtn.classList.remove('active-heal');
        if (card1) card1.classList.remove('active');
        if (card2) card2.classList.remove('active');
        
        // Reset Custom Builder selection UI
        for (let nid = 1; nid <= 5; nid++) {
            customNodeGroups[nid] = 'A';
            const avatar = document.getElementById(`node-avatar-${nid}`);
            if (avatar) {
                avatar.className = "node-selection-avatar group-a";
                avatar.querySelector('.avatar-group-tag').innerText = 'A';
            }
        }
    }
}

function matchesPartitionPreset(p1, p2) {
    if (p1.length !== p2.length) return false;
    const norm1 = p1.map(group => [...group].sort((a,b)=>a-b).join(',')).sort().join('|');
    const norm2 = p2.map(group => [...group].sort((a,b)=>a-b).join(',')).sort().join('|');
    return norm1 === norm2;
}

// App init listeners
window.addEventListener('resize', () => {
    resizeCanvas();
    updateNodeCoordinates();
});

// Init execution
connectWebSocket();
resizeCanvas();
updateNodeCoordinates();
drawTopology();
addSystemLog("LeaderSync topology visualization initialized.");
updatePartitionUIState();
