import json
import logging
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import detector, models, schemas
from .database import SessionLocal, engine

models.Base.metadata.create_all(bind=engine)


def run_column_migrations():
    columns = (
        ("password_fingerprint", "VARCHAR DEFAULT ''"),
        ("verdict", "VARCHAR DEFAULT 'AUTHENTIC'"),
        ("risk_score", "INTEGER DEFAULT 0"),
        ("matched_username", "VARCHAR"),
        ("matched_account_id", "INTEGER"),
        ("signals_json", "TEXT DEFAULT '{}'"),
        ("review_status", "VARCHAR DEFAULT 'AUTO'"),
        ("client_ip", "VARCHAR DEFAULT 'unknown'"),
        ("user_agent", "VARCHAR DEFAULT 'unknown'"),
        ("created_at", "TIMESTAMP"),
    )
    with engine.begin() as conn:
        for col_name, col_type in columns:
            try:
                conn.execute(
                    text(
                        f"ALTER TABLE items "
                        f"ADD COLUMN {col_name} {col_type}"
                    )
                )
            except Exception:
                pass


run_column_migrations()

logging.basicConfig(
    filename="server.log",
    encoding="utf-8",
    level=logging.INFO,
)

app = FastAPI(title="Account Clone Detector API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5174",
        "http://localhost:5173",
    ],
    allow_origin_regex=r"https://.*\.onrender\.com",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def extract_telemetry(request: Request) -> tuple[str, str]:
    sim_ip = request.headers.get("x-simulated-ip", "").strip()
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if sim_ip:
        client_ip = sim_ip
    elif forwarded:
        client_ip = forwarded.split(",")[0].strip()
    elif request.client:
        client_ip = request.client.host
    else:
        client_ip = "unknown"

    sim_ua = request.headers.get("x-simulated-ua", "").strip()
    user_agent = sim_ua or request.headers.get("user-agent", "unknown")
    return client_ip, user_agent


def serialize_item(db_item: models.Item) -> schemas.Item:
    raw_signals = {}
    if db_item.signals_json:
        try:
            raw_signals = json.loads(db_item.signals_json)
        except json.JSONDecodeError:
            raw_signals = {}

    return schemas.Item(
        id=db_item.id,
        username=db_item.username,
        email=db_item.email,
        password=db_item.password,
        verdict=db_item.verdict or "AUTHENTIC",
        risk_score=db_item.risk_score or 0,
        matched_username=db_item.matched_username,
        matched_account_id=db_item.matched_account_id,
        signals=schemas.SignalBreakdown(**raw_signals),
        review_status=db_item.review_status or "AUTO",
        client_ip=db_item.client_ip or "unknown",
        user_agent=db_item.user_agent or "unknown",
        created_at=db_item.created_at,
    )


@app.get("/")
def root():
    return {"message": "Welcome to the API"}


@app.post("/items/", response_model=schemas.Item)
def create_item(
    item: schemas.ItemCreate,
    request: Request,
    db: Session = Depends(get_db)
):
    client_ip, user_agent = extract_telemetry(request)
    existing = (
        db.query(models.Item)
        .order_by(models.Item.id.asc())
        .all()
    )
    analysis = detector.analyze_account(
        username=item.username,
        email=item.email,
        password=item.password,
        client_ip=client_ip,
        user_agent=user_agent,
        existing_accounts=existing,
    )

    db_item = models.Item(
        username=item.username,
        email=item.email,
        password=item.password,
        password_fingerprint=analysis["password_fingerprint"],
        verdict=analysis["verdict"],
        risk_score=analysis["risk_score"],
        matched_username=analysis["matched_username"],
        matched_account_id=analysis["matched_account_id"],
        signals_json=json.dumps(analysis["signals"]),
        review_status="AUTO",
        client_ip=client_ip,
        user_agent=user_agent,
    )
    try:
        db.add(db_item)
        db.commit()
        db.refresh(db_item)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Username or email already exists",
        )
    return serialize_item(db_item)


@app.get("/items/", response_model=list[schemas.Item])
def read_items(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    items = (
        db.query(models.Item)
        .order_by(models.Item.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [serialize_item(item) for item in items]


@app.get("/items/search/{query}", response_model=list[schemas.Item])
def search_items(query: str, db: Session = Depends(get_db)):
    items = (
        db.query(models.Item)
        .filter(
            or_(
                models.Item.username.contains(query),
                models.Item.email.contains(query),
            )
        )
        .order_by(models.Item.id.desc())
        .all()
    )
    return [serialize_item(item) for item in items]


@app.get("/items/{item_id}", response_model=schemas.Item)
def read_item(item_id: int, db: Session = Depends(get_db)):
    db_item = (
        db.query(models.Item)
        .filter(models.Item.id == item_id)
        .first()
    )
    if db_item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return serialize_item(db_item)


@app.patch("/items/{item_id}/review", response_model=schemas.Item)
def review_item(
    item_id: int,
    review: schemas.ReviewUpdate,
    db: Session = Depends(get_db),
):
    db_item = (
        db.query(models.Item)
        .filter(models.Item.id == item_id)
        .first()
    )
    if db_item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    db_item.verdict = review.verdict
    db_item.review_status = review.review_status
    db.commit()
    db.refresh(db_item)
    return serialize_item(db_item)


@app.put("/items/{item_id}", response_model=schemas.Item)
def update_item(
    item_id: int,
    item: schemas.ItemCreate,
    db: Session = Depends(get_db),
):
    db_item = (
        db.query(models.Item)
        .filter(models.Item.id == item_id)
        .first()
    )
    if db_item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    db_item.username = item.username
    db_item.email = item.email
    db_item.password = item.password
    db_item.password_fingerprint = detector.fingerprint_password(
        item.password
    )
    try:
        db.commit()
        db.refresh(db_item)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Username or email already exists",
        )
    return serialize_item(db_item)


@app.delete("/items/{item_id}")
def delete_item(item_id: int, db: Session = Depends(get_db)):
    db_item = (
        db.query(models.Item)
        .filter(models.Item.id == item_id)
        .first()
    )
    if db_item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    db.delete(db_item)
    db.commit()
    return {"message": "Item deleted successfully"}
