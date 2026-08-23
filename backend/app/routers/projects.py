"""
Projects module (Step 4, 22 Aug 2026) -- a workspace per site/client that
existing Boreholes/Lab Data can be linked into. See models.py's Project
docstring for why there's no per-project ownership/permission table: this
app has exactly one shared login, and every route here already sits behind
the same global auth check (main.py's middleware) as every other /api/
route -- that IS the access control for a single-user app.

Deliberately does NOT touch Document/CalculationLog/report generation --
those stay project-agnostic for now (see ProjectDetailOut's boreholes list
being the only real linked data; the frontend shows Documents/Calculations/
Reports as "coming soon" placeholders within a project). Only Boreholes/Lab
Data (BoreholeProfile) get a real, working link -- reusing the existing
table via a new nullable `project_id` FK column, not a new lab-data table.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.models import Project, BoreholeProfile
from app.schemas import ProjectCreate, ProjectUpdate, ProjectOut, ProjectDetailOut
from app.services.investigation_dashboard import build_investigation_dashboard
from app.config import logger

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _project_out(project: Project, borehole_count: int) -> ProjectOut:
    """Builds the response from plain fields captured up front -- same reason
    as lab_data.py's upload endpoint (see its Aug 21 fix comment): avoids any
    ORM lazy-load surprise after commit()/refresh()."""
    return ProjectOut(
        id=project.id,
        name=project.name,
        client=project.client,
        location=project.location,
        project_code=project.project_code,
        description=project.description,
        created_at=project.created_at,
        updated_at=project.updated_at,
        borehole_count=borehole_count,
    )


@router.post("", response_model=ProjectOut)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    project = Project(
        name=payload.name,
        client=payload.client,
        location=payload.location,
        project_code=payload.project_code,
        description=payload.description,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    logger.info(f"[projects] Created project '{project.name}' ({project.id})")
    return _project_out(project, borehole_count=0)


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    # One grouped COUNT query for all projects instead of len(project.boreholes)
    # per row -- avoids an N+1 lazy-load query per project, same performance
    # principle as the lab-data upload fix (PROJECT_STATUS.md #102).
    counts = dict(
        db.query(BoreholeProfile.project_id, func.count(BoreholeProfile.id))
        .filter(BoreholeProfile.project_id.isnot(None))
        .group_by(BoreholeProfile.project_id)
        .all()
    )
    projects = db.query(Project).order_by(Project.updated_at.desc()).all()
    return [_project_out(p, counts.get(p.id, 0)) for p in projects]


@router.get("/{project_id}", response_model=ProjectDetailOut)
def get_project(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    boreholes = (
        db.query(BoreholeProfile)
        .filter(BoreholeProfile.project_id == project_id)
        .order_by(BoreholeProfile.created_at.desc())
        .all()
    )
    return ProjectDetailOut(
        id=project.id,
        name=project.name,
        client=project.client,
        location=project.location,
        project_code=project.project_code,
        description=project.description,
        created_at=project.created_at,
        updated_at=project.updated_at,
        borehole_count=len(boreholes),
        boreholes=boreholes,
    )


# ---------------------------------------------------------------------------
# Step 7 (23 Aug 2026) -- Investigation Dashboard. Read-only aggregation of
# this project's linked boreholes -- reuses Step 5's validate_layer_ranges/
# check_layer_continuity and Step 6's interpret_borehole exactly as they are
# (see app/services/investigation_dashboard.py). Deliberately a separate
# endpoint from GET /{project_id} above, so that response is untouched for
# any existing consumer.
# ---------------------------------------------------------------------------
@router.get("/{project_id}/investigation-dashboard")
def get_investigation_dashboard(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    boreholes = (
        db.query(BoreholeProfile)
        .filter(BoreholeProfile.project_id == project_id)
        .order_by(BoreholeProfile.created_at.desc())
        .all()
    )
    return build_investigation_dashboard(project, boreholes)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: str, payload: ProjectUpdate, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, field, value)
    db.commit()
    db.refresh(project)
    count = db.query(func.count(BoreholeProfile.id)).filter(BoreholeProfile.project_id == project_id).scalar()
    logger.info(f"[projects] Updated project {project_id}")
    return _project_out(project, borehole_count=count)


@router.delete("/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    # Unlink boreholes rather than deleting them -- a project going away
    # should never silently destroy real lab data. The boreholes themselves
    # are untouched and remain deletable individually via the existing
    # DELETE /api/lab-data/{id} endpoint (unchanged, not duplicated here).
    unlinked = (
        db.query(BoreholeProfile)
        .filter(BoreholeProfile.project_id == project_id)
        .update({"project_id": None})
    )
    db.delete(project)
    db.commit()
    logger.info(f"[projects] Deleted project {project_id}, unlinked {unlinked} borehole(s)")
    return {"status": "deleted", "unlinked_boreholes": unlinked}


@router.post("/{project_id}/boreholes/{borehole_id}")
def link_borehole(project_id: str, borehole_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    borehole = db.query(BoreholeProfile).filter(BoreholeProfile.id == borehole_id).first()
    if not borehole:
        raise HTTPException(404, "Borehole not found")
    borehole.project_id = project_id
    db.commit()
    logger.info(f"[projects] Linked borehole {borehole_id} -> project {project_id}")
    return {"status": "linked"}


@router.delete("/{project_id}/boreholes/{borehole_id}")
def unlink_borehole(project_id: str, borehole_id: str, db: Session = Depends(get_db)):
    borehole = (
        db.query(BoreholeProfile)
        .filter(BoreholeProfile.id == borehole_id, BoreholeProfile.project_id == project_id)
        .first()
    )
    if not borehole:
        raise HTTPException(404, "That borehole isn't linked to this project")
    borehole.project_id = None
    db.commit()
    logger.info(f"[projects] Unlinked borehole {borehole_id} from project {project_id}")
    return {"status": "unlinked"}
