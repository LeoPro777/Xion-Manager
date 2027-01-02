"""
Matriz oficial de separación de roles y permisos (RBAC) — Fuente única de verdad en el Backend.
El frontend jamás decide qué módulos o acciones están permitidos; el backend valida el rol real
del usuario en base de datos y entrega únicamente los módulos y acciones autorizados.
"""
from __future__ import annotations

from typing import Dict, List, Set
from fastapi import HTTPException, status

ALL_MODULES: List[str] = [
    "dashboard",
    "seller-dashboard",
    "pos",
    "sales",
    "branches",
    "inventory",
    "catalog",
    "purchases",
    "payment-methods",
    "payment-reports",
    "clients",
    "reports",
    "users",
    "audit",
    "billing",
    "settings",
    "preferences",
]

ROLE_MATRIX: Dict[str, Dict[str, object]] = {
    "OWNER": {
        "default_module": "dashboard",
        "actions": {
            "dashboard": ["view"],
            "pos": ["view", "sell", "hold_sale", "open_session"],
            "sales": ["view", "create", "refund", "export"],
            "branches": ["view", "create", "edit", "delete", "pair_register"],
            "inventory": ["view", "create", "edit", "delete", "adjust_stock", "shrinkage", "transfer", "export", "import"],
            "catalog": ["view", "edit", "export"],
            "purchases": ["view", "create", "edit", "pay", "manage_suppliers"],
            "payment-methods": ["view", "create", "edit", "delete"],
            "payment-reports": ["view", "create", "verify"],
            "clients": ["view", "create", "edit", "delete", "collect", "remind"],
            "reports": ["view", "export"],
            "users": ["view", "create", "edit", "delete", "approve"],
            "audit": ["view", "export"],
            "billing": ["view", "manage_billing"],
            "settings": ["view", "edit"],
            "preferences": ["view", "edit"],
        },
    },
    "ADMIN": {
        "default_module": "dashboard",
        "actions": {
            "dashboard": ["view"],
            "pos": ["view", "sell", "hold_sale", "open_session"],
            "sales": ["view", "create", "refund", "export"],
            "branches": ["view", "create", "edit", "pair_register"],
            "inventory": ["view", "create", "edit", "delete", "adjust_stock", "shrinkage", "transfer", "export", "import"],
            "catalog": ["view", "edit", "export"],
            "purchases": ["view", "create", "edit", "pay", "manage_suppliers"],
            "payment-methods": ["view", "create", "edit"],
            "payment-reports": ["view", "create", "verify"],
            "clients": ["view", "create", "edit", "delete", "collect", "remind"],
            "reports": ["view", "export"],
            "users": ["view", "create", "edit", "approve"],
            "audit": ["view", "export"],
            "settings": ["view", "edit"],
            "preferences": ["view", "edit"],
        },
    },
    "BRANCH_MANAGER": {
        "default_module": "dashboard",
        "actions": {
            "dashboard": ["view"],
            "pos": ["view", "sell", "hold_sale", "open_session"],
            "sales": ["view", "create", "refund", "export"],
            "branches": ["view", "edit", "pair_register"],
            "inventory": ["view", "create", "edit", "adjust_stock", "shrinkage", "transfer", "export"],
            "catalog": ["view", "edit", "export"],
            "purchases": ["view", "create", "pay"],
            "clients": ["view", "create", "edit", "collect", "remind"],
            "reports": ["view", "export"],
            "preferences": ["view", "edit"],
        },
    },
    "SUPERVISOR": {
        "default_module": "dashboard",
        "actions": {
            "dashboard": ["view"],
            "pos": ["view", "sell", "hold_sale", "open_session"],
            "sales": ["view", "create", "refund"],
            "inventory": ["view", "adjust_stock", "shrinkage"],
            "clients": ["view", "create", "collect", "remind"],
            "preferences": ["view", "edit"],
        },
    },
    "AUDITOR": {
        "default_module": "dashboard",
        "actions": {
            "dashboard": ["view"],
            "sales": ["view", "export"],
            "inventory": ["view", "export"],
            "purchases": ["view", "export"],
            "clients": ["view"],
            "reports": ["view", "export"],
            "audit": ["view", "export"],
            "preferences": ["view", "edit"],
        },
    },
    "CASHIER": {
        "default_module": "seller-dashboard",
        "actions": {
            "seller-dashboard": ["view", "open_session"],
            "pos": ["view", "sell", "hold_sale", "open_session"],
            "sales": ["view", "create"],
            "clients": ["view", "create"],
            "preferences": ["view", "edit"],
        },
    },
}


def normalize_role(role: str | None) -> str:
    code = (role or "CASHIER").strip().upper()
    return code if code in ROLE_MATRIX else "CASHIER"


def get_role_access_payload(role: str | None) -> Dict[str, object]:
    """Retorna los módulos y acciones permitidas para el rol validado en servidor."""
    norm = normalize_role(role)
    spec = ROLE_MATRIX[norm]
    actions_map: Dict[str, List[str]] = {
        mod: list(acts) for mod, acts in (spec["actions"]).items()  # type: ignore[union-attr]
    }
    allowed_modules = [m for m in ALL_MODULES if m in actions_map]
    return {
        "role": norm,
        "default_module": str(spec["default_module"]),
        "allowed_modules": allowed_modules,
        "allowed_actions": actions_map,
    }


def has_permission(role: str | None, module: str, action: str = "view") -> bool:
    norm = normalize_role(role)
    actions_map: Dict[str, List[str]] = ROLE_MATRIX[norm]["actions"]  # type: ignore[assignment]
    allowed: Set[str] = set(actions_map.get(module, []))
    return action in allowed


def enforce_permission(role: str | None, module: str, action: str = "view") -> None:
    if not has_permission(role, module, action):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permisos para acceder a este módulo o realizar esta acción.",
        )
