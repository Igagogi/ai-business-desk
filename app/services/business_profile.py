from sqlalchemy.orm import Session

from app.models.business_profile import BusinessProfile
from app.schemas.business_profile import BusinessProfileUpdate


def get_business_profile(db: Session) -> BusinessProfile | None:
    return db.get(BusinessProfile, 1)


def update_business_profile(
    db: Session,
    profile_data: BusinessProfileUpdate,
) -> BusinessProfile:
    profile_values = profile_data.model_dump()
    profile = get_business_profile(db)

    if profile is None:
        profile = BusinessProfile(id=1, **profile_values)
        db.add(profile)
    else:
        for field, value in profile_values.items():
            setattr(profile, field, value)

    try:
        db.commit()
        db.refresh(profile)
    except Exception:
        db.rollback()
        raise

    return profile
