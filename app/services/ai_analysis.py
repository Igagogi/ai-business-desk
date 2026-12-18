from sqlalchemy.orm import Session

from app.integrations.llm.groq_client import GroqClient
from app.models.inquiry import Inquiry
from app.schemas.ai_analysis import AIAnalysisResult


class InquiryNotFoundError(LookupError):
    """Raised when the requested inquiry does not exist."""


def analyze_inquiry(
    db: Session,
    inquiry_id: int,
    business_context: str | None = None,
) -> Inquiry:
    """Analyze an inquiry and persist the validated AI result."""
    inquiry = db.get(Inquiry, inquiry_id)
    if inquiry is None:
        raise InquiryNotFoundError(f"Inquiry with id {inquiry_id} was not found.")

    analysis: AIAnalysisResult = GroqClient().analyze_inquiry(
        inquiry.message,
        business_context,
    )

    try:
        inquiry.category = analysis.category
        inquiry.priority = analysis.priority
        inquiry.summary = analysis.summary
        inquiry.draft_response = analysis.draft_response
        inquiry.status = "analyzed"
        db.commit()
    except Exception:
        db.rollback()
        raise

    return inquiry
