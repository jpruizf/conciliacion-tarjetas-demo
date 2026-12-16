from __future__ import annotations

import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

import openpyxl

from src.models import MatchStatus
from src.pipeline import run_reconciliation


class TestReconciliationPipeline(unittest.TestCase):
    def _create_sample_excels(self, tmp_dir: Path) -> tuple[Path, Path]:
        erp_path = tmp_dir / "erp.xlsx"
        visa_path = tmp_dir / "visa.xlsx"

        wb_erp = openpyxl.Workbook()
        ws_erp = wb_erp.active
        ws_erp.append(["ID", "FECHA", "DETALLE", "DEBE", "HABER"])
        ws_erp.append(["ERP-1", date(2026, 4, 8), "08-04-26 * SANCOR COOP SE", 0, 674.00])
        ws_erp.append(["ERP-2", date(2026, 4, 10), "COMPRAS ML - SCOCIMARRO", 0, 89999.90])
        ws_erp.append(["ERP-3", date(2026, 4, 12), "OPENAI CHATGPT", 0, 23000.00])
        ws_erp.append(["ERP-4", date(2026, 4, 15), "VIATICOS CAROLINA CASTRO", 0, 15000.00])
        ws_erp.append(["ERP-5", date(2026, 4, 16), "COMPRA SIN MATCH", 0, 5000.00])
        wb_erp.save(erp_path)

        wb_visa = openpyxl.Workbook()
        ws_visa = wb_visa.active
        ws_visa.append(["ID", "FECHA", "DETALLE", "PESOS", "DOLARES"])
        ws_visa.append(["VISA-1", date(2026, 4, 8), "* SANCOR COOP SE", 674.00, 0])
        ws_visa.append(["VISA-2", date(2026, 4, 10), "K MERPAGO*SCOCIMARRO", 90000.00, 0])
        ws_visa.append(["VISA-3", date(2026, 4, 12), "OPENAI *CHATGPT", 0, 20.00])
        ws_visa.append(["VISA-4", date(2026, 4, 30), "COMISION MANTENIMIENTO", 1200.00, 0])
        wb_visa.save(visa_path)

        return erp_path, visa_path

    def test_end_to_end_reconciliation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            erp_path, visa_path = self._create_sample_excels(tmp_dir)
            out_path = tmp_dir / "Reporte_Salida.xlsx"

            report, result, generated = run_reconciliation(
                erp_path=erp_path,
                visa_path=visa_path,
                output_path=out_path,
                usd_to_ars_rate=Decimal("1150.00"),
                empresa="INTERREDES S.A.",
            )

            self.assertTrue(report.valid, msg=f"Errores: {report.errors}")
            self.assertIsNotNone(result)
            self.assertIsNotNone(generated)
            self.assertTrue(out_path.exists())

            assert result is not None
            self.assertEqual(len(result.matches), 3)
            self.assertEqual(sum(1 for m in result.matches if m.confirmacion_automatica), 3)
            self.assertTrue(all(m.estado == MatchStatus.CONCILIADO_AUTO for m in result.matches))
            self.assertEqual(len(result.consolidated), 1)
            self.assertEqual(result.consolidated[0].estado, MatchStatus.INFORMATIVO)

            wb_out = openpyxl.load_workbook(out_path)
            self.assertEqual(
                wb_out.sheetnames,
                ["RESUMEN EJECUTIVO", "CONCILIADOS", "CONSOLIDADOS", "AUDITORÍA"],
            )


if __name__ == "__main__":
    unittest.main()
