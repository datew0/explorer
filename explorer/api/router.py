from fastapi import APIRouter
from explorer.api.routes import files, symbols
from explorer.core.config import APIConfig

def create_api_router(config: APIConfig) -> APIRouter:
      router = APIRouter(prefix=config.api_prefix)
      router.include_router(files.router)
      router.include_router(symbols.router)
      return router