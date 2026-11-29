from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model
from django.db import connection
from django_tenants.utils import get_public_schema_name
from profiles.models import Profile

User = get_user_model()


class TenantUsernameBackend(ModelBackend):
    """
    Allows authentication using the 'local_username' stored in the tenant's profile
    or global identifier (username/email), strictly enforcing active user status
    and active tenant membership via user_can_authenticate.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if not username or not password:
            return None

        schema_name = connection.schema_name

        # 1. TENANT SCHEMA: the school's own local_username first. If its password does not match, the same text
        #    may still be someone's global username, so fall through rather than stop.
        local = None
        if schema_name != get_public_schema_name():
            try:
                profile = Profile.objects.filter(local_username=username).first()
                if profile and profile.user_id:
                    local = User.objects.filter(id=profile.user_id).first()
            except Exception:
                pass
        if local is not None and local.check_password(password) and self.user_can_authenticate(local):
            return local

        # 2. Global identifier (username or email)
        user = self._global_user(username)
        if user is None:
            # Run the default password hasher once to reduce the timing
            # difference between an existing and a nonexistent user (Django #20760).
            User().set_password(password)
            return None
        if user == local:
            return None  # already checked above

        # 3. Verify password first, then assert user_can_authenticate
        if user.check_password(password) and self.user_can_authenticate(user):
            return user

        return None

    @staticmethod
    def _global_user(identifier):
        """The account this username or email names. Matching ignores case, but the unique rules do not, so two
        accounts may differ only in case: then only an exact match counts, and with none, nobody (never a 500)."""
        field = "email" if "@" in identifier else "username"
        matches = list(User.objects.filter(**{f"{field}__iexact": identifier})[:10])
        if len(matches) == 1:
            return matches[0]
        exact = [u for u in matches if getattr(u, field) == identifier]
        return exact[0] if len(exact) == 1 else None

    def user_can_authenticate(self, user):
        """
        Reject inactive users and users who do not belong to the current tenant schema.
        """
        # Base Django check: asserts user.is_active is True
        if not super().user_can_authenticate(user):
            return False

        # Public schema: global users can authenticate
        if connection.schema_name == get_public_schema_name():
            return True

        # Platform superusers retain administrative access across all schemas
        if getattr(user, "is_superuser", False):
            return True

        # Tenant schema: must be an active tenant member
        from accounts.tenant_access import is_tenant_member
        return is_tenant_member(user)
