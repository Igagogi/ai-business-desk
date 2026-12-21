from pydantic import BaseModel


class CSVImportRowError(BaseModel):
    row_number: int
    reason: str


class CSVImportResponse(BaseModel):
    imported_count: int
    skipped_count: int
    errors: list[CSVImportRowError]
