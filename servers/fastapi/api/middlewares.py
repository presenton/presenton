from collections.abc import Callable

from fastapi import Request
from sqlalchemy import func, select
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from api.v1.auth.assets import is_app_data_path_authorized
from api.v1.auth.desktop import desktop_request_denied
from api.v1.auth.context import (
    reset_current_owner_id,
    reset_current_owner_is_admin,
    set_current_owner_id,
    set_current_owner_is_admin,
)
from api.v1.auth.principal import AuthPrincipal, resolve_request_principal
from api.v1.auth.users import get_jwt_strategy
from models.sql.user import User
from services.database import async_session_maker
from services.presenton_cloud_proxy import maybe_proxy_presenton_cloud_request
from utils.get_env import is_disable_auth_enabled
from utils.user_config import update_env_with_user_config

CAP_ADMIN = "admin"
CAP_FONTS_READ = "fonts:read"
CAP_FONTS_WRITE = "fonts:write"

PathMatcher = Callable[[str], bool]


def _exact(path: str) -> PathMatcher:
    return lambda candidate: candidate == path


def _prefix(prefix: str) -> PathMatcher:
    root = prefix.rstrip("/")
    return lambda candidate: candidate == root or candidate.startswith(prefix)


# Single place to declare privileged routes: (HTTP method, path matcher,
# required capability), checked in order. "*" matches any method. Routes that
# match no row stay available to every authenticated principal, so new
# privileged routes must be declared here instead of being inferred from a URL
# prefix (OWASP API5:2023).
#
# Deliberate: font reads and any future font route are intentionally open to
# every authenticated principal; there is no blanket POST/DELETE rule for
# /api/v1/ppt/fonts/ anymore.
_PRIVILEGED_ROUTES: tuple[tuple[str, PathMatcher, str], ...] = (
    ("*", _prefix("/api/v1/admin/"), CAP_ADMIN),
    ("*", _prefix("/api/v1/ppt/codex/auth/"), CAP_ADMIN),
    ("*", _exact("/api/v1/ppt/ollama/models/pull"), CAP_ADMIN),
    ("*", _exact("/api/v1/ppt/ollama/models/available"), CAP_ADMIN),
    ("*", _exact("/api/v1/ppt/openai/models/available"), CAP_ADMIN),
    ("*", _exact("/api/v1/ppt/images/test"), CAP_ADMIN),
    ("*", _exact("/api/v1/ppt/openrouter/providers/available"), CAP_ADMIN),
    ("POST", _exact("/api/v1/ppt/fonts/check"), CAP_FONTS_READ),
    ("POST", _exact("/api/v1/ppt/fonts/upload"), CAP_FONTS_WRITE),
    ("DELETE", _prefix("/api/v1/ppt/fonts/delete/"), CAP_FONTS_WRITE),
)


class UserConfigEnvUpdateMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        update_env_with_user_config()
        return await call_next(request)


class SessionAuthMiddleware(BaseHTTPMiddleware):
    _PUBLIC_AUTH_PATHS = {
        "/api/v1/auth/status",
        "/api/v1/auth/verify",
        "/api/v1/auth/setup",
        "/api/v1/auth/login",
        "/api/v1/auth/logout",
    }
    _PUBLIC_AUTH_PREFIXES: tuple[str, ...] = ()
    _PUBLIC_APP_DATA_PREFIXES = (
        "/app_data/fonts/",
        "/app_data/templates/",
    )
    _PROTECTED_NON_API_PATHS = {"/docs", "/openapi.json", "/redoc"}

    def _requires_auth(self, path: str) -> bool:
        if any(path.startswith(prefix) for prefix in self._PUBLIC_AUTH_PREFIXES):
            return False
        if path.startswith("/api/"):
            return True
        if any(path.startswith(prefix) for prefix in self._PUBLIC_APP_DATA_PREFIXES):
            return False
        if path.startswith("/app_data/"):
            return True
        return path in self._PROTECTED_NON_API_PATHS

    @staticmethod
    def _required_capability(method: str, path: str) -> str | None:
        # Normalize one trailing slash so gated routes cannot fall through as
        # an unlisted variant.
        match_path = path.rstrip("/") or "/"
        for route_method, matches, capability in _PRIVILEGED_ROUTES:
            if route_method in (method, "*") and matches(match_path):
                return capability
        return None

    @staticmethod
    def _capability_allowed(capability: str | None, principal: AuthPrincipal) -> bool:
        if capability is None or capability == CAP_FONTS_READ:
            return True
        # Any other capability is treated as privileged: CAP_ADMIN and
        # CAP_FONTS_WRITE need a native admin browser session.
        return principal.method == "jwt" and principal.is_admin

    async def dispatch(self, request: Request, call_next):
        denied = desktop_request_denied(request)
        if denied is not None:
            return denied
        if is_disable_auth_enabled():
            # Electron uses the auth-disabled, single-user runtime. It still
            # needs the Presenton Cloud provider proxy when that provider is
            # selected; desktop-owned rows use the existing nullable owner_id.
            async with async_session_maker() as session:
                cloud_response = await maybe_proxy_presenton_cloud_request(
                    request,
                    session,
                    None,
                    allow_unowned=True,
                )
                if cloud_response is not None:
                    return cloud_response
            return await call_next(request)

        path = request.url.path
        if (
            request.method == "OPTIONS"
            or not self._requires_auth(path)
            or path in self._PUBLIC_AUTH_PATHS
        ):
            return await call_next(request)

        async with async_session_maker() as session:
            configured = bool(
                await session.scalar(select(func.count()).select_from(User))
            )
            if not configured:
                return JSONResponse(
                    status_code=428,
                    content={
                        "detail": "Login setup is required",
                        "setup_required": True,
                    },
                )
            principal, user = await resolve_request_principal(request, session)
            if principal is None:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Unauthorized"},
                )
            required_capability = self._required_capability(request.method, path)
            if not self._capability_allowed(required_capability, principal):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Admin browser session required"},
                )
            request.state.auth_principal = principal
            request.state.current_user = user
            request.state.auth_username = principal.username
            if principal.method == "api_key" and user is not None:
                request.state.internal_session_token = (
                    await get_jwt_strategy().write_token(user)
                )
            context_token = set_current_owner_id(principal.user_id)
            admin_context_token = set_current_owner_is_admin(principal.is_admin)
            try:
                if principal.method == "jwt":
                    cloud_response = await maybe_proxy_presenton_cloud_request(
                        request,
                        session,
                        user,
                    )
                    if cloud_response is not None:
                        return cloud_response
                if path.startswith(
                    "/app_data/"
                ) and not is_app_data_path_authorized(
                    path,
                    user_id=principal.user_id,
                    is_admin=principal.is_admin,
                ):
                    return JSONResponse(
                        status_code=404,
                        content={"detail": "Asset not found"},
                    )
                return await call_next(request)
            finally:
                reset_current_owner_is_admin(admin_context_token)
                reset_current_owner_id(context_token)
