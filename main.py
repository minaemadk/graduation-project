from auth import router as auth_router
from database import engine
from document_service import DocumentProcessError
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from models import Base
from routers.documents import router as documents_router
from users import router as users_router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Document Verification Backend API",
    version="1.0.0",
)


@app.exception_handler(DocumentProcessError)
async def document_process_error_handler(request: Request, exc: DocumentProcessError):
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "error_code": exc.error_code,
            "message": exc.message,
        },
    )


@app.get("/")
def read_root():
    return {"message": "Welcome to the Backend API Task!"}


app.include_router(auth_router)
app.include_router(users_router)
app.include_router(documents_router)