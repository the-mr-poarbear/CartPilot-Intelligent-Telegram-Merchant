from decimal import Decimal

from app.schemas.catalog import CategoryCreate, ProductCreate
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.tools.customer.registry import CUSTOMER_TOOL_SCHEMAS, CustomerToolExecutor


async def test_customer_tools_never_expose_admin_or_identity_fields() -> None:
    forbidden_tools = {
        "create_product",
        "update_product",
        "archive_product",
        "approve_payment",
        "reject_payment",
        "add_admin",
        "remove_admin",
        "run_sql",
    }
    assert forbidden_tools.isdisjoint(CUSTOMER_TOOL_SCHEMAS.keys())

    for name, schema in CUSTOMER_TOOL_SCHEMAS.items():
        props = set(schema.model_json_schema().get("properties", {}).keys())
        assert "user_id" not in props, f"{name} must not accept user_id"
        assert "telegram_id" not in props, f"{name} must not accept telegram_id"
        assert "role" not in props, f"{name} must not accept role"
        assert "price" not in props, f"{name} must not accept price"
        assert "total_cost" not in props, f"{name} must not accept total_cost"


async def test_customer_tool_executor_blocks_admin_tools_and_places_orders(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
) -> None:
    await auth_service.ensure_owner_exists(300001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=300001, firstname="Owner")
    customer = await auth_service.authenticate_telegram_user(telegram_id=300002, firstname="Reza")

    cat = await catalog_service.add_category(owner, CategoryCreate(name="Peripherals"))
    product = await catalog_service.create_product(
        owner,
        ProductCreate(
            category_id=cat.id,
            name="Mech Keyboard",
            price=Decimal("3200000"),
            inventory=4,
        ),
    )

    executor = CustomerToolExecutor(
        auth=customer,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
    )

    # Admin tool blocked
    blocked = await executor.execute("archive_product", {"product_id": product.id})
    assert "not available" in blocked.payload["error"]

    # Search populates structured state updates
    search = await executor.execute("find_products", {"keyword": "mech"})
    assert len(search.payload["products"]) == 1
    assert search.state_updates["last_search_results"][0]["product_id"] == product.id

    # Place order computes backend total strictly from DB
    placed = await executor.execute(
        "place_order",
        {
            "items": [{"product_id": product.id, "quantity": 2}],
            "address": "Tehran, Vanak Sq.",
            "phone_number": "+989123334455",
        },
    )
    assert Decimal(placed.payload["order"]["total_cost"]) == Decimal("6400000.00")
    assert placed.state_updates["active_order_id"] == placed.payload["order"]["id"]
