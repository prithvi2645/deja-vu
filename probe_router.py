"""Probe the Memcode router: which models are live, and does it do JSON schema?"""
import json, os
import httpx
from dotenv import load_dotenv

load_dotenv()
KEY = os.environ["MEMCODE_API_KEY"]
H = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}

for base in ("https://api.memcode.in/v1", "https://router.memcode.in/v1"):
    print("=" * 62)
    print("BASE:", base)
    try:
        r = httpx.get(f"{base}/models", headers=H, timeout=20)
        print("  /models ->", r.status_code)
        if r.status_code == 200:
            ids = [m["id"] for m in r.json().get("data", [])]
            print("  models:", ", ".join(ids))
            WORKING = base
    except Exception as e:
        print("  /models failed:", type(e).__name__, str(e)[:90])

print()
print("=" * 62)
print("STRUCTURED OUTPUT TEST (json_schema) on gpt-4.1-mini")
print("=" * 62)
schema = {
    "type": "object",
    "properties": {
        "root_cause_category": {"type": "string",
                                "enum": ["async-lifecycle", "config-drift", "other"]},
        "entities": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["root_cause_category", "entities"],
    "additionalProperties": False,
}
body = {
    "model": "gpt-4.1-mini",
    "messages": [{"role": "user", "content":
                  "RuntimeError: Session is closed - aiohttp ClientSession exited "
                  "before asyncio.gather finished awaiting."}],
    "response_format": {"type": "json_schema",
                        "json_schema": {"name": "fp", "strict": True, "schema": schema}},
}
try:
    r = httpx.post("https://api.memcode.in/v1/chat/completions", headers=H,
                   json=body, timeout=60)
    print("  status:", r.status_code)
    if r.status_code == 200:
        content = r.json()["choices"][0]["message"]["content"]
        print("  raw:", content)
        print("  parsed:", json.loads(content))
        print("  -> JSON SCHEMA WORKS")
    else:
        print("  body:", r.text[:400])
        print("  -> json_schema NOT supported; would need prompt-and-validate")
except Exception as e:
    print("  failed:", type(e).__name__, str(e)[:200])
