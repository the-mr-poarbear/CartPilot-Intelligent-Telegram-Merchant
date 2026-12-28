from decimal import Decimal

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.catalog import Product, ProductMedia, ProductsArgs
from app.schemas.catalog import ProductSortBy


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class ProductRepository:
    """Async SQLAlchemy repository for products, dynamic attributes, media, and search."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _with_relations():  # type: ignore[no-untyped-def]
        return (
            selectinload(Product.category),
            selectinload(Product.attributes).selectinload(ProductsArgs.attribute_key),
            selectinload(Product.media_items),
        )

    async def get_by_id(self, product_id: int, *, for_update: bool = False) -> Product | None:
        stmt = select(Product).where(Product.id == product_id).options(*self._with_relations())
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        category_id: int,
        name: str,
        description: str,
        price: Decimal,
        inventory: int,
        attributes: dict[int, str],
    ) -> Product:
        product = Product(
            category_id=category_id,
            name=name,
            description=description,
            price=price,
            inventory=inventory,
            is_active=True,
        )
        self._session.add(product)
        await self._session.flush()

        for arg_id, arg_value in attributes.items():
            self._session.add(
                ProductsArgs(product_id=product.id, arg_id=arg_id, arg_value=arg_value)
            )
        await self._session.flush()

        loaded = await self.get_by_id(product.id)
        assert loaded is not None
        return loaded

    async def upsert_attributes(self, product: Product, attributes: dict[int, str]) -> None:
        existing_by_arg_id = {attr.arg_id: attr for attr in product.attributes}
        for arg_id, arg_value in attributes.items():
            current = existing_by_arg_id.get(arg_id)
            if current is not None:
                current.arg_value = arg_value
            else:
                self._session.add(
                    ProductsArgs(product_id=product.id, arg_id=arg_id, arg_value=arg_value)
                )
        await self._session.flush()

    async def clear_attributes(self, product: Product) -> None:
        product.attributes.clear()
        await self._session.flush()

    async def save(self, product: Product) -> Product:
        await self._session.flush()
        self._session.expire(product, ["category", "attributes", "media_items"])
        loaded = await self.get_by_id(product.id)
        assert loaded is not None
        return loaded

    async def add_media(
        self, *, product_id: int, media: str, media_type: str = "photo"
    ) -> ProductMedia:
        item = ProductMedia(product_id=product_id, media=media, media_type=media_type)
        self._session.add(item)
        await self._session.flush()
        await self._session.refresh(item)
        return item

    async def get_media_by_id(self, media_id: int) -> ProductMedia | None:
        result = await self._session.execute(
            select(ProductMedia).where(ProductMedia.id == media_id)
        )
        return result.scalar_one_or_none()

    async def delete_media(self, media_item: ProductMedia) -> None:
        await self._session.delete(media_item)
        await self._session.flush()

    async def find_products(
        self,
        *,
        category_ids: list[int] | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        keyword: str | None = None,
        attribute_filters: list[tuple[list[int], list[str]]] | None = None,
        in_stock_only: bool = False,
        include_inactive: bool = False,
        sort_by: ProductSortBy = ProductSortBy.NEWEST,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Product]:
        """Structured PostgreSQL/SQLite product query with dynamic attribute filters."""
        stmt = select(Product).options(*self._with_relations())

        if not include_inactive:
            stmt = stmt.where(Product.is_active.is_(True))
        if category_ids is not None:
            stmt = stmt.where(Product.category_id.in_(category_ids))
        if min_price is not None:
            stmt = stmt.where(Product.price >= min_price)
        if max_price is not None:
            stmt = stmt.where(Product.price <= max_price)
        if in_stock_only:
            stmt = stmt.where(Product.inventory > 0)
        if keyword:
            pattern = f"%{_escape_like(keyword)}%"
            stmt = stmt.where(
                or_(
                    Product.name.ilike(pattern, escape="\\"),
                    Product.description.ilike(pattern, escape="\\"),
                )
            )
        if attribute_filters:
            for arg_ids, accepted_values in attribute_filters:
                stmt = stmt.where(
                    exists().where(
                        ProductsArgs.product_id == Product.id,
                        ProductsArgs.arg_id.in_(arg_ids),
                        ProductsArgs.arg_value.in_(accepted_values),
                    )
                )

        if sort_by == ProductSortBy.PRICE_ASC:
            stmt = stmt.order_by(Product.price.asc(), Product.id.asc())
        elif sort_by == ProductSortBy.PRICE_DESC:
            stmt = stmt.order_by(Product.price.desc(), Product.id.desc())
        elif sort_by == ProductSortBy.NAME_ASC:
            stmt = stmt.order_by(Product.name.asc(), Product.id.asc())
        else:
            stmt = stmt.order_by(Product.created_at.desc(), Product.id.desc())

        stmt = stmt.limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return list(result.scalars().unique().all())
