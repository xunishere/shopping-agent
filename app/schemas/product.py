"""Product-related schema models.

This module defines the normalized product data contract shared by the
mock product search layer, the shopping agent, and the structured SSE
response formatter. The goal is to keep product fields consistent across
all layers of the backend.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field, HttpUrl


class ProductRequirementMatch(BaseModel):
    """Represents one matched requirement dimension for a product.

    Args:
        dimension: Requirement dimension name such as budget or brand.
        value: The concrete requirement value matched by the product.
        priority: Priority level assigned by the requirement collector.

    Returns:
        A validated requirement-match object.
    """

    dimension: str = Field(..., description="Requirement dimension name.")
    value: str = Field(..., description="Matched requirement value.")
    priority: str = Field(..., description="Priority level, e.g. high or low.")


class ProductItem(BaseModel):
    """Normalized product item returned by the search layer.

    Args:
        product_id: Internal or upstream product identifier.
        title: Product title displayed to the user.
        platform: Source platform such as JD or Taobao.
        price: Human-readable price text.
        product_url: Product detail URL.
        image_url: Optional image URL for future frontend rendering.
        description: Optional short description of the product.
        reason: Recommendation rationale generated or attached downstream.
        matched_requirements: Requirement dimensions satisfied by the item.
        tags: Optional tags that help later filtering or display.

    Returns:
        A validated product item object.
    """

    product_id: str = Field(..., description="Unique product identifier.")
    title: str = Field(..., description="Product title.")
    platform: str = Field(..., description="Source platform name.")
    price: str = Field(..., description="Display-friendly price string.")
    product_url: HttpUrl = Field(..., description="Product detail page URL.")
    image_url: Optional[HttpUrl] = Field(
        default=None,
        description="Optional product image URL.",
    )
    description: Optional[str] = Field(
        default=None,
        description="Optional short product description.",
    )
    reason: Optional[str] = Field(
        default=None,
        description="Recommendation reason for the product.",
    )
    matched_requirements: List[ProductRequirementMatch] = Field(
        default_factory=list,
        description="Requirement dimensions matched by the product.",
    )
    tags: List[str] = Field(
        default_factory=list,
        description="Optional tags used for filtering and display.",
    )


class ProductSearchResult(BaseModel):
    """Container for a ranked product recommendation result set.

    Args:
        summary: High-level summary of how the results were selected.
        products: Ordered product items returned by the search workflow.

    Returns:
        A validated recommendation result payload.
    """

    summary: str = Field(..., description="Selection strategy summary.")
    products: List[ProductItem] = Field(
        default_factory=list,
        description="Ranked product recommendation list.",
    )
