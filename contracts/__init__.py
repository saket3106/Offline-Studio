"""Bridge contracts: the single source of truth for frontend <-> backend calls and events (see contracts.bridge)."""
from .bridge import METHODS, EVENTS, METHOD_BY_NAME, EVENT_BY_TYPE  # noqa: F401
from .validate import ContractError, check_call, check_event, checked  # noqa: F401
