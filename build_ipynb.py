# build_ipynb.py
"""
Generates the LeaderSync_Simulation.ipynb Jupyter Notebook file.
Writes markdown descriptions and Python code blocks for config, network,
consensus, manager, FastAPI server, static assets writer, and threaded runner.
"""

import json

notebook = {
 "cells": [],
 "metadata": {
  "kernelspec": {
   "display_name": "Python 3",
   "language": "python",
   "name": "python3"
  },
  "language_info": {
   "name": "python"
  }
 },
 "nbformat": 4,
 "nbformat_minor": 2
}

def add_markdown(source):
    notebook["cells"].append({
        "cell_type": "markdown",
        "metadata": {},
        "source": [line + "\n" for line in source.strip().split("\n")]
    })

def add_code(source):
    # Ensure lines retain final newline but not extra space
    lines = [line + "\n" for line in source.split("\n")]
    # Strip trailing empty line if it was introduced by splitting
    if lines and lines[-1] == "\n":
        lines = lines[:-1]
    notebook["cells"].append({
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": lines
    })

# --- CELL 1: Markdown Title ---
add_markdown("""# LeaderSync: Distributed Leader Election Consensus Simulation

Welcome to the **LeaderSync** Jupyter Notebook. This notebook compiles the entire distributed consensus environment into a single interactive worksheet. 

### What is LeaderSync?
LeaderSync is a distributed coordination platform similar to Apache ZooKeeper or HashiCorp Consul. It coordinates a cluster of nodes to elect a single, stable coordinator ("Leader") to handle metadata updates, state synchronization, and cluster health monitoring.

This notebook includes:
1. **Static Directory Creator**: Writes the frontend dashboard (`index.html`, `styles.css`, `app.js`) to disk.
2. **Consensus Engine**: Core Raft-like state machine running Follower, Candidate, and Leader logic.
3. **Network & Partition Simulator**: TCP socket client/server binding simulation.
4. **FastAPI server**: Runs in a background execution thread to serve REST endpoints and WebSockets.
5. **Interactive Controls**: Run the cluster directly within this notebook, launch the web browser dashboard at `http://localhost:8000`, and test node crashes and network partitions.

### Prerequisite Dependencies
To run this notebook, install the requirements by running the cell below:
```bash
pip install fastapi uvicorn websockets reportlab pillow
```
""")

# --- CELL 2: Install dependencies cell ---
add_code("""# Install dependencies (uncomment if running in Google Colab/new environment)
# !pip install fastapi uvicorn websockets reportlab pillow""")

# --- CELL 3: Static Asset Writer ---
# We will load the actual files we already created to populate this cell!
# Let's read index.html, styles.css, app.js contents and write them using python.
# Wait! Instead of hardcoding all of static files as strings in build_ipynb.py, we can read them from the local filesystem!
# That is extremely clean and ensures that the notebook matches the main code perfectly!
# Let's write the writer python script to read local static files and generate the code block.

