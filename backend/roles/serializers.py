from rest_framework import serializers
from .models import Role, Permission, UserRole


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ["id", "name", "codename", "module", "description"]


class RoleSerializer(serializers.ModelSerializer):
    permissions = PermissionSerializer(many=True, read_only=True)
    permission_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        write_only=True,
        queryset=Permission.objects.all(),
        source="permissions",
        required=False,
    )
    user_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Role
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "is_system_role",
            "permissions",
            "permission_ids",
            "user_count",
            "created_at",
        ]
        read_only_fields = ["slug", "is_system_role", "created_at"]

    def _check_permission_delegation_ceiling(self, permissions):
        request = self.context.get("request")
        if not request or not getattr(request, "user", None) or not request.user.is_authenticated:
            return permissions

        user = request.user
        if getattr(user, "is_superuser", False):
            return permissions

        from roles.cache import OWNER, role_permissions
        from roles.models import UserRole

        granted = role_permissions(request)

        # Tenant Owner holds all permissions
        if OWNER in granted or UserRole.objects.filter(user=user, role__slug=OWNER, is_active=True).exists():
            return permissions

        caller_codenames = {code for codes in granted.values() for code in codes}
        requested_codenames = {p.codename for p in permissions}
        # On an edit only what is being added counts: keeping a permission the role already grants is not granting it.
        if self.instance is not None:
            requested_codenames -= set(self.instance.permissions.values_list("codename", flat=True))
        unauthorized = requested_codenames - caller_codenames

        if unauthorized:
            raise serializers.ValidationError(
                f"Permission delegation ceiling exceeded. You cannot grant permissions you do not hold: "
                f"{', '.join(sorted(unauthorized))}"
            )
        return permissions

    def validate_permission_ids(self, permissions):
        return self._check_permission_delegation_ceiling(permissions)

    def validate(self, attrs):
        if self.instance and self.instance.is_system_role:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("System roles are immutable and cannot be updated.")
        if "permissions" in attrs:
            self._check_permission_delegation_ceiling(attrs["permissions"])
        return attrs


class UserRoleSerializer(serializers.ModelSerializer):
    role = RoleSerializer(read_only=True)

    class Meta:
        model = UserRole
        fields = ["id", "role", "is_active", "created_at"]


class UserRoleAdminSerializer(serializers.ModelSerializer):
    role = RoleSerializer(read_only=True)
    role_id = serializers.PrimaryKeyRelatedField(
        queryset=Role.objects.all(), source="role", write_only=True, required=False
    )
    user_id = serializers.UUIDField(write_only=True, required=False)
    user = serializers.SerializerMethodField(read_only=True)
    user_details = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = UserRole
        fields = [
            "id",
            "user",
            "user_id",
            "role",
            "role_id",
            "is_active",
            "created_at",
            "user_details",
        ]
        read_only_fields = ["id", "created_at"]

    def get_user(self, obj):
        return str(obj.user_id)

    def get_user_details(self, obj):
        from profiles.models import Profile

        profile = Profile.objects.filter(user_id=obj.user_id).first()
        if profile:
            return {
                "user_id": str(obj.user_id),
                "first_name": profile.first_name,
                "last_name": profile.last_name,
                "local_username": profile.local_username,
            }
        return {
            "user_id": str(obj.user_id),
            "first_name": "Unknown",
            "last_name": "User",
        }

    def validate(self, attrs):
        if self.instance is not None:
            # Updating existing UserRole: role and user are strictly immutable
            if "role_id" in self.initial_data or "role" in attrs:
                raise serializers.ValidationError(
                    {"role_id": "Role cannot be modified on an existing UserRole. Revoke and create a new assignment."}
                )
            if "user_id" in self.initial_data or "user" in attrs:
                raise serializers.ValidationError(
                    {"user_id": "User cannot be modified on an existing UserRole. Revoke and create a new assignment."}
                )
            return attrs

        # Creation: require user_id and role_id
        if "user_id" not in self.initial_data and "user_id" not in attrs:
            raise serializers.ValidationError({"user_id": "This field is required."})
        if "role_id" not in self.initial_data and "role" not in attrs:
            raise serializers.ValidationError({"role_id": "This field is required."})

        user_id = attrs.pop("user_id", None) or self.initial_data.get("user_id")
        from accounts.models import User
        from profiles.models import Profile

        user = User.objects.filter(id=user_id).first()
        if not user:
            raise serializers.ValidationError({"user_id": "Target user does not exist."})
        if not user.is_active:
            raise serializers.ValidationError({"user_id": "Target user account is globally deactivated."})

        profile = Profile.objects.filter(user_id=user_id).first()
        if not profile:
            raise serializers.ValidationError({"user_id": "Target user does not have a profile in this organization."})

        attrs["user"] = user
        return attrs
