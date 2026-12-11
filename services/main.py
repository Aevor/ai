import logging
import traceback
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from services.core.config import settings
from services.core.logging import setup_logging
from services.api.router import root_router

# Initialize configured logging system
setup_logging()
logger = logging.getLogger("services.main")

app = FastAPI(
    title=settings.APP_NAME,
    debug=False,
    version="0.1.0"
)

# Register canonical versioned routes (/v1/...) matching the Platform client contract
app.include_router(root_router)

@app.middleware("http")
async def safe_error_boundary(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as exc:
        return await global_exception_handler(request, exc)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Return a generic error and log frame locations without exception payloads."""
    frames = traceback.extract_tb(exc.__traceback__, limit=12)
    locations = " -> ".join(
        f"{Path(frame.filename).name}:{frame.lineno}" for frame in frames
    )
    logger.error("Unhandled application exception; frames=%s", locations)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )

@app.get("/")
async def root():
    """Simple root welcome endpoint."""
    return {"message": f"{settings.APP_NAME} is running."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("services.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
