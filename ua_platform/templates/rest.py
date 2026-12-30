import os
import httpx
from fastapi import APIRouter, HTTPException

router = APIRouter()

@router.get("ROUTE", operation_id="get_OPERATION", tags=["REST piloto"])
def query(student_id: str):
    if student_id != "demo-001":
        raise HTTPException(404, "Solo datos de prueba")
    try:
        base = httpx.URL(os.getenv("UA_REST_BASE_URL", ""))
        if base.scheme != "https" or not base.host or base.userinfo or base.query or base.fragment:
            raise HTTPException(503, "Configure UA_REST_BASE_URL con HTTPS")
        response = httpx.get(str(base).rstrip("/") + "ROUTE".format(student_id=student_id),
                             timeout=5, follow_redirects=False, trust_env=False)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or payload.get("student_id") != student_id or payload.get("synthetic") is not True:
            raise ValueError()
        return {"student_id":student_id, "synthetic":True, "data":payload["data"]}
    except httpx.TimeoutException:
        raise HTTPException(504, "Tiempo de espera agotado")
    except httpx.InvalidURL:
        raise HTTPException(503, "Configuración inválida")
    except (httpx.HTTPError, ValueError, KeyError):
        raise HTTPException(502, "Respuesta externa inválida")
