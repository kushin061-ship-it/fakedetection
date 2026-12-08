"""Pluggable platform adapter registry.

To add a new platform:
1. Create a module in `extractors/adapters/` implementing `BaseAdapter`.
2. Import and call `register_adapter(YourAdapter())` below.
"""

from typing import Dict, List, Optional

from extractors.adapters.aliexpress import AliExpressAdapter
from extractors.adapters.amazon import AmazonAdapter
from extractors.adapters.base import BaseAdapter
from extractors.adapters.bestbuy import BestBuyAdapter
from extractors.adapters.ebay import EbayAdapter
from extractors.adapters.etsy import EtsyAdapter
from extractors.adapters.flipkart import FlipkartAdapter
from extractors.adapters.meesho import MeeshoAdapter
from extractors.adapters.myntra import MyntraAdapter
from extractors.adapters.nykaa import NykaaAdapter
from extractors.adapters.target import TargetAdapter
from extractors.adapters.walmart import WalmartAdapter

ADAPTER_REGISTRY: Dict[str, BaseAdapter] = {}


def register_adapter(adapter: BaseAdapter) -> None:
    """Register a platform adapter by its canonical platform_id."""
    ADAPTER_REGISTRY[adapter.platform_id] = adapter


def get_adapter(platform_id: str) -> Optional[BaseAdapter]:
    """Return a registered adapter for `platform_id`, or None if generic."""
    return ADAPTER_REGISTRY.get(platform_id)


def list_supported_platforms() -> List[Dict[str, str]]:
    """Return metadata for all registered dedicated platform adapters."""
    return [
        {"id": adapter.platform_id, "name": adapter.platform_name}
        for adapter in ADAPTER_REGISTRY.values()
    ]


for _adapter in (
    AmazonAdapter(),
    FlipkartAdapter(),
    EbayAdapter(),
    WalmartAdapter(),
    AliExpressAdapter(),
    MyntraAdapter(),
    MeeshoAdapter(),
    NykaaAdapter(),
    BestBuyAdapter(),
    EtsyAdapter(),
    TargetAdapter(),
):
    register_adapter(_adapter)
