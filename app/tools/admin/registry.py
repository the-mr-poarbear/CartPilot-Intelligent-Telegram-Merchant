import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.core.exceptions import CartPilotError
from app.core.permissions import Permission
from app.schemas.catalog import (
    CategoryArgCreate,
    CategoryArgUpdate,
    CategoryCreate,
    CategoryUpdate,
    InventoryUpdate,
    ProductCreate,
    ProductSearchFilters,
    ProductUpdate,
)
from app.schemas.store import StorePaymentInfoUpdate
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService
from app.services.batch_import_service import BatchImportExportService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.store_service import StoreService
from app.services.ticket_service import TicketService
from app.tools.admin.schemas import (
    AdminAddCategoryAttributeInput,
    AdminAddCategoryInput,
    AdminBulkAddAttributesInput,
    AdminBulkAddCategoriesInput,
    AdminBulkCreateProductsInput,
    AdminChangeOrderStatusInput,
    AdminCreateProductInput,
    AdminCustomerIdInput,
    AdminExportCsvInput,
    AdminFindProductsInput,
    AdminGetCategoriesInput,
    AdminGetOrdersInput,
    AdminGetTicketsInput,
    AdminListCustomersInput,
    AdminOrderIdInput,
    AdminPaymentIdInput,
    AdminPendingPaymentsInput,
    AdminProductIdInput,
    AdminRequestCsvImportInput,
    AdminSalesReportInput,
    AdminSetCardInput,
    AdminTicketIdInput,
    AdminUpdateCategoryAttributeInput,
    AdminUpdateCategoryInput,
    AdminUpdateInventoryInput,
    AdminUpdateProductInput,
)
from app.tools.customer.registry import ToolExecutionResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _AdminToolDef:
    name: str
    description: str
    schema: type[BaseModel]
    required_permission: Permission


