from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inquiry import Inquiry
from app.schemas.inquiry import InquiryCreate


def create_inquiry(db: Session, inquiry_data: InquiryCreate) -> Inquiry:
    inquiry = Inquiry(
        customer_name=inquiry_data.customer_name,
        message=inquiry_data.message,
    )
    db.add(inquiry)
    db.commit()
    db.refresh(inquiry)
    return inquiry


def get_inquiries(db: Session) -> list[Inquiry]:
    statement = select(Inquiry).order_by(Inquiry.created_at.desc(), Inquiry.id.desc())
    return list(db.scalars(statement).all())


def get_inquiry_by_id(db: Session, inquiry_id: int) -> Inquiry | None:
    return db.get(Inquiry, inquiry_id)

