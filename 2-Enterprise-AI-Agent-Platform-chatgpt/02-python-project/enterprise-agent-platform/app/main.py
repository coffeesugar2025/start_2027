import logging
from fastapi.responses import PlainTextResponse
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.core.config import get_settings
from app.core.observability import RequestContextMiddleware, METRICS, ContextJsonFormatter, configure_otel, shutdown_otel
from app.api.routes import router

settings = get_settings()
handler = logging.StreamHandler()
handler.setFormatter(ContextJsonFormatter())
root_logger = logging.getLogger()
root_logger.handlers.clear()
root_logger.addHandler(handler)
root_logger.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_otel(enabled=settings.otel_enabled, service_name=settings.observability_service_name,
                   endpoint=settings.otel_exporter_otlp_endpoint, sample_ratio=settings.otel_sample_ratio)
    # Schema lifecycle is managed by Alembic, not create_all at application startup.
    try:
        yield
    finally:
        shutdown_otel()


app = FastAPI(title=settings.app_name, version="0.11.0", lifespan=lifespan)
app.add_middleware(RequestContextMiddleware)
app.include_router(router, prefix="/api/v1")


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logging.getLogger("enterprise_agent.errors").exception(
        "Unhandled request error", extra={"request_id": getattr(request.state, "request_id", None)})
    return JSONResponse(status_code=500, content={
        "error": {"code": "internal_server_error", "message": "An unexpected error occurred",
                  "request_id": getattr(request.state, "request_id", None)}
    })


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=exc.status_code, headers=exc.headers, content={
        "error": {"code": "http_error", "message": str(exc.detail),
                  "request_id": getattr(request.state, "request_id", None)}
    })


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={
        "error": {"code": "validation_error", "message": "Request validation failed",
                  "details": exc.errors(), "request_id": getattr(request.state, "request_id", None)}
    })


@app.get("/metrics", include_in_schema=False)
def metrics():
    return PlainTextResponse(METRICS.render(), media_type="text/plain; version=0.0.4; charset=utf-8")


@app.get("/")
def root():
    return {"name": settings.app_name, "version": "0.11.0", "docs": "/docs", "health": "/api/v1/health", "metrics": "/metrics"}
