import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from services.core.inference_guard import InferenceGuard, check_service_configuration
from services.core.config import settings
from services.core.logging import setup_logging
from services.api.router import root_router

# Initialize configured logging system
setup_logging()
logger = logging.getLogger("services.main")

@asynccontextmanager
async def lifespan(_app):
    check_service_configuration()
    yield


app = FastAPI(
    lifespan=lifespan,
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    version="0.1.0"
)

# Register canonical versioned routes (/v1/...) matching the Platform client contract
app.include_router(root_router)
app.add_middleware(InferenceGuard)

@app.exception_handler(RequestValidationError)
async def safe_validation_error(_request, _exc):
    return JSONResponse(status_code=422, content={"detail": "Invalid request"})

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler to capture raw stack traces and return a sanitized response."""
    # Log the exception stack trace internally for developers
    logger.error("Unhandled exception: %s at path %s", exc, request.url.path, exc_info=True)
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
