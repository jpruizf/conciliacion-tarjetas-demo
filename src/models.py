from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Optional


class MatchStatus(str, Enum):
    CONCILIADO_AUTO = "CONCILIADO AUTOMATICAMENTE"
    CORRESPONDENCIA_PROPUESTA = "CORRESPONDENCIA PROPUESTA"
    REQUIERE_REVISION = "REQUIERE REVISION"
    CONFLICTO = "CONFLICTO"
    INFORMATIVO = "INFORMATIVO"


class ExclusivityStatus(str, Enum):
    SIN_CONFLICTOS = "SIN CONFLICTOS DETECTADOS"
    REQUIERE_REVISION = "REQUIERE REVISION"
    CONFLICTO = "CONFLICTO"


class ConsolidatedType(str, Enum):
    COMPRA_AGRUPADA = "COMPRA AGRUPADA"
    PAGO_TARJETA = "PAGO DE TARJETA"
    VIATICOS = "VIATICOS"
    INSUMOS = "INSUMOS"


@dataclass
class ERPMovement:
    id_erp: str
    fecha: date
    detalle: str
    detalle_normalizado: str = ""
    debe: Decimal = Decimal("0.00")
    haber: Decimal = Decimal("0.00")
    importe: Decimal = Decimal("0.00")
    moneda: str = "ARS"
    modalidad: str = "Compra individual"
    es_viatico: bool = False
    es_insumo: bool = False
    es_pago_tarjeta: bool = False
    periodo_referencia: Optional[str] = None


@dataclass
class VISAMovement:
    id_visa: str
    fecha: date
    detalle: str
    detalle_normalizado: str = ""
    importe_ars: Decimal = Decimal("0.00")
    importe_usd: Decimal = Decimal("0.00")
    moneda_original: str = "ARS"
    es_comision_o_gasto: bool = False
    periodo_cierre: Optional[str] = None


@dataclass
class ReconciliationMatch:
    relacion: int
    modalidad: str
    id_erp: str
    fecha_erp: date
    detalle_erp: str
    importe_erp_ars: Decimal
    id_visa: str
    fecha_visa: date
    detalle_visa: str
    importe_visa_ars: Decimal
    diferencia_ars: Decimal
    estado: MatchStatus
    importe_visa_usd: Decimal = Decimal("0.00")
    similitud_texto: float = 0.0
    confirmacion_automatica: bool = False
    exclusividad: ExclusivityStatus = ExclusivityStatus.SIN_CONFLICTOS


@dataclass
class ConsolidatedItem:
    referencia: str
    tipo_consolidado: ConsolidatedType
    registro: str
    periodo: Optional[str] = None
    id_erp: Optional[str] = None
    fecha_erp: Optional[date] = None
    detalle_erp: Optional[str] = None
    importe_erp_ars: Optional[Decimal] = None
    id_visa: Optional[str] = None
    fecha_visa: Optional[date] = None
    detalle_visa: Optional[str] = None
    importe_visa_ars: Optional[Decimal] = None
    diferencia_ars: Optional[Decimal] = None
    estado: MatchStatus = MatchStatus.INFORMATIVO


@dataclass
class AuditRecord:
    registro: str
    referencia: str
    origen_tipo: str
    modalidad: str
    id_erp: Optional[str] = None
    id_visa: Optional[str] = None
    fecha_erp: Optional[date] = None
    fecha_visa: Optional[date] = None
    detalle_erp: Optional[str] = None
    detalle_visa: Optional[str] = None
    debe_erp_ars: Decimal = Decimal("0.00")
    haber_erp_ars: Decimal = Decimal("0.00")
    visa_pesos_ars: Decimal = Decimal("0.00")
    visa_dolares_usd: Decimal = Decimal("0.00")


@dataclass
class ValidationReport:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    erp_count: int = 0
    visa_count: int = 0


@dataclass
class ReconciliationResult:
    usd_to_ars_rate: Decimal
    erp_movements: list[ERPMovement]
    visa_movements: list[VISAMovement]
    matches: list[ReconciliationMatch]
    consolidated: list[ConsolidatedItem]
    audit_records: list[AuditRecord]
    empresa: str = "EMPRESA"
    entidad: str = "VISA"
    hoja_visa: str = "RESUMEN"
    fecha_generacion: datetime = field(default_factory=datetime.now)
    incidencias_erp: int = 0
    incidencias_visa: int = 0
