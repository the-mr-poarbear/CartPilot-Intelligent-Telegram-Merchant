from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationError, ConflictError
from app.models.enums import TicketStatus, UserRole
from app.repositories.category_repository import CategoryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.ticket_repository import TicketRepository
from app.repositories.user_repository import UserRepository
from app.schemas.catalog import CategoryCreate, ProductCreate
from app.schemas.order import OrderCreate, OrderItemInput
from app.schemas.ticket import TicketCreate
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.ticket_service import TicketService


async def test_ticket_lifecycle_and_permissions(db_session: AsyncSession) -> None:
    auth_s = AuthService(UserRepository(db_session))
    order_repo = OrderRepository(db_session)
    cat_s = CatalogService(CategoryRepository(db_session), ProductRepository(db_session))
    order_s = OrderService(order_repo, ProductRepository(db_session))
    ticket_s = TicketService(TicketRepository(db_session), order_repo)

    await auth_s.ensure_owner_exists(610001)
    owner = await auth_s.authenticate_telegram_user(telegram_id=610001, firstname="Owner")
    await auth_s.add_admin(owner, target_telegram_id=610002, role=UserRole.SUPPORT)
    support = await auth_s.authenticate_telegram_user(telegram_id=610002, firstname="Sup")
    alice = await auth_s.authenticate_telegram_user(telegram_id=610003, firstname="Alice")
    bob = await auth_s.authenticate_telegram_user(telegram_id=610004, firstname="Bob")

    cat = await cat_s.add_category(owner, CategoryCreate(name="Audio"))
    prod = await cat_s.create_product(
        owner,
        ProductCreate(category_id=cat.id, name="Buds", price=Decimal("1000000"), inventory=5),
    )
    order = await order_s.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=prod.id, quantity=1)],
            address="Tehran, St. 1",
            phone_number="+989120001111",
        ),
    )

    # Bob cannot link a ticket to Alice's order
    with pytest.raises(AuthorizationError):
        await ticket_s.create_ticket(bob, TicketCreate(reason="Fake dispute", order_id=order.id))

    # Alice creates ticket linked to her order
    ticket = await ticket_s.create_ticket(
        alice,
        TicketCreate(reason="Need urgent shipping update", order_id=order.id),
    )
    assert ticket.status == TicketStatus.OPEN
    assert ticket.order_id == order.id
    assert ticket.order_total_cost == Decimal("1000000.00")

    # Bob cannot view Alice's ticket; Alice can view her own
    with pytest.raises(AuthorizationError):
        await ticket_s.get_ticket_details(bob, ticket.id)
    assert (await ticket_s.get_ticket_details(alice, ticket.id)).id == ticket.id

    # Customer cannot list, assign, or resolve tickets
    with pytest.raises(AuthorizationError):
        await ticket_s.get_tickets(alice)
    with pytest.raises(AuthorizationError):
        await ticket_s.assign_ticket(alice, ticket.id)
    with pytest.raises(AuthorizationError):
        await ticket_s.resolve_ticket(alice, ticket.id)

    # Support assigns and resolves ticket
    assigned = await ticket_s.assign_ticket(support, ticket.id)
    assert assigned.status == TicketStatus.ASSIGNED
    assert assigned.assigned_admin_id == support.user_id

    resolved = await ticket_s.resolve_ticket(support, ticket.id)
    assert resolved.status == TicketStatus.RESOLVED

    # Double-resolve blocked
    with pytest.raises(ConflictError):
        await ticket_s.resolve_ticket(support, ticket.id)
