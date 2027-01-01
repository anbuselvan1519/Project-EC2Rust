from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_owned_project
from app.models import CDriverSource, DeviceSVD, MigrationJob, Project, User
from app.schemas import (
    CDriverSourceResponse,
    DeviceSVDResponse,
    MigrationJobSummary,
    ProjectCreateRequest,
    ProjectDetailResponse,
    ProjectResponse,
)
from app.storage.file_store import delete_project_storage, ensure_project_storage, list_project_files

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _serialize_project(project: Project, db: Session) -> ProjectResponse:
    sources_count = db.query(CDriverSource).filter(CDriverSource.project_id == project.project_id).count()
    svds_count = db.query(DeviceSVD).filter(DeviceSVD.project_id == project.project_id).count()
    latest = (
        db.query(MigrationJob)
        .filter(MigrationJob.project_id == project.project_id)
        .order_by(MigrationJob.job_id.desc())
        .first()
    )
    return ProjectResponse(
        project_id=project.project_id,
        user_id=project.user_id,
        project_name=project.project_name,
        target_architecture=project.target_architecture,
        created_at=project.created_at,
        status=project.status,
        sources_count=sources_count,
        svds_count=svds_count,
        latest_job=MigrationJobSummary.model_validate(latest) if latest else None,
    )


@router.get("", response_model=list[ProjectResponse])
def list_projects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProjectResponse]:
    rows = (
        db.query(Project)
        .filter(Project.user_id == current_user.user_id)
        .order_by(Project.created_at.desc())
        .all()
    )
    return [_serialize_project(p, db) for p in rows]


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = Project(
        user_id=current_user.user_id,
        project_name=payload.project_name.strip(),
        target_architecture=payload.target_architecture,
        status="CREATED",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    ensure_project_storage(project.project_id)
    return _serialize_project(project, db)


@router.get("/{project_id}", response_model=ProjectDetailResponse)
def get_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectDetailResponse:
    project = get_owned_project(project_id, current_user, db)
    sources = (
        db.query(CDriverSource)
        .filter(CDriverSource.project_id == project_id)
        .order_by(CDriverSource.uploaded_at.desc())
        .all()
    )
    svds = (
        db.query(DeviceSVD)
        .filter(DeviceSVD.project_id == project_id)
        .order_by(DeviceSVD.uploaded_at.desc())
        .all()
    )
    jobs = (
        db.query(MigrationJob)
        .filter(MigrationJob.project_id == project_id)
        .order_by(MigrationJob.job_id.desc())
        .all()
    )
    base = _serialize_project(project, db)
    return ProjectDetailResponse(
        **base.model_dump(),
        sources=[CDriverSourceResponse.model_validate(s) for s in sources],
        svds=[DeviceSVDResponse.model_validate(s) for s in svds],
        jobs=[MigrationJobSummary.model_validate(j) for j in jobs],
    )


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    project = get_owned_project(project_id, current_user, db)
    db.delete(project)
    db.commit()
    delete_project_storage(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/files")
def get_project_files(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, current_user, db)
    return {"project_id": project_id, "files": list_project_files(project_id)}
