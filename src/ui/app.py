from __future__ import annotations

import tempfile
from decimal import Decimal
from email.parser import BytesParser
from email.policy import default as email_policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from src.pipeline import run_reconciliation

HTML_PAGE = """<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <title>Conciliación de Tarjetas</title>
  <style>
    body { font-family: Arial, sans-serif; max-width: 640px; margin: 40px auto; background: #f5f7fa; color: #1b1f24; }
    .card { background: #fff; padding: 24px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,.08); }
    h2 { margin-top: 0; color: #1f4e78; }
    label { display: block; margin-top: 14px; font-weight: bold; font-size: 14px; }
    input { width: 100%; padding: 8px; margin-top: 6px; box-sizing: border-box; }
    button { margin-top: 20px; width: 100%; padding: 12px; background: #1f4e78; color: #fff; border: 0; border-radius: 6px; font-size: 15px; cursor: pointer; }
    button:hover { background: #163a59; }
  </style>
</head>
<body>
  <div class="card">
    <h2>Conciliación de Gastos de Tarjetas</h2>
    <form method="POST" enctype="multipart/form-data">
      <label>Registro de Compras (ERP .xlsx):</label>
      <input type="file" name="erp_file" accept=".xlsx" required />
      <label>Resumen Tarjeta (VISA .xlsx):</label>
      <input type="file" name="visa_file" accept=".xlsx" required />
      <label>Tipo de Cambio USD → ARS:</label>
      <input type="number" step="0.01" name="usd_rate" value="1150.00" required />
      <label>Empresa:</label>
      <input type="text" name="empresa" value="INTERREDES S.A." required />
      <button type="submit">Ejecutar Conciliación y Descargar Excel</button>
    </form>
  </div>
</body>
</html>
"""


def _parse_multipart(content_type: str, body: bytes) -> dict[str, bytes | str]:
    raw_msg = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8") + body
    msg = BytesParser(policy=email_policy).parsebytes(raw_msg)
    fields: dict[str, bytes | str] = {}
    if not msg.is_multipart():
        return fields
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        fields[name] = payload if filename else payload.decode("utf-8", errors="replace").strip()
    return fields


class ConciliacionHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = HTML_PAGE.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length)
        fields = _parse_multipart(self.headers.get("Content-Type", ""), raw_body)

        erp_bytes = fields.get("erp_file")
        visa_bytes = fields.get("visa_file")
        if not isinstance(erp_bytes, bytes) or not isinstance(visa_bytes, bytes):
            self.send_error(HTTPStatus.BAD_REQUEST, "Faltan archivos .xlsx")
            return

        usd_rate = Decimal(str(fields.get("usd_rate", "1150.00")))
        empresa = str(fields.get("empresa", "EMPRESA"))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            erp_path = tmp_dir / "erp.xlsx"
            visa_path = tmp_dir / "visa.xlsx"
            out_path = tmp_dir / "Reporte_Conciliacion_Ejecutivo.xlsx"

            erp_path.write_bytes(erp_bytes)
            visa_path.write_bytes(visa_bytes)

            try:
                report, _, generated = run_reconciliation(
                    erp_path=erp_path,
                    visa_path=visa_path,
                    output_path=out_path,
                    usd_to_ars_rate=usd_rate,
                    empresa=empresa,
                )
            except Exception as exc:
                err = f"Error procesando archivos: {exc}".encode("utf-8")
                self.send_response(HTTPStatus.BAD_REQUEST)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(err)))
                self.end_headers()
                self.wfile.write(err)
                return

            if not report.valid or generated is None:
                err = ("Errores de validación: " + "; ".join(report.errors)).encode("utf-8")
                self.send_response(HTTPStatus.BAD_REQUEST)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(err)))
                self.end_headers()
                self.wfile.write(err)
                return

            payload = generated.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", 'attachment; filename="Reporte_Conciliacion_Ejecutivo.xlsx"')
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)


def start_web_ui(host: str = "127.0.0.1", port: int = 8080) -> None:
    server = HTTPServer((host, port), ConciliacionHandler)
    print(f"Interfaz gráfica disponible en http://{host}:{port}")
    server.serve_forever()
