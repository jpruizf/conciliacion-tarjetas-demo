from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from src.config_loader import load_rules
from src.models import ReconciliationResult, ValidationReport
from src.normalizers.excel_normalizer import ExcelNormalizer
from src.reconciler.engine import ReconciliationEngine
from src.reporters.excel_reporter import ExcelReporter
from src.validators.schema_validator import SchemaValidator


def run_reconciliation(
    erp_path: str | Path,
    visa_path: str | Path,
    output_path: str | Path,
    usd_to_ars_rate: Decimal | None = None,
    config_path: str | Path = "config/rules.json",
    empresa: str = "EMPRESA",
    entidad: str = "Banco Galicia - VISA",
) -> tuple[ValidationReport, ReconciliationResult | None, Path | None]:
    rules = load_rules(config_path)
    normalizer = ExcelNormalizer(rules)

    erp_movs, inc_erp = normalizer.load_erp(erp_path)
    visa_movs, inc_visa = normalizer.load_visa(visa_path)

    report = SchemaValidator.validate(erp_movs, visa_movs)
    if not report.valid:
        return report, None, None

    engine = ReconciliationEngine(rules)
    result = engine.run(
        erp_movements=erp_movs,
        visa_movements=visa_movs,
        usd_to_ars_rate=usd_to_ars_rate,
        empresa=empresa,
        entidad=entidad,
        incidencias_erp=inc_erp,
        incidencias_visa=inc_visa,
    )
    out_file = ExcelReporter.export(result, output_path)
    return report, result, out_file
