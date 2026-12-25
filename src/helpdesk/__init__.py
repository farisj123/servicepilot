"""AI IT Helpdesk Assistant — explainable ticket triage."""

from .classifier import TicketResult, classify_ticket

__all__ = ["TicketResult", "classify_ticket"]
__version__ = "0.1.0"
