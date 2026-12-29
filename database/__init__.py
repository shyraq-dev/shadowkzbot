"""
ShadowKZ Bot - Database package exports
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from database.models import (
    NIGHT_ORDER,
    ROLE_INFO,
    ROLES,
    SCHEMA_SQL,
    TEAMS,
    RoleDefinition,
    build_role_counts,
    build_role_pool,
    check_winner,
    get_bonus_winners,
)

if TYPE_CHECKING:
    from database.db import Database


def __getattr__(name: str):
    if name == "Database":
        from database.db import Database
        return Database
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "Database",
    "NIGHT_ORDER",
    "ROLE_INFO",
    "ROLES",
    "SCHEMA_SQL",
    "TEAMS",
    "RoleDefinition",
    "build_role_counts",
    "build_role_pool",
    "check_winner",
    "get_bonus_winners",
]
