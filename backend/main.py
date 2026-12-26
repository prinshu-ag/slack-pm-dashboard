import os
import io
import pandas as pd
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pymongo import MongoClient
from dotenv import load_dotenv

from data_processor import clean_slack_data
from ml_engine import process_review
from security import require_operator, allowed_origins

load_dotenv()

app = FastAPI(title="Slack PM Sentiment API", dependencies=[Depends(require_operator)], docs_url=None, redoc_url=None, openapi_url=None)

# Enable CORS for React frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

# Database setup with fallback for offline/local testing
MONGO_URI = os.getenv("MONGO_URI", "")
use_mongo = False

if MONGO_URI and "mongodb+srv" in MONGO_URI:
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
        db = client.slack_db
        collection = db.reviews
        # Quick check connection
        client.admin.command('ping')
        use_mongo = True
        print("Connected successfully to MongoDB Atlas!")
    except Exception as e:
        print("MongoDB connection failed. Falling back to in-memory store.")

# Fallback in-memory list if MongoDB isn't active
memory_db = []

class SingleReviewInput(BaseModel):
    text: str = Field(min_length=1, max_length=5000)

@app.post("/api/analyze")
async def analyze_single(input_data: SingleReviewInput):
    """Analyzes a single review submitted via text input."""
    if not input_data.text.strip():
        raise HTTPException(status_code=400, detail="Review cannot be blank.")
    result = process_review(input_data.text.strip(), source_file="manual_entry")
    
    if use_mongo:
        collection.insert_one(result.copy())
    else:
        memory_db.append(result)
        
    return {"status": "success", "data": result}

@app.post("/api/upload-csv")
async def upload_csv(file: UploadFile = File(...)):
    """Processes a CSV upload through the Pandas ETL pipeline and ML Engine."""
    if not file.filename or not file.filename.lower().endswith('.csv'):
        raise HTTPException(status_code=400, detail="Only CSV files are supported.")

    max_bytes = 2 * 1024 * 1024
    try:
        contents = await file.read(max_bytes + 1)
    finally:
        await file.close()
    if len(contents) > max_bytes:
        raise HTTPException(status_code=413, detail='CSV must be at most 2 MB.')
    try:
        df = pd.read_csv(io.BytesIO(contents), on_bad_lines='error', nrows=2001)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail='Invalid CSV file.')
    if len(df) > 2000:
        raise HTTPException(status_code=413, detail='CSV must contain at most 2,000 rows.')

    # Auto-detect the text column (e.g., 'review_text', 'review', 'text', 'comment')
    text_col = None
    possible_cols = ['review_text', 'text', 'review', 'comments', 'comment', 'content']
    for col in df.columns:
        if col.lower() in possible_cols:
            text_col = col
            break
    
    if not text_col:
        # Default to the first text column if no standard name is matched
        candidates = df.select_dtypes(include=['object', 'string']).columns
        if len(candidates) == 0:
            raise HTTPException(status_code=400, detail='CSV needs a text column.')
        text_col = candidates[0]

    if df[text_col].dropna().astype(str).str.len().gt(5000).any():
        raise HTTPException(status_code=400, detail='Each review must be at most 5,000 characters.')

    # 1. Run through ETL Pipeline (data_processor.py)
    cleaned_df = clean_slack_data(df, text_column=text_col)

    # 2. Run through ML Engine (ml_engine.py)
    processed_records = []
    for raw_text in cleaned_df['cleaned_text']:
        record = process_review(raw_text, source_file=file.filename)
        processed_records.append(record)

    # 3. Save records
    if processed_records:
        if use_mongo:
            # Make copies to prevent MongoDB _id mutations
            db_records = [r.copy() for r in processed_records]
            collection.insert_many(db_records)
        else:
            memory_db.extend(processed_records)

    return {
        "status": "success",
        "filename": file.filename,
        "rows_raw": len(df),
        "rows_cleaned": len(cleaned_df),
        "inserted_count": len(processed_records)
    }

@app.get("/api/reviews")
async def get_all_reviews():
    """Fetches all stored reviews for the React Dashboard."""
    if use_mongo:
        reviews = list(collection.find({}, {"_id": 0}))
        reviews.reverse()
        return {"reviews": reviews}
    else:
        reversed_mem = list(reversed(memory_db))
        return {"reviews": reversed_mem}

@app.delete("/api/reviews/clear")
async def clear_database():
    """Clears all dataset records."""
    if use_mongo:
        collection.delete_many({})
    else:
        memory_db.clear()
    return {"status": "success", "message": "All reviews cleared"}

# NEW: Delete specific file source route
@app.delete("/api/reviews/source/{source_name}")
async def clear_specific_source(source_name: str):
    """Clears records originating from a specific uploaded CSV file."""
    if use_mongo:
        collection.delete_many({"source_file": source_name})
    else:
        # Modify the in-memory list in place to remove the specific source
        memory_db[:] = [r for r in memory_db if r.get("source_file") != source_name]
    return {"status": "success", "message": f"Cleared data for {source_name}"}