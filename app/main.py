import logging
import time

from fastapi import FastAPI, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from . import schemas
from .database import engine, get_db
from . import models
from .logging_config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

models.Base.metadata.create_all(bind=engine)

app = FastAPI()


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error: %s %s", request.method, request.url.path)
        raise
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s -> %s (%.1f ms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


@app.get("/")
def root():
    return {"message": "FastAPI is running"}


# CREATE
@app.post("/users", response_model=schemas.UserResponse)
def create_user(user: schemas.UserCreate, db: Session = Depends(get_db)):

    existing = db.query(models.User).filter(
        models.User.email == user.email
    ).first()

    if existing:
        logger.warning("Create failed, email already exists: %s", user.email)
        raise HTTPException(status_code=409, detail="Email already exists")

    new_user = models.User(**user.model_dump())

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    logger.info("Created user id=%s", new_user.id)

    return new_user


# READ ALL
@app.get("/users", response_model=list[schemas.UserResponse])
def get_users(db: Session = Depends(get_db)):

    users = db.query(models.User).all()
    logger.debug("Fetched %d users", len(users))

    return users


# READ ONE
@app.get("/users/{user_id}", response_model=schemas.UserResponse)
def get_user(user_id: int, db: Session = Depends(get_db)):

    user = db.query(models.User).filter(
        models.User.id == user_id
    ).first()

    if not user:
        logger.warning("User not found: id=%s", user_id)
        raise HTTPException(status_code=404, detail="User not found")

    return user


# UPDATE
@app.put("/users/{user_id}", response_model=schemas.UserResponse)
def update_user(user_id: int, updated: schemas.UserCreate, db: Session = Depends(get_db)):

    user = db.query(models.User).filter(
        models.User.id == user_id
    ).first()

    if not user:
        logger.warning("Update failed, user not found: id=%s", user_id)
        raise HTTPException(status_code=404, detail="User not found")

    for key, value in updated.model_dump().items():
        setattr(user, key, value)

    db.commit()
    db.refresh(user)

    logger.info("Updated user id=%s", user.id)

    return user


# DELETE
@app.delete("/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db)):

    user = db.query(models.User).filter(
        models.User.id == user_id
    ).first()

    if not user:
        logger.warning("Delete failed, user not found: id=%s", user_id)
        raise HTTPException(status_code=404, detail="User not found")

    db.delete(user)
    db.commit()

    logger.info("Deleted user id=%s", user_id)

    return {"message": "User deleted"}