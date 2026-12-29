from sqlalchemy.orm import Session

from app.integrations.llm.cloudru_client import CloudRuClient
from app.models.business_profile import BusinessProfile
from app.models.inquiry import Inquiry
from app.schemas.ai_analysis import AIAnalysisResult


class InquiryNotFoundError(LookupError):
    """Raised when the requested inquiry does not exist."""


def _build_business_context(profile: BusinessProfile | None) -> str | None:
    if profile is None:
        return None

    profile_fields = (
        ("Название компании", profile.company_name),
        ("Описание компании", profile.description),
        ("Сфера деятельности", profile.industry),
        ("Услуги и продукты", profile.services),
        ("Цены и тарифы", profile.pricing),
        ("График работы", profile.working_hours),
        ("Правила и условия", profile.policies),
        ("Часто задаваемые вопросы", profile.faq),
        ("Стиль общения", profile.communication_style),
    )
    context_lines = [
        f"{label}: {value}"
        for label, value in profile_fields
        if value is not None and value.strip()
    ]
    return "\n".join(context_lines) or None


def analyze_inquiry(
    db: Session,
    inquiry_id: int,
) -> Inquiry:
    """Analyze an inquiry and persist the validated AI result."""
    inquiry = db.get(Inquiry, inquiry_id)
    if inquiry is None:
        raise InquiryNotFoundError(f"Inquiry with id {inquiry_id} was not found.")

    business_profile = db.get(BusinessProfile, 1)
    business_context = _build_business_context(business_profile)
    client = CloudRuClient()
    try:
        analysis: AIAnalysisResult = client.analyze_inquiry(
            inquiry.message,
            business_context,
        )
    finally:
        client.close()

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
