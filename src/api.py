
from __future__ import annotations

import logging
import tempfile

from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse

from src.pipeline import run_reconciliation
from src.ui.app import HTML_PAGE


# =========================================================
# CONFIGURACION
# =========================================================

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Sistema de Conciliación de Gastos de Tarjetas",
    description="API para conciliación ERP y VISA.",
    version="1.0.0",
)


# =========================================================
# INTERFAZ WEB
# =========================================================

@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PAGE


# =========================================================
# CONTROL DE SALUD
# =========================================================

@app.get("/health")
def health():
    return {"status": "healthy"}


# =========================================================
# PROCESAMIENTO DE CONCILIACION
# =========================================================

@app.post("/")
def conciliar(
    erp_file: UploadFile = File(...),
    visa_file: UploadFile = File(...),
    usd_rate: str = Form("1150.00"),
    empresa: str = Form("INTERREDES S.A."),
):

    # Validar tipo de cambio
    try:
        rate = Decimal(usd_rate)
        if not rate.is_finite() or rate <= 0:
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        raise HTTPException(
            status_code=400,
            detail="El tipo de cambio ingresado no es válido.",
        )

    # Validar archivos
    if not erp_file.filename or not erp_file.filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=400,
            detail="El archivo ERP debe tener formato .xlsx.",
        )

    if not visa_file.filename or not visa_file.filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=400,
            detail="El archivo VISA debe tener formato .xlsx.",
        )

    try:
        erp_bytes = erp_file.file.read()
        visa_bytes = visa_file.file.read()

        if not erp_bytes or not visa_bytes:
            raise HTTPException(
                status_code=400,
                detail="Los archivos seleccionados están vacíos.",
            )

        with tempfile.TemporaryDirectory() as tmp:

            tmp_dir = Path(tmp)

            erp_path = tmp_dir / "erp.xlsx"
            visa_path = tmp_dir / "visa.xlsx"
            output_path = tmp_dir / "Reporte_Conciliacion_Ejecutivo.xlsx"

            erp_path.write_bytes(erp_bytes)
            visa_path.write_bytes(visa_bytes)

            report, result, generated = run_reconciliation(
                erp_path=erp_path,
                visa_path=visa_path,
                output_path=output_path,
                usd_to_ars_rate=rate,
                empresa=empresa,
            )

            if not report.valid:
                raise HTTPException(
                    status_code=400,
                    detail="Errores de validación: "
                    + "; ".join(report.errors),
                )

            if result is None or generated is None:
                raise HTTPException(
                    status_code=500,
                    detail="La conciliación no generó un reporte.",
                )

            # Leer antes de cerrar el directorio temporal
            payload = generated.read_bytes()

        logger.info(
            "Conciliación completada. ERP: %s | VISA: %s",
            len(result.erp_movements),
            len(result.visa_movements),
        )

        return StreamingResponse(
            BytesIO(payload),
            media_type=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
            headers={
                "Content-Disposition": (
                    'attachment; filename="Reporte_Conciliacion_Ejecutivo.xlsx"'
                )
            },
        )

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception("Error durante la conciliación")

        raise HTTPException(
            status_code=500,
            detail=f"Error procesando los archivos: {exc}",
        )

    finally:
        erp_file.file.close()
        visa_file.file.close()
