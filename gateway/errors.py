"""Additive errors retain legacy detail while never echoing validation input."""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from fastapi.responses import JSONResponse

_CODES = {400: "INVALID_OPERATION", 401: "SESSION_REQUIRED", 403: "FORBIDDEN", 404: "NOT_FOUND",
          409: "CONFLICT", 413: "PAYLOAD_TOO_LARGE", 422: "INVALID_REQUEST", 429: "RATE_LIMITED", 503: "UNAVAILABLE"}


def envelope(request, status, message):
    return {"detail": message, "error": {"code": _CODES.get(status, "REQUEST_FAILED"),
        "message": message, "request_id": getattr(request.state, "request_id", ""),
        "retryable": status in {429, 503}}}


def install(app):
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        safe_config_message = "Owner sign-in is not configured. Configure OPS_SESSION_SECRET and restart the API."
        message = str(exc.detail) if exc.status_code < 500 or exc.detail == safe_config_message else "Service temporarily unavailable"
        return JSONResponse(envelope(request, exc.status_code, message), status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(envelope(request, 422, "Request validation failed"), status_code=422)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        return JSONResponse(envelope(request,500,'Request could not be completed'),status_code=500)
