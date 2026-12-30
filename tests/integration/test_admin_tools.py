from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission
from app.models.enums import UserRole
from app.repositories.store_repository import StoreSettingsRepository
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.store_service import StoreService
from app.tools.admin.registry import ADMIN_TOOL_MAP, AdminToolExecutor, build_admin_tool_specs


async def test_forbidden_high_risk_tools_never_exist() -> None:
    forbidden = {
        "approve_payment",
        "reject_payment",
        "add_admin",
        "remove_admin",
        "run_sql",
        "execute_sql",
    }
    assert forbidden.isdisjoint(ADMIN_TOOL_MAP.keys())
    assert ADMIN_TOOL_MAP["set_card"].required_permission == Permission.MANAGE_ADMINS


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


async def test_set_card_tool_owner_only(
    db_session: AsyncSession,
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
) -> None:
    store_service = StoreService(StoreSettingsRepository(db_session))
    await auth_service.ensure_owner_exists(520001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=520001, firstname="Owner")
    await auth_service.add_admin(owner, target_telegram_id=520002, role=UserRole.ADMIN)
    admin = await auth_service.authenticate_telegram_user(telegram_id=520002, firstname="Admin")
    await auth_service.add_admin(owner, target_telegram_id=520003, role=UserRole.SUPPORT)
    support = await auth_service.authenticate_telegram_user(telegram_id=520003, firstname="Sup")
    customer = await auth_service.authenticate_telegram_user(telegram_id=520004, firstname="Cust")

    assert "set_card" in {t["function"]["name"] for t in build_admin_tool_specs(owner)}
    for non_owner in (admin, support, customer):
        assert "set_card" not in {t["function"]["name"] for t in build_admin_tool_specs(non_owner)}

    # Admin blocked even via direct executor call
    admin_exec = AdminToolExecutor(
        auth=admin,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
        payment_service=payment_service,
        store_service=store_service,
    )
    denied = await admin_exec.execute(
        "set_card",
        {"card_number": "6037997123456789", "card_holder_name": "Evil Admin"},
    )
    assert "do not have permission" in denied.payload["error"]

    # Owner succeeds
    owner_exec = AdminToolExecutor(
        auth=owner,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
        payment_service=payment_service,
        store_service=store_service,
    )
    res = await owner_exec.execute(
        "set_card",
        {
            "card_number": "6037997123456789",
            "card_holder_name": "Ali Rezaei",
            "bank_name": "Melli",
            "iban": "IR120170000000123456789012",
            "payment_instructions": "Send receipt after transfer.",
        },
    )
    assert res.payload["store_settings"]["card_number"] == "6037997123456789"
    assert res.payload["store_settings"]["bank_name"] == "Melli"
