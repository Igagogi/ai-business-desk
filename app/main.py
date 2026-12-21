from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes.business_profile import router as business_profile_router
from app.api.routes.inquiries import router as inquiries_router
from app.core.config import settings

app = FastAPI(title=settings.app_name, debug=settings.debug)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app.include_router(inquiries_router, prefix="/api/v1/inquiries", tags=["inquiries"])
app.include_router(
    business_profile_router,
    prefix="/api/v1/business-profile",
    tags=["business-profile"],
)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/", include_in_schema=False)
def get_frontend() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
