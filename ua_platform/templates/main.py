import logging, time, uuid, json
from fastapi import FastAPI, Request
from pathlib import Path
from importlib import import_module

app = FastAPI(title="SERVICE", version="0.1.0", description="Piloto DES con datos sintéticos. Sin acceso a registros reales.")

@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.monotonic()
    trace = uuid.uuid4().hex
    status = 500
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = trace
        status = response.status_code
        return response
    finally:
        logging.getLogger("uvicorn.error").info(json.dumps(dict(
            request_id=trace, status=status, route=getattr(request.scope.get("route"),"path","unknown"),
            duration_ms=round((time.monotonic()-start)*1000,2))))

@app.get("/health")
def health():
    return {"status":"ok","service":"SERVICE"}

for path in sorted(Path(__file__).parent.glob("op_*.py")):
    app.include_router(import_module(path.stem).router)
