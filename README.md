# scrubproxy

Lightweight local proxy that masks secrets (API keys, JWTs, emails, phone numbers) before prompts hit an LLM API, then restores them in the response.

Everything stays in RAM per request. Zero DB, zero raw logging, no telemetry.

## Run

    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    uvicorn app.main:app --port 8080

## Quick test (no API key needed)

    curl -X POST "http://127.0.0.1:8080/v1/chat/completions?dry_run=true" \
      -H "Content-Type: application/json" \
      -d '{"model":"gpt-4o-mini","messages":[{"role":"user","content":"My key is sk-proj-1234567890abcdefghij and email is rahul@example.com"}]}'

## Docker

    docker build -t scrubproxy .
    docker run -p 8080:8080 scrubproxy

Point any OpenAI-compatible client's base_url to http://localhost:8080/v1. Override UPSTREAM_BASE for Groq, OpenRouter, etc.
