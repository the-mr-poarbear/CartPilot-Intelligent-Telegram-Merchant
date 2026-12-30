from app.core.permissions import STAFF_ROLES
from app.models.enums import UserRole
from app.schemas.user import AuthContext

# Staff-only chat mode preference (customers are NEVER allowed into admin mode).
staff_chat_modes: dict[int, str] = {}

# Owner-only live LangGraph node trace toggle (/dev, /dadev).
dev_mode_users: set[int] = set()


def get_effective_chat_mode(auth: AuthContext) -> str:
    """Resolve active chat mode strictly from DB role (staff may opt down to customer mode)."""
    if auth.role not in STAFF_ROLES:
        return "customer"
    return staff_chat_modes.get(auth.telegram_id, "admin")


def is_dev_mode_enabled(auth: AuthContext) -> bool:
    """Return True only when an active OWNER has enabled dev trace mode."""
    return auth.is_active and auth.role == UserRole.OWNER and auth.telegram_id in dev_mode_users


def set_dev_mode(auth: AuthContext, enabled: bool) -> bool:
    """Enable or disable dev mode for an active OWNER. Returns False if unauthorized."""
    if not (auth.is_active and auth.role == UserRole.OWNER):
        return False
    if enabled:
        dev_mode_users.add(auth.telegram_id)
    else:
        dev_mode_users.discard(auth.telegram_id)
    return True
