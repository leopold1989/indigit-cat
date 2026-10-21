"""Offline adapter boundary; no live execution before a trusted preflight."""
from dataclasses import dataclass

from .contracts import Document
from .model_contracts import parse_output
from .model_routes import RouteReceipt
from .sources import SourceCatalog


@dataclass(frozen=True, slots=True)
class ModelResponse:
    document: Document
    backend: str
    route_receipt: RouteReceipt | None


class FixtureAdapter:
    def respond(self, raw: bytes, *, campaign_id: str, batch_no: int, role: str, stage: str,
                quota: int, bundle_hash: str | None = None, catalog: SourceCatalog | None = None) -> ModelResponse:
        document = parse_output(raw, campaign_id=campaign_id, batch_no=batch_no, role=role,
                                stage=stage, quota=quota, bundle_hash=bundle_hash, catalog=catalog)
        return ModelResponse(document, 'fixture', None)
