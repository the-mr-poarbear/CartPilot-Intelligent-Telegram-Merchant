import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.core.exceptions import CartPilotError
from app.schemas.catalog import ProductSearchFilters
from app.schemas.order import OrderCreate
from app.schemas.user import AuthContext, UserProfileUpdate
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.tools.customer.schemas import (
    FindProductsInput,
    GetCategoriesInput,
    GetCategoryAttributesInput,
    GetOrderInput,
    GetProductInput,
    PlaceOrderInput,
    UpdateCustomerProfileInput,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolExecutionResult:
    """Result returned by a tool call plus structured state updates for LangGraph."""

    payload: dict[str, Any]
    state_updates: dict[str, Any] = field(default_factory=dict)


def _tool_spec(name: str, description: str, schema: type[BaseModel]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": schema.model_json_schema(),
        },
    }


CUSTOMER_TOOL_SPECS: list[dict[str, Any]] = [
    _tool_spec(
        "get_categories",
        "List top-level categories or child categories under a parent category ID.",
        GetCategoriesInput,
    ),
    _tool_spec(
        "get_category_attributes",
        "Get dynamic attribute definitions (types, units, allowed values, filterable flags) "
        "for a category.",
        GetCategoryAttributesInput,
    ),
    _tool_spec(
        "find_products",
        "Search active products using structured filters (category, price range, keyword, "
        "filterable dynamic attributes, stock, sorting).",
        FindProductsInput,
    ),
    _tool_spec(
        "get_product",
        "Get full details of one active product by ID, including price, stock, and attributes.",
        GetProductInput,
    ),
    _tool_spec(
        "update_customer_profile",
        "Update the authenticated customer's own first name, last name, or phone number.",
        UpdateCustomerProfileInput,
    ),
    _tool_spec(
        "place_order",
        "Place a new order for the authenticated customer. Prices and totals are always computed "
        "by the backend from PostgreSQL. Ask the customer for confirmation, address, and phone "
        "number before calling this tool.",
        PlaceOrderInput,
    ),
    _tool_spec(
        "get_order",
        "Get full details of an order belonging to the authenticated customer.",
        GetOrderInput,
    ),
    _tool_spec(
        "get_order_status",
        "Check the current status and total of an order belonging to the authenticated customer.",
        GetOrderInput,
    ),
]

CUSTOMER_TOOL_SCHEMAS: dict[str, type[BaseModel]] = {
    "get_categories": GetCategoriesInput,
    "get_category_attributes": GetCategoryAttributesInput,
    "find_products": FindProductsInput,
    "get_product": GetProductInput,
    "update_customer_profile": UpdateCustomerProfileInput,
    "place_order": PlaceOrderInput,
    "get_order": GetOrderInput,
    "get_order_status": GetOrderInput,
}


