# config.py
"""
Configuration parameters for LeaderSync cluster nodes.
"""

import random

# Cluster nodes mapping node_id to TCP port
CLUSTER_NODES = {
    1: 8001,
    2: 8002,
    3: 8003,
    4: 8004,
    5: 8005
}

# Web server port
WEB_SERVER_PORT = 8000

# Consensus parameters (in seconds)
HEARTBEAT_INTERVAL = 0.05  # 50ms - frequent heartbeats for fast state sync
ELECTION_TIMEOUT_MIN = 0.15  # 150ms
ELECTION_TIMEOUT_MAX = 0.30  # 300ms

def get_random_election_timeout() -> float:
    """Generates a randomized election timeout to reduce split vote probability."""
    return random.uniform(ELECTION_TIMEOUT_MIN, ELECTION_TIMEOUT_MAX)
