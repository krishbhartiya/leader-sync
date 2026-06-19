# app.py
"""
FastAPI application for LeaderSync.
Provides APIs for client proposals, administrative controls, WebSocket-based
telemetry broadcasts, and hosts the visual simulation dashboard.
"""

import os
import json
import logging
from contextlib import asynccontextmanager
from typing import List, Dict, Any
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Body
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse

from leadersync.cluster_manager import ClusterManager
from leadersync.config import WEB_SERVER_PORT

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("LeaderSync.App")

# WebSocket active client pool
active_websockets: List[WebSocket] = []

async def broadcast_event(event: Dict[str, Any]):
    """Sends a JSON-serialized event to all active WebSocket dashboard clients."""
    if not active_websockets:
        return
        
    message = json.dumps(event)
    disconnected_clients = []
    
    for ws in active_websockets:
        try:
            await ws.send_text(message)
        except Exception:
            disconnected_clients.append(ws)
            
    for ws in disconnected_clients:
        if ws in active_websockets:
            active_websockets.remove(ws)

# Lifespan manager to orchestrate Cluster startup and tear down
cluster_manager: ClusterManager = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global cluster_manager
    # Initialize cluster manager with WebSocket broadcast callback
    cluster_manager = ClusterManager(broadcast_callback=broadcast_event)
    
    # Start the Raft cluster
    await cluster_manager.start_cluster()
    
    yield
    
    # Tear down cluster nodes
    await cluster_manager.stop_cluster()

app = FastAPI(
    title="LeaderSync Control Dashboard",
    description="Interactive control center for LeaderSync consensus simulation.",
    lifespan=lifespan
)

# --- WebSocket Channel ---

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint to pipe live cluster state and logs to the browser."""
    await websocket.accept()
    active_websockets.append(websocket)
    
    # Immediately send the client the current cluster status
    try:
        initial_status = {
            "type": "init",
            "nodes": cluster_manager.get_cluster_status()
        }
        await websocket.send_text(json.dumps(initial_status))
        
        # Keep connection open and listen for client-side events if any
        while True:
            await websocket.receive_text()
            
    except WebSocketDisconnect:
        pass
    finally:
        if websocket in active_websockets:
            active_websockets.remove(websocket)

# --- Client Transactions API ---

@app.post("/api/propose")
async def propose_transaction(
    key: str = Body(..., embed=True),
    value: str = Body(..., embed=True)
):
    """
    Client state update API. Proposes writing key-value pair to the cluster.
    Translates Raft replication successes or errors to HTTP codes.
    """
    success, leader_id, message = await cluster_manager.propose_value(key, value)
    
    if not success:
        raise HTTPException(
            status_code=503, 
            detail={
                "message": message,
                "leader_id": leader_id
            }
        )
        
    return {
        "status": "success",
        "leader_id": leader_id,
        "message": message
    }

# --- Cluster Administration API ---

@app.get("/api/status")
async def get_status():
    """Fetches the state details of all nodes."""
    return cluster_manager.get_cluster_status()

@app.post("/api/nodes/{node_id}/crash")
async def crash_node(node_id: int):
    """Crashes the target cluster node."""
    if node_id not in cluster_manager.nodes:
        raise HTTPException(status_code=404, detail="Node ID not found")
        
    await cluster_manager.crash_node(node_id)
    return {"status": "success", "message": f"Node {node_id} crashed"}

@app.post("/api/nodes/{node_id}/revive")
async def revive_node(node_id: int):
    """Revives the target cluster node."""
    if node_id not in cluster_manager.nodes:
        raise HTTPException(status_code=404, detail="Node ID not found")
        
    await cluster_manager.revive_node(node_id)
    return {"status": "success", "message": f"Node {node_id} revived"}

@app.post("/api/partition")
async def partition_network(partitions: List[List[int]] = Body(..., embed=True)):
    """
    Applies a network partitioning scheme.
    Example payload: {"partitions": [[1, 2], [3, 4, 5]]}
    """
    # Validate node IDs
    all_input_nodes = set(nid for p in partitions for nid in p)
    for nid in all_input_nodes:
        if nid not in cluster_manager.nodes:
            raise HTTPException(status_code=400, detail=f"Invalid Node ID {nid}")
            
    await cluster_manager.apply_partition(partitions)
    return {"status": "success", "message": f"Network partitioned into: {partitions}"}

@app.post("/api/partition/heal")
async def heal_partition():
    """Removes all network partitions, restoring full communication."""
    await cluster_manager.heal_partition()
    return {"status": "success", "message": "Network partition healed"}

# --- Static UI Serving ---

# Mount static folder if it exists
static_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
if os.path.exists(static_path):
    app.mount("/static", StaticFiles(directory=static_path), name="static")

@app.get("/")
async def get_index():
    """Root route redirect to serving static index dashboard."""
    index_file = os.path.join(static_path, "index.html")
    if os.path.exists(index_file):
        with open(index_file, "r") as f:
            return HTMLResponse(content=f.read(), status_code=200)
    return HTMLResponse(content="Dashboard static assets not found.", status_code=404)
