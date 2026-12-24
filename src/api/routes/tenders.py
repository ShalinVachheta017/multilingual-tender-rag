"""The tender list and one tender with its key dates and files."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.security import check_rate_limit, verify_api_key
from src.core.tenders import tender, tenders

router = APIRouter(dependencies=[Depends(verify_api_key), Depends(check_rate_limit)])


@router.get("/tenders", summary="List all tenders", description="Title, issuer, place, kind and the key dates found in the documents")
def list_tenders():
    return {"tenders": list(tenders().values())}


@router.get("/tenders/{tender_id}", summary="One tender with its files")
def get_tender(tender_id: str):
    found = tender(tender_id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown tender.")
    return found
