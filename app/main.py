import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.staticfiles import StaticFiles

from app import config, db
from app.parsers import ParseError, detect_file_type, parse_orders
from app.service import process_upload


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="Supplier Order Integration Portal", version="1.0.0", lifespan=lifespan)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/uploads")
def upload_orders(file: UploadFile = File(...)):
    # Sync handler: FastAPI runs it in a threadpool, so DB work doesn't block the event loop.
    filename = os.path.basename(file.filename or "")[:255]
    file_type = detect_file_type(filename)
    if file_type is None:
        raise HTTPException(415, "Unsupported file type. Upload a .json or .xml file.")

    content = file.file.read(config.MAX_FILE_SIZE + 1)
    if len(content) > config.MAX_FILE_SIZE:
        raise HTTPException(413, f"File too large. Maximum size is {config.MAX_FILE_SIZE // 1024} KB.")
    if not content.strip():
        raise HTTPException(400, "File is empty.")

    try:
        raw_orders = parse_orders(file_type, content)
    except ParseError as exc:
        raise HTTPException(400, str(exc))

    if not raw_orders:
        raise HTTPException(400, "No orders found in file.")
    if len(raw_orders) > config.MAX_ORDERS_PER_FILE:
        raise HTTPException(400, f"Too many orders. Maximum is {config.MAX_ORDERS_PER_FILE} per file.")

    return process_upload(filename, file_type, raw_orders)


@app.get("/api/uploads")
def list_uploads(limit: int = Query(50, ge=1, le=500)):
    return db.list_uploads(limit)


@app.get("/api/uploads/{upload_id}")
def get_upload(upload_id: int):
    upload = db.get_upload(upload_id)
    if upload is None:
        raise HTTPException(404, "Upload not found.")
    return upload


@app.get("/api/stats")
def stats():
    return db.get_stats()


# Mounted last so /api routes take precedence.
app.mount("/", StaticFiles(directory=config.STATIC_DIR, html=True), name="static")