class CustomerToolExecutor:
    """Executes strictly typed customer-only tools using backend services and ``AuthContext``."""

    def __init__(
        self,
        *,
        auth: AuthContext,
        auth_service: AuthService,
        catalog_service: CatalogService,
        order_service: OrderService,
        timeout_seconds: float = 15.0,
    ) -> None:
        self._auth = auth
        self._auth_service = auth_service
        self._catalog_service = catalog_service
        self._order_service = order_service
        self._timeout_seconds = timeout_seconds

    async def execute(self, tool_name: str, raw_arguments: dict[str, Any]) -> ToolExecutionResult:
        schema = CUSTOMER_TOOL_SCHEMAS.get(tool_name)
        if schema is None:
            logger.warning(
                "Blocked unknown or unauthorized customer tool", extra={"tool": tool_name}
            )
            return ToolExecutionResult(payload={"error": f"Tool '{tool_name}' is not available."})

        try:
            validated = schema.model_validate(raw_arguments)
        except PydanticValidationError as exc:
            return ToolExecutionResult(
                payload={"error": "Invalid tool arguments.", "details": exc.errors()}
            )

        try:
            return await asyncio.wait_for(
                self._dispatch(tool_name, validated),
                timeout=self._timeout_seconds,
            )
        except TimeoutError:
            logger.warning("Customer tool timed out", extra={"tool": tool_name})
            return ToolExecutionResult(payload={"error": f"Tool '{tool_name}' timed out."})
        except CartPilotError as exc:
            return ToolExecutionResult(payload={"error": exc.message, "code": exc.error_code})
        except Exception:
            logger.exception("Unexpected error executing customer tool", extra={"tool": tool_name})
            return ToolExecutionResult(
                payload={"error": "Unable to complete that operation right now."}
            )

    async def _dispatch(self, tool_name: str, args: BaseModel) -> ToolExecutionResult:
        if tool_name == "get_categories":
            assert isinstance(args, GetCategoriesInput)
            categories = await self._catalog_service.get_categories(
                parent_id=args.parent_category_id
            )
            return ToolExecutionResult(
                payload={"categories": [c.model_dump(mode="json") for c in categories]}
            )

        if tool_name == "get_category_attributes":
            assert isinstance(args, GetCategoryAttributesInput)
            attrs = await self._catalog_service.get_category_attributes(args.category_id)
            return ToolExecutionResult(
                payload={"attributes": [a.model_dump(mode="json") for a in attrs]}
            )

        if tool_name == "find_products":
            assert isinstance(args, FindProductsInput)
            filters = ProductSearchFilters(
                category_id=args.category_id,
                min_price=args.min_price,
                max_price=args.max_price,
                keyword=args.keyword,
                attributes=args.attributes,
                in_stock_only=args.in_stock_only,
                sort_by=args.sort_by,
                limit=args.limit,
            )
            products = await self._catalog_service.find_products(filters, actor=self._auth)
            summaries = [
                {
                    "rank": idx,
                    "product_id": p.id,
                    "name": p.name,
                    "price": str(p.price),
                    "inventory": p.inventory,
                    "category": p.category_name,
                }
                for idx, p in enumerate(products, start=1)
            ]
            return ToolExecutionResult(
                payload={"products": [p.model_dump(mode="json") for p in products]},
                state_updates={
                    "search_criteria": args.model_dump(mode="json", exclude_none=True),
                    "last_search_results": summaries,
                    "intent": "product_discovery",
                },
            )

        if tool_name == "get_product":
            assert isinstance(args, GetProductInput)
            product = await self._catalog_service.get_product(args.product_id, actor=self._auth)
            return ToolExecutionResult(payload={"product": product.model_dump(mode="json")})

        if tool_name == "update_customer_profile":
            assert isinstance(args, UpdateCustomerProfileInput)
            updated = await self._auth_service.update_own_profile(
                self._auth,
                UserProfileUpdate(
                    firstname=args.firstname,
                    lastname=args.lastname,
                    phone_number=args.phone_number,
                ),
            )
            return ToolExecutionResult(payload={"profile": updated.model_dump(mode="json")})

        if tool_name == "place_order":
            assert isinstance(args, PlaceOrderInput)
            order = await self._order_service.place_order(
                self._auth,
                OrderCreate(
                    items=args.items,
                    address=args.address,
                    phone_number=args.phone_number,
                    idempotency_key=args.idempotency_key,
                ),
            )
            return ToolExecutionResult(
                payload={
                    "order": order.model_dump(mode="json"),
                    "payment_instructions": (
                        f"Order #{order.id} created with status '{order.state.value}'. "
                        f"Total due: {order.total_cost}. Please submit your payment receipt "
                        "to proceed (receipt submission is added in Phase 4)."
                    ),
                },
                state_updates={"active_order_id": order.id, "intent": "order_placed"},
            )

        if tool_name == "get_order":
            assert isinstance(args, GetOrderInput)
            order = await self._order_service.get_order(self._auth, args.order_id)
            return ToolExecutionResult(
                payload={"order": order.model_dump(mode="json")},
                state_updates={"active_order_id": order.id, "intent": "order_tracking"},
            )

        if tool_name == "get_order_status":
            assert isinstance(args, GetOrderInput)
            status_info = await self._order_service.get_order_status(self._auth, args.order_id)
            return ToolExecutionResult(
                payload={"status": status_info.model_dump(mode="json")},
                state_updates={"active_order_id": status_info.order_id, "intent": "order_tracking"},
            )

        return ToolExecutionResult(payload={"error": f"Unhandled tool '{tool_name}'."})
