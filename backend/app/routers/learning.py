from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import LearningProgress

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
