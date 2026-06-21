import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from explorer.api.exception_handlers import register_exception_handlers
from explorer.api.router import create_api_router
from explorer.core.config import load_config
from explorer.core.explorer import Explorer
from explorer.core.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.explorer = Explorer(app.state.config.explorer)
    yield


def create_app() -> FastAPI:
    cfg = load_config()

    setup_logging(cfg.logging.level)
    logger = logging.getLogger(__name__)

    app = FastAPI(title=cfg.api.service_name, lifespan=lifespan)
    app.state.config = cfg

    register_exception_handlers(app)
    app.include_router(create_api_router(cfg.api))

    logger.info("Запуск сервиса %s", cfg.api.service_name)
    return app
