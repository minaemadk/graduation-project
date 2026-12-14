from datetime import date, datetime
from io import BytesIO
import json
import os
import time
import uuid

from fastapi import HTTPException, UploadFile, status
from models import Document
from PIL import Image, ImageFilter, ImageStat
from sqlalchemy.orm import Session

UPLOAD_DIR = "uploaded_documents"
MAX_FILE_SIZE_MB = 10
ALLOWED_EXTENSIONS = {"image/png", "image/jpeg"}
ALLOWED_EXTENSIONS_EXT = {".png", ".jpg", ".jpeg"}
BLUR_STDDEV_THRESHOLD = float(os.getenv("BLUR_STDDEV_THRESHOLD", "18.0"))
AI_TIMEOUT_SECONDS = float(os.getenv("AI_TIMEOUT_SECONDS", "15.0"))
AI_MAX_RETRIES = int(os.getenv("AI_MAX_RETRIES", "2"))
AI_RETRY_BACKOFF_SECONDS = float(os.getenv("AI_RETRY_BACKOFF_SECONDS", "0.5"))

os.makedirs(UPLOAD_DIR, exist_ok=True)


class DocumentProcessError(Exception):
    def __init__(
        self,
        error_code: str,
        message: str,
        http_status: int = status.HTTP_400_BAD_REQUEST,
    ):
        self.error_code = error_code
        self.message = message
        self.http_status = http_status
        super().__init__(message)


def check_image_blur(image: Image.Image) -> tuple[bool, float]:
    gray = image.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    stat = ImageStat.Stat(edges)
    edge_stddev = float(stat.stddev[0]) if stat.stddev else 0.0
    is_blurry = edge_stddev < BLUR_STDDEV_THRESHOLD
    return is_blurry, edge_stddev


def validate_document_type(document_type: str | None) -> str:
    allowed_types = {"id_card", "driver_license", "passport", "national_id"}
    normalized = (document_type or "").strip().lower()
    if normalized not in allowed_types:
        raise DocumentProcessError(
            error_code="Wrong Document Type",
            message=f"Unsupported document type '{document_type}'. Expected one of: {', '.join(sorted(allowed_types))}.",
            http_status=status.HTTP_400_BAD_REQUEST,
        )
    return normalized


async def validate_and_save_image(file: UploadFile) -> dict:
    if file.content_type not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رفض: الملف المرفوع ليس بصيغة PNG أو JPG صالحة.",
        )

    contents = await file.read()

    file_size_mb = len(contents) / (1024 * 1024)
    if file_size_mb > MAX_FILE_SIZE_MB:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رفض: حجم الملف يتعدى الحد الأقصى المسموح به وهو 10 ميجابايت.",
        )

    try:
        image = Image.open(BytesIO(contents))
        image.verify()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رفض: الصورة تالفة، غير قابلة للقراءة، أو الملف مزيف.",
        )

    file_extension = os.path.splitext(file.filename or "")[1].lower()
    if file_extension not in ALLOWED_EXTENSIONS_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رفض: امتداد الملف غير متوافق.",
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
            detail="خطأ في حفظ الملف على السيرفر.",
        )

    return {
        "file_name": unique_filename,
        "original_name": file.filename,
        "file_path": file_path,
        "file_type": file.content_type,
        "file_size": len(contents),
    }


def _parse_optional_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _call_ai_service(
    image_path: str,
    document_type: str,
    user_id: int | None,
    document_id: int,
    timeout_seconds: float = AI_TIMEOUT_SECONDS,
) -> dict:
    """
    نقطة ربط الـ AI حسب الـ Contract المتفق عليه مع فريق الـ AI.
    ترجع dict يطابق الـ Contract بعد التحقق من timeout_seconds.
    عند جاهزية الـ endpoint الفعلي للـ AI استبدل جسم هذه الدالة باستدعاء HTTP/Client مع timeout=timeout_seconds.
    """
    _ = (image_path, user_id, document_id, timeout_seconds)
    return {
        "status": "Completed",
        "document_type": document_type,
        "fields": {},
        "raw_result": {"document_type": document_type, "verified": True},
    }


