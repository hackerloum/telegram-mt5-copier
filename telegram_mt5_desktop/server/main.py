# server/main.py
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from server.ws_manager import ws_manager
from server.routes import copier, channels, positions, signals, settings, symbols, news, tools, replay, history
from server.deps import telegram, mt5


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    telegram.stop()
    mt5.shutdown()


app = FastAPI(title="TG MT5 Copier API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["tauri://localhost", "http://localhost", "http://localhost:1420", "http://127.0.0.1:1420"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(copier.router, prefix="/api")
app.include_router(channels.router, prefix="/api")
app.include_router(positions.router, prefix="/api")
app.include_router(signals.router, prefix="/api")
app.include_router(settings.router, prefix="/api")
app.include_router(symbols.router, prefix="/api")
app.include_router(news.router, prefix="/api")
app.include_router(tools.router, prefix="/api")
app.include_router(replay.router, prefix="/api")
app.include_router(history.router, prefix="/api")


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
