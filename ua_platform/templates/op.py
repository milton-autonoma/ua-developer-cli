from fastapi import APIRouter, HTTPException

router = APIRouter()

@router.get("ROUTE", operation_id="get_OPERATION", tags=["Datos sintéticos"])
def query(student_id: str):
    if student_id != "demo-001":
        raise HTTPException(404, "Solo se admite el alumno sintético demo-001")
    return {"student_id":student_id, "synthetic":True, "data":SAMPLE}
