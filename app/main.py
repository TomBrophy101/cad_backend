# uvicorn main:app --reload
# http://127.0.0.1:8000/docs

from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware
import logging
from .database import SessionLocal, engine
from . import models
from . import schemas

# Create all tables in the database
models.Base.metadata.create_all(bind=engine)

# create log file
logging.basicConfig(filename='server.log',
                    encoding='utf-8', level=logging.DEBUG)

# Create the FastAPI application
app = FastAPI(title="My SaaS Application", description="A simple SaaS application built with FastAPI")

# Add CORS middleware to allow React frontend to connect
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins
    allow_methods=["*"],  # Allow all HTTP methods
    allow_headers=["*"],  # Allow all headers
    allow_credentials=True
)


# Dependency to get database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ROOT
@app.get("/")
def read_root():
    return {"message": "Use the RESTful API"}


# CREATE - Add new item
@app.post("/items/", response_model=schemas.Item)
def create_item(item: schemas.ItemCreate, db: Session = Depends(get_db)):
    logging.info("CREATE : %s ", item)
    db_item = models.Item(**item.model_dump())
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


# READ - Get all items
@app.get("/items/", response_model=list[schemas.Item])
def read_items(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    logging.info("READ ALL : skip=%s limit=%s", skip, limit)
    items = db.query(models.Item).offset(skip).limit(limit).all()
    return items


# READ - Get a single item by ID
@app.get("/items/{item_id}", response_model=schemas.Item)
def read_item(item_id: int, db: Session = Depends(get_db)):
    logging.info("READ ONE : %s", item_id)
    item = db.query(models.Item).filter(models.Item.id == item_id).first()
    if item is None:
        logging.error("READ ONE : Item %s not found", item_id)
        raise HTTPException(status_code=404, detail="Item not found")
    return item


# UPDATE - Update an existing item
@app.put("/items/{item_id}", response_model=schemas.Item)
def update_item(item_id: int,
                item: schemas.ItemCreate, db: Session = Depends(get_db)):
    logging.info("UPDATE : item_id=%s new data={%s}", item_id, item)
    db_item = db.query(models.Item).filter(models.Item.id == item_id).first()
    if db_item is None:
        logging.error("UPDATE : Item %s not found", item_id)
        raise HTTPException(status_code=404, detail="Item not found")

    for field, value in item.model_dump().items():
        setattr(db_item, field, value)

    db.commit()
    db.refresh(db_item)
    return db_item


# DELETE - Remove an item
@app.delete("/items/{item_id}")
def delete_item(item_id: int, db: Session = Depends(get_db)):
    logging.info("DELETE : %s", item_id)
    item = db.query(models.Item).filter(models.Item.id == item_id).first()
    if item is None:
        logging.error("DELETE : Item %s not found", item_id)
        raise HTTPException(status_code=404, detail="Item not found")

    db.delete(item)
    db.commit()
    return {"message": "Item deleted successfully"}


# SEARCH - look up a keyword
@app.get("/search/{keyword}", response_model=list[schemas.Item])
def search_items(keyword: str,
                 limit: int = 100, db: Session = Depends(get_db)):
    logging.info("SEARCH : keyword=%s limit=%s", keyword, limit)
    items = db.query(models.Item)\
        .filter(models.Item.name.like('%{0}%'.format(keyword)))\
        .limit(limit).all()
    return items
