from __future__ import annotations

from fastapi import APIRouter

from app.services.tool_detection import detect_all_tools

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/tools")
def get_system_tools():
    return detect_all_tools()