def _execute_ai_with_retry(
    image_path: str,
    document_type: str,
    user_id: int | None,
    document_id: int,
) -> dict:
    start_time = time.monotonic()
    last_network_error: Exception | None = None

    for attempt in range(AI_MAX_RETRIES + 1):
        elapsed = time.monotonic() - start_time
        remaining_timeout = AI_TIMEOUT_SECONDS - elapsed
        if remaining_timeout <= 0:
            raise DocumentProcessError(
                error_code="Connection Lost",
                message="AI service timed out while processing the document.",
                http_status=status.HTTP_504_GATEWAY_TIMEOUT,
            )

        try:
            response = _call_ai_service(
                image_path=image_path,
                document_type=document_type,
                user_id=user_id,
                document_id=document_id,
                timeout_seconds=remaining_timeout,
            )
            if not isinstance(response, dict):
                raise DocumentProcessError(
                    error_code="Something Went Wrong",
                    message="Invalid response format received from AI service.",
                    http_status=status.HTTP_502_BAD_GATEWAY,
                )

            ai_error = response.get("error_code")
            if ai_error in {"Wrong Document Type", "Image Too Blurry", "Connection Lost", "Something Went Wrong"}:
                raise DocumentProcessError(
                    error_code=ai_error,
                    message=str(response.get("error_message") or ai_error),
                    http_status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

            return response

        except DocumentProcessError:
            raise
        except TimeoutError as exc:
            last_network_error = exc
        except OSError as exc:
            last_network_error = exc
        except Exception as exc:
            raise DocumentProcessError(
                error_code="Something Went Wrong",
                message=f"AI processing failed: {str(exc)}",
                http_status=status.HTTP_502_BAD_GATEWAY,
            )

        if attempt < AI_MAX_RETRIES:
            if time.monotonic() - start_time + AI_RETRY_BACKOFF_SECONDS >= AI_TIMEOUT_SECONDS:
                break
            time.sleep(AI_RETRY_BACKOFF_SECONDS)

    raise DocumentProcessError(
        error_code="Connection Lost",
        message=f"Connection to AI service lost or timed out: {str(last_network_error or 'timeout')}",
        http_status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


def _apply_ai_result_to_document(doc: Document, ai_payload: dict) -> None:
    fields = ai_payload.get("fields") or {}
    if isinstance(fields, dict):
        if "document_number" in fields:
            doc.document_number = fields["document_number"]
        if "first_name" in fields:
            doc.first_name = fields["first_name"]
        if "last_name" in fields:
            doc.last_name = fields["last_name"]
        if "dob" in fields:
            doc.dob = _parse_optional_date(fields["dob"]) if isinstance(fields["dob"], str) else fields["dob"]
        if "issue_date" in fields:
            doc.issue_date = (
                _parse_optional_date(fields["issue_date"])
                if isinstance(fields["issue_date"], str)
                else fields["issue_date"]
            )
        if "exp_date" in fields:
            doc.exp_date = (
                _parse_optional_date(fields["exp_date"])
                if isinstance(fields["exp_date"], str)
                else fields["exp_date"]
            )
        if "street_address" in fields:
            doc.street_address = fields["street_address"]
        if "city" in fields:
            doc.city = fields["city"]
        if "state" in fields:
            doc.state = fields["state"]
        if "zip_code" in fields:
            doc.zip_code = fields["zip_code"]
        if "sex" in fields:
            doc.sex = fields["sex"]
        if "eye_color" in fields:
            doc.eye_color = fields["eye_color"]
        if "hair_color" in fields:
            doc.hair_color = fields["hair_color"]
        if "weight" in fields:
            doc.weight = fields["weight"]
        if "height" in fields:
            doc.height = fields["height"]

    raw_result = ai_payload.get("raw_result", ai_payload)
    doc.ai_result = json.dumps(raw_result, ensure_ascii=False)


def mark_document_failed(
    db: Session,
    doc: Document,
    error_code: str,
    error_message: str,
) -> Document:
    doc.status = "Failed"
    doc.error_code = error_code
    doc.error_message = error_message[:500]
    db.commit()
    db.refresh(doc)
    return doc


def process_document_workflow(db: Session, doc: Document) -> Document:
    try:
        doc.status = "Processing"
        doc.error_code = None
        doc.error_message = None
        db.commit()
        db.refresh(doc)

        normalized_type = validate_document_type(doc.document_type)
        doc.document_type = normalized_type

        if not doc.image_path or not os.path.exists(doc.image_path):
            raise DocumentProcessError(
                error_code="Connection Lost",
                message="Uploaded document image could not be accessed on storage.",
                http_status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        with Image.open(doc.image_path) as img:
            img.load()
            is_blurry, blur_score = check_image_blur(img)

        if is_blurry:
            raise DocumentProcessError(
                error_code="Image Too Blurry",
                message=f"Image is too blurry for reliable extraction (sharpness score: {blur_score:.2f}).",
                http_status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        ai_payload = _execute_ai_with_retry(
            image_path=doc.image_path,
            document_type=normalized_type,
            user_id=doc.user_id,
            document_id=doc.document_id,
        )
        _apply_ai_result_to_document(doc, ai_payload)

        doc.status = "Completed"
        doc.error_code = None
        doc.error_message = None
        db.commit()
        db.refresh(doc)
        return doc

    except DocumentProcessError as exc:
        return mark_document_failed(db, doc, exc.error_code, exc.message)
    except Exception as exc:
        return mark_document_failed(
            db,
            doc,
            error_code="Something Went Wrong",
            message=f"Unexpected error during document processing: {str(exc)}",
        )