from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.business_profile import (
    BusinessProfileResponse,
    BusinessProfileUpdate,
)
from app.services.business_profile import (
    get_business_profile,
    update_business_profile,
)

router = APIRouter()


@router.get("", response_model=BusinessProfileResponse)
def get_business_profile_endpoint(
    db: Session = Depends(get_db),
) -> BusinessProfileResponse:
    profile = get_business_profile(db)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business profile not found",
        )
    return profile


@router.put("", response_model=BusinessProfileResponse)
def update_business_profile_endpoint(
    profile_data: BusinessProfileUpdate,
    db: Session = Depends(get_db),
) -> BusinessProfileResponse:
    return update_business_profile(db, profile_data)
