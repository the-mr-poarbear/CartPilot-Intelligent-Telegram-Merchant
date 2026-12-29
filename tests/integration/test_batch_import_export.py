import csv
import io
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationError
from app.models.enums import CategoryArgDataType
from app.repositories.category_repository import CategoryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.user_repository import UserRepository
from app.schemas.catalog import CategoryArgCreate, CategoryCreate, ProductCreate
from app.services.auth_service import AuthService
from app.services.batch_import_service import BatchImportExportService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.tools.admin.registry import AdminToolExecutor


def _make_batch(
    db_session: AsyncSession,
) -> tuple[AuthService, CatalogService, BatchImportExportService]:
    auth_s = AuthService(UserRepository(db_session))
    cat_repo = CategoryRepository(db_session)
    prod_repo = ProductRepository(db_session)
    cat_s = CatalogService(cat_repo, prod_repo)
    batch_s = BatchImportExportService(cat_s, cat_repo, prod_repo)
    return auth_s, cat_s, batch_s


async def test_csv_round_trip_export_edit_reimport_with_dynamic_attrs(
    db_session: AsyncSession,
) -> None:
    auth_s, cat_s, batch_s = _make_batch(db_session)
    await auth_s.ensure_owner_exists(710001)
    owner = await auth_s.authenticate_telegram_user(telegram_id=710001, firstname="Owner")
    customer = await auth_s.authenticate_telegram_user(telegram_id=710002, firstname="Cust")

    # Customers cannot export or import
    with pytest.raises(AuthorizationError):
        await batch_s.export_products_csv(customer)
    with pytest.raises(AuthorizationError):
        await batch_s.import_categories_csv(customer, b"id,name\n,Hack\n")

    # Seed category, dynamic attribute, and product (with Persian text)
    cat = await cat_s.add_category(owner, CategoryCreate(name="هدفون"))
    await cat_s.add_category_attribute(
        owner,
        CategoryArgCreate(
            category_id=cat.id,
            arg_name="color",
            data_type=CategoryArgDataType.STRING,
            allowed_values=["black", "white"],
            is_required=True,
        ),
    )
    prod = await cat_s.create_product(
        owner,
        ProductCreate(
            category_id=cat.id,
            name="Pilot Buds",
            description="هدفون بی‌سیم",
            price=Decimal("2500000"),
            inventory=10,
            attributes={"color": "black"},
        ),
    )

    # Export products CSV (UTF-8-SIG with BOM for Excel)
    exported = await batch_s.export_products_csv(owner)
    assert exported.startswith(b"\xef\xbb\xbf")

    rows = list(csv.DictReader(io.StringIO(exported.decode("utf-8-sig"))))
    assert len(rows) == 1
    assert rows[0]["name"] == "Pilot Buds"
    assert rows[0]["attr:color"] == "black"

    # Edit existing row + append 1 valid new row + append 1 invalid row (partial success!)
    buf = io.StringIO()
    fieldnames = list(rows[0].keys())
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()

    edited = dict(rows[0])
    edited["price"] = "2750000"
    edited["inventory"] = "25"
    edited["attr:color"] = "white"
    writer.writerow(edited)

    writer.writerow(
        {
            "id": "",
            "category_id": str(cat.id),
            "name": "Pilot Pro",
            "description": "مدل جدید",
            "price": "3900000",
            "inventory": "8",
            "is_active": "true",
            "attr:color": "black",
        }
    )
    writer.writerow(
        {
            "id": "",
            "category_id": str(cat.id),
            "name": "Bad Color Item",
            "description": "",
            "price": "1000000",
            "inventory": "5",
            "is_active": "true",
            "attr:color": "purple",  # invalid allowed_value
        }
    )

    result = await batch_s.import_products_csv(owner, buf.getvalue().encode("utf-8-sig"))
    assert result.updated == 1
    assert result.created == 1
    assert len(result.errors) == 1
    assert result.errors[0].row == 4
    assert "Allowed values" in result.errors[0].message

    updated_prod = await cat_s.get_product(prod.id, actor=owner)
    assert updated_prod.price == Decimal("2750000.00")
    assert updated_prod.inventory == 25
    assert updated_prod.attributes[0].arg_value == "white"


async def test_admin_agent_bulk_create_products_tool_partial_success(
    db_session: AsyncSession,
) -> None:
    auth_s, cat_s, batch_s = _make_batch(db_session)
    await auth_s.ensure_owner_exists(720001)
    owner = await auth_s.authenticate_telegram_user(telegram_id=720001, firstname="Owner")
    cat = await cat_s.add_category(owner, CategoryCreate(name="Audio"))

    executor = AdminToolExecutor(
        auth=owner,
        auth_service=auth_s,
        catalog_service=cat_s,
        order_service=OrderService(OrderRepository(db_session), ProductRepository(db_session)),
        payment_service=PaymentService(PaymentRepository(db_session), OrderRepository(db_session)),
        batch_service=batch_s,
    )

    res = await executor.execute(
        "bulk_create_products",
        {
            "items": [
                {
                    "category_id": cat.id,
                    "product_name": "Item One",
                    "price": "100000",
                    "inventory": 5,
                },
                {
                    "category_id": 99999,  # missing category
                    "product_name": "Bad Item",
                    "price": "100000",
                    "inventory": 5,
                },
                {
                    "category_id": cat.id,
                    "product_name": "Item Two",
                    "price": "200000",
                    "inventory": 3,
                },
            ]
        },
    )
    assert res.payload["created"] == 2
    assert res.payload["failed"] == 1
    assert res.payload["errors"][0]["row"] == 2


async def test_export_csv_tool_and_plain_large_price_formatting(
    db_session: AsyncSession,
) -> None:
    auth_s, cat_s, batch_s = _make_batch(db_session)
    await auth_s.ensure_owner_exists(730001)
    owner = await auth_s.authenticate_telegram_user(telegram_id=730001, firstname="Owner")
    cat = await cat_s.add_category(owner, CategoryCreate(name="Laptops"))
    await cat_s.create_product(
        owner,
        ProductCreate(
            category_id=cat.id,
            name="لپتاپ ایسوز",
            price=Decimal("200000000.00"),
            inventory=3,
        ),
    )

    sent_docs: list[tuple[str, bytes]] = []

    async def _capture_doc(filename: str, data: bytes) -> None:
        sent_docs.append((filename, data))

    executor = AdminToolExecutor(
        auth=owner,
        auth_service=auth_s,
        catalog_service=cat_s,
        order_service=OrderService(OrderRepository(db_session), ProductRepository(db_session)),
        payment_service=PaymentService(PaymentRepository(db_session), OrderRepository(db_session)),
        batch_service=batch_s,
        on_send_document=_capture_doc,
    )

    exported = await executor.execute("export_csv", {"table": "products"})
    assert exported.payload["exported"] is True
    assert len(sent_docs) == 1
    filename, raw_bytes = sent_docs[0]
    assert filename == "products.csv"
    csv_text = raw_bytes.decode("utf-8-sig")
    assert "200000000" in csv_text
    assert "2e+" not in csv_text.lower()

    found = await executor.execute("find_products", {})
    assert found.payload["products"][0]["price"] == "200,000,000"
