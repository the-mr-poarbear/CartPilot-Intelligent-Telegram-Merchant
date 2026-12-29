import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.core.exceptions import CartPilotError
from app.schemas.catalog import ProductSearchFilters
from app.schemas.order import OrderCreate
from app.schemas.payment import PaymentRead, PaymentSubmitInput
from app.schemas.user import AuthContext, UserProfileUpdate
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.store_service import StoreService
from app.tools.customer.schemas import (
    EmptyInput,
    FindProductsInput,
    GetCategoriesInput,
    GetCategoryAttributesInput,
    GetOrderInput,
    GetProductInput,
    ListMyOrdersInput,
    PlaceOrderInput,
    SubmitPaymentProofInput,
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
    _tool_spec(
        "list_my_orders",
        "List the authenticated customer's recent past orders so they can inspect history "
        "or refer to a specific order.",
        ListMyOrdersInput,
    ),
    _tool_spec(
        "submit_payment_proof",
        "Submit payment receipt proof for an order awaiting payment. Set "
        "use_verbatim_message=true whenever the customer's message is a bank receipt, SMS, "
        "or tracking message so the exact original text is saved unchanged. "
        "Does NOT approve the payment; an admin verifies it.",
        SubmitPaymentProofInput,
    ),
    _tool_spec(
        "get_payment_instructions",
        "Get the store's official bank card number, cardholder name, bank, IBAN/Shaba, and "
        "payment instructions from the database. Never guess card numbers.",
        EmptyInput,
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
    "list_my_orders": ListMyOrdersInput,
    "submit_payment_proof": SubmitPaymentProofInput,
    "get_payment_instructions": EmptyInput,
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
        payment_service: PaymentService | None = None,
        store_service: StoreService | None = None,
        on_payment_submitted: Any = None,
        raw_user_text: str | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        self._auth = auth
        self._auth_service = auth_service
        self._catalog_service = catalog_service
        self._order_service = order_service
        self._payment_service = payment_service
        self._store_service = store_service
        self._on_payment_submitted = on_payment_submitted
        self._raw_user_text = raw_user_text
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
                limit=min(50, args.limit + 1),
                offset=args.offset,
            )
            raw_products = await self._catalog_service.find_products(filters, actor=self._auth)
            has_more = len(raw_products) > args.limit
            products = raw_products[: args.limit]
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
                payload={
                    "products": [p.model_dump(mode="json") for p in products],
                    "pagination": {
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
                },
                state_updates={
                    "search_criteria": args.model_dump(
                        mode="json", exclude_none=True, exclude={"offset"}
                    ),
                    "last_search_results": summaries,
                    "last_pagination": {
                        "resource": "c_products",
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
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
            payment_details: dict[str, Any] = {}
            instructions = (
                f"Order #{order.id} created with status '{order.state.value}'. "
                f"Total due: {order.total_cost}. To pay, send "
                f"`/pay {order.id} <receipt>` or upload a receipt photo/PDF "
                f"(or paste your full bank receipt). An admin will verify your payment."
            )
            if self._store_service is not None:
                store = await self._store_service.get_settings()
                if store.is_payment_configured:
                    payment_details = store.model_dump(
                        mode="json",
                        include={
                            "store_name",
                            "card_number",
                            "card_holder_name",
                            "bank_name",
                            "iban",
                            "payment_instructions",
                        },
                    )
                    instructions = (
                        f"Order #{order.id} created with status '{order.state.value}'. "
                        f"Total due: {order.total_cost}. "
                        f"Transfer to card {store.card_number} ({store.card_holder_name})"
                        + (f" — {store.bank_name}" if store.bank_name else "")
                        + (f" | IBAN: {store.iban}" if store.iban else "")
                        + f". Then send your receipt photo/PDF or paste the full receipt text "
                        f"(or `/pay {order.id} <receipt>`)."
                    )
            return ToolExecutionResult(
                payload={
                    "order": order.model_dump(mode="json"),
                    "payment_details": payment_details,
                    "payment_instructions": instructions,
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

        if tool_name == "list_my_orders":
            assert isinstance(args, ListMyOrdersInput)
            raw_orders = await self._order_service.list_own_orders(
                self._auth,
                limit=min(50, args.limit + 1),
                offset=args.offset,
            )
            has_more = len(raw_orders) > args.limit
            orders = raw_orders[: args.limit]
            summaries = [
                {
                    "rank": idx,
                    "order_id": o.id,
                    "state": o.state.value,
                    "total_cost": str(o.total_cost),
                    "item_count": len(o.items),
                }
                for idx, o in enumerate(orders, start=1)
            ]
            return ToolExecutionResult(
                payload={
                    "orders": [o.model_dump(mode="json") for o in orders],
                    "pagination": {
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
                },
                state_updates={
                    "last_order_results": summaries,
                    "last_pagination": {
                        "resource": "c_orders",
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
                    "intent": "order_history",
                },
            )

        if tool_name == "submit_payment_proof":
            assert isinstance(args, SubmitPaymentProofInput)
            if self._payment_service is None:
                return ToolExecutionResult(
                    payload={"error": "Payment submission is currently unavailable."}
                )
            attachment_value = (
                self._raw_user_text
                if args.use_verbatim_message and self._raw_user_text
                else args.attachment
            )
            if not attachment_value or not attachment_value.strip():
                return ToolExecutionResult(
                    payload={
                        "error": (
                            "No payment receipt text was provided. "
                            "Ask the customer to send their receipt text or upload a photo/PDF."
                        )
                    }
                )
            payment: PaymentRead = await self._payment_service.submit_payment_proof(
                self._auth,
                PaymentSubmitInput(
                    order_id=args.order_id,
                    attachment=attachment_value,
                    attachment_type=args.attachment_type,
                ),
            )
            if self._on_payment_submitted is not None:
                await self._on_payment_submitted(payment)
            return ToolExecutionResult(
                payload={
                    "payment": payment.model_dump(mode="json"),
                    "message": (
                        f"Payment receipt #{payment.id} submitted for order #{payment.order_id} "
                        "and is pending administrator verification."
                    ),
                },
                state_updates={"active_order_id": payment.order_id, "intent": "payment_submitted"},
            )

        if tool_name == "get_payment_instructions":
            if self._store_service is None:
                return ToolExecutionResult(
                    payload={"error": "Store payment information is unavailable."}
                )
            store = await self._store_service.get_settings()
            return ToolExecutionResult(
                payload={
                    "is_configured": store.is_payment_configured,
                    "payment_details": store.model_dump(
                        mode="json",
                        include={
                            "store_name",
                            "card_number",
                            "card_holder_name",
                            "bank_name",
                            "iban",
                            "payment_instructions",
                        },
                    ),
                }
            )

        return ToolExecutionResult(payload={"error": f"Unhandled tool '{tool_name}'."})
