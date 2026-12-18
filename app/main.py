from fastapi import FastAPI

from app.api.routes.business_profile import router as business_profile_router
from app.api.routes.inquiries import router as inquiries_router
from app.core.config import settings

app = FastAPI(title=settings.app_name, debug=settings.debug)
app.include_router(inquiries_router, prefix="/api/v1/inquiries", tags=["inquiries"])
app.include_router(
    business_profile_router,
    prefix="/api/v1/business-profile",
    tags=["business-profile"],
)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
