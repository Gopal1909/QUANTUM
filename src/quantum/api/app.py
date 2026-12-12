"""FastAPI application entry point for QUANTUM Institutional Trading Dashboard."""

import asyncio
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from quantum.api.routes import (
    audit,
    auth,
    backtests,
    dashboard,
    data_health,
    experiments,
    market,
    ml,
    options,
    paper,
    portfolio,
    research,
    risk,
    strategies,
)
from quantum.api.state import get_app_state
from quantum.api.websocket import ws_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Background streaming simulator: updates mock quotes and broadcasts to connected WebSockets
    state = get_app_state()

    async def _market_feed_loop():
        while True:
            await asyncio.sleep(2.0)
            try:
                for _sym, provider in state.providers.items():
                    event = provider.generate_next_event()
                    state.paper_engine.process_event(event)
                # Broadcast latest quotes
                quotes = {
                    s: float(state.paper_engine.latest_prices.get(s, Decimal("0")))
                    for s in state.providers
                }
                await ws_manager.broadcast({"type": "MARKET_TICK", "quotes": quotes})
            except asyncio.CancelledError:
                break
            except Exception:
                pass

    feed_task = asyncio.create_task(_market_feed_loop())
    yield
    feed_task.cancel()
    state.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="QUANTUM Institutional Research & Paper Trading Terminal",
        version="1.0.0",
        lifespan=lifespan,
    )

    # 1. CORS Middleware (restricted to local interface)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 2. Strict Live Trading Blocker Middleware
    @app.middleware("http")
    async def block_live_execution_middleware(request: Request, call_next):
        path = request.url.path.lower()
        if "/live" in path or "live_order" in path or "live_broker" in path:
            return JSONResponse(
                status_code=403,
                content={
                    "error": "Live execution is structurally unavailable",
                    "code": "LIVE_TRADING_DISABLED",
                    "mode": "RESEARCH_AND_PAPER_ONLY",
                },
            )
        response = await call_next(request)
        return response

    # 3. Base Health Check
    @app.get("/api/v1/health", tags=["Health"])
    def health():
        return {
            "status": "HEALTHY",
            "platform": "QUANTUM Institutional Trading System",
            "live_execution": "UNAVAILABLE",
            "mode": "PAPER_TRADING",
        }

    # 4. Include Route Groups
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(dashboard.router, prefix="/api/v1")
    app.include_router(market.router, prefix="/api/v1")
    app.include_router(strategies.router, prefix="/api/v1")
    app.include_router(paper.router, prefix="/api/v1")
    app.include_router(research.router, prefix="/api/v1")
    app.include_router(backtests.router, prefix="/api/v1")
    app.include_router(portfolio.router, prefix="/api/v1")
    app.include_router(risk.router, prefix="/api/v1")
    app.include_router(options.router, prefix="/api/v1")
    app.include_router(ml.router, prefix="/api/v1")
    app.include_router(data_health.router, prefix="/api/v1")
    app.include_router(experiments.router, prefix="/api/v1")
    app.include_router(audit.router, prefix="/api/v1")

    # 5. WebSocket Route
    @app.websocket("/ws/live")
    async def live_websocket_endpoint(websocket: WebSocket):
        await ws_manager.connect(websocket)
        try:
            while True:
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_text('{"type": "pong"}')
        except WebSocketDisconnect:
            ws_manager.disconnect(websocket)
        except Exception:
            ws_manager.disconnect(websocket)

    # 6. Mount Static Frontend (if dist directory exists)
    dist_dir = Path("D:/Hermes/quantum/dashboard/dist")
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="frontend")

    return app


app = create_app()
