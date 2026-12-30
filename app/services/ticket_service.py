import logging

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.core.permissions import Permission
from app.models.enums import TicketStatus
from app.models.ticket import Ticket
from app.repositories.order_repository import OrderRepository
from app.repositories.ticket_repository import TicketRepository
from app.schemas.ticket import TicketCreate, TicketDetailRead
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService

logger = logging.getLogger(__name__)


def _to_detail(ticket: Ticket) -> TicketDetailRead:
    return TicketDetailRead(
        id=ticket.id,
        user_id=ticket.user_id,
        assigned_admin_id=ticket.assigned_admin_id,
        order_id=ticket.order_id,
        status=ticket.status,
        reason=ticket.reason,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        customer_telegram_id=ticket.customer.telegram_id,
        customer_username=ticket.customer.username,
        customer_firstname=ticket.customer.firstname,
        customer_phone=ticket.customer.phone_number,
        assigned_admin_telegram_id=(
            ticket.assigned_admin.telegram_id if ticket.assigned_admin else None
        ),
        assigned_admin_username=(
            ticket.assigned_admin.username if ticket.assigned_admin else None
        ),
        order_state=ticket.order.state if ticket.order else None,
        order_total_cost=ticket.order.total_cost if ticket.order else None,
    )


class TicketService:
    """Human-in-the-loop support ticket workflow."""

    def __init__(
        self,
        ticket_repository: TicketRepository,
        order_repository: OrderRepository,
    ) -> None:
        self._tickets = ticket_repository
        self._orders = order_repository

    async def create_ticket(self, actor: AuthContext, payload: TicketCreate) -> TicketDetailRead:
        """Create a support ticket strictly for the authenticated customer."""
        AuthService.authorize(actor, Permission.CREATE_TICKET)

        if payload.order_id is not None:
            order = await self._orders.get_by_id(payload.order_id)
            if order is None:
                raise NotFoundError(f"Order {payload.order_id} not found.")
            if order.user_id != actor.user_id:
                raise AuthorizationError("You can only link tickets to your own orders.")

        ticket = await self._tickets.create(
            user_id=actor.user_id,
            reason=payload.reason,
            order_id=payload.order_id,
        )
        logger.info(
            "Support ticket created",
            extra={
                "ticket_id": ticket.id,
                "user_id": actor.user_id,
                "order_id": payload.order_id,
            },
        )
        return _to_detail(ticket)

    async def get_tickets(
        self,
        actor: AuthContext,
        *,
        status: TicketStatus | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[TicketDetailRead]:
        """List support tickets for authorized staff with pagination."""
        AuthService.authorize(actor, Permission.VIEW_TICKETS)
        safe_limit = max(1, min(limit, 50))
        safe_offset = max(0, offset)
        tickets = await self._tickets.list_tickets(
            status=status,
            limit=safe_limit,
            offset=safe_offset,
        )
        return [_to_detail(t) for t in tickets]

    async def get_ticket_details(self, actor: AuthContext, ticket_id: int) -> TicketDetailRead:
        """Return ticket details (own ticket for customer, or any ticket for staff)."""
        ticket = await self._tickets.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket {ticket_id} not found.")
        if ticket.user_id != actor.user_id:
            AuthService.authorize(actor, Permission.VIEW_TICKETS)
        return _to_detail(ticket)

    async def assign_ticket(self, actor: AuthContext, ticket_id: int) -> TicketDetailRead:
        """Assign an open ticket to the authenticated staff member."""
        AuthService.authorize(actor, Permission.MANAGE_TICKETS)
        ticket = await self._tickets.get_by_id(ticket_id, for_update=True)
        if ticket is None:
            raise NotFoundError(f"Ticket {ticket_id} not found.")
        if ticket.status == TicketStatus.RESOLVED:
            raise ConflictError(f"Ticket #{ticket.id} is already resolved.")

        ticket.assigned_admin_id = actor.user_id
        ticket.status = TicketStatus.ASSIGNED
        saved = await self._tickets.save(ticket)
        logger.info(
            "Support ticket assigned",
            extra={"ticket_id": saved.id, "admin_telegram_id": actor.telegram_id},
        )
        return _to_detail(saved)

    async def resolve_ticket(self, actor: AuthContext, ticket_id: int) -> TicketDetailRead:
        """Mark a ticket resolved (records resolver if unassigned)."""
        AuthService.authorize(actor, Permission.MANAGE_TICKETS)
        ticket = await self._tickets.get_by_id(ticket_id, for_update=True)
        if ticket is None:
            raise NotFoundError(f"Ticket {ticket_id} not found.")
        if ticket.status == TicketStatus.RESOLVED:
            raise ConflictError(f"Ticket #{ticket.id} is already resolved.")

        if ticket.assigned_admin_id is None:
            ticket.assigned_admin_id = actor.user_id
        ticket.status = TicketStatus.RESOLVED
        saved = await self._tickets.save(ticket)
        logger.info(
            "Support ticket resolved",
            extra={"ticket_id": saved.id, "admin_telegram_id": actor.telegram_id},
        )
        return _to_detail(saved)
