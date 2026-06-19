# LeaderSync: Distributed Leader Election and Coordination System

LeaderSync is a distributed coordination platform similar to infrastructures used by Apache (ZooKeeper) and HashiCorp (Consul) for electing and managing leader nodes in distributed systems. Large-scale distributed applications often require a single node to act as a coordinator for scheduling, replication management, metadata synchronization, and cluster health monitoring.

This project implements a fully functional 5-node cluster running a custom **Raft Consensus Protocol** implemented over real TCP sockets using Python's asynchronous I/O (`asyncio`). It features a real-time glassmorphic dashboard UI powered by FastAPI and WebSockets, enabling interactive fault injection (node crashes and network partitions) and live state monitoring.

---

## System Architecture Diagram

Below is the detailed architectural overview of the LeaderSync system, showcasing the communication mesh between consensus nodes, client interactions, the API server, and the simulation controller:

![LeaderSync Architecture](docs/system_architecture.png)

---

## Key Features

1. **Raft Consensus State Machine**: Real-world implementation of the three node roles:
   - **Follower**: Responds to incoming vote requests and heartbeats.
   - **Candidate**: Triggers elections when timeouts expire, requests votes from peers, and claims leadership upon achieving a majority.
   - **Leader**: Manages client proposals, broadcasts heartbeats (AppendEntries), and replicates metadata states.
2. **Randomized Election Timeouts**: Uses randomized timeout intervals (150ms - 300ms) to significantly reduce the likelihood of split votes and ensure fast, deterministic elections.
3. **Split-Brain Mitigation (Leader Lease Quorum Check)**: If a network partition splits the cluster, the leader on the minority side will fail to receive heartbeat acknowledgments from a majority of nodes. To prevent split-brain and stale writes, the leader immediately demotes itself back to a Follower.
4. **Data Replication and Consensus**: State write proposals are processed through the active leader. The values are appended to the replication logs, broadcasted to all followers, and committed to the key-value database only after achieving cluster quorum (majority validation).
5. **Interactive Glassmorphic Dashboard**: A beautiful, real-time web interface showing:
   - Live Canvas graph node topology and active statuses.
   - Animated visual pulses representing RPC packets (Heartbeats, Votes, Logs).
   - Dynamic buttons to inject network partitions and crash/revive individual nodes.
   - Live database viewer showing the committed key-value state.
   - Streaming console log aggregation from all 5 nodes.

---

## Tech Stack & Dependencies

- **Backend**: Python 3.10+ (using `asyncio`, `sockets`, `json`, `logging`)
- **API & Broadcaster**: FastAPI, Uvicorn, WebSockets
- **Documentation**: ReportLab, Pillow (for PDF generation)
- **Frontend Dashboard**: HTML5, CSS3 (Vanilla Glassmorphic Design System), Vanilla Javascript (HTML5 2D Canvas)

---

## Setup & Installation

### 1. Clone the Repository
```bash
git clone https://github.com/krishbhartiya/sd.git
cd sd
```

### 2. Set Up a Virtual Environment (Optional but Recommended)
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows, use `venv\Scripts\activate`
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

---

## Execution Steps

### 1. Launch the Cluster & Dashboard
Run the central entry point:
```bash
python main.py
```
Upon startup:
- The 5 Raft nodes will start listening on ports `8001` through `8005`.
- The FastAPI server will start on port `8000`.
- Automatic leader election will trigger immediately.

### 2. Access the Interactive Dashboard
Open your web browser and navigate to:
**[http://localhost:8000](http://localhost:8000)**

### 3. Compile Project Documentation (PDF)
To compile or rebuild the consolidated PDF documentation:
```bash
python generate_pdf.py
```
This will compile all text chapters, architecture diagrams, and dashboard mockups into a single publication-quality file named `documentation.pdf`.

---

## Manual Verification Scenarios

### Scenario A: Leader Crash and Failover
1. Open the dashboard at `http://localhost:8000`. Identify the current leader node (marked in glowing cyan, e.g., Node 1).
2. Click the **Crash** button on the active leader's card.
3. Observe:
   - The crashed node turns red/offline.
   - The remaining 4 followers detect the missing heartbeat.
   - One node becomes a Candidate (amber) and requests votes.
   - A new Leader is elected within ~300ms, stabilizing the cluster.
4. Click **Revive** on the crashed node. Watch it rejoin the cluster as a follower and synchronize its state.

### Scenario B: Network Partition and Quorum Control (Split-Brain Prevention)
1. Propose a metadata transaction: `cluster_key = cluster_val`. Watch it commit across all nodes.
2. Click **Partition [1, 2] | [3, 4, 5]**. This divides the cluster into two isolated networks.
3. Observe:
   - The partition boundaries are drawn as dotted red lines.
   - If the leader was in the minority partition `[1, 2]`, it will realize it cannot reach a majority. It steps down to Follower.
   - The majority partition `[3, 4, 5]` triggers a new election and elects a new Leader from their group.
4. Try to write a transaction: `test_key = fail_val`. The minority leader is gone, and writing to the minority partition will fail since it cannot gather a quorum.
5. Click **Heal Network Partitions**.
6. Observe:
   - The partition lines disappear.
   - The nodes in `[1, 2]` detect a higher term leader from the healed network, update their terms, and synchronize logs from the active leader.
   - Consistency is restored across all 5 nodes.
