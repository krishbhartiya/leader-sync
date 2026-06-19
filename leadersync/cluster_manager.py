# cluster_manager.py
"""
Cluster Manager for LeaderSync.
Initializes the cluster nodes, handles node failures and network partitions,
and acts as the coordinator for dashboard communications.
"""

import asyncio
import logging
from typing import Dict, List, Set, Optional, Tuple, Any
from leadersync.config import CLUSTER_NODES
from leadersync.consensus import RaftNode
from leadersync.network import global_network

logger = logging.getLogger("LeaderSync.ClusterManager")

class ClusterManager:
    """
    Coordinates all nodes in the cluster, network controls, and dashboard events.
    """
    def __init__(self, broadcast_callback=None):
        self.broadcast_callback = broadcast_callback
        # Instantiate 5 Raft nodes
        self.nodes: Dict[int, RaftNode] = {
            nid: RaftNode(nid, broadcast_callback=self._handle_node_event)
            for nid in CLUSTER_NODES.keys()
        }
        
    async def _handle_node_event(self, event: Dict[str, Any]):
        """Passes node logs/states directly to the web socket broadcast callback."""
        if self.broadcast_callback:
            await self.broadcast_callback(event)

    async def start_cluster(self):
        """Starts all nodes in the cluster."""
        logger.info("Starting LeaderSync Cluster...")
        # Start all nodes concurrently
        tasks = [node.start() for node in self.nodes.values()]
        await asyncio.gather(*tasks)
        logger.info("LeaderSync Cluster started.")

    async def stop_cluster(self):
        """Stops all nodes in the cluster."""
        logger.info("Stopping LeaderSync Cluster...")
        tasks = [node.stop() for node in self.nodes.values()]
        await asyncio.gather(*tasks)
        logger.info("LeaderSync Cluster stopped.")

    async def crash_node(self, node_id: int):
        """Simulates node crash by stopping its consensus node and closing its socket server."""
        if node_id not in self.nodes:
            return
        
        # Stop node execution loop first
        await self.nodes[node_id].stop()
        
        # Mark as crashed in the network layer to drop inbound/outbound packets
        global_network.crash_node(node_id)
        
        # Dispatch notification to dashboard
        await self.nodes[node_id].notify_status_update()
        logger.info(f"Admin command: Node {node_id} has been crashed.")

    async def revive_node(self, node_id: int):
        """Revives a crashed node, restarting its consensus engine and opening ports."""
        if node_id not in self.nodes:
            return
        
        # Mark as online in the network layer
        global_network.revive_node(node_id)
        
        # Restart node execution
        await self.nodes[node_id].start()
        
        logger.info(f"Admin command: Node {node_id} has been revived.")

    async def apply_partition(self, partitions: List[List[int]]):
        """Applies a custom network partitioning scheme to simulate split-brain."""
        global_network.set_partitions(partitions)
        
        # Notify dashboard of network partition updates
        if self.broadcast_callback:
            await self.broadcast_callback({
                "type": "network_partition",
                "partitions": partitions
            })
            
        # Re-broadcast statuses to update connections
        for node in self.nodes.values():
            await node.notify_status_update()
            
        logger.info(f"Admin command: Partition applied {partitions}.")

    async def heal_partition(self):
        """Heals the network, allowing all nodes to communicate."""
        global_network.clear_partitions()
        
        # Notify dashboard
        if self.broadcast_callback:
            await self.broadcast_callback({
                "type": "network_partition",
                "partitions": []
            })
            
        # Re-broadcast statuses
        for node in self.nodes.values():
            await node.notify_status_update()
            
        logger.info("Admin command: Network partition healed.")

    async def propose_value(self, key: str, value: str) -> Tuple[bool, int, str]:
        """
        Attempts to write a key-value pair to the cluster.
        Finds the leader and sends the write proposal to it.
        Returns: Tuple[success_boolean, leader_node_id, status_message]
        """
        # 1. Identify the current leader node (if any)
        leader_node: Optional[RaftNode] = None
        for node in self.nodes.values():
            if node.state == "leader" and node.is_running:
                leader_node = node
                break
                
        if not leader_node:
            return False, -1, "No active leader in the cluster. Cannot process write proposals."

        # 2. Forward proposal to leader
        success, msg = await leader_node.client_write(key, value)
        return success, leader_node.node_id, msg

    def get_cluster_status(self) -> List[Dict[str, Any]]:
        """Returns the current state summary of all cluster nodes."""
        status = []
        for nid, node in self.nodes.items():
            status.append({
                "node_id": nid,
                "term": node.current_term,
                "state": node.state,
                "leader_id": node.leader_id,
                "voted_for": node.voted_for,
                "commit_index": node.commit_index,
                "last_applied": node.last_applied,
                "log_len": len(node.log),
                "kv_store": node.kv_store,
                "is_crashed": nid in global_network.crashed_nodes
            })
        return status
