import os
import uuid
from fastapi import APIRouter, Depends, UploadFile, File, status, HTTPException
from PIL import Image
from io import BytesIO
from auth import get_current_user

router = APIRouter(prefix="/documents", tags=["Documents"])

UPLOAD_DIR = "uploaded_documents"
MAX_FILE_SIZE_MB = 10
ALLOWED_EXTENSIONS = {"image/png", "image/jpeg"}
ALLOWED_EXTENSIONS_EXT = {".png", ".jpg", ".jpeg"}

os.makedirs(UPLOAD_DIR, exist_ok=True)

async def validate_and_save_image(file: UploadFile) -> dict:
    if file.content_type not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رفض: الملف المرفوع ليس بصيغة PNG أو JPG صالحة."
        )

    contents = await file.read()
    
    file_size_mb = len(contents) / (1024 * 1024)
    if file_size_mb > MAX_FILE_SIZE_MB:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رفض: حجم الملف يتعدى الحد الأقصى المسموح به وهو 10 ميجابايت."
        )

    try:
        image = Image.open(BytesIO(contents))
        image.verify()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رفض: الصورة تالفة، غير قابلة للقراءة، أو الملف مزيف."
        )

    image = Image.open(BytesIO(contents))
    file_extension = os.path.splitext(file.filename)[1].lower()
    
    if file_extension not in ALLOWED_EXTENSIONS_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رفض: امتداد الملف غير متوافق."
        )

    unique_filename = f"{uuid.uuid4()}{file_extension}"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)

    try:
        with open(file_path, "wb") as buffer:
            buffer.write(contents)
    except Exception:
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="خطأ في حفظ الملف على السيرفر."
        )

    return {
        "file_name": unique_filename,
        "original_name": file.filename,
        "file_path": file_path,
        "file_type": file.content_type,
        "file_size": len(contents)
    }

@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: str = Depends(get_current_user)
):
    if not file or not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رفض: لم يتم إرسال أي ملف."
        )
    
    result = await validate_and_save_image(file)
    
    return {
        "message": "تم رفع وفحص وحفظ الصورة بنجاح",
        "user": current_user,
        "data": result
    }