import collections, httpx
CASES = {
    "CSS grid":     "CSS grid columns collapse to zero width when the parent has overflow hidden.",
    "Docker build": "My Docker build takes eleven minutes because every layer reinvalidates.",
    "regex":        "The regex is matching greedily and swallowing the closing tag.",
    "502 gateway":  "Getting 502 from the gateway. Upstream says connection refused even though the container is definitely running.",
    "JS promise":   "Unhandled rejection: write after end. Promise.all settled but the socket had already been torn down by the timeout handler.",
}
N = 6
for label, text in CASES.items():
    causes, hits = collections.Counter(), collections.Counter()
    for _ in range(N):
        d = httpx.post("http://127.0.0.1:8000/probe", json={"text": text}, timeout=90).json()
        causes[d["fingerprint"]["root_cause_category"]] += 1
        hits["hit" if d["hits"] else "quiet"] += 1
    spread = ", ".join(f"{c}x{n}" for c, n in causes.most_common())
    stable = "STABLE  " if len(causes) == 1 else "UNSTABLE"
    print(f"  {stable} {label:13s} {spread:44s} {dict(hits)}")
