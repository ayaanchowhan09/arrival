"""Rate limit, body size limit and security headers. Counters are per process: run one instance."""
import os, time
from collections import defaultdict, deque
from fastapi.responses import JSONResponse

hits = defaultdict(deque)

async def protect(request, call_next):
    if int(request.headers.get("content-length") or 0) > 100_000:
        return JSONResponse({"detail": "Request too large"}, 413)
    if request.url.path != "/health":
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        who = forwarded or (request.client.host if request.client else "unknown")
        cap = int(os.getenv("RATE_LIMIT_PER_MINUTE", "300"))
        now = time.monotonic()
        if len(hits) > 10_000:
            hits.clear()
        # The "*" bucket still caps callers who fake X-Forwarded-For.
        for key, limit in ((who, cap), ("*", cap * 20)):
            queue = hits[key]
            while queue and queue[0] < now - 60:
                queue.popleft()
            if len(queue) >= limit:
                return JSONResponse({"detail": "Too many requests. Wait a minute."}, 429, {"Retry-After": "60"})
            queue.append(now)
    response = await call_next(request)
    response.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                             "Referrer-Policy": "no-referrer", "Strict-Transport-Security": "max-age=31536000"})
    return response
