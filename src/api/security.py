"""Résolution d'identité et contrôle des rôles pour l'API HTTP."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer_auth = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    """Identité authentifiée résolue une fois pour chaque requête API."""

    user_id: str
    tenant_id: str
    roles: frozenset[str]

    @property
    def audit_id(self) -> str:
        """Clé pseudonyme stable pour les budgets et traces par principal."""
        identity = f"{self.tenant_id}\0{self.user_id}".encode()
        return hashlib.sha256(identity).hexdigest()


DEV_PRINCIPAL = Principal(
    user_id="local-dev",
    tenant_id="local",
    roles=frozenset({"admin", "analyst"}),
)


def get_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_auth),
) -> Principal:
    """Résout l'identité bearer configurée ou l'identité locale de développement."""
    expected_token = os.environ.get("API_ACCESS_TOKEN", "").strip()
    if not expected_token:
        client_host = request.client.host if request.client is not None else ""
        try:
            is_loopback = ipaddress.ip_address(client_host).is_loopback
        except ValueError:
            is_loopback = False
        if is_loopback:
            return DEV_PRINCIPAL
        raise HTTPException(
            status_code=401,
            detail="Bearer authentication is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not hmac.compare_digest(
            credentials.credentials.strip().encode("utf-8"),
            expected_token.encode("utf-8"),
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    roles = frozenset(
        role.strip()
        for role in os.environ.get("API_ROLES", "admin,analyst").split(",")
        if role.strip()
    )
    user_id = os.environ.get("API_USER_ID", DEV_PRINCIPAL.user_id).strip()
    tenant_id = os.environ.get("API_TENANT_ID", DEV_PRINCIPAL.tenant_id).strip()
    if not user_id or not tenant_id:
        raise HTTPException(
            status_code=500, detail="API principal identity is misconfigured."
        )
    return Principal(user_id=user_id, tenant_id=tenant_id, roles=roles)


def require_admin(principal: Principal = Depends(get_principal)) -> Principal:
    """Exige le rôle admin pour le monitoring et les données d'exploitation."""
    if "admin" not in principal.roles:
        raise HTTPException(status_code=403, detail="Admin role required.")
    return principal
