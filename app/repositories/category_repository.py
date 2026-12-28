from collections import deque

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalog import Category, CategoryArgsKeys
from app.models.enums import CategoryArgDataType


class CategoryRepository:
    """Async SQLAlchemy repository for categories and dynamic attribute definitions."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, category_id: int) -> Category | None:
        result = await self._session.execute(select(Category).where(Category.id == category_id))
        return result.scalar_one_or_none()

    async def list_categories(self, parent_id: int | None = None) -> list[Category]:
        stmt = select(Category).where(Category.parent_id == parent_id).order_by(Category.name.asc())
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_all(self) -> list[Category]:
        result = await self._session.execute(select(Category).order_by(Category.name.asc()))
        return list(result.scalars().all())

    async def get_descendant_ids(self, root_id: int) -> list[int]:
        """Return ``root_id`` plus all descendant category IDs (cycle-safe BFS)."""
        rows = (await self._session.execute(select(Category.id, Category.parent_id))).all()
        children_map: dict[int | None, list[int]] = {}
        for cid, pid in rows:
            children_map.setdefault(pid, []).append(cid)

        visited: set[int] = set()
        queue: deque[int] = deque([root_id])
        ordered: list[int] = []
        while queue:
            current = queue.popleft()
            if current in visited:
                continue
            visited.add(current)
            ordered.append(current)
            for child_id in children_map.get(current, []):
                if child_id not in visited:
                    queue.append(child_id)
        return ordered

    async def create(
        self,
        *,
        name: str,
        description: str = "",
        parent_id: int | None = None,
    ) -> Category:
        category = Category(name=name, description=description, parent_id=parent_id)
        self._session.add(category)
        await self._session.flush()
        await self._session.refresh(category)
        return category

    async def save(self, category: Category) -> Category:
        await self._session.flush()
        await self._session.refresh(category)
        return category

    # --- CategoryArgsKeys ---

    async def get_attribute_by_id(self, attribute_id: int) -> CategoryArgsKeys | None:
        result = await self._session.execute(
            select(CategoryArgsKeys).where(CategoryArgsKeys.id == attribute_id)
        )
        return result.scalar_one_or_none()

    async def get_attribute_by_name(
        self, category_id: int, arg_name: str
    ) -> CategoryArgsKeys | None:
        result = await self._session.execute(
            select(CategoryArgsKeys).where(
                CategoryArgsKeys.category_id == category_id,
                CategoryArgsKeys.arg_name == arg_name,
            )
        )
        return result.scalar_one_or_none()

    async def list_attributes(self, category_id: int) -> list[CategoryArgsKeys]:
        stmt = (
            select(CategoryArgsKeys)
            .where(CategoryArgsKeys.category_id == category_id)
            .order_by(CategoryArgsKeys.arg_name.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_attributes_by_name(
        self,
        arg_name: str,
        *,
        category_ids: list[int] | None = None,
    ) -> list[CategoryArgsKeys]:
        stmt = select(CategoryArgsKeys).where(CategoryArgsKeys.arg_name == arg_name)
        if category_ids is not None:
            stmt = stmt.where(CategoryArgsKeys.category_id.in_(category_ids))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create_attribute(
        self,
        *,
        category_id: int,
        arg_name: str,
        data_type: CategoryArgDataType,
        unit: str | None = None,
        allowed_values: list[str] | None = None,
        is_required: bool = False,
        is_filterable: bool = False,
    ) -> CategoryArgsKeys:
        attr = CategoryArgsKeys(
            category_id=category_id,
            arg_name=arg_name,
            data_type=data_type,
            unit=unit,
            allowed_values=allowed_values,
            is_required=is_required,
            is_filterable=is_filterable,
        )
        self._session.add(attr)
        await self._session.flush()
        await self._session.refresh(attr)
        return attr

    async def save_attribute(self, attr: CategoryArgsKeys) -> CategoryArgsKeys:
        await self._session.flush()
        await self._session.refresh(attr)
        return attr
