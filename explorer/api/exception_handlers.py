import logging

from fastapi import FastAPI
from fastapi import Request
from fastapi.responses import JSONResponse


logger = logging.getLogger(__name__)

async def permission_error_handler(request: Request, exc: PermissionError):
    return JSONResponse(
        status_code=403,
        content={
            "detail": str(exc),
        }
    )

async def file_not_found_handler(request: Request, exc: FileNotFoundError):
    return JSONResponse(
        status_code=404,
        content={
            "detail": str(exc),
        }
    )

async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(
        status_code=400,
        content={
            "detail": str(exc),
        }
    )

async def generic_exception_handler(request: Request, exc: Exception):
    logger.exception("Необработанная ошибка: %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Внутренняя ошибка сервера",
        }
    )

def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(
        PermissionError,
        permission_error_handler,
    )

    app.add_exception_handler(
        FileNotFoundError,
        file_not_found_handler,
    )
    app.add_exception_handler(
        ValueError,
        value_error_handler,
    )

    app.add_exception_handler(
        Exception,
        generic_exception_handler,
    )