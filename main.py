# main.py
"""
Entry point for the LeaderSync Distributed Coordination Platform.
Launches the FastAPI server and starts the cluster simulation.
"""

import uvicorn
from leadersync.config import WEB_SERVER_PORT

if __name__ == "__main__":
    print(f"=========================================================")
    print(f" Starting LeaderSync Distributed Coordination Platform ")
    print(f" Control Dashboard URL: http://localhost:{WEB_SERVER_PORT} ")
    print(f"=========================================================")
    uvicorn.run("leadersync.app:app", host="0.0.0.0", port=WEB_SERVER_PORT, reload=False)