_ADMIN_TOOL_DEFS: tuple[_AdminToolDef, ...] = (
    # Categories
    _AdminToolDef(
        "get_categories",
        "List categories including nested subcategories with full hierarchy `path` by default "
        "(set include_subcategories=false for direct children only). "
        "Bot renders items as inline buttons; do not repeat them as a bullet list.",
        AdminGetCategoriesInput,
        Permission.BROWSE_CATALOG,
    ),
    _AdminToolDef(
        "add_category",
        "Create a new product category.",
        AdminAddCategoryInput,
        Permission.MANAGE_CATEGORIES,
    ),
    _AdminToolDef(
        "update_category",
        "Update category name, description, or parent category.",
        AdminUpdateCategoryInput,
        Permission.MANAGE_CATEGORIES,
    ),
    _AdminToolDef(
        "add_category_attribute",
        "Define a dynamic attribute on a category.",
        AdminAddCategoryAttributeInput,
        Permission.MANAGE_CATEGORIES,
    ),
    _AdminToolDef(
        "update_category_attribute",
        "Update an existing dynamic category attribute definition.",
        AdminUpdateCategoryAttributeInput,
        Permission.MANAGE_CATEGORIES,
    ),
    # Products & inventory
    _AdminToolDef(
        "create_product",
        "Create a new product with validated dynamic attributes.",
        AdminCreateProductInput,
        Permission.MANAGE_PRODUCTS,
    ),
    _AdminToolDef(
        "update_product",
        "Update fields or attributes of an existing product.",
        AdminUpdateProductInput,
        Permission.MANAGE_PRODUCTS,
    ),
    _AdminToolDef(
        "archive_product",
        "Archive (soft-deactivate) a product so customers can no longer order it.",
        AdminProductIdInput,
        Permission.MANAGE_PRODUCTS,
    ),
    _AdminToolDef(
        "update_inventory",
        "Set, increase, or decrease stock quantity for a product (never negative).",
        AdminUpdateInventoryInput,
        Permission.MANAGE_INVENTORY,
    ),
    _AdminToolDef(
        "get_product",
        "Get full details of a product (including archived products for admins).",
        AdminProductIdInput,
        Permission.BROWSE_CATALOG,
    ),
    _AdminToolDef(
        "find_products",
        "Search products with pagination (limit 1-50, offset >= 0). "
        "Bot renders matching products as inline buttons; reply with a short summary "
        "instead of repeating the list as bullets.",
        AdminFindProductsInput,
        Permission.BROWSE_CATALOG,
    ),
    # Orders & customers
    _AdminToolDef(
        "get_orders",
        "List orders with optional state/user filters and pagination (limit 1-50, offset >= 0).",
        AdminGetOrdersInput,
        Permission.VIEW_ORDERS,
    ),
    _AdminToolDef(
        "get_order_details",
        "Get complete details of a single order by ID.",
        AdminOrderIdInput,
        Permission.VIEW_ORDERS,
    ),
    _AdminToolDef(
        "change_order_status",
        "Transition an order to a valid next status.",
        AdminChangeOrderStatusInput,
        Permission.MANAGE_ORDERS,
    ),
    _AdminToolDef(
        "get_customers",
        "List customer accounts with pagination (limit 1-50, offset >= 0).",
        AdminListCustomersInput,
        Permission.VIEW_CUSTOMERS,
    ),
    _AdminToolDef(
        "get_customer_details",
        "Get profile details of a specific customer by internal user ID.",
        AdminCustomerIdInput,
        Permission.VIEW_CUSTOMERS,
    ),
    # Payments (strictly READ-ONLY — approve/reject are inline buttons only!)
    _AdminToolDef(
        "get_pending_payments",
        "List pending payment submissions (read-only) with pagination.",
        AdminPendingPaymentsInput,
        Permission.VIEW_PAYMENTS,
    ),
    _AdminToolDef(
        "get_payment_details",
        "Get details and attachments for a specific payment ID (read-only).",
        AdminPaymentIdInput,
        Permission.VIEW_PAYMENTS,
    ),
    # Sales reporting (SQL-computed)
    _AdminToolDef(
        "get_sales_report",
        "Get SQL-calculated sales report (orders, revenue, breakdown by state, top products).",
        AdminSalesReportInput,
        Permission.VIEW_SALES_REPORTS,
    ),
    # Batch operations (partial success + per-row error report)
    _AdminToolDef(
        "bulk_add_categories",
        "Create multiple categories in one batch from extracted text.",
        AdminBulkAddCategoriesInput,
        Permission.MANAGE_CATEGORIES,
    ),
    _AdminToolDef(
        "bulk_add_category_attributes",
        "Define multiple dynamic category attributes in one batch.",
        AdminBulkAddAttributesInput,
        Permission.MANAGE_CATEGORIES,
    ),
    _AdminToolDef(
        "bulk_create_products",
        "Create multiple products in one batch with validated dynamic attributes.",
        AdminBulkCreateProductsInput,
        Permission.MANAGE_PRODUCTS,
    ),
    _AdminToolDef(
        "export_csv",
        "Export categories, category attributes ('attrs'), or products as a downloadable CSV "
        "file and send it directly to the admin in Telegram.",
        AdminExportCsvInput,
        Permission.MANAGE_PRODUCTS,
    ),
    _AdminToolDef(
        "request_csv_import",
        "Show inline buttons letting the admin pick a CSV table (categories, attrs, or products) "
        "and then upload their .csv file directly. Call this whenever the admin says they want "
        "to upload or import a CSV file — NEVER ask them to copy-paste a CSV.",
        AdminRequestCsvImportInput,
        Permission.MANAGE_CATEGORIES,
    ),
    # Human support tickets
    _AdminToolDef(
        "get_tickets",
        "List support tickets with optional status filter and pagination.",
        AdminGetTicketsInput,
        Permission.VIEW_TICKETS,
    ),
    _AdminToolDef(
        "get_ticket_details",
        "Get details for a specific support ticket (customer contact and order context).",
        AdminTicketIdInput,
        Permission.VIEW_TICKETS,
    ),
    _AdminToolDef(
        "assign_ticket",
        "Assign a support ticket to the authenticated staff member.",
        AdminTicketIdInput,
        Permission.MANAGE_TICKETS,
    ),
    _AdminToolDef(
        "resolve_ticket",
        "Mark a support ticket as resolved.",
        AdminTicketIdInput,
        Permission.MANAGE_TICKETS,
    ),
    # Store settings (owner only)
    _AdminToolDef(
        "set_card",
        "Update the store bank card number, holder name, bank, IBAN/Shaba, "
        "and payment instructions (owner only).",
        AdminSetCardInput,
        Permission.MANAGE_ADMINS,
    ),
)

