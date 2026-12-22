from fastapi import APIRouter, Depends, Request

from app.schemas import NoteIn, ResolveIn
from app.security.auth import require_roles
from app.serialization import to_json
from app.services import cases as svc

router = APIRouter(prefix="/api/cases", tags=["Dossiers de fraude (analyste)"])
staff = require_roles("ANALYST", "ADMIN")


@router.get("", summary="Dossiers visibles selon le rôle")
def list_cases(status: str | None = None, user: dict = Depends(staff)):
    allowed = {None, "OPEN", "IN_REVIEW", "CONFIRMED_FRAUD", "FALSE_POSITIVE"}
    return to_json(svc.list_cases(user, status if status in allowed else None))


@router.get("/{case_number}", summary="Détail d'un dossier")
def get_case(case_number: str, user: dict = Depends(staff)):
    return to_json(svc.get_case(user, case_number))


@router.get("/{case_number}/network", summary="Réseau du client (Neo4j)")
def case_network(case_number: str, user: dict = Depends(staff)):
    return svc.network(user, case_number)


@router.post("/{case_number}/assign", summary="Prendre en charge")
def assign(case_number: str, request: Request, user: dict = Depends(require_roles("ANALYST"))):
    svc.assign(user, case_number, request)
    return {"ok": True}


@router.post("/{case_number}/notes", summary="Ajouter une note")
def add_note(case_number: str, body: NoteIn, request: Request, user: dict = Depends(staff)):
    svc.add_note(user, case_number, body.text, request)
    return {"ok": True}


@router.post("/{case_number}/resolve", summary="Clôturer (fraude confirmée / faux positif)")
def resolve(case_number: str, body: ResolveIn, request: Request, user: dict = Depends(staff)):
    return svc.resolve(user, case_number, body.resolution, body.comment, body.freeze_wallet, request)
