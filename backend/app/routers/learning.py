import json
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import LearningProgress, LearningProject

router = APIRouter(prefix="/api/learning", tags=["learning"])


class ProgressUpdate(BaseModel):
    completed: bool


@router.get("/progress")
def get_progress(db: Session = Depends(get_db)):
    return {"completed": [row.lesson_id for row in db.query(LearningProgress).all()]}


@router.put("/progress/{lesson_id}")
def set_progress(lesson_id: str, update: ProgressUpdate, db: Session = Depends(get_db)):
    row = db.get(LearningProgress, lesson_id)
    if update.completed and row is None:
        db.add(LearningProgress(lesson_id=lesson_id))
    elif not update.completed and row is not None:
        db.delete(row)
    db.commit()
    return get_progress(db)


class SegmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["surface", "elevated", "river", "underground"]
    length: int = Field(ge=50, le=200000)
    asks: list[str] = []


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    segments: list[SegmentIn] = Field(min_length=1, max_length=100)


@router.get("/project/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db)):
    row = db.get(LearningProject, project_id)
    return {"data": json.loads(row.data) if row else None}


@router.put("/project/{project_id}")
def save_project(project_id: str, body: ProjectIn, db: Session = Depends(get_db)):
    row = db.get(LearningProject, project_id) or LearningProject(id=project_id)
    row.data = body.model_dump_json()
    db.add(row)
    db.commit()
    return get_project(project_id, db)


class BoreholeIn(BaseModel):
    chainage: int = Field(ge=0)
    depth: int = Field(ge=1, le=200)
    interval: float = Field(ge=0.5, le=6)
    piezometer: bool = False
    reason: str = Field(min_length=3, max_length=300)


@router.get("/boreholes/{project_id}")
def get_boreholes(project_id: str, db: Session = Depends(get_db)):
    row = db.get(LearningProject, f"{project_id}:boreholes")
    return {"data": json.loads(row.data) if row else []}


@router.put("/boreholes/{project_id}")
def save_boreholes(project_id: str, body: list[BoreholeIn], db: Session = Depends(get_db)):
    key = f"{project_id}:boreholes"
    row = db.get(LearningProject, key) or LearningProject(id=key)
    row.data = json.dumps([b.model_dump() for b in body[:300]])
    db.add(row)
    db.commit()
    return get_boreholes(project_id, db)