ADMIN_TOOL_MAP: dict[str, _AdminToolDef] = {d.name: d for d in _ADMIN_TOOL_DEFS}


def build_admin_tool_specs(auth: AuthContext) -> list[dict[str, Any]]:
    """Return ONLY the OpenAI-style tool specs permitted by ``auth.permissions``."""
    specs: list[dict[str, Any]] = []
    for tool in _ADMIN_TOOL_DEFS:
        if auth.has_permission(tool.required_permission):
            specs.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.schema.model_json_schema(),
                    },
                }
            )
    return specs


class AdminToolExecutor:
    """Executes role-scoped administrator tools with defense-in-depth RBAC checks."""

    def __init__(
        self,
        *,
        auth: AuthContext,
        auth_service: AuthService,
        catalog_service: CatalogService,
        order_service: OrderService,
        payment_service: PaymentService,
        batch_service: BatchImportExportService | None = None,
        ticket_service: TicketService | None = None,
        store_service: StoreService | None = None,
        on_send_document: Any = None,
        on_prompt_csv_import: Any = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        self._auth = auth
        self._auth_service = auth_service
        self._catalog = catalog_service
        self._orders = order_service
        self._payments = payment_service
        self._batch = batch_service
        self._tickets = ticket_service
        self._store = store_service
        self._on_send_document = on_send_document
        self._on_prompt_csv_import = on_prompt_csv_import
        self._timeout_seconds = timeout_seconds

    async def execute(self, tool_name: str, raw_arguments: dict[str, Any]) -> ToolExecutionResult:
        tool_def = ADMIN_TOOL_MAP.get(tool_name)
        if tool_def is None:
            logger.warning("Blocked unknown admin tool", extra={"tool": tool_name})
            return ToolExecutionResult(payload={"error": f"Tool '{tool_name}' is not available."})

        if not self._auth.has_permission(tool_def.required_permission):
            logger.warning(
                "Blocked unauthorized admin tool call",
                extra={"tool": tool_name, "role": self._auth.role.value},
            )
            return ToolExecutionResult(
                payload={"error": "You do not have permission to execute this tool."}
            )

        try:
            validated = tool_def.schema.model_validate(raw_arguments)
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
            return ToolExecutionResult(payload={"error": f"Tool '{tool_name}' timed out."})
        except CartPilotError as exc:
            return ToolExecutionResult(payload={"error": exc.message, "code": exc.error_code})
        except Exception:
            logger.exception("Unexpected error executing admin tool", extra={"tool": tool_name})
            return ToolExecutionResult(
                payload={"error": "Unable to complete that operation right now."}
            )

    async def _dispatch(self, tool_name: str, args: BaseModel) -> ToolExecutionResult:
        # Categories
        if tool_name == "get_categories":
            assert isinstance(args, AdminGetCategoriesInput)
            if args.include_subcategories:
                category_rows = await self._catalog.get_categories_tree(
                    parent_id=args.parent_category_id
                )
                direct_ids = [
                    int(c["id"])  # type: ignore[arg-type]
                    for c in category_rows
                    if c["parent_id"] == args.parent_category_id
                ]
            else:
                cats = await self._catalog.get_categories(parent_id=args.parent_category_id)
                category_rows = [c.model_dump(mode="json") for c in cats]
                direct_ids = [c.id for c in cats]
            parent_detail = (
                await self._catalog.get_category_details(args.parent_category_id)
                if args.parent_category_id is not None
                else None
            )
            return ToolExecutionResult(
                payload={"categories": category_rows},
                state_updates={
                    "ui_view": {
                        "type": "category_list",
                        "parent_id": args.parent_category_id,
                        "parent_name": parent_detail.name if parent_detail else None,
                        "grandparent_id": parent_detail.parent_id if parent_detail else None,
                        "category_ids": direct_ids,
                        "show_all_products_button": args.parent_category_id is not None,
                    }
                },
            )

        if tool_name == "add_category":
            assert isinstance(args, AdminAddCategoryInput)
            cat = await self._catalog.add_category(
                self._auth,
                CategoryCreate(
                    name=args.category_name,
                    description=args.description,
                    parent_id=args.parent_category_id,
                ),
            )
            return ToolExecutionResult(payload={"category": cat.model_dump(mode="json")})

        if tool_name == "update_category":
            assert isinstance(args, AdminUpdateCategoryInput)
            cat = await self._catalog.update_category(
                self._auth,
                args.category_id,
                CategoryUpdate(
                    name=args.name,
                    description=args.description,
                    parent_id=args.parent_category_id,
                    clear_parent=args.clear_parent,
                ),
            )
            return ToolExecutionResult(payload={"category": cat.model_dump(mode="json")})

        if tool_name == "add_category_attribute":
            assert isinstance(args, AdminAddCategoryAttributeInput)
            attr = await self._catalog.add_category_attribute(
                self._auth,
                CategoryArgCreate(
                    category_id=args.category_id,
                    arg_name=args.arg_name,
                    data_type=args.data_type,
                    is_required=args.is_required,
                    is_filterable=args.is_filterable,
                    allowed_values=args.allowed_values,
                    unit=args.unit,
                ),
            )
            return ToolExecutionResult(payload={"attribute": attr.model_dump(mode="json")})

        if tool_name == "update_category_attribute":
            assert isinstance(args, AdminUpdateCategoryAttributeInput)
            attr = await self._catalog.update_category_attribute(
                self._auth,
                args.attribute_id,
                CategoryArgUpdate(
                    data_type=args.data_type,
                    unit=args.unit,
                    clear_unit=args.clear_unit,
                    allowed_values=args.allowed_values,
                    clear_allowed_values=args.clear_allowed_values,
                    is_required=args.is_required,
                    is_filterable=args.is_filterable,
                ),
            )
            return ToolExecutionResult(payload={"attribute": attr.model_dump(mode="json")})

        # Products & inventory
        if tool_name == "create_product":
            assert isinstance(args, AdminCreateProductInput)
            prod = await self._catalog.create_product(
                self._auth,
                ProductCreate(
                    category_id=args.category_id,
                    name=args.product_name,
                    description=args.description,
                    price=args.price,
                    inventory=args.inventory,
                    attributes=args.attributes,
                ),
            )
            return ToolExecutionResult(payload={"product": prod.model_dump(mode="json")})

        if tool_name == "update_product":
            assert isinstance(args, AdminUpdateProductInput)
            prod = await self._catalog.update_product(
                self._auth,
                args.product_id,
                ProductUpdate(
                    category_id=args.category_id,
                    name=args.name,
                    description=args.description,
                    price=args.price,
                    is_active=args.is_active,
                    attributes=args.attributes,
                ),
            )
            return ToolExecutionResult(payload={"product": prod.model_dump(mode="json")})

        if tool_name == "archive_product":
            assert isinstance(args, AdminProductIdInput)
            prod = await self._catalog.archive_product(self._auth, args.product_id)
            return ToolExecutionResult(payload={"product": prod.model_dump(mode="json")})

        if tool_name == "update_inventory":
            assert isinstance(args, AdminUpdateInventoryInput)
            prod = await self._catalog.update_inventory(
                self._auth,
                args.product_id,
                InventoryUpdate(quantity=args.quantity, operation=args.operation),
            )
            return ToolExecutionResult(payload={"product": prod.model_dump(mode="json")})

        if tool_name == "get_product":
            assert isinstance(args, AdminProductIdInput)
            prod = await self._catalog.get_product(args.product_id, actor=self._auth)
            return ToolExecutionResult(
                payload={"product": prod.model_dump(mode="json")},
                state_updates={
                    "ui_view": {
                        "type": "product_detail",
                        "product_id": prod.id,
                        "has_stock": prod.inventory > 0,
                    }
                },
            )

        if tool_name == "find_products":
            assert isinstance(args, AdminFindProductsInput)
            fetch_limit = min(50, args.limit + 1)
            raw_products = await self._catalog.find_products(
                ProductSearchFilters(
                    category_id=args.category_id,
                    min_price=args.min_price,
                    max_price=args.max_price,
                    keyword=args.keyword,
                    attributes=args.attributes,
                    in_stock_only=args.in_stock_only,
                    include_inactive=args.include_inactive,
                    sort_by=args.sort_by,
                    limit=fetch_limit,
                    offset=args.offset,
                ),
                actor=self._auth,
            )
            has_more = len(raw_products) > args.limit
            products = raw_products[: args.limit]
            summaries = [
                {
                    "rank": idx,
                    "product_id": p.id,
                    "name": p.name,
                    "price": f"{p.price:,.0f}" if p.price == int(p.price) else f"{p.price:,.2f}",
                    "inventory": p.inventory,
                    "is_active": p.is_active,
                }
                for idx, p in enumerate(products, start=1)
            ]
            serialized_products = []
            for p in products:
                dumped = p.model_dump(mode="json")
                dumped["price"] = (
                    f"{p.price:,.0f}" if p.price == int(p.price) else f"{p.price:,.2f}"
                )
                serialized_products.append(dumped)
            return ToolExecutionResult(
                payload={
                    "products": serialized_products,
                    "pagination": {
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
                },
                state_updates={
                    "product_filters": args.model_dump(
                        mode="json", exclude_none=True, exclude={"offset"}
                    ),
                    "last_product_results": summaries,
                    "last_pagination": {
                        "resource": "a_products",
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
                    "ui_view": {
                        "type": "product_list",
                        "category_id": args.category_id,
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                        "product_ids": [p.id for p in products],
                    },
                },
            )

        # Orders & customers
        if tool_name == "get_orders":
            assert isinstance(args, AdminGetOrdersInput)
            raw_orders = await self._orders.list_orders(
                self._auth,
                state=args.state,
                user_id=args.user_id,
                limit=min(50, args.limit + 1),
                offset=args.offset,
            )
            has_more = len(raw_orders) > args.limit
            orders = raw_orders[: args.limit]
            summaries = [
                {
                    "rank": idx,
                    "order_id": o.id,
                    "user_id": o.user_id,
                    "state": o.state.value,
                    "total_cost": str(o.total_cost),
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
                    "order_filters": args.model_dump(
                        mode="json", exclude_none=True, exclude={"offset"}
                    ),
                    "last_order_results": summaries,
                    "last_pagination": {
                        "resource": "a_orders",
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
                },
            )

        if tool_name == "get_order_details":
            assert isinstance(args, AdminOrderIdInput)
            order = await self._orders.get_order(self._auth, args.order_id)
            return ToolExecutionResult(payload={"order": order.model_dump(mode="json")})

        if tool_name == "change_order_status":
            assert isinstance(args, AdminChangeOrderStatusInput)
            order = await self._orders.change_order_status(
                self._auth, args.order_id, args.new_status
            )
            return ToolExecutionResult(payload={"order": order.model_dump(mode="json")})

        if tool_name == "get_customers":
            assert isinstance(args, AdminListCustomersInput)
            raw_customers = await self._auth_service.get_customers(
                self._auth,
                limit=min(50, args.limit + 1),
                offset=args.offset,
            )
            has_more = len(raw_customers) > args.limit
            customers = raw_customers[: args.limit]
            return ToolExecutionResult(
                payload={
                    "customers": [c.model_dump(mode="json") for c in customers],
                    "pagination": {
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
                },
                state_updates={
                    "last_pagination": {
                        "resource": "a_customers",
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
                },
            )

        if tool_name == "get_customer_details":
            assert isinstance(args, AdminCustomerIdInput)
            customer = await self._auth_service.get_customer_details(self._auth, args.user_id)
            return ToolExecutionResult(payload={"customer": customer.model_dump(mode="json")})

        # Payments (read-only)
        if tool_name == "get_pending_payments":
            assert isinstance(args, AdminPendingPaymentsInput)
            raw_payments = await self._payments.get_pending_payments(
                self._auth,
                limit=min(50, args.limit + 1),
                offset=args.offset,
            )
            has_more = len(raw_payments) > args.limit
            payments = raw_payments[: args.limit]
            return ToolExecutionResult(
                payload={
                    "payments": [p.model_dump(mode="json") for p in payments],
                    "pagination": {
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
                },
                state_updates={
                    "last_pagination": {
                        "resource": "a_payments",
                        "offset": args.offset,
                        "limit": args.limit,
                        "has_more": has_more,
                    },
                },
            )

        if tool_name == "get_payment_details":
            assert isinstance(args, AdminPaymentIdInput)
            payment = await self._payments.get_payment_details(self._auth, args.payment_id)
            return ToolExecutionResult(payload={"payment": payment.model_dump(mode="json")})

        # Sales report
        if tool_name == "get_sales_report":
            assert isinstance(args, AdminSalesReportInput)
            report = await self._orders.get_sales_report(
                self._auth,
                date_from=args.date_from,
                date_to=args.date_to,
            )
            return ToolExecutionResult(payload={"report": report.model_dump(mode="json")})

        # Bulk operations
        if tool_name in (
            "bulk_add_categories",
            "bulk_add_category_attributes",
            "bulk_create_products",
        ):
            if self._batch is None:
                return ToolExecutionResult(payload={"error": "Batch service is unavailable."})

            if tool_name == "bulk_add_categories":
                assert isinstance(args, AdminBulkAddCategoriesInput)
                cat_items = [
                    CategoryCreate(
                        name=it.category_name,
                        description=it.description,
                        parent_id=it.parent_category_id,
                    )
                    for it in args.items
                ]
                res = await self._batch.bulk_add_categories(self._auth, cat_items)
                return ToolExecutionResult(payload=res.to_dict())

            if tool_name == "bulk_add_category_attributes":
                assert isinstance(args, AdminBulkAddAttributesInput)
                attr_items = [
                    CategoryArgCreate(
                        category_id=it.category_id,
                        arg_name=it.arg_name,
                        data_type=it.data_type,
                        is_required=it.is_required,
                        is_filterable=it.is_filterable,
                        allowed_values=it.allowed_values,
                        unit=it.unit,
                    )
                    for it in args.items
                ]
                res = await self._batch.bulk_add_attributes(self._auth, attr_items)
                return ToolExecutionResult(payload=res.to_dict())

            if tool_name == "bulk_create_products":
                assert isinstance(args, AdminBulkCreateProductsInput)
                prod_items = [
                    ProductCreate(
                        category_id=it.category_id,
                        name=it.product_name,
                        description=it.description,
                        price=it.price,
                        inventory=it.inventory,
                        attributes=it.attributes,
                    )
                    for it in args.items
                ]
                res = await self._batch.bulk_create_products(self._auth, prod_items)
                return ToolExecutionResult(payload=res.to_dict())

        # CSV Export
        if tool_name == "export_csv":
            assert isinstance(args, AdminExportCsvInput)
            if self._batch is None or self._on_send_document is None:
                return ToolExecutionResult(
                    payload={"error": "CSV export delivery is unavailable right now."}
                )
            if args.table == "categories":
                data = await self._batch.export_categories_csv(self._auth)
                filename = "categories.csv"
            elif args.table == "attrs":
                data = await self._batch.export_attributes_csv(self._auth)
                filename = "category_attributes.csv"
            else:
                data = await self._batch.export_products_csv(self._auth)
                filename = "products.csv"
            await self._on_send_document(filename, data)
            return ToolExecutionResult(
                payload={"exported": True, "table": args.table, "filename": filename}
            )

        if tool_name == "request_csv_import":
            assert isinstance(args, AdminRequestCsvImportInput)
            if self._on_prompt_csv_import is not None:
                await self._on_prompt_csv_import(args.table)
            return ToolExecutionResult(
                payload={
                    "buttons_shown": True,
                    "table": args.table,
                    "note": (
                        "Inline CSV import buttons have been sent. Tell the admin to tap the "
                        "button and then upload their .csv file (no caption needed)."
                    ),
                }
            )

        # Support tickets
        if tool_name in (
            "get_tickets",
            "get_ticket_details",
            "assign_ticket",
            "resolve_ticket",
        ):
            if self._tickets is None:
                return ToolExecutionResult(payload={"error": "Ticket service is unavailable."})

            if tool_name == "get_tickets":
                assert isinstance(args, AdminGetTicketsInput)
                raw_tickets = await self._tickets.get_tickets(
                    self._auth,
                    status=args.status,
                    limit=min(50, args.limit + 1),
                    offset=args.offset,
                )
                has_more = len(raw_tickets) > args.limit
                tickets = raw_tickets[: args.limit]
                return ToolExecutionResult(
                    payload={
                        "tickets": [t.model_dump(mode="json") for t in tickets],
                        "pagination": {
                            "offset": args.offset,
                            "limit": args.limit,
                            "has_more": has_more,
                        },
                    }
                )

            if tool_name == "get_ticket_details":
                assert isinstance(args, AdminTicketIdInput)
                ticket = await self._tickets.get_ticket_details(self._auth, args.ticket_id)
                return ToolExecutionResult(payload={"ticket": ticket.model_dump(mode="json")})

            if tool_name == "assign_ticket":
                assert isinstance(args, AdminTicketIdInput)
                ticket = await self._tickets.assign_ticket(self._auth, args.ticket_id)
                return ToolExecutionResult(payload={"ticket": ticket.model_dump(mode="json")})

            if tool_name == "resolve_ticket":
                assert isinstance(args, AdminTicketIdInput)
                ticket = await self._tickets.resolve_ticket(self._auth, args.ticket_id)
                return ToolExecutionResult(payload={"ticket": ticket.model_dump(mode="json")})

        # Store settings (owner only)
        if tool_name == "set_card":
            assert isinstance(args, AdminSetCardInput)
            if self._store is None:
                return ToolExecutionResult(
                    payload={"error": "Store settings service is not available."}
                )
            updated = await self._store.update_payment_info(
                self._auth,
                StorePaymentInfoUpdate(
                    store_name=args.store_name,
                    card_number=args.card_number,
                    card_holder_name=args.card_holder_name,
                    bank_name=args.bank_name,
                    iban=args.iban,
                    payment_instructions=args.payment_instructions,
                ),
            )
            return ToolExecutionResult(
                payload={
                    "message": "Store payment info updated successfully.",
                    "store_settings": updated.model_dump(mode="json"),
                }
            )

        return ToolExecutionResult(payload={"error": f"Unhandled tool '{tool_name}'."})
