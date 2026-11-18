"""'Volvieron a casa' y contador de reencuentros (decisión de Daniela, 2026-11-18; migración 7).

- Historias: reportes de mascota PERDIDA ya resueltos cuyo dueño aceptó compartirlos.
  Solo se muestran foto, especie, raza, color, tamaño, zona y fecha: nunca contactos,
  ubicación exacta, nombres ni comentarios. Se ven con sesión, como los demás reportes (D1).
- Contador público para la portada: cuántas coincidencias se confirmaron (sin datos de nadie).
"""
import time
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from .. import supabase
from ..auth import User, require_user
from .reportes import attach_photos


router = APIRouter(prefix="/api", tags=["reencuentros"])

STORY_COLS = "id,species,breed,color,size,location_label,resolved_at,reunion_shared_at"
_stats_cache: dict = {"at": 0.0, "value": None}
STATS_TTL = 300  # segundos: el contador no necesita ser instantáneo


class ReunionShare(BaseModel):
    model_config = ConfigDict(extra="forbid")
    share: bool


@router.get("/reunions")
async def list_reunions(
    species: str | None = Query(default=None, pattern=r"^[a-z_]{2,30}$"),
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10_000),
    user: User = Depends(require_user),
):
    if user.is_anonymous:
        raise HTTPException(status_code=403, detail="Crea una cuenta para ver los reportes")
    params = {"select": STORY_COLS, "reunion_shared_at": "not.is.null", "status": "eq.resolved",
              "type": "eq.lost", "order": "reunion_shared_at.desc", "limit": str(limit), "offset": str(offset)}
    if species:
        params["species"] = f"eq.{species}"
    rows = await supabase.db("GET", "reports", admin=True, params=params)
    await attach_photos(rows, admin=True)
    return [r | {"reunion": True} for r in rows]


@router.post("/reports/{report_id}/reunion")
async def share_reunion(report_id: UUID, body: ReunionShare, user: User = Depends(require_user)):
    """El dueño comparte (o deja de compartir) su reencuentro en 'Volvieron a casa'."""
    shared_at = await supabase.rpc("share_reunion", {"p_report_id": str(report_id), "p_share": body.share},
                                   token=user.token)
    _stats_cache["at"] = 0.0
    return {"reunion_shared_at": shared_at}


@router.get("/stats")
async def public_stats():
    """Público (portada): cuántas mascotas volvieron a casa con PetAlert."""
    now = time.monotonic()
    if _stats_cache["value"] is None or now - _stats_cache["at"] > STATS_TTL:
        rows = await supabase.db("GET", "matches", admin=True, params={
            "select": "id", "status": "eq.confirmed", "limit": "100000"})
        _stats_cache.update(at=now, value={"reunited": len(rows)})
    return _stats_cache["value"]