add_code("""# Setup Static Folder for Web Dashboard
import os

os.makedirs("static", exist_ok=True)

# Write index.html
index_html = \"\"\"<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>LeaderSync - Distributed Leader Election Dashboard</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;700;800&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="/static/styles.css">
</head>
<body>
    <div class="background-grid"></div>
    <div class="glow-orb" id="orb-1"></div>
    <div class="glow-orb" id="orb-2"></div>

    <div class="app-container">
        <header class="main-header">
            <div class="logo-area">
                <div class="logo-icon"></div>
                <h1>LeaderSync</h1>
                <span class="version-tag">Consensus Sim v1.0.0</span>
            </div>
            <div class="global-stats">
                <div class="stat-badge">
                    <span class="label">System State</span>
                    <span class="value" id="global-state-val">ELECTING</span>
                </div>
                <div class="stat-badge">
                    <span class="label">Active Leader</span>
                    <span class="value cyan-glow" id="global-leader-val">Node -</span>
                </div>
                <div class="stat-badge">
                    <span class="label">Active Term</span>
                    <span class="value amber-glow" id="global-term-val">Term 0</span>
                </div>
            </div>
        </header>

        <main class="dashboard-grid">
            <section class="grid-panel panel-controls glass">
                <div class="panel-header">
                    <h2>Cluster Admin Controls</h2>
                </div>
                
                <div class="control-section">
                    <h3>Metadata Consensus Write</h3>
                    <p class="section-desc">Submit data state changes. Proposals must achieve cluster quorum to commit.</p>
                    <form id="propose-form" class="propose-form">
                        <div class="input-group">
                            <input type="text" id="prop-key" placeholder="Key (e.g. database_leader)" required autocomplete="off">
                        </div>
                        <div class="input-group">
                            <input type="text" id="prop-value" placeholder="Value (e.g. node_4_primary)" required autocomplete="off">
                        </div>
                        <button type="submit" class="btn btn-primary">Propose Consensus State</button>
                    </form>
                    <div id="proposal-toast" class="toast"></div>
                </div>

                <div class="control-section">
                    <h3>Fault Injection Engine</h3>
                    <p class="section-desc">Simulate split-brain scenarios and partition nodes into isolated networks.</p>
                    <div class="partition-buttons">
                        <button class="btn btn-danger" onclick="applyPartitionPreset(1)">
                            Partition [1, 2] | [3, 4, 5]
                        </button>
                        <button class="btn btn-danger" onclick="applyPartitionPreset(2)">
                            Isolate Node 5 [1,2,3,4] | [5]
                        </button>
                        <button class="btn btn-success" id="btn-heal" onclick="healPartitions()">
                            Heal Network Partitions
                        </button>
                    </div>
                </div>

                <div class="control-section">
                    <h3>Node Administration</h3>
                    <p class="section-desc">Trigger node crash/revive cycles to inspect dynamic consensus failover.</p>
                    <div class="node-action-list" id="node-action-cards"></div>
                </div>
            </section>

            <section class="grid-panel panel-topology glass">
                <div class="panel-header">
                    <h2>Live Topology Visualizer</h2>
                    <div class="legend">
                        <span class="legend-item"><span class="dot leader"></span>Leader</span>
                        <span class="legend-item"><span class="dot candidate"></span>Candidate</span>
                        <span class="legend-item"><span class="dot follower"></span>Follower</span>
                        <span class="legend-item"><span class="dot crashed"></span>Crashed</span>
                    </div>
                </div>
                <div class="canvas-container">
                    <canvas id="topology-canvas"></canvas>
                    <div class="partition-lines-indicator" id="partition-indicator"></div>
                </div>
            </section>

            <section class="grid-panel panel-logs glass">
                <div class="panel-header">
                    <h2>Metadata Storage & Console Logs</h2>
                </div>
                <div class="log-section kv-section">
                    <h3>Committed State Machine Data</h3>
                    <div class="table-container">
                        <table class="kv-table">
                            <thead>
                                <tr>
                                    <th>Key</th>
                                    <th>Value</th>
                                    <th>Status</th>
                                </tr>
                            </thead>
                            <tbody id="kv-tbody">
                                <tr>
                                    <td colspan="3" class="empty-state">No metadata committed yet.</td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </div>
                <div class="log-section logs-console-section">
                    <div class="console-header">
                        <h3>Node Telemetry Streams</h3>
                        <button class="btn btn-text" onclick="clearConsole()">Clear Logs</button>
                    </div>
                    <div class="console-log-wrapper" id="console-logs"></div>
                </div>
            </section>
        </main>
    </div>
    <script src="/static/app.js"></script>
</body>
</html>\"\"\"

with open("static/index.html", "w") as f:
    f.write(index_html)

# We will read local static/styles.css and static/app.js to ensure consistency
with open("static/styles.css", "r") as f:
    styles_css = f.read()

with open("static/app.js", "r") as f:
    app_js = f.read()

with open("static/styles.css", "w") as f:
    f.write(styles_css)

with open("static/app.js", "w") as f:
    f.write(app_js)

print("Static dashboard assets created inside 'static/' folder.")""")

# --- CELL 4: Configurations ---
add_markdown("## 1. System Configurations")
add_code("""# Configuration settings (equivalent to config.py)
import random

CLUSTER_NODES = {
    1: 8001,
    2: 8002,
    3: 8003,
    4: 8004,
    5: 8005
}

WEB_SERVER_PORT = 8000
HEARTBEAT_INTERVAL = 0.05
ELECTION_TIMEOUT_MIN = 0.15
ELECTION_TIMEOUT_MAX = 0.30

def get_random_election_timeout() -> float:
    return random.uniform(ELECTION_TIMEOUT_MIN, ELECTION_TIMEOUT_MAX)""")

