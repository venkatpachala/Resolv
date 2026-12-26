"""Local shadow HTTP wrapper around the shared runtime and historical checks."""
from contextlib import asynccontextmanager
from threading import BoundedSemaphore
import time

from .contracts import SupervisorRequest
from .runtime import assess


def create_app(runtime):
    from fastapi import FastAPI, HTTPException, Request
    from starlette.concurrency import run_in_threadpool
    gate = BoundedSemaphore(1)

    @asynccontextmanager
    async def lifespan(app):
        runtime.load()
        app.state.ready = True
        try:
            yield
        finally:
            app.state.ready = False
            runtime.close()

    app = FastAPI(title="Resolv Edge V2 shadow supervisor", lifespan=lifespan)

    @app.get("/health")
    def health():
        return {"status": "alive", "mode": "shadow", "authoritative": False}

    @app.get("/ready")
    def ready():
        if not getattr(app.state, "ready", False):
            raise HTTPException(503, "Model not ready")
        return {"status": "ready", "mode": "shadow"}

    @app.post("/v1/supervisor/predict")
    async def predict(request: Request):
        if not getattr(app.state, "ready", False):
            raise HTTPException(503, "Model not ready")
        body = await request.body()
        if len(body) > 32768:
            raise HTTPException(413, "Request body exceeds 32 KiB")
        try:
            parsed = SupervisorRequest.model_validate_json(body)
        except ValueError:
            raise HTTPException(422, "Invalid supervisor request")
        if not gate.acquire(blocking=False):
            raise HTTPException(429, "Inference busy")
        try:
            started = time.perf_counter()
            generation = await run_in_threadpool(runtime.generate, parsed)
            result = assess(parsed, generation)
            result["server_latency_ms"] = (time.perf_counter() - started) * 1000
            return result
        except ValueError as exc:
            raise HTTPException(413, str(exc))
        except Exception:
            app.state.ready = False
            raise HTTPException(503, "Inference unavailable")
        finally:
            gate.release()

    return app
