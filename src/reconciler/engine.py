from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from src.config_loader import RulesConfig
from src.models import (
    AuditRecord,
    ConsolidatedItem,
    ConsolidatedType,
    ERPMovement,
    ExclusivityStatus,
    MatchStatus,
    ReconciliationMatch,
    ReconciliationResult,
    VISAMovement,
)
from src.normalizers.text_utils import text_similarity


class ReconciliationEngine:
    """Motor de conciliación ERP vs VISA con tolerancias por moneda y control de exclusividad."""

    def __init__(self, rules: RulesConfig) -> None:
        self.rules = rules

    def run(
        self,
        erp_movements: list[ERPMovement],
        visa_movements: list[VISAMovement],
        usd_to_ars_rate: Decimal | None = None,
        empresa: str = "EMPRESA",
        entidad: str = "Banco Galicia - VISA",
        hoja_visa: str = "RESUMEN",
        incidencias_erp: int = 0,
        incidencias_visa: int = 0,
    ) -> ReconciliationResult:
        rate = usd_to_ars_rate if usd_to_ars_rate is not None else self.rules.fx.default_usd_to_ars

        consolidated: list[ConsolidatedItem] = []
        erp_elegibles: list[ERPMovement] = []
        pagos_por_periodo: dict[str, list[ERPMovement]] = defaultdict(list)

        for m in erp_movements:
            if m.es_viatico:
                consolidated.append(
                    ConsolidatedItem(
                        referencia="VIATICOS_CONSOLIDADOS",
                        tipo_consolidado=ConsolidatedType.VIATICOS,
                        registro="COMPONENTE ERP",
                        id_erp=m.id_erp,
                        fecha_erp=m.fecha,
                        detalle_erp=m.detalle,
                        importe_erp_ars=m.importe,
                        estado=MatchStatus.INFORMATIVO,
                    )
                )
            elif m.es_insumo:
                consolidated.append(
                    ConsolidatedItem(
                        referencia="INSUMOS_CONSOLIDADOS",
                        tipo_consolidado=ConsolidatedType.INSUMOS,
                        registro="COMPONENTE ERP",
                        id_erp=m.id_erp,
                        fecha_erp=m.fecha,
                        detalle_erp=m.detalle,
                        importe_erp_ars=m.importe,
                        estado=MatchStatus.INFORMATIVO,
                    )
                )
            elif m.es_pago_tarjeta:
                periodo = m.periodo_referencia or "SIN-PERIODO"
                pagos_por_periodo[periodo].append(m)
            else:
                erp_elegibles.append(m)

        visa_elegibles = [v for v in visa_movements if not v.es_comision_o_gasto]

        total_visa_pesos = sum((v.importe_ars for v in visa_movements if not v.es_comision_o_gasto), Decimal("0.00"))
        total_visa_comisiones = sum((v.importe_ars for v in visa_movements if v.es_comision_o_gasto), Decimal("0.00"))

        for periodo, pagos in sorted(pagos_por_periodo.items()):
            ref = f"PAGO-{periodo}"
            suma_erp = sum((p.importe for p in pagos), Decimal("0.00"))
            for p in pagos:
                consolidated.append(
                    ConsolidatedItem(
                        referencia=ref,
                        tipo_consolidado=ConsolidatedType.PAGO_TARJETA,
                        registro="COMPONENTE ERP",
                        periodo=periodo,
                        id_erp=p.id_erp,
                        fecha_erp=p.fecha,
                        detalle_erp=p.detalle,
                        importe_erp_ars=p.importe,
                        estado=MatchStatus.REQUIERE_REVISION,
                    )
                )
            total_visa_pago = total_visa_pesos + total_visa_comisiones if periodo != "SIN-PERIODO" else None
            diff_pago = (suma_erp - total_visa_pago) if total_visa_pago is not None else None
            estado_pago = (
                MatchStatus.CONCILIADO_AUTO
                if diff_pago is not None and abs(diff_pago) <= self.rules.tolerances.ARS and len(pagos) >= 1
                else MatchStatus.REQUIERE_REVISION
            )
            consolidated.append(
                ConsolidatedItem(
                    referencia=ref,
                    tipo_consolidado=ConsolidatedType.PAGO_TARJETA,
                    registro="TOTAL",
                    periodo=periodo,
                    id_erp=", ".join(p.id_erp for p in pagos),
                    detalle_erp=" + ".join(p.detalle for p in pagos),
                    importe_erp_ars=suma_erp,
                    importe_visa_ars=total_visa_pago,
                    diferencia_ars=diff_pago,
                    estado=estado_pago,
                )
            )

        candidates_by_erp: dict[str, list[tuple[VISAMovement, Decimal, Decimal, float]]] = defaultdict(list)
        candidates_by_visa: dict[str, list[str]] = defaultdict(list)

        for erp in erp_elegibles:
            for visa in visa_elegibles:
                if visa.moneda_original == "USD":
                    if not self.rules.fx.allow_auto_usd_to_ars:
                        continue
                    visa_ars_equiv = (visa.importe_usd * rate).quantize(Decimal("0.01"))
                    tol = max(self.rules.tolerances.ARS, (self.rules.tolerances.USD * rate).quantize(Decimal("0.01")))
                else:
                    visa_ars_equiv = visa.importe_ars
                    tol = self.rules.tolerances.ARS

                diff = (erp.importe - visa_ars_equiv).quantize(Decimal("0.01"))
                if abs(diff) <= tol:
                    sim = text_similarity(erp.detalle_normalizado, visa.detalle_normalizado)
                    candidates_by_erp[erp.id_erp].append((visa, visa_ars_equiv, diff, sim))
                    candidates_by_visa[visa.id_visa].append(erp.id_erp)

        matches: list[ReconciliationMatch] = []
        matched_erp_ids: set[str] = set()
        matched_visa_ids: set[str] = set()
        rel_counter = 1

        for erp in erp_elegibles:
            cands = candidates_by_erp.get(erp.id_erp, [])
            for visa, visa_ars_equiv, diff, sim in cands:
                erp_unique = len(cands) == 1
                visa_unique = len(candidates_by_visa.get(visa.id_visa, [])) == 1
                sin_conflicto = erp_unique and visa_unique

                if sin_conflicto and sim >= self.rules.matching.text_similarity_threshold:
                    estado = MatchStatus.CONCILIADO_AUTO
                    confirmado = True
                    exclusividad = ExclusivityStatus.SIN_CONFLICTOS
                elif sin_conflicto:
                    estado = MatchStatus.REQUIERE_REVISION
                    confirmado = False
                    exclusividad = ExclusivityStatus.SIN_CONFLICTOS
                else:
                    estado = MatchStatus.REQUIERE_REVISION
                    confirmado = False
                    exclusividad = ExclusivityStatus.REQUIERE_REVISION

                matches.append(
                    ReconciliationMatch(
                        relacion=rel_counter,
                        modalidad=erp.modalidad,
                        id_erp=erp.id_erp,
                        fecha_erp=erp.fecha,
                        detalle_erp=erp.detalle,
                        importe_erp_ars=erp.importe,
                        id_visa=visa.id_visa,
                        fecha_visa=visa.fecha,
                        detalle_visa=visa.detalle,
                        importe_visa_ars=visa_ars_equiv,
                        importe_visa_usd=visa.importe_usd,
                        diferencia_ars=diff,
                        similitud_texto=sim,
                        estado=estado,
                        confirmacion_automatica=confirmado,
                        exclusividad=exclusividad,
                    )
                )
                matched_erp_ids.add(erp.id_erp)
                matched_visa_ids.add(visa.id_visa)
                rel_counter += 1

        audit_records: list[AuditRecord] = []
        erp_map = {m.id_erp: m for m in erp_movements}
        visa_map = {v.id_visa: v for v in visa_movements}

        for m in matches:
            erp_obj = erp_map[m.id_erp]
            visa_obj = visa_map[m.id_visa]
            audit_records.append(
                AuditRecord(
                    registro="RELACION CONFIRMADA" if m.confirmacion_automatica else "RELACION PROPUESTA",
                    referencia=str(m.relacion),
                    origen_tipo="ERP_A_VISA",
                    modalidad=m.modalidad,
                    id_erp=m.id_erp,
                    id_visa=m.id_visa,
                    fecha_erp=m.fecha_erp,
                    fecha_visa=m.fecha_visa,
                    detalle_erp=m.detalle_erp,
                    detalle_visa=m.detalle_visa,
                    debe_erp_ars=erp_obj.debe,
                    haber_erp_ars=erp_obj.haber,
                    visa_pesos_ars=visa_obj.importe_ars,
                    visa_dolares_usd=visa_obj.importe_usd,
                )
            )

        for erp in erp_elegibles:
            if erp.id_erp not in matched_erp_ids:
                audit_records.append(
                    AuditRecord(
                        registro="NO CONCILIADO ERP",
                        referencia="-",
                        origen_tipo="SOLO_ERP",
                        modalidad=erp.modalidad,
                        id_erp=erp.id_erp,
                        fecha_erp=erp.fecha,
                        detalle_erp=erp.detalle,
                        debe_erp_ars=erp.debe,
                        haber_erp_ars=erp.haber,
                    )
                )

        for visa in visa_movements:
            if visa.id_visa not in matched_visa_ids:
                audit_records.append(
                    AuditRecord(
                        registro="COMISION / GASTO VISA" if visa.es_comision_o_gasto else "NO CONCILIADO VISA",
                        referencia="-",
                        origen_tipo="SOLO_VISA",
                        modalidad="Comision/Impuesto" if visa.es_comision_o_gasto else "Consumo VISA",
                        id_visa=visa.id_visa,
                        fecha_visa=visa.fecha,
                        detalle_visa=visa.detalle,
                        visa_pesos_ars=visa.importe_ars,
                        visa_dolares_usd=visa.importe_usd,
                    )
                )

        return ReconciliationResult(
            empresa=empresa,
            entidad=entidad,
            hoja_visa=hoja_visa,
            usd_to_ars_rate=rate,
            erp_movements=erp_movements,
            visa_movements=visa_movements,
            matches=matches,
            consolidated=consolidated,
            audit_records=audit_records,
            incidencias_erp=incidencias_erp,
            incidencias_visa=incidencias_visa,
        )