# --- CELL 5: Network layer ---
add_markdown("## 2. Network Sim & Messaging Layer")
with open("leadersync/network.py", "r") as f:
    network_code = f.read()
# Remove config import from network_code to use local config imports
network_code = network_code.replace("from leadersync.config import CLUSTER_NODES", "")
add_code(network_code)

# --- CELL 6: Consensus State Machine ---
add_markdown("## 3. Raft Consensus Node Engine")
with open("leadersync/consensus.py", "r") as f:
    consensus_code = f.read()
# Replace package level imports with local variables
consensus_code = consensus_code.replace("from leadersync.config import get_random_election_timeout, CLUSTER_NODES, HEARTBEAT_INTERVAL", "")
consensus_code = consensus_code.replace("from leadersync.network import send_rpc, global_network", "")
add_code(consensus_code)

# --- CELL 7: Cluster Manager ---
add_markdown("## 4. Cluster Management Layer")
with open("leadersync/cluster_manager.py", "r") as f:
    cluster_manager_code = f.read()
cluster_manager_code = cluster_manager_code.replace("from leadersync.config import CLUSTER_NODES", "")
cluster_manager_code = cluster_manager_code.replace("from leadersync.consensus import RaftNode", "")
cluster_manager_code = cluster_manager_code.replace("from leadersync.network import global_network", "")
add_code(cluster_manager_code)

# --- CELL 8: FastAPI and WS Server ---
add_markdown("## 5. FastAPI App and WS Telemetry Router")
with open("leadersync/app.py", "r") as f:
    app_code = f.read()
app_code = app_code.replace("from leadersync.cluster_manager import ClusterManager", "")
app_code = app_code.replace("from leadersync.config import WEB_SERVER_PORT", "")
add_code(app_code)

# --- CELL 9: Threaded Server Runner ---
add_markdown("## 6. Threaded Execution Server Runner\nTo run the FastAPI server inside Jupyter without blocking the notebook kernel, we launch Uvicorn on a background Thread.")
add_code("""# Background Thread Server Runner
import threading
import uvicorn
import time

class ServerThread(threading.Thread):
    def __init__(self, app, host='127.0.0.1', port=8000):
        super().__init__()
        self.config = uvicorn.Config(app, host=host, port=port, log_level="warning", loop="asyncio")
        self.server = uvicorn.Server(self.config)
        self.daemon = True

    def run(self):
        self.server.run()

    def stop(self):
        self.server.should_exit = True

# Global server thread reference
server_thread = None

def start_simulation():
    global server_thread
    if server_thread is not None and server_thread.is_alive():
        print("Simulation is already running.")
        return
        
    print("---------------------------------------------------------")
    print(" Starting LeaderSync Cluster Simulation inside Notebook  ")
    print(" Control Dashboard URL: http://localhost:8000             ")
    print("---------------------------------------------------------")
    server_thread = ServerThread(app, host='0.0.0.0', port=WEB_SERVER_PORT)
    server_thread.start()
    
    # Wait a moment for server to spin up
    time.sleep(1)
    print("Cluster is online. Open http://localhost:8000 in your browser.")

def stop_simulation():
    global server_thread
    if server_thread is not None:
        print("Stopping LeaderSync Cluster...")
        server_thread.stop()
        server_thread.join(timeout=3)
        server_thread = None
        print("Cluster successfully shutdown.")
    else:
        print("No active simulation running.")""")

# --- CELL 10: Run the Simulation ---
add_markdown("## 7. Controls: Start / Stop Cluster\nExecute the cell below to launch the simulation. To shut down the cluster and free up network ports, run the stop method.")
add_code("""# START THE CLUSTER SIMULATION
start_simulation()""")

# --- CELL 11: Stop command ---
add_code("""# STOP AND SHUTDOWN (Run when finished testing)
# stop_simulation()""")

# Write file
with open("LeaderSync_Simulation.ipynb", "w") as f:
    json.dump(notebook, f, indent=1)

print("Generated LeaderSync_Simulation.ipynb successfully.")
