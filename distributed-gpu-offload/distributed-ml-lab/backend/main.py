import asyncio
import logging
import os
import sys
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Add backend directory to sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from coordinator.config import settings
from coordinator.tcp_server import tcp_server
from coordinator.worker_manager import worker_manager
from coordinator.task_manager import task_manager
from coordinator.websocket_manager import ws_manager

from api.workers import router as workers_router
from api.tasks import router as tasks_router
from api.experiments import router as experiments_router
from api.datasets import router as datasets_router

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("coordinator.main")

app = FastAPI(
    title="Distributed ML Lab Platform Coordinator",
    description="Web-Based Parallel & Distributed Machine Learning Platform Coordinator API",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(workers_router)
app.include_router(tasks_router)
app.include_router(experiments_router)
app.include_router(datasets_router)

@app.on_event("startup")
async def on_startup():
    logger.info("Initializing Distributed ML Lab Coordinator...")
    # Start TCP socket server for worker connections
    asyncio.create_task(tcp_server.start())
    # Start background health monitor for heartbeats
    asyncio.create_task(worker_manager.start_health_monitor())

@app.get("/api/health")
def health_check():
    return {
        "status": "HEALTHY",
        "coordinator_tcp_port": settings.COORDINATOR_TCP_PORT,
        "active_workers": len(worker_manager.workers),
        "available_workers": len(worker_manager.get_available_workers())
    }

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        # Initial state payload
        await websocket.send_json({
            "type": "INITIAL_STATE",
            "workers": worker_manager.get_all_workers(),
            "tasks": task_manager.get_all_tasks()
        })
        while True:
            data = await websocket.receive_text()
            # Can receive ping messages from UI
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        ws_manager.disconnect(websocket)

# Serve static React UI files if frontend build exists
frontend_dist = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'frontend', 'dist'))
if os.path.exists(frontend_dist):
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=settings.COORDINATOR_HOST, port=settings.COORDINATOR_HTTP_PORT, reload=True)
