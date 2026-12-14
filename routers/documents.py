from auth import get_current_user
from database import get_db
from document_service import process_document_workflow, validate_and_save_image
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from models import Document, User
from schemas import DocumentResponse
from sqlalchemy.orm import Session

router = APIRouter(prefix="/documents", tags=["Documents"])


def _get_verified_user(db: Session, email: str) -> User:
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found",
        )
    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email is not verified",
        )
    return user


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form("id_card"),
    current_user_email: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not file or not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رفض: لم يتم إرسال أي ملف.",
        )

    user = _get_verified_user(db, current_user_email)
    saved_file = await validate_and_save_image(file)

    new_doc = Document(
        user_id=user.user_id,
        document_type=document_type,
        image_path=saved_file["file_path"],
        status="Processing",
        error_code=None,
        error_message=None,
    )
    db.add(new_doc)
    db.commit()
    db.refresh(new_doc)

    processed_doc = process_document_workflow(db=db, doc=new_doc)
    return processed_doc


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document_status(
    document_id: int,
    current_user_email: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = _get_verified_user(db, current_user_email)
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    if doc.user_id != user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this document",
        )
    return doc