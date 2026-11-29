from rest_framework import viewsets, status, generics
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from django.db import transaction, IntegrityError
from django.db.models import Count, Q
from django.utils.text import slugify
from .models import Role, Permission, UserRole
from .serializers import RoleSerializer, PermissionSerializer, UserRoleAdminSerializer
from .permissions import HasPermission
from core.audit import log_action
from core.query_params import model_param


def _is_userrole_unique_violation(exc):
    cause = getattr(exc, "__cause__", None)
    diag = getattr(cause, "diag", None)
    constraint_name = getattr(diag, "constraint_name", None)
    if constraint_name == "roles_userrole_user_id_role_id_uniq":
        return True
    err_str = str(exc).lower()
    return "roles_userrole_user_id_role_id_uniq" in err_str or (
        "unique constraint" in err_str and ("user_id" in err_str or "roles_userrole" in err_str)
    )


def caller_authority(request):
    """(is the caller an owner or superuser, the permission codenames the caller's active roles grant)."""
    from roles.cache import OWNER, role_permissions

    user = request.user
    if getattr(user, "is_superuser", False):
        return True, set()
    granted = role_permissions(request)
    if OWNER in granted or UserRole.objects.filter(user=user, role__slug=OWNER, is_active=True).exists():
        return True, set()
    return False, {code for codes in granted.values() for code in codes}


def guard_assignment(request, target_user_id, role):
    """Every way a role becomes active for someone (assign, reactivate) passes here: nobody raises their own roles,
    only an owner hands out the Owner role, and nobody grants permissions they do not hold themselves."""
    if not getattr(request.user, "is_superuser", False) and request.user.id == target_user_id:
        raise PermissionDenied("Users cannot assign or elevate roles for themselves.")
    full, mine = caller_authority(request)
    if full:
        return
    if role.slug == "owner":
        raise PermissionDenied("Only current institution owners or platform superusers may assign the Owner role.")
    beyond = set(role.permissions.values_list("codename", flat=True)) - mine
    if beyond:
        raise PermissionDenied(
            "You cannot give someone a role that grants permissions you do not hold: " + ", ".join(sorted(beyond)))


class RoleViewSet(viewsets.ModelViewSet):
    serializer_class = RoleSerializer

    def get_permissions(self):
        base_permissions = [IsAuthenticated()]
        if self.action in ["list", "retrieve"]:
            base_permissions.append(HasPermission("view_role"))
        elif self.action == "create":
            base_permissions.append(HasPermission("add_role"))
        elif self.action in ["update", "partial_update"]:
            base_permissions.append(HasPermission("change_role"))
        elif self.action == "destroy":
            base_permissions.append(HasPermission("delete_role"))
        return base_permissions

    def get_queryset(self):
        return Role.objects.annotate(
            user_count=Count("user_roles", filter=Q(user_roles__is_active=True))
        ).prefetch_related("permissions").order_by("-is_system_role", "name")

    def perform_create(self, serializer):
        name = serializer.validated_data.get("name")
        slug = slugify(name)

        original_slug = slug
        counter = 1
        while Role.objects.filter(slug=slug).exists():
            slug = f"{original_slug}-{counter}"
            counter += 1

        role = serializer.save(slug=slug, is_system_role=False)
        log_action(
            self.request,
            action="role_created",
            model_name="Role",
            object_id=role.id,
            changes={"name": role.name, "slug": role.slug},
        )

    def perform_update(self, serializer):
        role = self.get_object()
        if role.is_system_role:
            raise PermissionDenied("System roles cannot be modified via API.")

        with transaction.atomic():
            updated_role = serializer.save()
            log_action(
                self.request,
                action="role_updated",
                model_name="Role",
                object_id=updated_role.id,
                changes={
                    "name": updated_role.name,
                    "permissions": list(
                        updated_role.permissions.values_list("codename", flat=True)
                    ),
                },
            )

    def perform_destroy(self, instance):
        if instance.is_system_role:
            raise ValidationError("System roles cannot be deleted.")
        role_id, role_name = instance.id, instance.name
        with transaction.atomic():
            instance.delete()
            log_action(
                self.request,
                action="role_deleted",
                model_name="Role",
                object_id=role_id,
                changes={"name": role_name},
            )


