from fastapi import APIRouter, UploadFile, File, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from src.models import Document
from database import SessionLocal

router = APIRouter()

async def get_db():
    async with SessionLocal() as session:
        yield session

@router.post("/upload-document")
async def upload_document(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    content = (await file.read()).decode("utf-8")

    new_doc = Document(filename=file.filename, content=content)

    db.add(new_doc)
    await db.commit()
    await db.refresh(new_doc)

    return {"message": "Uploaded successfully", "document_id": new_doc.id}
