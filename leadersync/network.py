# network.py
"""
Network simulation and communication layer for LeaderSync using asyncio TCP sockets.
Handles message passing, node failures, and simulated network partitions.
"""

import asyncio
import json
import logging
from typing import Dict, List, Set, Optional, Tuple, Any
from leadersync.config import CLUSTER_NODES

logger = logging.getLogger("LeaderSync.Network")

class NetworkManager:
    """
    Manages the cluster network topology, simulated partitions, and routing.
    """
    def __init__(self):
        # Active partitions: list of disjoint sets of node IDs.
        # If empty, all nodes can communicate.
        # Example: [{1, 2}, {3, 4, 5}] means 1 and 2 can talk, 3, 4, 5 can talk, but no crossing.
        self.partitions: List[Set[int]] = []
        # Nodes that are currently marked as "crashed" / offline.
        self.crashed_nodes: Set[int] = set()

    def set_partitions(self, partitions: List[List[int]]):
        """Sets the current network partitions."""
        self.partitions = [set(p) for p in partitions]
        logger.info(f"Network partitions updated: {self.partitions}")

    def clear_partitions(self):
        """Clears all network partitions (heals the network)."""
        self.partitions = []
        logger.info("Network partitions cleared. All online nodes can communicate.")

    def crash_node(self, node_id: int):
        """Simulates node crash."""
        self.crashed_nodes.add(node_id)
        logger.info(f"Node {node_id} crashed.")

    def revive_node(self, node_id: int):
        """Simulates node revival."""
        self.crashed_nodes.discard(node_id)
        logger.info(f"Node {node_id} revived.")

    def can_communicate(self, node_a: int, node_b: int) -> bool:
        """
        Returns True if node_a and node_b can communicate under current conditions.
        """
        if node_a in self.crashed_nodes or node_b in self.crashed_nodes:
            return False

        if not self.partitions:
            return True

        # Find which partition node_a belongs to
        part_a = None
        for p in self.partitions:
            if node_a in p:
                part_a = p
                break

        # Find which partition node_b belongs to
        part_b = None
        for p in self.partitions:
            if node_b in p:
                part_b = p
                break

        # If either is not in any partition, assume default behavior
        if part_a is None or part_b is None:
            return True

        return part_a == part_b

# Global network manager instance
global_network = NetworkManager()


async def send_rpc(sender_id: int, receiver_id: int, rpc_type: str, data: Dict[str, Any], timeout: float = 0.15) -> Optional[Dict[str, Any]]:
    """
    Sends an RPC to a target node over TCP.
    Returns the JSON response, or None if the RPC failed or was blocked by partition/crash.
    """
    if not global_network.can_communicate(sender_id, receiver_id):
        return None

    receiver_port = CLUSTER_NODES.get(receiver_id)
    if not receiver_port:
        return None

    reader = None
    writer = None
    try:
        # Establish connection with timeout
        connect_coro = asyncio.open_connection('127.0.0.1', receiver_port)
        reader, writer = await asyncio.wait_for(connect_coro, timeout=timeout)

        # Prepare payload
        payload = {
            "sender_id": sender_id,
            "rpc_type": rpc_type,
            "data": data
        }
        message = json.dumps(payload) + "\n"
        writer.write(message.encode())
        await writer.drain()

        # Read response
        response_line = await asyncio.wait_for(reader.readline(), timeout=timeout)
        if not response_line:
            return None

        response_data = json.loads(response_line.decode().strip())
        
        # Verify communication is still possible for the return trip (symmetric partition)
        if not global_network.can_communicate(sender_id, receiver_id):
            return None

        return response_data

    except (asyncio.TimeoutError, ConnectionRefusedError, OSError):
        # Node is offline or timeout occurred
        return None
    finally:
        if writer:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
