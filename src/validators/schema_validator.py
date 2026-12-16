from __future__ import annotations

from src.models import ERPMovement, VISAMovement, ValidationReport


class SchemaValidator:
    """Valida contratos de datos e integridad estructural de los movimientos importados."""

    @staticmethod
    def validate(erp_list: list[ERPMovement], visa_list: list[VISAMovement]) -> ValidationReport:
        errors: list[str] = []
        warnings: list[str] = []

        if not erp_list:
            errors.append("El documento ERP no contiene movimientos válidos.")
        if not visa_list:
            errors.append("El resumen VISA no contiene movimientos válidos.")

        erp_ids = [m.id_erp for m in erp_list]
        if len(erp_ids) != len(set(erp_ids)):
            errors.append("Se detectaron IDs duplicados en el universo ERP.")

        visa_ids = [m.id_visa for m in visa_list]
        if len(visa_ids) != len(set(visa_ids)):
            errors.append("Se detectaron IDs duplicados en el universo VISA.")

        for m in erp_list:
            if m.debe < 0 or m.haber < 0:
                warnings.append(f"{m.id_erp}: contiene importes negativos en DEBE/HABER.")

        for v in visa_list:
            if v.importe_ars != 0 and v.importe_usd != 0:
                warnings.append(f"{v.id_visa}: registra importe simultáneo en ARS y USD.")

        return ValidationReport(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            erp_count=len(erp_list),
            visa_count=len(visa_list),
        )
