from typing import Literal

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user, require_admin, require_admin_claims
from app.models.user import User
from app.schemas.import_export import (
    ImportConfirmRequest,
    ImportConfirmResponse,
    ImportPreviewResponse,
)
from app.services import import_export_service
from app.utils.security import TokenClaims

router = APIRouter(prefix="/api/import-export", tags=["Import & Export"])


@router.get("/products/template")
def download_product_template(
    fmt: Literal["csv", "xlsx"] = Query(default="xlsx", alias="format"),
    _current_user: User = Depends(get_current_user),
) -> Response:
    data, media = import_export_service.build_tabular_bytes(
        import_export_service.TEMPLATE_HEADERS,
        [import_export_service.SAMPLE_TEMPLATE_ROW],
        fmt=fmt,
        sheet_name="ProductTemplate",
    )
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="smartretail_product_template.{fmt}"'},
    )


@router.post("/products/preview", response_model=ImportPreviewResponse)
async def preview_import(
    file: UploadFile = File(...),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ImportPreviewResponse:
    raw = await file.read(import_export_service.MAX_UPLOAD_BYTES + 1)
    return import_export_service.preview_product_import(db, file.filename or "upload.csv", raw)


@router.post("/products/confirm", response_model=ImportConfirmResponse)
def confirm_import(
    payload: ImportConfirmRequest,
    claims: TokenClaims = Depends(require_admin_claims),
    db: Session = Depends(get_db),
) -> ImportConfirmResponse:
    created = import_export_service.confirm_product_import(db, payload.rows, claims=claims)
    return ImportConfirmResponse(
        created_count=created,
        message=f"Successfully imported {created} new product(s).",
    )


@router.get("/export/{entity}")
def export_data(
    entity: Literal["products", "inventory", "sales", "purchases"],
    fmt: Literal["csv", "xlsx"] = Query(default="xlsx", alias="format"),
    exclude_demo: bool = Query(default=False, alias="excludeDemo"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    data, media, filename = import_export_service.export_entity(
        db, entity=entity, fmt=fmt, user=current_user, exclude_demo=exclude_demo
    )
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
