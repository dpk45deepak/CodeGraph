"""Cloudflare Python Worker entrypoint (Workers Free Tier compatible, zero vendored wheels)."""
from app.worker_app import WorkerAPI
from workers import Response, WorkerEntrypoint, fetch


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        api = WorkerAPI(env=self.env, fetch_fn=fetch)
        body_text = ""
        req_method = getattr(request.method, "value", str(request.method))
        if req_method in ("POST", "PUT", "PATCH"):
            body_text = await request.text()
        headers = {k: v for k, v in request.headers.items()}
        status, resp_headers, resp_body = await api.handle(
            method=req_method,
            url=str(request.url),
            headers=headers,
            body_text=body_text,
            wait_until=self.ctx.waitUntil,
        )
        return Response(resp_body, status=status, headers=resp_headers)
