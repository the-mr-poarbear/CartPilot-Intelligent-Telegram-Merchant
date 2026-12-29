from decimal import Decimal

from app.models.enums import UserRole
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.tools.admin.registry import ADMIN_TOOL_MAP, AdminToolExecutor, build_admin_tool_specs


async def test_forbidden_high_risk_tools_never_exist() -> None:
    forbidden = {
        "approve_payment",
        "reject_payment",
        "add_admin",
        "remove_admin",
        "set_card",
        "update_payment_info",
        "run_sql",
        "execute_sql",
    }
    assert forbidden.isdisjoint(ADMIN_TOOL_MAP.keys())


async def test_role_scoped_admin_tools_and_execution(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
) -> None:
    await auth_service.ensure_owner_exists(510001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=510001, firstname="Owner")
    await auth_service.add_admin(owner, target_telegram_id=510002, role=UserRole.SUPPORT)
    support = await auth_service.authenticate_telegram_user(telegram_id=510002, firstname="Sup")
    customer = await auth_service.authenticate_telegram_user(telegram_id=510003, firstname="Cust")

    # Customer gets NO mutating admin tools in specs
    customer_tool_names = {t["function"]["name"] for t in build_admin_tool_specs(customer)}
    assert "create_product" not in customer_tool_names
    assert "update_inventory" not in customer_tool_names
    assert "get_orders" not in customer_tool_names
    assert "get_pending_payments" not in customer_tool_names
    assert "get_sales_report" not in customer_tool_names

    # Support gets read-only orders/customers, NOT products/payments/reports
    support_tool_names = {t["function"]["name"] for t in build_admin_tool_specs(support)}
    assert "get_orders" in support_tool_names
    assert "get_customers" in support_tool_names
    assert "create_product" not in support_tool_names
    assert "update_inventory" not in support_tool_names
    assert "get_pending_payments" not in support_tool_names
    assert "get_sales_report" not in support_tool_names

    # Defense in depth: even calling directly via executor fails for support
    support_exec = AdminToolExecutor(
        auth=support,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
        payment_service=payment_service,
    )
    denied = await support_exec.execute(
        "add_category", {"category_name": "Unauthorized Category"}
    )
    assert "do not have permission" in denied.payload["error"]

    # Owner creates category, product, and updates inventory via AdminToolExecutor
    owner_exec = AdminToolExecutor(
        auth=owner,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
        payment_service=payment_service,
    )
    cat_res = await owner_exec.execute("add_category", {"category_name": "Gaming Accessories"})
    cat_id = cat_res.payload["category"]["id"]

    prod_res = await owner_exec.execute(
        "create_product",
        {
            "category_id": cat_id,
            "product_name": "Wireless Gaming Headset",
            "price": "2500000",
            "inventory": 50,
        },
    )
    prod_id = prod_res.payload["product"]["id"]
    assert Decimal(prod_res.payload["product"]["price"]) == Decimal("2500000.00")

    inv_res = await owner_exec.execute(
        "update_inventory",
        {"product_id": prod_id, "quantity": 10, "operation": "increase"},
    )
    assert inv_res.payload["product"]["inventory"] == 60
