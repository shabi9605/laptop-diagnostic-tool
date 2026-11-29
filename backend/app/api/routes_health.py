from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.collectors.registry import PlatformInfo, is_verified
from app.core.config import APP_NAME, APP_VERSION
from app.core.keyboard import KEY_ROWS

router = APIRouter(prefix="/api")


class Health(BaseModel):
    app: str
    version: str
    os_name: str
    os_version: str
    architecture: str
    supported: bool
    verified: bool
    report_directory: str


class Key(BaseModel):
    code: str
    label: str


@router.get("/health")
def health(request: Request) -> Health:
    info: PlatformInfo = request.app.state.platform
    return Health(
        app=APP_NAME,
        version=APP_VERSION,
        os_name=info.os_name,
        os_version=info.os_version,
        architecture=info.architecture,
        supported=request.app.state.scans is not None,
        verified=is_verified(info),
        report_directory=str(request.app.state.writer.directory),
    )


@router.get("/keyboard-layout")
def keyboard_layout() -> list[list[Key]]:
    return [[Key(code=code, label=label) for code, label in row] for row in KEY_ROWS]
