import json
import logging
import os

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from app.redactor import SessionRedactor

load_dotenv()

UPSTREAM_BASE = os.getenv("UPSTREAM_BASE", "https://api.openai.com").rstrip("/")

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
log = logging.getLogger("scrubproxy")

app = FastAPI(title="scrubproxy", version="0.1.0")


class TokenStreamBuffer:
    def __init__(self, redactor: SessionRedactor):
        self.redactor = redactor
        self.buf = ""

    def push(self, chunk: str) -> str:
        text = self.buf + chunk
        self.buf = ""
        lt = text.rfind("<")
        if lt != -1 and ">" not in text[lt:]:
            tail = text[lt:]
            if len(tail) < 40 and not any(c.isspace() for c in tail):
                self.buf = tail
                text = text[:lt]
        return self.redactor.unmask(text)

    def flush(self) -> str:
        remaining = self.redactor.unmask(self.buf)
        self.buf = ""
        return remaining


@app.get("/health")
async def health():
    return {"status": "ok", "upstream": UPSTREAM_BASE}


@app.post("/v1/chat/completions")
async def chat_completions(request: Request, dry_run: bool = Query(False)):
    body = await request.json()
    redactor = SessionRedactor()

    for msg in body.get("messages", []):
        content = msg.get("content")
        if isinstance(content, str):
            msg["content"] = redactor.mask(content)

    stats = redactor.summary()
    if stats:
        log.info("Redacted before forwarding: %s", stats)

    if dry_run:
        return {
            "dry_run": True,
            "redacted_counts": stats,
            "payload_preview": body,
        }

    headers = {"Content-Type": "application/json"}
    auth = request.headers.get("authorization")
    if auth:
        headers["Authorization"] = auth

    url = f"{UPSTREAM_BASE}/v1/chat/completions"

    if body.get("stream"):
        return StreamingResponse(
            _stream_upstream(url, body, headers, redactor),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            upstream = await client.post(url, json=body, headers=headers)
    except httpx.RequestError as exc:
        return JSONResponse(
            status_code=502,
            content={"error": f"Could not reach upstream API: {exc}"},
        )

    if upstream.status_code != 200:
        return Response(
            content=upstream.content,
            status_code=upstream.status_code,
            media_type=upstream.headers.get("content-type", "application/json"),
        )

    data = upstream.json()
    for choice in data.get("choices", []):
        msg = choice.get("message", {})
        if isinstance(msg.get("content"), str):
            msg["content"] = redactor.unmask(msg["content"])

    return data


async def _stream_upstream(url: str, body: dict, headers: dict, redactor: SessionRedactor):
    buf = TokenStreamBuffer(redactor)
    async with httpx.AsyncClient(timeout=None) as client:
        async with client.stream("POST", url, json=body, headers=headers) as resp:
            if resp.status_code != 200:
                err = await resp.aread()
                yield f"data: {err.decode('utf-8', errors='ignore')}\n\n"
                return

            async for line in resp.aiter_lines():
                if not line:
                    continue
                if line.strip() == "data: [DONE]":
                    tail = buf.flush()
                    if tail:
                        yield f"data: {json.dumps({'choices': [{'delta': {'content': tail}}]})}\n\n"
                    yield "data: [DONE]\n\n"
                    continue
                if not line.startswith("data: "):
                    continue
                raw = line[6:]
                try:
                    chunk = json.loads(raw)
                except json.JSONDecodeError:
                    yield f"{line}\n\n"
                    continue
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta", {})
                    if isinstance(delta.get("content"), str):
                        delta["content"] = buf.push(delta["content"])
                yield f"data: {json.dumps(chunk)}\n\n"
