from __future__ import annotations

import argparse
from decimal import Decimal

from src.pipeline import run_reconciliation
from src.ui.app import start_web_ui


def main() -> None:
    parser = argparse.ArgumentParser(description="Sistema de Conciliación de Gastos de Tarjetas")
    parser.add_argument("--web", action="store_true", help="Inicia la interfaz gráfica web local")
    parser.add_argument("--port", type=int, default=8080, help="Puerto para la interfaz web")
    parser.add_argument("--erp", type=str, help="Ruta al archivo .xlsx de Registro de Compras (ERP)")
    parser.add_argument("--visa", type=str, help="Ruta al archivo .xlsx de Resumen Tarjeta (VISA)")
    parser.add_argument("--out", type=str, default="data/output/Reporte_Conciliacion_Ejecutivo.xlsx", help="Ruta de salida .xlsx")
    parser.add_argument("--tc", type=str, default=None, help="Tipo de cambio USD -> ARS")
    parser.add_argument("--empresa", type=str, default="EMPRESA", help="Nombre de la empresa")
    args = parser.parse_args()

    if args.web:
        start_web_ui(port=args.port)
        return

    if not args.erp or not args.visa:
        parser.error("Debe indicar --erp y --visa, o usar --web para iniciar la interfaz gráfica.")

    rate = Decimal(args.tc) if args.tc else None
    report, result, out_file = run_reconciliation(
        erp_path=args.erp,
        visa_path=args.visa,
        output_path=args.out,
        usd_to_ars_rate=rate,
        empresa=args.empresa,
    )

    if not report.valid:
        print("VALIDACIÓN FALLIDA:", report.errors)
        raise SystemExit(1)

    assert result is not None and out_file is not None
    confirmadas = sum(1 for m in result.matches if m.confirmacion_automatica)
    print(f"Conciliación completada. ERP: {len(result.erp_movements)} | VISA: {len(result.visa_movements)} | Confirmadas: {confirmadas}")
    print(f"Reporte generado en: {out_file}")


if __name__ == "__main__":
    main()
