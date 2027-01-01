from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.core.file_utils import (
    ALLOWED_SOURCE_EXTENSIONS,
    ALLOWED_SVD_EXTENSIONS,
    sanitize_filename,
    validate_extension,
    validate_file_size,
)
from app.database import get_db
from app.dependencies import get_current_user, get_owned_project
from app.models import CDriverSource, DeviceSVD, User
from app.schemas import CDriverSourceResponse, DeviceSVDResponse
from app.services.svd_parser import count_unsafe_pointer_ops, parse_svd_bytes, parse_svd_file
from app.storage.file_store import save_project_file

router = APIRouter(prefix="/api/projects", tags=["uploads"])


@router.post("/{project_id}/source", response_model=CDriverSourceResponse, status_code=status.HTTP_201_CREATED)
async def upload_source(
    project_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CDriverSourceResponse:
    project = get_owned_project(project_id, current_user, db)
    safe_name = sanitize_filename(file.filename or "")
    validate_extension(safe_name, ALLOWED_SOURCE_EXTENSIONS)

    raw = await file.read()
    validate_file_size(raw, settings.MAX_SOURCE_UPLOAD_BYTES, "C source")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", errors="replace")

    stats = count_unsafe_pointer_ops(text)
    dest = save_project_file(project.project_id, "source", safe_name, raw)

    rec = CDriverSource(
        project_id=project.project_id,
        file_name=safe_name,
        file_path=str(dest),
        file_size_bytes=len(raw),
        unsafe_pointer_count=stats["total_unsafe_pointer_ops"],
    )
    db.add(rec)
    project.status = "READY" if db.query(DeviceSVD).filter(DeviceSVD.project_id == project.project_id).first() else "SOURCE_UPLOADED"
    db.commit()
    db.refresh(rec)
    return CDriverSourceResponse.model_validate(rec)


@router.get("/{project_id}/source/content")
def get_latest_source_content(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, current_user, db)
    src = (
        db.query(CDriverSource)
        .filter(CDriverSource.project_id == project_id)
        .order_by(CDriverSource.uploaded_at.desc())
        .first()
    )
    if not src:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No C source uploaded yet.")
    content = Path(src.file_path).read_text(encoding="utf-8", errors="replace")
    return {
        "source_id": src.source_id,
        "file_name": src.file_name,
        "unsafe_pointer_count": src.unsafe_pointer_count,
        "content": content,
    }


@router.post("/{project_id}/svd", status_code=status.HTTP_201_CREATED)
async def upload_svd(
    project_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_owned_project(project_id, current_user, db)
    safe_name = sanitize_filename(file.filename or "")
    validate_extension(safe_name, ALLOWED_SVD_EXTENSIONS)

    raw = await file.read()
    validate_file_size(raw, settings.MAX_SVD_UPLOAD_BYTES, "CMSIS-SVD")

    parsed = parse_svd_bytes(raw)
    dest = save_project_file(project.project_id, "svd", safe_name, raw)

    svd = DeviceSVD(
        project_id=project.project_id,
        device_name=parsed["device_name"],
        vendor=parsed["vendor"],
        svd_file_path=str(dest),
        total_peripherals=parsed["total_peripherals"],
        total_registers=parsed["total_registers"],
    )
    db.add(svd)
    project.status = "READY" if db.query(CDriverSource).filter(CDriverSource.project_id == project.project_id).first() else "SVD_UPLOADED"
    db.commit()
    db.refresh(svd)

    return {
        "svd": DeviceSVDResponse.model_validate(svd).model_dump(),
        "validation_summary": {
            "valid": True,
            "device_name": parsed["device_name"],
            "vendor": parsed["vendor"],
            "cpu": parsed["cpu"],
            "total_peripherals": parsed["total_peripherals"],
            "total_registers": parsed["total_registers"],
            "peripherals": [
                {
                    "name": p["name"],
                    "category": p["category"],
                    "base_address_hex": p["base_address_hex"],
                    "registers_count": p["registers_count"],
                }
                for p in parsed["peripherals"]
            ],
        },
    }


@router.get("/{project_id}/svd")
def get_project_svd(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, current_user, db)
    svd = (
        db.query(DeviceSVD)
        .filter(DeviceSVD.project_id == project_id)
        .order_by(DeviceSVD.uploaded_at.desc())
        .first()
    )
    if not svd:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No SVD file uploaded for this project.")
    return {
        "svd": DeviceSVDResponse.model_validate(svd).model_dump(),
        "metadata": parse_svd_file(svd.svd_file_path),
    }


@router.get("/{project_id}/registers")
def get_project_registers(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, current_user, db)
    svd = (
        db.query(DeviceSVD)
        .filter(DeviceSVD.project_id == project_id)
        .order_by(DeviceSVD.uploaded_at.desc())
        .first()
    )
    if not svd:
        return {"device_name": None, "peripherals": []}
    parsed = parse_svd_file(svd.svd_file_path)
    return {
        "device_name": parsed["device_name"],
        "vendor": parsed["vendor"],
        "cpu": parsed["cpu"],
        "total_peripherals": parsed["total_peripherals"],
        "total_registers": parsed["total_registers"],
        "peripherals": parsed["peripherals"],
    }
