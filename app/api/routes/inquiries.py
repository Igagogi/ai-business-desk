from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.integrations.llm.groq_client import (
    GroqAPIError,
    GroqConfigurationError,
    GroqResponseError,
)
from app.schemas.inquiry import InquiryCreate, InquiryResponse
from app.services.ai_analysis import InquiryNotFoundError, analyze_inquiry
from app.services.inquiry import (
    create_inquiry,
    get_inquiries,
    get_inquiry_by_id,
)

router = APIRouter()


@router.post("/", response_model=InquiryResponse, status_code=status.HTTP_201_CREATED)
def create_inquiry_endpoint(
    inquiry_data: InquiryCreate,
    db: Session = Depends(get_db),
) -> InquiryResponse:
    return create_inquiry(db, inquiry_data)


@router.get("/", response_model=list[InquiryResponse])
def get_inquiries_endpoint(db: Session = Depends(get_db)) -> list[InquiryResponse]:
    return get_inquiries(db)


@router.get("/{inquiry_id}", response_model=InquiryResponse)
def get_inquiry_endpoint(
    inquiry_id: int,
    db: Session = Depends(get_db),
) -> InquiryResponse:
    inquiry = get_inquiry_by_id(db, inquiry_id)
    if inquiry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inquiry not found",
        )
    return inquiry


@router.post("/{inquiry_id}/analyze", response_model=InquiryResponse)
def analyze_inquiry_endpoint(
    inquiry_id: int,
    db: Session = Depends(get_db),
) -> InquiryResponse:
    try:
        return analyze_inquiry(db, inquiry_id)
    except InquiryNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inquiry not found",
        ) from None
    except (GroqAPIError, GroqResponseError, GroqConfigurationError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI analysis is temporarily unavailable",
        ) from None
