"""Single-operator workstation. Bind to loopback, never a public interface."""

import json
import os
import secrets
from pathlib import Path

import engine
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
config = json.loads((ROOT / "config.json").read_text())
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
key = secrets.token_urlsafe()


@app.get("/")
def home():
    return FileResponse("index.html")


@app.get("/config")
def options():
    return JSONResponse(
        {**config, "session": key}, headers={"Cache-Control": "no-store"}
    )


@app.post("/run")
async def handle(request: Request):
    if request.headers.get("x-session") != key:
        raise HTTPException(403, "Refresh this tab")
    if int(request.headers.get("content-length", "0")) > 44000000:
        raise HTTPException(413, "Use a smaller file")
    try:
        data = await request.json()
        if not isinstance(data, dict) or any(
            not isinstance(v, str)
            or len(v) > (43000000 if k in ["media", "photo"] else 120000)
            for k, v in data.items()
        ):
            raise ValueError("Check input sizes")
        result = await run_in_threadpool(engine.run, data)
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    except ValueError as e:
        raise HTTPException(422, str(e)[:320]) from e
    except Exception as e:
        raise HTTPException(
            422, "Check input, dependencies or database · " + type(e).__name__
        ) from e


import sign

sign.routes(app)
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=config["port"])
