from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path


@dataclass
class TolerancesConfig:
    ARS: Decimal = Decimal("0.20")
    USD: Decimal = Decimal("0.10")


@dataclass
class FXConfig:
    default_usd_to_ars: Decimal = Decimal("1150.00")
    allow_auto_usd_to_ars: bool = True


@dataclass
class ConsolidatedKeywords:
    viaticos: list[str] = field(default_factory=lambda: ["VIATICO", "VIATICOS"])
    insumos: list[str] = field(default_factory=lambda: ["INSUMO", "INSUMOS"])
    pagos: list[str] = field(default_factory=lambda: ["PAGO TARJETA", "PAGO SALDO TARJETA"])


@dataclass
class MatchingConfig:
    text_similarity_threshold: float = 0.75
    strip_prefixes: list[str] = field(
        default_factory=lambda: ["K MERPAGO*", "MERPAGO*", "MP*", "K DLO*", "DLO*", "*"]
    )
    consolidated_keywords: ConsolidatedKeywords = field(default_factory=ConsolidatedKeywords)


@dataclass
class RulesConfig:
    tolerances: TolerancesConfig = field(default_factory=TolerancesConfig)
    fx: FXConfig = field(default_factory=FXConfig)
    matching: MatchingConfig = field(default_factory=MatchingConfig)


def load_rules(config_path: str | Path = "config/rules.json") -> RulesConfig:
    path = Path(config_path)
    if not path.exists():
        return RulesConfig()
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    tol = data.get("tolerances", {})
    fx = data.get("fx", {})
    match = data.get("matching", {})
    kw = match.get("consolidated_keywords", {})

    return RulesConfig(
        tolerances=TolerancesConfig(
            ARS=Decimal(str(tol.get("ARS", "0.20"))),
            USD=Decimal(str(tol.get("USD", "0.10"))),
        ),
        fx=FXConfig(
            default_usd_to_ars=Decimal(str(fx.get("default_usd_to_ars", "1150.00"))),
            allow_auto_usd_to_ars=bool(fx.get("allow_auto_usd_to_ars", True)),
        ),
        matching=MatchingConfig(
            text_similarity_threshold=float(match.get("text_similarity_threshold", 0.75)),
            strip_prefixes=list(match.get("strip_prefixes", ["K MERPAGO*", "MERPAGO*", "MP*", "K DLO*", "DLO*", "*"])),
            consolidated_keywords=ConsolidatedKeywords(
                viaticos=list(kw.get("viaticos", ["VIATICO", "VIATICOS"])),
                insumos=list(kw.get("insumos", ["INSUMO", "INSUMOS"])),
                pagos=list(kw.get("pagos", ["PAGO TARJETA", "PAGO SALDO TARJETA"])),
            ),
        ),
    )
