from rest_framework import permissions


class HasPermission(permissions.BasePermission):
    """
    Checks if the user has the required permission 'codename' (or any of the codenames if multiple are provided).
    Usage: permission_classes = [HasPermission('edit_grade')] or [HasPermission('activate_student_portal', 'change_student')]
    """

    def __init__(self, *required_permissions):
        self.required_permissions = required_permissions
        self.required_permission = required_permissions[0] if required_permissions else None

    def __call__(self):
        return self

    def has_permission(self, request, view):
        user = request.user
        tenant = getattr(request, "tenant", None)

        if not tenant or tenant.schema_name == "public":
            return False

        # 1. Allow superusers to bypass role checks inside a valid tenant context
        if request.user.is_superuser:
            return True

        # Get Active Role Slug
        # In a real request flow, 'request.GET' may not be the robust place if used in mutations
        # We really need a consistent way. For now, let's check query_params or header.
        # But wait! Permission checks happen BEFORE the view.
        # Let's rely on the user's role in the DB.

        requested_active_role = getattr(request, "query_params", getattr(request, "GET", {})).get("active_role")

        from roles.cache import OWNER, role_permissions

        # {role_slug: codenames} for every role the user holds in this school, computed once per
        # request and cached across requests (invalidated whenever roles or grants change).
        granted = role_permissions(request)
        if not granted:
            return False

        # If an active role is explicitly supplied by the caller, validate it strictly.
        # An invalid, unheld, or forged active role must fail closed and NEVER fall back
        # to the union of all held roles (privilege-boundary protection).
        if requested_active_role is not None and str(requested_active_role).strip() != "":
            cleaned_role = str(requested_active_role).strip()
            if cleaned_role not in granted:
                return False
            if cleaned_role == OWNER:
                return True
            return any(perm in granted[cleaned_role] for perm in self.required_permissions)

        # Ambient fallback when active_role is genuinely omitted or empty:
        # Any of the user's held roles may grant the permission; owner passes everything.
        if OWNER in granted:
            return True
        return any(
            any(perm in codes for perm in self.required_permissions)
            for codes in granted.values()
        )
