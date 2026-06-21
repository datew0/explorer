from fastapi import Request

from explorer.core.explorer import Explorer


def get_explorer(request: Request) -> Explorer:
    return request.app.state.explorer