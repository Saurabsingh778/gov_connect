"""GovConnect Public Connector SDK (Phase 6 — v2.0 Open Ecosystem).

Provides a clean, zero-dependency plugin registry, canonical manifest metadata,
canary schema-drift assertions, and Indian state centroid coordinates for
GeoJSON exports so contributors can onboard a new portal in <1 day.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, TypeVar

from services.connectors.base import BaseConnector

# Approximate geographic centroids (lon, lat) for Indian States & UTs (WGS84 / EPSG:4326)
STATE_CENTROIDS: dict[str, tuple[float, float]] = {
    "Andhra Pradesh": (79.7400, 15.9129),
    "Arunachal Pradesh": (94.7278, 28.2180),
    "Assam": (92.9376, 26.2006),
    "Bihar": (85.3131, 25.0961),
    "Chhattisgarh": (81.8661, 21.2787),
    "Goa": (74.1240, 15.2993),
    "Gujarat": (71.1924, 22.2587),
    "Haryana": (76.0856, 29.0588),
    "Himachal Pradesh": (77.1734, 31.1048),
    "Jharkhand": (85.2799, 23.6102),
    "Karnataka": (75.7139, 15.3173),
    "Kerala": (76.2711, 10.8505),
    "Madhya Pradesh": (78.6569, 22.9734),
    "Maharashtra": (75.7139, 19.7515),
    "Manipur": (93.9063, 24.6637),
    "Meghalaya": (91.3662, 25.4670),
    "Mizoram": (92.9376, 23.1645),
    "Nagaland": (94.5624, 26.1584),
    "Odisha": (85.0985, 20.9517),
    "Punjab": (75.3412, 31.1471),
    "Rajasthan": (74.2179, 27.0238),
    "Sikkim": (88.5122, 27.5330),
    "Tamil Nadu": (78.6569, 11.1271),
    "Telangana": (79.0193, 18.1124),
    "Tripura": (91.9882, 23.9408),
    "Uttar Pradesh": (80.9462, 26.8467),
    "Uttarakhand": (79.0193, 30.0668),
    "West Bengal": (87.8550, 22.9868),
    "Delhi": (77.1025, 28.7041),
    "NCT of Delhi": (77.1025, 28.7041),
    "Jammu and Kashmir": (76.5762, 33.7782),
    "Ladakh": (77.5771, 34.1526),
    "Chandigarh": (76.7794, 30.7333),
    "Puducherry": (79.8083, 11.9416),
    "Andaman and Nicobar Islands": (92.6586, 11.7401),
    "Dadra and Nagar Haveli and Daman and Diu": (73.0169, 20.1809),
    "Lakshadweep": (72.6369, 10.5667),
    "India": (78.9629, 20.5937),
}


def get_state_centroid(state_name: str | None) -> tuple[float, float] | None:
    """Resolve an Indian State/UT name to `(longitude, latitude)` for GeoJSON export."""
    if not state_name:
        return None
    cleaned = state_name.strip()
    if cleaned in STATE_CENTROIDS:
        return STATE_CENTROIDS[cleaned]
    lower = cleaned.lower()
    for name, coords in STATE_CENTROIDS.items():
        if name.lower() == lower:
            return coords
    return None


@dataclass(frozen=True)
class ConnectorManifest:
    """Declarative metadata describing a registered GovConnect portal connector."""

    source_code: str
    portal_name: str
    base_url: str
    tier: str = "TIER_2_DAILY"
    entity_kind: str = "TENDER"  # TENDER, PROJECT, OFFICIAL, DIRECTORY, GEO
    states_covered: tuple[str, ...] = field(default_factory=lambda: ("India",))
    supports_corrigenda: bool = False
    version: str = "1.0.0"
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_code": self.source_code,
            "portal_name": self.portal_name,
            "base_url": self.base_url,
            "tier": self.tier,
            "entity_kind": self.entity_kind,
            "states_covered": list(self.states_covered),
            "supports_corrigenda": self.supports_corrigenda,
            "version": self.version,
            "description": self.description,
        }


@dataclass(frozen=True)
class CanaryReport:
    """Schema-drift canary validation summary for a batch of normalized connector records."""

    source_code: str
    total_records: int
    field_fill_rates: dict[str, float]
    min_fill_rate_threshold: float
    passed: bool
    failing_fields: list[str]


def validate_records_canary(
    source_code: str,
    records: list[dict[str, Any]],
    required_fields: tuple[str, ...] = ("official_ref_no", "title", "state"),
    min_fill_rate: float = 0.95,
) -> CanaryReport:
    """Run schema-drift canary assertions over a batch of normalized connector records.

    Pauses/flags connectors if required field fill rates drop below `min_fill_rate`
    (default 95%, matching the Phase 6 production SLA).
    """
    total = len(records)
    if total == 0:
        return CanaryReport(
            source_code=source_code,
            total_records=0,
            field_fill_rates={f: 0.0 for f in required_fields},
            min_fill_rate_threshold=min_fill_rate,
            passed=False,
            failing_fields=list(required_fields),
        )

    fill_rates: dict[str, float] = {}
    failing: list[str] = []
    for fld in required_fields:
        filled = sum(1 for r in records if r.get(fld) not in (None, "", []))
        rate = round(filled / total, 4)
        fill_rates[fld] = rate
        if rate < min_fill_rate:
            failing.append(fld)

    return CanaryReport(
        source_code=source_code,
        total_records=total,
        field_fill_rates=fill_rates,
        min_fill_rate_threshold=min_fill_rate,
        passed=len(failing) == 0,
        failing_fields=failing,
    )


TConnector = TypeVar("TConnector", bound=type[BaseConnector])


class ConnectorRegistry:
    """Global registry for GovConnect Connector SDK plugins."""

    def __init__(self) -> None:
        self._plugins: dict[str, tuple[ConnectorManifest, type[BaseConnector] | None]] = {}

    def register(
        self,
        manifest: ConnectorManifest,
        connector_cls: type[BaseConnector] | None = None,
    ) -> None:
        self._plugins[manifest.source_code] = (manifest, connector_cls)

    def get(self, source_code: str) -> tuple[ConnectorManifest, type[BaseConnector] | None] | None:
        return self._plugins.get(source_code)

    def list_manifests(self) -> list[ConnectorManifest]:
        return sorted((m for m, _ in self._plugins.values()), key=lambda m: m.source_code)


registry = ConnectorRegistry()


def register_connector(manifest: ConnectorManifest) -> Callable[[TConnector], TConnector]:
    """Class decorator that registers a `BaseConnector` subclass in the SDK registry."""

    def decorator(cls: TConnector) -> TConnector:
        cls.source_code = manifest.source_code
        cls.portal_name = manifest.portal_name
        cls.base_url = manifest.base_url
        registry.register(manifest, cls)
        return cls

    return decorator


def register_builtin_manifests() -> None:
    """Ensure built-in Waves 1–4 portal connectors appear in the SDK catalog."""
    builtins = (
        ConnectorManifest(
            source_code="lgd_geo_spine",
            portal_name="Local Government Directory (LGD)",
            base_url="https://lgdirectory.gov.in",
            tier="TIER_3_WEEKLY",
            entity_kind="GEO",
            states_covered=("All 36 States & UTs",),
            supports_corrigenda=False,
            version="1.0.0",
            description="Canonical Indian State/UT and District geography spine.",
        ),
        ConnectorManifest(
            source_code="igod_gov_directory",
            portal_name="Integrated Government Online Directory (IGOD)",
            base_url="https://igod.gov.in",
            tier="TIER_3_WEEKLY",
            entity_kind="DIRECTORY",
            states_covered=("All 36 States & UTs",),
            supports_corrigenda=False,
            version="1.0.0",
            description="Central and State ministry/department hierarchy registry.",
        ),
        ConnectorManifest(
            source_code="ocds_civicdatalab_bootstrap",
            portal_name="CivicDataLab Open Procurement (Assam OCDS)",
            base_url="https://github.com/CivicDataLab",
            tier="TIER_1_HOURLY",
            entity_kind="TENDER",
            states_covered=("Assam",),
            supports_corrigenda=True,
            version="1.1.0",
            description="Open Contracting Data Standard (OCDS) public procurement feed.",
        ),
        ConnectorManifest(
            source_code="wb_india_public_projects",
            portal_name="World Bank India Public Investment Projects",
            base_url="https://search.worldbank.org/api/v2/projects",
            tier="TIER_2_DAILY",
            entity_kind="PROJECT",
            states_covered=("India", "Multi-State"),
            supports_corrigenda=False,
            version="1.2.0",
            description="Public investment projects in India with automated state extraction.",
        ),
        ConnectorManifest(
            source_code="public_official_directory_ogd",
            portal_name="Cabinet Secretariat Union Council of Ministers",
            base_url="https://cabsec.gov.in",
            tier="TIER_3_WEEKLY",
            entity_kind="OFFICIAL",
            states_covered=("India",),
            supports_corrigenda=False,
            version="1.0.0",
            description="DPDP-compliant official ministerial directory with automated PII scrubbing.",
        ),
    )
    for manifest in builtins:
        if registry.get(manifest.source_code) is None:
            registry.register(manifest, None)


register_builtin_manifests()
