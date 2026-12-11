"""WP9 - export / import of the signed .lfb bundle."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response

from ..modules import sync as sync_mod
from ..security import require_staff

router = APIRouter(prefix="/api/sync", tags=["sync"], dependencies=[Depends(require_staff)])


@router.get("/export")
async def export_bundle() -> Response:
    filename, blob = sync_mod.export_bundle()
    return Response(
        content=blob,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/import")
async def import_bundle(file: UploadFile = File(...)) -> dict:
    blob = await file.read()
    try:
        return await sync_mod.import_bundle(blob)
    except sync_mod.BundleError as exc:
        raise HTTPException(status_code=400, detail={"error": "bad_bundle", "message": str(exc)}) from exc
