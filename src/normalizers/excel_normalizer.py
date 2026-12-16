from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import pandas as pd

from src.config_loader import RulesConfig
from src.models import ERPMovement, VISAMovement
from src.normalizers.text_utils import normalize_description

CONTROL_KEYWORDS = ("TOTAL", "SUBTOTAL", "SALDO ANTERIOR", "SALDO ACTUAL", "RESUMEN")


def _to_decimal(val: Any) -> Decimal:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return Decimal("0.00")
    if isinstance(val, Decimal):
        return val.quantize(Decimal("0.01"))
    s = str(val).strip().replace("$", "").replace("USD", "").strip()
    if not s or s.lower() in {"nan", "none", "-"}:
        return Decimal("0.00")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        return Decimal("0.00")


def _to_date(val: Any) -> date | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    parsed = pd.to_datetime(val, dayfirst=True, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.date()


def _find_col(columns: list[str], candidates: tuple[str, ...]) -> str | None:
    upper_map = {str(c).strip().upper(): c for c in columns}
    for cand in candidates:
        for col_up, orig in upper_map.items():
            if cand in col_up:
                return orig
    return None


def _read_excel_auto_header(
    path: str | Path,
    sheet_name: str | int,
    fecha_cands: tuple[str, ...],
    det_cands: tuple[str, ...],
) -> pd.DataFrame:
    raw = pd.read_excel(path, sheet_name=sheet_name, header=None)
    header_row = 0
    for idx in range(min(30, len(raw))):
        vals = [str(v).strip().upper() for v in raw.iloc[idx].tolist() if pd.notna(v)]
        has_fecha = any(any(fc in v for fc in fecha_cands) for v in vals)
        has_det = any(any(dc in v for dc in det_cands) for v in vals)
        if has_fecha and has_det:
            header_row = idx
            break
    df = pd.read_excel(path, sheet_name=sheet_name, header=header_row)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _is_control_row(detail: str) -> bool:
    up = detail.upper().strip()
    return any(up.startswith(k) for k in CONTROL_KEYWORDS)


def _extract_period(detail: str) -> str | None:
    m = re.search(r"\b(0[1-9]|1[0-2])[-/](20\d{2})\b", detail)
    return f"{m.group(1)}-{m.group(2)}" if m else None


class ExcelNormalizer:
    """Normaliza archivos .xlsx de Registro de Compras (ERP) y Resumen Tarjeta (VISA)."""

    def __init__(self, rules: RulesConfig) -> None:
        self.rules = rules

    def load_erp(self, path: str | Path, sheet_name: str | int = 0) -> tuple[list[ERPMovement], int]:
        fecha_cands = ("FECHA", "FEC", "DATE")
        det_cands = ("DETALLE", "DESCRIPCION", "CONCEPTO", "REFERENCIA")
        df = _read_excel_auto_header(path, sheet_name, fecha_cands, det_cands)

        col_id = _find_col(df.columns.tolist(), ("ID", "CODIGO"))
        col_fecha = _find_col(df.columns.tolist(), fecha_cands)
        col_det = _find_col(df.columns.tolist(), det_cands)
        col_debe = _find_col(df.columns.tolist(), ("DEBE",))
        col_haber = _find_col(df.columns.tolist(), ("HABER",))
        col_imp = _find_col(df.columns.tolist(), ("IMPORTE", "MONTO", "TOTAL"))

        if not col_fecha or not col_det:
            raise ValueError(
                f"El Excel ERP debe contener columnas de Fecha y Detalle/Descripción. Columnas detectadas: {df.columns.tolist()}"
            )

        movements: list[ERPMovement] = []
        incidencias = 0
        kw = self.rules.matching.consolidated_keywords

        for idx, row in df.iterrows():
            detalle_raw = str(row.get(col_det, "") or "").strip()
            fecha = _to_date(row.get(col_fecha))
            if not detalle_raw or detalle_raw.lower() == "nan" or fecha is None:
                if detalle_raw and detalle_raw.lower() != "nan" and not _is_control_row(detalle_raw):
                    incidencias += 1
                continue
            if _is_control_row(detalle_raw):
                continue

            debe = _to_decimal(row.get(col_debe)) if col_debe else Decimal("0.00")
            haber = _to_decimal(row.get(col_haber)) if col_haber else Decimal("0.00")
            importe = _to_decimal(row.get(col_imp)) if col_imp else (haber if haber > 0 else debe)
            if importe == Decimal("0.00"):
                importe = haber if haber > 0 else debe

            det_up = detalle_raw.upper()
            es_viatico = any(k in det_up for k in kw.viaticos)
            es_insumo = any(k in det_up for k in kw.insumos)
            es_pago = any(k in det_up for k in kw.pagos)
            modalidad = "Factura nacional" if "FAC " in det_up or "FACTURA" in det_up else "Compra individual"

            id_erp = str(row.get(col_id)).strip() if col_id and pd.notna(row.get(col_id)) else f"ERP-{idx + 1}"
            movements.append(
                ERPMovement(
                    id_erp=id_erp,
                    fecha=fecha,
                    detalle=detalle_raw,
                    detalle_normalizado=normalize_description(
                        detalle_raw, self.rules.matching.strip_prefixes
                    ),
                    debe=debe,
                    haber=haber,
                    importe=importe,
                    modalidad=modalidad,
                    es_viatico=es_viatico,
                    es_insumo=es_insumo,
                    es_pago_tarjeta=es_pago,
                    periodo_referencia=_extract_period(detalle_raw),
                )
            )
        return movements, incidencias

    def load_visa(self, path: str | Path, sheet_name: str | int = 0) -> tuple[list[VISAMovement], int]:
        fecha_cands = ("FECHA", "FEC", "DATE")
        det_cands = ("DETALLE", "DESCRIPCION", "COMERCIO", "ESTABLECIMIENTO", "CONCEPTO", "REFERENCIA")
        df = _read_excel_auto_header(path, sheet_name, fecha_cands, det_cands)

        col_id = _find_col(df.columns.tolist(), ("ID", "CODIGO"))
        col_fecha = _find_col(df.columns.tolist(), fecha_cands)
        col_det = _find_col(df.columns.tolist(), det_cands)
        col_ars = _find_col(df.columns.tolist(), ("PESOS", "ARS", "IMPORTE ($)"))
        col_usd = _find_col(df.columns.tolist(), ("DOLAR", "USD", "U$S"))
        col_imp = _find_col(df.columns.tolist(), ("IMPORTE", "MONTO"))

        if not col_fecha or not col_det:
            raise ValueError(
                f"El Excel VISA debe contener columnas de Fecha y Detalle/Comercio. Columnas detectadas: {df.columns.tolist()}"
            )

        movements: list[VISAMovement] = []
        incidencias = 0

        for idx, row in df.iterrows():
            detalle_raw = str(row.get(col_det, "") or "").strip()
            fecha = _to_date(row.get(col_fecha))
            if not detalle_raw or detalle_raw.lower() == "nan" or fecha is None:
                if detalle_raw and detalle_raw.lower() != "nan" and not _is_control_row(detalle_raw):
                    incidencias += 1
                continue
            if _is_control_row(detalle_raw):
                continue

            ars = _to_decimal(row.get(col_ars)) if col_ars else Decimal("0.00")
            usd = _to_decimal(row.get(col_usd)) if col_usd else Decimal("0.00")
            if ars == Decimal("0.00") and usd == Decimal("0.00") and col_imp:
                ars = _to_decimal(row.get(col_imp))

            moneda = "USD" if usd != Decimal("0.00") and ars == Decimal("0.00") else "ARS"
            det_up = detalle_raw.upper()
            es_comision = any(k in det_up for k in ("COMISION", "IVA", "IMPUESTO", "SELLOS", "PERCEPCION", "INTERES"))

            id_visa = str(row.get(col_id)).strip() if col_id and pd.notna(row.get(col_id)) else f"VISA-{idx + 1}"
            movements.append(
                VISAMovement(
                    id_visa=id_visa,
                    fecha=fecha,
                    detalle=detalle_raw,
                    detalle_normalizado=normalize_description(
                        detalle_raw, self.rules.matching.strip_prefixes
                    ),
                    importe_ars=ars,
                    importe_usd=usd,
                    moneda_original=moneda,
                    es_comision_o_gasto=es_comision,
                )
            )
        return movements, incidencias
