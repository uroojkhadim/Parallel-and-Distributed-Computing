import os
import pandas as pd
from fastapi import APIRouter, HTTPException, UploadFile, File
from coordinator.config import settings

router = APIRouter(prefix="/api/datasets", tags=["datasets"])

@router.get("")
def list_datasets():
    """Lists available CSV datasets in the datasets folder."""
    os.makedirs(settings.DATASETS_DIR, exist_ok=True)
    files = [f for f in os.listdir(settings.DATASETS_DIR) if f.endswith('.csv')]
    
    dataset_info = []
    for f in files:
        filepath = os.path.join(settings.DATASETS_DIR, f)
        size_mb = os.path.getsize(filepath) / (1024 * 1024)
        dataset_info.append({
            "name": f,
            "size_mb": round(size_mb, 2)
        })
    return {"datasets": dataset_info}

@router.get("/{name}/summary")
def get_dataset_summary(name: str):
    filepath = os.path.join(settings.DATASETS_DIR, name)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail=f"Dataset '{name}' not found")

    try:
        df = pd.read_csv(filepath)
        col_types = {col: str(dtype) for col, dtype in df.dtypes.items()}
        missing_vals = df.isnull().sum().to_dict()
        
        preview = df.head(10).to_dict(orient="records")
        
        return {
            "name": name,
            "rows": len(df),
            "columns": len(df.columns),
            "column_names": list(df.columns),
            "column_types": col_types,
            "missing_values": missing_vals,
            "preview": preview
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading dataset: {str(e)}")

@router.post("/upload")
async def upload_dataset(file: UploadFile = File(...)):
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Only CSV files are supported.")

    os.makedirs(settings.DATASETS_DIR, exist_ok=True)
    target_path = os.path.join(settings.DATASETS_DIR, file.filename)
    
    contents = await file.read()
    with open(target_path, "wb") as f:
        f.write(contents)

    return {"message": f"Successfully uploaded {file.filename}", "filename": file.filename}