class UserRoleViewSet(viewsets.ModelViewSet):
    """
    Administrative API for listing, assigning, deactivating, and revoking user roles within the current tenant.
    """
    serializer_class = UserRoleAdminSerializer

    def get_permissions(self):
        base_permissions = [IsAuthenticated()]
        if self.action in ["list", "retrieve"]:
            base_permissions.append(HasPermission("view_role"))
        else:
            base_permissions.append(HasPermission("change_role"))
        return base_permissions

    def get_queryset(self):
        qs = UserRole.objects.select_related("role").order_by("-created_at")
        user_id = model_param(self.request, "user_id", UserRole, "user_id")
        role_slug = self.request.query_params.get("role")
        is_active = self.request.query_params.get("is_active")

        if user_id:
            qs = qs.filter(user_id=user_id)
        if role_slug:
            qs = qs.filter(role__slug=role_slug)
        if is_active is not None and is_active.lower() in ("true", "false", "1", "0"):
            qs = qs.filter(is_active=(is_active.lower() in ("true", "1")))
        return qs

    def perform_create(self, serializer):
        target_user = serializer.validated_data["user"]
        role = serializer.validated_data["role"]

        # Self-promotion, Owner role, and the delegation ceiling (the role may not grant more than the caller holds).
        guard_assignment(self.request, target_user.id, role)

        # Duplicate Assignment Handling
        existing = UserRole.objects.filter(user=target_user, role=role).first()
        if existing:
            if existing.is_active:
                raise ValidationError({"detail": "User already holds this role."})
            else:
                with transaction.atomic():
                    locked_ur = UserRole.objects.select_for_update().get(id=existing.id)
                    if locked_ur.is_active:
                        raise ValidationError({"detail": "User already holds this role."})
                    locked_ur.is_active = True
                    locked_ur.save(update_fields=["is_active"])
                    self._log_rbac_strict("user_role_reactivated", locked_ur.id, {
                        "user_id": str(target_user.id),
                        "role_slug": role.slug,
                        "is_active": True,
                    })
                    serializer.instance = locked_ur
                    return

        # Attempt creation with savepoint protection against concurrent duplicate race
        try:
            with transaction.atomic():
                user_role = serializer.save()
                self._log_rbac_strict("user_role_assigned", user_role.id, {
                    "user_id": str(user_role.user_id),
                    "role_slug": user_role.role.slug,
                    "is_active": user_role.is_active,
                })
        except IntegrityError as exc:
            if _is_userrole_unique_violation(exc):
                with transaction.atomic():
                    locked_ur = UserRole.objects.select_for_update().get(user=target_user, role=role)
                    if locked_ur.is_active:
                        raise ValidationError({"detail": "User already holds this role."})
                    locked_ur.is_active = True
                    locked_ur.save(update_fields=["is_active"])
                    self._log_rbac_strict("user_role_reactivated", locked_ur.id, {
                        "user_id": str(target_user.id),
                        "role_slug": role.slug,
                        "is_active": True,
                    })
                    serializer.instance = locked_ur
                    return
            raise exc

    def perform_update(self, serializer):
        user_role = self.get_object()
        # (Moving an assignment to another role or user is refused by UserRoleAdminSerializer.validate.)
        is_active_requested = serializer.validated_data.get("is_active")

        # Switching an assignment back on grants the role again: the same checks as assigning it.
        if is_active_requested is True and not user_role.is_active:
            guard_assignment(self.request, user_role.user_id, user_role.role)

        if is_active_requested is False:
            updated_ur = self._deactivate_userrole_safely(user_role, is_deletion=False)
            serializer.instance = updated_ur
        elif is_active_requested is True:
            with transaction.atomic():
                user_role.is_active = True
                user_role.save(update_fields=["is_active"])
                self._log_rbac_strict("user_role_updated", user_role.id, {
                    "user_id": str(user_role.user_id),
                    "role_slug": user_role.role.slug,
                    "is_active": True,
                })
                serializer.instance = user_role
        else:
            with transaction.atomic():
                updated_ur = serializer.save()
                self._log_rbac_strict("user_role_updated", updated_ur.id, {
                    "user_id": str(updated_ur.user_id),
                    "role_slug": updated_ur.role.slug,
                    "is_active": updated_ur.is_active,
                })

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self._deactivate_userrole_safely(instance, is_deletion=True)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _deactivate_userrole_safely(self, instance, is_deletion=False):
        request_user = self.request.user

        # Anti-Self-Deactivation Guard
        if not getattr(request_user, "is_superuser", False) and request_user.id == instance.user_id:
            raise PermissionDenied("Users cannot deactivate their own active roles.")

        is_owner_target = (instance.role.slug == "owner")
        if is_owner_target:
            from roles.cache import OWNER, role_permissions
            caller_granted = role_permissions(self.request)
            is_owner = (OWNER in caller_granted) or UserRole.objects.filter(
                user=request_user, role__slug="owner", is_active=True
            ).exists()
            if not getattr(request_user, "is_superuser", False) and not is_owner:
                raise PermissionDenied("Only current institution owners or platform superusers may deactivate an Owner role.")

        with transaction.atomic():
            if is_owner_target:
                # Deterministic lock order: 1. Role(slug="owner") mutex, 2. UserRole row
                Role.objects.select_for_update().get(slug="owner")
                target_ur = UserRole.objects.select_for_update().select_related("role", "user").get(id=instance.id)

                if target_ur.role.slug != "owner":
                    raise ValidationError("Target role mismatch detected under lock.")

                if not target_ur.is_active:
                    return target_ur

                active_owner_count = UserRole.objects.filter(role__slug="owner", is_active=True).count()
                if active_owner_count <= 1:
                    raise ValidationError("Cannot deactivate the last active owner of the institution.")
            else:
                target_ur = UserRole.objects.select_for_update().select_related("role", "user").get(id=instance.id)
                if target_ur.role.slug == "owner":
                    raise ValidationError("Target role mismatch detected under lock.")

                if not target_ur.is_active:
                    return target_ur

            target_ur.is_active = False
            target_ur.save(update_fields=["is_active"])

            action_name = "user_role_revoked" if is_deletion else "user_role_updated"
            self._log_rbac_strict(action_name, target_ur.id, {
                "user_id": str(target_ur.user_id),
                "role_slug": target_ur.role.slug,
                "is_active": False,
            })
            return target_ur

    def _log_rbac_strict(self, action, object_id, changes):
        """Strict transactional audit logging. Must run inside transaction.atomic()."""
        from core.models import AuditLog
        from core.audit import _get_client_ip
        user = self.request.user
        AuditLog.objects.create(
            actor_id=user.id if getattr(user, "is_authenticated", False) else None,
            actor_username=user.username if getattr(user, "is_authenticated", False) else None,
            action=action,
            model_name="UserRole",
            object_id=str(object_id),
            changes=changes,
            ip_address=_get_client_ip(self.request),
            user_agent=(self.request.META.get("HTTP_USER_AGENT", "") or "")[:512],
        )


class PermissionListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, HasPermission("view_role")]
    serializer_class = PermissionSerializer
    queryset = Permission.objects.all().order_by("module", "name")
