# consensus.py
"""
Core Raft consensus implementation for LeaderSync.
Handles node roles, randomized elections, heartbeats, log replication,
commit indexing, state machine updates, and WebSocket updates for the dashboard.
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Set, Optional, Any, Tuple
from leadersync.config import get_random_election_timeout, CLUSTER_NODES, HEARTBEAT_INTERVAL
from leadersync.network import send_rpc, global_network

logger = logging.getLogger("LeaderSync.Consensus")

class RaftNode:
    """
    Implements a Raft consensus node.
    """
    def __init__(self, node_id: int, broadcast_callback=None):
        self.node_id = node_id
        self.peers = [nid for nid in CLUSTER_NODES.keys() if nid != node_id]
        
        # Volatile state on all servers
        self.state = "follower"  # follower, candidate, leader
        self.current_term = 0
        self.voted_for: Optional[int] = None
        
        # Log representation: 0-indexed. Initialize with a dummy index 0 entry.
        # Format: {"term": int, "command": Dict[str, Any] or None}
        self.log: List[Dict[str, Any]] = [{"term": 0, "command": None}]
        
        # Volatile state on all servers
        self.commit_index = 0
        self.last_applied = 0
        self.leader_id: Optional[int] = None
        
        # Volatile state on leaders (re-initialized after election)
        self.next_index: Dict[int, int] = {}
        self.match_index: Dict[int, int] = {}
        
        # Key-value state machine storage
        self.kv_store: Dict[str, str] = {}
        
        # Timer references
        self.election_task: Optional[asyncio.Task] = None
        self.heartbeat_task: Optional[asyncio.Task] = None
        
        # TCP Server reference
        self.server: Optional[asyncio.AbstractServer] = None
        self.is_running = False
        
        # Lock for thread-safety within asyncio loop
        self.lock = asyncio.Lock()
        
        # Dashboard event notification callback
        self.broadcast_callback = broadcast_callback
        
        # Timeout settings
        self.election_timeout = get_random_election_timeout()
        self.last_heartbeat_time = time.time()

    def log_state(self, message: str, level: str = "info"):
        """Logs message with state details and executes broadcast callback."""
        msg = f"[Node {self.node_id} | Term {self.current_term} | {self.state.upper()}] {message}"
        if level == "error":
            logger.error(msg)
        elif level == "warning":
            logger.warning(msg)
        else:
            logger.info(msg)
            
        if self.broadcast_callback:
            asyncio.create_task(self.broadcast_callback({
                "type": "log",
                "node_id": self.node_id,
                "term": self.current_term,
                "state": self.state,
                "message": msg,
                "timestamp": time.time()
            }))

    async def notify_status_update(self):
        """Sends the current state of the node to the broadcast channel."""
        if self.broadcast_callback:
            asyncio.create_task(self.broadcast_callback({
                "type": "node_status",
                "node_id": self.node_id,
                "term": self.current_term,
                "state": self.state,
                "leader_id": self.leader_id,
                "voted_for": self.voted_for,
                "commit_index": self.commit_index,
                "last_applied": self.last_applied,
                "log_len": len(self.log),
                "kv_store": self.kv_store,
                "is_crashed": self.node_id in global_network.crashed_nodes
            }))

    async def start(self):
        """Starts the node: starts TCP server and begins election timer."""
        async with self.lock:
            if self.is_running:
                return
            
            self.is_running = True
            self.state = "follower"
            self.voted_for = None
            self.leader_id = None
            
            # Start TCP Socket Server
            port = CLUSTER_NODES[self.node_id]
            self.server = await asyncio.start_server(
                self.handle_connection, '127.0.0.1', port
            )
            
            self.log_state(f"Node started listening on port {port}")
            
            # Start Election Timer Loop
            self.last_heartbeat_time = time.time()
            self.election_timeout = get_random_election_timeout()
            self.election_task = asyncio.create_task(self.run_election_loop())
            
            await self.notify_status_update()

    async def stop(self):
        """Stops the node: cancels tasks and shuts down the TCP server."""
        async with self.lock:
            if not self.is_running:
                return
            
            self.is_running = False
            
            if self.election_task:
                self.election_task.cancel()
                self.election_task = None
                
            if self.heartbeat_task:
                self.heartbeat_task.cancel()
                self.heartbeat_task = None
                
            if self.server:
                self.server.close()
                try:
                    await asyncio.wait_for(self.server.wait_closed(), timeout=0.02)
                except asyncio.TimeoutError:
                    pass
                self.server = None
                
            self.log_state("Node stopped.")
            await self.notify_status_update()

    async def run_election_loop(self):
        """Runs continuously, checking if the node should trigger a new election."""
        try:
            while self.is_running:
                await asyncio.sleep(0.02)  # Check frequently
                async with self.lock:
                    if self.state == "leader":
                        continue
                    
                    elapsed = time.time() - self.last_heartbeat_time
                    if elapsed >= self.election_timeout:
                        # Timeout expired! Start election.
                        await self.start_election()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            self.log_state(f"Error in election loop: {str(e)}", "error")

    async def start_election(self):
        """Transitions node to candidate and initiates vote collection."""
        self.state = "candidate"
        self.current_term += 1
        self.voted_for = self.node_id
        self.leader_id = None
        self.election_timeout = get_random_election_timeout()
        self.last_heartbeat_time = time.time()
        
        self.log_state(f"Election timeout expired! Started election for Term {self.current_term}. Timeout: {self.election_timeout:.3f}s")
        await self.notify_status_update()
        
        # Prepare RequestVote data
        last_log_idx = len(self.log) - 1
        last_log_t = self.log[last_log_idx]["term"]
        
        vote_request = {
            "term": self.current_term,
            "candidate_id": self.node_id,
            "last_log_index": last_log_idx,
            "last_log_term": last_log_t
        }
        
        # Gather votes asynchronously
        asyncio.create_task(self.collect_votes(self.current_term, vote_request))

    async def collect_votes(self, election_term: int, vote_request: Dict[str, Any]):
        """Sends RequestVote RPCs to all peers and transitions to leader if majority is met."""
        votes = 1  # Vote for self
        pending_peers = list(self.peers)
        
        # Visual dashboard RPC broadcast notification
        if self.broadcast_callback:
            await self.broadcast_callback({
                "type": "rpc_broadcast",
                "sender_id": self.node_id,
                "receivers": pending_peers,
                "rpc_type": "RequestVote",
                "term": election_term
            })
            
        async def send_and_count(peer_id: int):
            nonlocal votes
            response = await send_rpc(self.node_id, peer_id, "RequestVote", vote_request, timeout=0.05)
            
            async with self.lock:
                # Ensure node is still candidate, running, and in the same election term
                if not self.is_running or self.state != "candidate" or self.current_term != election_term:
                    return
                
                if response:
                    res_term = response.get("term", 0)
                    vote_granted = response.get("vote_granted", False)
                    
                    if res_term > self.current_term:
                        self.log_state(f"Peer {peer_id} has higher term {res_term}. Stepping down to follower.")
                        self.current_term = res_term
                        self.state = "follower"
                        self.voted_for = None
                        self.last_heartbeat_time = time.time()
                        await self.notify_status_update()
                        return
                        
                    if vote_granted:
                        votes += 1
                        self.log_state(f"Received vote from Node {peer_id}. Current votes: {votes}/{len(self.peers)+1}")
                        
                        majority = (len(self.peers) + 1) // 2 + 1
                        if votes >= majority and self.state == "candidate":
                            await self.become_leader()
        
        tasks = [send_and_count(pid) for pid in pending_peers]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def become_leader(self):
        """Transitions candidate to leader and initializes replication indexing state."""
        self.state = "leader"
        self.leader_id = self.node_id
        
        self.log_state(f"Elected leader for Term {self.current_term}!")
        
        # Initialize next_index and match_index
        last_log_idx = len(self.log) - 1
        for peer_id in self.peers:
            self.next_index[peer_id] = last_log_idx + 1
            self.match_index[peer_id] = 0
            
        await self.notify_status_update()
        
        # Start Heartbeat loop
        if self.heartbeat_task:
            self.heartbeat_task.cancel()
        self.heartbeat_task = asyncio.create_task(self.run_heartbeat_loop())

    async def run_heartbeat_loop(self):
        """Fires regularly to broadcast AppendEntries heartbeats to peer nodes."""
        try:
            while self.is_running and self.state == "leader":
                await self.broadcast_append_entries()
                await asyncio.sleep(HEARTBEAT_INTERVAL)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            self.log_state(f"Error in heartbeat loop: {str(e)}", "error")

    async def broadcast_append_entries(self):
        """Sends AppendEntries (heartbeats/logs) to peers and handles responses."""
        success_count = 1  # Self acknowledgment
        pending_peers = list(self.peers)
        
        # Check lease: if network partition causes leader to disconnect from majority, step down
        async def send_to_peer(peer_id: int):
            nonlocal success_count
            
            async with self.lock:
                if not self.is_running or self.state != "leader":
                    return
                
                prev_idx = self.next_index[peer_id] - 1
                prev_term = self.log[prev_idx]["term"] if prev_idx < len(self.log) else 0
                
                # Fetch pending log entries for this peer
                entries = self.log[self.next_index[peer_id]:]
                
                payload = {
                    "term": self.current_term,
                    "leader_id": self.node_id,
                    "prev_log_index": prev_idx,
                    "prev_log_term": prev_term,
                    "entries": entries,
                    "leader_commit": self.commit_index
                }
                
            # Broadcast RPC notification to dashboard
            if self.broadcast_callback:
                asyncio.create_task(self.broadcast_callback({
                    "type": "rpc_send",
                    "sender_id": self.node_id,
                    "receiver_id": peer_id,
                    "rpc_type": "AppendEntries",
                    "term": self.current_term,
                    "is_heartbeat": len(entries) == 0
                }))

            response = await send_rpc(self.node_id, peer_id, "AppendEntries", payload, timeout=0.03)
            
            async with self.lock:
                if not self.is_running or self.state != "leader":
                    return
                
                if response:
                    success_count += 1
                    res_term = response.get("term", 0)
                    success = response.get("success", False)
                    match_idx = response.get("match_index", 0)
                    
                    if res_term > self.current_term:
                        self.log_state(f"Detected peer {peer_id} with higher term {res_term}. Stepping down to follower.")
                        self.current_term = res_term
                        self.state = "follower"
                        self.voted_for = None
                        self.last_heartbeat_time = time.time()
                        if self.heartbeat_task:
                            self.heartbeat_task.cancel()
                            self.heartbeat_task = None
                        await self.notify_status_update()
                        return
                    
                    if success:
                        # AppendEntries succeeded: update indices
                        if match_idx > self.match_index[peer_id]:
                            self.match_index[peer_id] = match_idx
                            self.next_index[peer_id] = match_idx + 1
                            
                            # Check if commit index can be advanced
                            await self.maybe_advance_commit_index()
                    else:
                        # Backtrack log synchronization index
                        self.next_index[peer_id] = max(1, self.next_index[peer_id] - 1)
        
        # Execute parallel sends
        if pending_peers:
            await asyncio.gather(*[send_to_peer(pid) for pid in pending_peers], return_exceptions=True)
            
        async with self.lock:
            if not self.is_running or self.state != "leader":
                return
            
            # Quorum/Lease Check: Step down if unable to communicate with a majority
            majority = (len(self.peers) + 1) // 2 + 1
            if success_count < majority:
                self.log_state(f"Heartbeat failed to reach quorum! Active count: {success_count}/{len(self.peers)+1}. Stepping down to prevent split-brain.", "warning")
                self.state = "follower"
                self.leader_id = None
                self.voted_for = None
                self.last_heartbeat_time = time.time()
                if self.heartbeat_task:
                    self.heartbeat_task.cancel()
                    self.heartbeat_task = None
                await self.notify_status_update()

    async def maybe_advance_commit_index(self):
        """Advances Leader commit index if log entries are replicated on a majority of nodes."""
        majority = (len(self.peers) + 1) // 2 + 1
        
        # Check indices from leader's last index down to commit_index+1
        for idx in range(len(self.log) - 1, self.commit_index, -1):
            if self.log[idx]["term"] == self.current_term:
                replicated_count = 1  # Count self
                for peer_id in self.peers:
                    if self.match_index[peer_id] >= idx:
                        replicated_count += 1
                
                if replicated_count >= majority:
                    self.commit_index = idx
                    self.log_state(f"Committed log entry index {idx} on quorum.")
                    await self.apply_committed_entries()
                    break

    async def apply_committed_entries(self):
        """Applies committed log entries to local Key-Value store state machine."""
        while self.last_applied < self.commit_index:
            self.last_applied += 1
            entry = self.log[self.last_applied]
            cmd = entry.get("command")
            if cmd:
                key = cmd.get("key")
                val = cmd.get("value")
                self.kv_store[key] = val
                self.log_state(f"Applied committed command to KV Store: {key} = '{val}'")
        
        await self.notify_status_update()

    # --- Connection and RPC Handling ---

    async def handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        """Handles incoming socket TCP connections on this node's port."""
        try:
            try:
                line = await asyncio.wait_for(reader.readline(), timeout=0.05)
            except asyncio.TimeoutError:
                return
            if not line:
                return
            
            payload = json.loads(line.decode().strip())
            sender_id = payload["sender_id"]
            rpc_type = payload["rpc_type"]
            data = payload["data"]
            
            # Double check network partition
            if not global_network.can_communicate(sender_id, self.node_id):
                writer.close()
                return

            response = None
            async with self.lock:
                if not self.is_running:
                    writer.close()
                    return

                if rpc_type == "RequestVote":
                    response = await self.process_request_vote(data)
                elif rpc_type == "AppendEntries":
                    response = await self.process_append_entries(data)
                    
            if response is not None:
                writer.write((json.dumps(response) + "\n").encode())
                await writer.drain()
                
        except Exception as e:
            # Silence connection reset / abort warnings
            pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def process_request_vote(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Validates and processes RequestVote RPCs."""
        candidate_term = data["term"]
        candidate_id = data["candidate_id"]
        candidate_last_log_idx = data["last_log_index"]
        candidate_last_log_term = data["last_log_term"]
        
        vote_granted = False
        
        # 1. Term update
        if candidate_term > self.current_term:
            self.log_state(f"RequestVote from Node {candidate_id}: candidate term {candidate_term} > current term {self.current_term}. Updating term and stepping down.")
            self.current_term = candidate_term
            self.state = "follower"
            self.voted_for = None
            self.leader_id = None
            self.last_heartbeat_time = time.time()  # Reset election timer to prevent cascading timeouts
            await self.notify_status_update()

        # 2. Check candidate eligibility
        if candidate_term == self.current_term:
            if self.voted_for is None or self.voted_for == candidate_id:
                # Check candidate log status
                our_last_log_idx = len(self.log) - 1
                our_last_log_term = self.log[our_last_log_idx]["term"]
                
                # Check if Candidate's log is up-to-date
                # Rule: Last entry term is greater, or terms are equal and index is greater/equal
                is_log_ok = False
                if candidate_last_log_term > our_last_log_term:
                    is_log_ok = True
                elif candidate_last_log_term == our_last_log_term:
                    if candidate_last_log_idx >= our_last_log_idx:
                        is_log_ok = True
                
                if is_log_ok:
                    vote_granted = True
                    self.voted_for = candidate_id
                    self.last_heartbeat_time = time.time()  # Reset election timeout
                    self.log_state(f"Voted for Node {candidate_id} in Term {self.current_term}")
                    await self.notify_status_update()
                else:
                    self.log_state(f"Denied vote to Node {candidate_id}: Candidate log is out-of-date (Cand last term: {candidate_last_log_term}, last idx: {candidate_last_log_idx} | Our last term: {our_last_log_term}, last idx: {our_last_log_idx})")
            else:
                self.log_state(f"Denied vote to Node {candidate_id}: Already voted for Node {self.voted_for} in Term {self.current_term}")
        else:
            self.log_state(f"Denied vote to Node {candidate_id}: Stale term {candidate_term} (Current: {self.current_term})")

        return {
            "term": self.current_term,
            "vote_granted": vote_granted
        }

    async def process_append_entries(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Processes AppendEntries RPC. Resets election timer and replicates log."""
        leader_term = data["term"]
        leader_id = data["leader_id"]
        prev_log_index = data["prev_log_index"]
        prev_log_term = data["prev_log_term"]
        entries = data["entries"]
        leader_commit = data["leader_commit"]
        
        success = False
        
        # 1. Term comparison
        if leader_term > self.current_term:
            self.log_state(f"AppendEntries from Leader {leader_id}: term {leader_term} > current term {self.current_term}. Updating term and stepping down.")
            self.current_term = leader_term
            self.state = "follower"
            self.voted_for = None
            self.leader_id = leader_id
            self.last_heartbeat_time = time.time()  # Reset election timer immediately
            await self.notify_status_update()
            
        elif leader_term == self.current_term:
            if self.state != "follower":
                self.log_state(f"AppendEntries received from Node {leader_id}. Stepping down candidate/leader state to follower.")
                self.state = "follower"
                self.voted_for = None
                await self.notify_status_update()
            
            self.leader_id = leader_id
            
        # If leader term is outdated, reject immediately
        if leader_term < self.current_term:
            self.log_state(f"Rejecting AppendEntries from outdated Leader {leader_id}: Term {leader_term} < Current {self.current_term}")
            return {
                "term": self.current_term,
                "success": False,
                "match_index": 0
            }

        # Reset election timeout
        self.last_heartbeat_time = time.time()

        # 2. Check log matching consistency
        if prev_log_index >= len(self.log):
            self.log_state(f"Rejecting AppendEntries: prev_log_index {prev_log_index} exceeds our log length {len(self.log)}")
            return {
                "term": self.current_term,
                "success": False,
                "match_index": len(self.log) - 1
            }
            
        if self.log[prev_log_index]["term"] != prev_log_term:
            self.log_state(f"Rejecting AppendEntries: Term mismatch at index {prev_log_index} (Expected term {prev_log_term}, found {self.log[prev_log_index]['term']})")
            # Return current log index for leader backtracking
            return {
                "term": self.current_term,
                "success": False,
                "match_index": prev_log_index - 1
            }

        # 3. Append any new entries not already in the log
        # If an existing entry conflicts with a new entry, delete existing and all following
        success = True
        idx = prev_log_index + 1
        
        for entry in entries:
            if idx < len(self.log):
                if self.log[idx]["term"] != entry["term"]:
                    # Term mismatch - truncate log
                    self.log_state(f"Conflict at index {idx}! Truncating log from index {idx} onward.")
                    self.log = self.log[:idx]
                    self.log.append(entry)
            else:
                self.log.append(entry)
            idx += 1
            
        # 4. Advance commit index
        if leader_commit > self.commit_index:
            self.commit_index = min(leader_commit, len(self.log) - 1)
            await self.apply_committed_entries()

        await self.notify_status_update()
        return {
            "term": self.current_term,
            "success": success,
            "match_index": len(self.log) - 1
        }

    # --- Client Interaction ---

    async def client_write(self, key: str, value: str) -> Tuple[bool, str]:
        """
        Accepts state updates from clients. Proposes writes to the cluster log.
        Returns: Tuple[success_boolean, status_message]
        """
        async with self.lock:
            if self.state != "leader":
                # Redirect client to current leader
                l_id = self.leader_id if self.leader_id else -1
                return False, f"Not leader. Redirect to Node {l_id}"
            
            # Log append
            entry = {
                "term": self.current_term,
                "command": {"key": key, "value": value}
            }
            self.log.append(entry)
            curr_idx = len(self.log) - 1
            self.log_state(f"Appended client write proposal: {key} = '{value}' at index {curr_idx}")
            await self.notify_status_update()
            
        # Wait for entry to be committed
        timeout = 2.0  # 2 seconds commit timeout
        start_wait = time.time()
        
        while time.time() - start_wait < timeout:
            async with self.lock:
                if not self.is_running or self.state != "leader":
                    return False, "Leadership lost during state commit"
                
                if self.commit_index >= curr_idx:
                    return True, "Key committed and replicated successfully"
                    
            await asyncio.sleep(0.05)
            
        return False, "Consensus timeout: Failed to commit on a majority of nodes"
