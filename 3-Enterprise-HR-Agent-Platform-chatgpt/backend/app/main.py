from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.core.logging import configure_logging
from app.core.errors import DomainError, PermissionDeniedError
from app.api.routes import router

configure_logging()
app=FastAPI(title=settings.app_name,version="0.1.0",description="Enterprise HR multi-agent platform API")
app.add_middleware(CORSMiddleware,allow_origins=settings.cors_origin_list,allow_credentials=True,
                   allow_methods=["*"],allow_headers=["*"])
app.include_router(router,prefix=settings.api_prefix)

@app.get("/health")
def health(): return {"status":"ok","environment":settings.app_env}

@app.exception_handler(PermissionDeniedError)
async def permission_handler(request: Request, exc: PermissionDeniedError):
    return JSONResponse(status_code=403,content={"detail":str(exc)})

@app.exception_handler(DomainError)
async def domain_handler(request: Request, exc: DomainError):
    return JSONResponse(status_code=400,content={"detail":str(exc)})
