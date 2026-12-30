"""Giriş yapmış kullanıcının PDF'ini n8n plan kontrol akışına ileten uç nokta.

Tarayıcı n8n'e doğrudan gitmez: oturum burada kontrol edilir, n8n'e yalnızca backend'in
bildiği X-ClubCheck-Key başlığıyla istek atılır.
"""

import os
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile

from app.auth import require_user

N8N_URL = os.getenv("N8N_INTERNAL_URL", "http://n8n:5678").rstrip("/")
WEBHOOK_KEY = os.getenv("CLUBCHECK_WEBHOOK_KEY", "").strip()
MAX_PDF_BYTES = 10 * 1024 * 1024
N8N_TIMEOUT = 180

router = APIRouter()


@router.post("/api/check-plan")
async def check_plan(
    file: UploadFile,
    mode: Literal["live", "test"] = "live",
    submission_date: str = Form("", max_length=20),
    event_date: str = Form("", max_length=20),
    president_signed: str = Form("", max_length=10),
    advisor_signed: str = Form("", max_length=10),
    user: dict = Depends(require_user),
):
    content = await file.read(MAX_PDF_BYTES + 1)
    if len(content) > MAX_PDF_BYTES:
        raise HTTPException(413, "PDF en fazla 10 MB olabilir.")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(415, "Yalnızca PDF dosyası yükleyebilirsiniz.")

    fields = {
        "submission_date": submission_date,
        "event_date": event_date,
        "president_signed": president_signed,
        "advisor_signed": advisor_signed,
    }
    path = "webhook-test" if mode == "test" else "webhook"
    try:
        async with httpx.AsyncClient(timeout=N8N_TIMEOUT) as client:
            res = await client.post(
                f"{N8N_URL}/{path}/clubcheck",
                files={"file": (file.filename or "plan.pdf", content, "application/pdf")},
                data={k: v for k, v in fields.items() if v},
                headers={"X-ClubCheck-Key": WEBHOOK_KEY} if WEBHOOK_KEY else {},
            )
    except httpx.TimeoutException:
        raise HTTPException(504, "Plan kontrolü zamanında tamamlanmadı. Tekrar deneyin.")
    except httpx.HTTPError:
        raise HTTPException(502, "n8n servisine ulaşılamadı. Servisin çalıştığından emin olun.")

    # n8n'in 401/403'ü kullanıcının oturumuyla ilgili değildir; giriş ekranına yönlendirmesin
    if res.status_code in (401, 403):
        raise HTTPException(502, "n8n isteği reddetti. CLUBCHECK_WEBHOOK_KEY ile n8n anahtarı aynı olmalı.")
    if res.status_code == 404:
        raise HTTPException(502, "n8n akışı bulunamadı. Akışın yayında (Active) olduğundan emin olun.")
    try:
        res.json()
    except ValueError:
        raise HTTPException(502, "n8n beklenen formatta yanıt vermedi.")
    return Response(res.content, status_code=res.status_code, media_type="application/json")
