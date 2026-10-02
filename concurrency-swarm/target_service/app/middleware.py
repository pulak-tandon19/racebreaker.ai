from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
import uuid
import time
from .config import settings

class ResponseHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        trace_id = str(uuid.uuid4())
        request.state.trace_id = trace_id
        start_time_us = time.perf_counter_ns() // 1000
        
        response = await call_next(request)
        
        response.headers["X-Pod-Name"] = settings.POD_NAME
        response.headers["X-Trace-ID"] = trace_id
        response.headers["X-Request-Start-Us"] = str(start_time_us)
        
        return response
