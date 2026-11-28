"""
Authoritative PostgreSQL role permission evaluation with request-level memoization.

role_permissions() answers authorization checks from:
1. the request itself (memoized on request._edusekai_role_permissions, computed at most once per request),
2. computed strictly from PostgreSQL (_from_database) using active UserRole assignments and committed Role grants.

PostgreSQL is the sole authorization authority: shared Redis permission payloads are never read
or used to grant access. A broken or recovering Redis cache cannot grant stale permissions.
"""
import logging

from django.conf import settings
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models.signals import m2m_changed, post_delete, post_save

logger = logging.getLogger(__name__)

OWNER = "owner"
_REQUEST_ATTR = "_edusekai_role_permissions"


def _seconds():
    return getattr(settings, "PERMISSION_CACHE_SECONDS", 0)


def _version_key(schema):
    return f"permver:{schema}"


def _from_database(user):
    """{role_slug: frozenset(codenames)} for every active role the user holds in the current school."""
    from .models import Role, UserRole

    slugs = list(
        UserRole.objects.filter(user=user, is_active=True)
        .values_list("role__slug", flat=True)
        .distinct()
    )
    if not slugs:
        return {}

    granted = {slug: set() for slug in slugs}
    for slug, codename in Role.objects.filter(
        slug__in=slugs, permissions__isnull=False
    ).values_list("slug", "permissions__codename"):
        granted[slug].add(codename)
    return {slug: frozenset(codes) for slug, codes in granted.items()}


def role_permissions(request):
    """
    What each of the request user's active roles grants in the current tenant.
    Empty when the user holds no active roles or is unauthenticated.
    Authoritative from PostgreSQL, memoized on the request object for intra-request reuse.
    """
    holder = getattr(request, "_request", request)  # Handle DRF Request vs Django HttpRequest
    memo = getattr(holder, _REQUEST_ATTR, None)
    schema = connection.schema_name
    if memo is not None and memo[0] == schema:
        return memo[1]

    user = getattr(request, "user", None)
    if not user or not getattr(user, "is_authenticated", False):
        result = {}
        setattr(holder, _REQUEST_ATTR, (schema, result))
        return result

    # Authoritative evaluation from PostgreSQL; let database errors propagate fail-closed
    result = _from_database(user)

    setattr(holder, _REQUEST_ATTR, (schema, result))
    return result


def forget_school_permissions(schema=None):
    """
    Bumps the school's version key in Redis if cache is configured.
    Retained for backward compatibility with external callers and signals;
    authorization decisions do not rely on Redis.
    """
    if _seconds() <= 0:
        return
    key = _version_key(schema or connection.schema_name)
    try:
        if not cache.add(key, 1, None):
            cache.incr(key)
    except Exception:
        logger.warning("Could not invalidate cached permissions version in Redis.", exc_info=True)


def _connect_signals():
    from .models import Permission, Role, UserRole

    def on_model_changed(**kwargs):
        schema = connection.schema_name
        try:
            transaction.on_commit(lambda: forget_school_permissions(schema))
        except Exception:
            forget_school_permissions(schema)

    def on_m2m_changed(action, **kwargs):
        if action in ["post_add", "post_remove", "post_clear"]:
            schema = connection.schema_name
            try:
                transaction.on_commit(lambda: forget_school_permissions(schema))
            except Exception:
                forget_school_permissions(schema)

    for model in (Role, UserRole, Permission):
        post_save.connect(on_model_changed, sender=model, dispatch_uid=f"perm-cache-save-{model.__name__}", weak=False)
        post_delete.connect(on_model_changed, sender=model, dispatch_uid=f"perm-cache-delete-{model.__name__}", weak=False)
    m2m_changed.connect(on_m2m_changed, sender=Role.permissions.through, dispatch_uid="perm-cache-grants", weak=False)


_connect_signals()
