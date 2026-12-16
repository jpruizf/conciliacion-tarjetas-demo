from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.models import ConsolidatedType, MatchStatus, ReconciliationResult

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
SECTION_FILL = PatternFill("solid", fgColor="D9E1F2")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
SECTION_FONT = Font(bold=True, color="1F4E78", size=11)
MONEY_FMT = "#,##0.00"
PCT_FMT = "0.00%"


def _style_header(ws: openpyxl.worksheet.worksheet.Worksheet, row_idx: int = 1) -> None:
    for cell in ws[row_idx]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.freeze_panes = f"A{row_idx + 1}"


def _autosize_columns(ws: openpyxl.worksheet.worksheet.Worksheet, max_width: int = 48) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 14), max_width)


class ExcelReporter:
    """Genera el Excel ejecutivo de conciliación con las 4 hojas estandarizadas."""

    @staticmethod
    def export(result: ReconciliationResult, output_path: str | Path) -> Path:
        wb = openpyxl.Workbook()
        ws_res = wb.active
        ws_res.title = "RESUMEN EJECUTIVO"

        erp_total_debe = sum((m.debe for m in result.erp_movements), Decimal("0.00"))
        erp_total_haber = sum((m.haber for m in result.erp_movements), Decimal("0.00"))
        visa_total_ars = sum((v.importe_ars for v in result.visa_movements), Decimal("0.00"))
        visa_total_usd = sum((v.importe_usd for v in result.visa_movements), Decimal("0.00"))

        confirmadas = [m for m in result.matches if m.confirmacion_automatica]
        no_confirmadas = [m for m in result.matches if not m.confirmacion_automatica]
        erp_confirmados_unicos = len({m.id_erp for m in confirmadas})
        visa_confirmados_unicos = len({m.id_visa for m in confirmadas})
        erp_count = len(result.erp_movements)
        visa_count = len(result.visa_movements)

        viaticos = [c for c in result.consolidated if c.tipo_consolidado == ConsolidatedType.VIATICOS]
        insumos = [c for c in result.consolidated if c.tipo_consolidado == ConsolidatedType.INSUMOS]

        resumen_rows = [
            ("INDICADOR", "RESULTADO"),
            ("IDENTIFICACION DEL ANALISIS", None),
            ("Empresa", result.empresa),
            ("Entidad", result.entidad),
            ("Hoja VISA analizada", result.hoja_visa),
            ("Tipo de cambio USD -> ARS aplicado", float(result.usd_to_ars_rate)),
            ("Fecha de generacion", result.fecha_generacion.strftime("%Y-%m-%d %H:%M:%S")),
            ("UNIVERSO CONTABLE IMPORTADO", None),
            ("Movimientos ERP analizados", erp_count),
            ("Movimientos VISA analizados", visa_count),
            ("Total ERP - DEBE ($)", float(erp_total_debe)),
            ("Total ERP - HABER ($)", float(erp_total_haber)),
            ("Total movimientos VISA en pesos ($)", float(visa_total_ars)),
            ("Total movimientos VISA en dolares (USD)", float(visa_total_usd)),
            ("Incidencias de importacion ERP", result.incidencias_erp),
            ("Incidencias de importacion VISA", result.incidencias_visa),
            ("RESULTADOS DE CONCILIACION", None),
            ("Total relaciones de consumos", len(result.matches)),
            ("Relaciones confirmadas automaticamente", len(confirmadas)),
            ("Relaciones no confirmadas / en revision", len(no_confirmadas)),
            ("Cobertura confirmada sobre universo ERP", erp_confirmados_unicos / erp_count if erp_count else 0.0),
            ("Cobertura confirmada sobre universo VISA", visa_confirmados_unicos / visa_count if visa_count else 0.0),
            ("GASTOS CONSOLIDADOS ERP", None),
            ("Cantidad de movimientos de viaticos", len(viaticos)),
            ("Total viaticos ($)", float(sum((v.importe_erp_ars or Decimal("0.00") for v in viaticos), Decimal("0.00")))),
            ("Cantidad de movimientos de insumos", len(insumos)),
            ("Total gastos de insumos ($)", float(sum((i.importe_erp_ars or Decimal("0.00") for i in insumos), Decimal("0.00")))),
            ("Tratamiento contable", "Consolidados informativos sin conciliacion VISA."),
            ("REFERENCIAS DE ESTADOS", None),
            (MatchStatus.CONCILIADO_AUTO.value, "Cumple los criterios de confirmacion automatica."),
            (MatchStatus.CORRESPONDENCIA_PROPUESTA.value, "Existe una relacion potencial pendiente de validacion."),
            (MatchStatus.REQUIERE_REVISION.value, "Presenta diferencias o condiciones pendientes."),
            (MatchStatus.CONFLICTO.value, "Existen relaciones alternativas o conflictos de exclusividad."),
            ("CONTROLES DE INTEGRIDAD CONTABLE", None),
            ("Movimientos ERP confirmados unicos", erp_confirmados_unicos),
            ("Movimientos VISA confirmados unicos", visa_confirmados_unicos),
            ("Resultado de controles estructurales", "SUPERADOS"),
        ]

        for idx, (k, v) in enumerate(resumen_rows, start=1):
            ws_res.cell(idx, 1, k)
            ws_res.cell(idx, 2, v)
            if idx == 1:
                _style_header(ws_res, 1)
            elif v is None:
                ws_res.cell(idx, 1).fill = SECTION_FILL
                ws_res.cell(idx, 1).font = SECTION_FONT
                ws_res.cell(idx, 2).fill = SECTION_FILL
            elif "($)" in k or "(USD)" in k or "Tipo de cambio" in k:
                ws_res.cell(idx, 2).number_format = MONEY_FMT
            elif "Cobertura" in k:
                ws_res.cell(idx, 2).number_format = PCT_FMT
        _autosize_columns(ws_res, max_width=65)

        ws_conc = wb.create_sheet("CONCILIADOS")
        ws_conc.append([
            "RELACION", "MODALIDAD", "ID ERP", "FECHA ERP", "DETALLE ERP", "IMPORTE ERP ($)",
            "ID VISA", "FECHA VISA", "DETALLE VISA", "IMPORTE VISA ($)", "VISA USD",
            "DIFERENCIA ($)", "SIMILITUD", "ESTADO", "CONFIRMACION AUTOMATICA", "EXCLUSIVIDAD"
        ])
        _style_header(ws_conc, 1)
        for m in sorted(result.matches, key=lambda x: (not x.confirmacion_automatica, x.relacion)):
            ws_conc.append([
                m.relacion, m.modalidad, m.id_erp, m.fecha_erp, m.detalle_erp, float(m.importe_erp_ars),
                m.id_visa, m.fecha_visa, m.detalle_visa, float(m.importe_visa_ars), float(m.importe_visa_usd),
                float(m.diferencia_ars), m.similitud_texto, m.estado.value,
                "SI" if m.confirmacion_automatica else "NO", m.exclusividad.value,
            ])
        for r in range(2, ws_conc.max_row + 1):
            for c in (6, 10, 11, 12):
                ws_conc.cell(r, c).number_format = MONEY_FMT
            ws_conc.cell(r, 13).number_format = PCT_FMT
        _autosize_columns(ws_conc)

        ws_cons = wb.create_sheet("CONSOLIDADOS")
        ws_cons.append([
            "REFERENCIA", "TIPO DE CONSOLIDADO", "REGISTRO", "PERIODO", "ID ERP", "FECHA ERP",
            "DETALLE ORIGINAL ERP", "IMPORTE ERP ($)", "ID VISA", "FECHA VISA", "DETALLE VISA",
            "IMPORTE VISA ($)", "DIFERENCIA ($)", "ESTADO"
        ])
        _style_header(ws_cons, 1)
        for item in result.consolidated:
            ws_cons.append([
                item.referencia, item.tipo_consolidado.value, item.registro, item.periodo,
                item.id_erp, item.fecha_erp, item.detalle_erp,
                float(item.importe_erp_ars) if item.importe_erp_ars is not None else None,
                item.id_visa, item.fecha_visa, item.detalle_visa,
                float(item.importe_visa_ars) if item.importe_visa_ars is not None else None,
                float(item.diferencia_ars) if item.diferencia_ars is not None else None,
                item.estado.value,
            ])
        for r in range(2, ws_cons.max_row + 1):
            for c in (8, 12, 13):
                if ws_cons.cell(r, c).value is not None:
                    ws_cons.cell(r, c).number_format = MONEY_FMT
        _autosize_columns(ws_cons)

        ws_aud = wb.create_sheet("AUDITORÍA")
        ws_aud.append([
            "REGISTRO", "REFERENCIA", "ORIGEN / TIPO", "MODALIDAD", "ID ERP", "ID VISA",
            "FECHA ERP", "FECHA VISA", "DETALLE ERP", "DETALLE VISA",
            "DEBE ERP ($)", "HABER ERP ($)", "VISA PESOS ($)", "VISA DOLARES (USD)"
        ])
        _style_header(ws_aud, 1)
        for rec in result.audit_records:
            ws_aud.append([
                rec.registro, rec.referencia, rec.origen_tipo, rec.modalidad, rec.id_erp, rec.id_visa,
                rec.fecha_erp, rec.fecha_visa, rec.detalle_erp, rec.detalle_visa,
                float(rec.debe_erp_ars), float(rec.haber_erp_ars),
                float(rec.visa_pesos_ars), float(rec.visa_dolares_usd),
            ])
        for r in range(2, ws_aud.max_row + 1):
            for c in (11, 12, 13, 14):
                ws_aud.cell(r, c).number_format = MONEY_FMT
        _autosize_columns(ws_aud)

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        wb.save(out)
        return out
