"""Give existing permissions to existing roles, in every school or in chosen ones.

New permissions are registered in every school when migrations run, but no existing role receives them
(only roles created afterwards get their defaults). This command adds them to the roles you name.

    python manage.py grant_permissions --permission review_marks --role staff            # dry run
    python manage.py grant_permissions --permission review_marks --permission approve_marks \
        --role staff --schema greenwood --apply

* Dry run unless --apply is given. Nothing is ever removed.
* Safe to run again: a role that already holds a permission is left alone.
* A school without the named role is skipped and reported. An unknown permission stops that school,
  because it means the school's migrations have not run yet.
* Each school is changed inside one transaction.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django_tenants.utils import get_tenant_model, tenant_context


class Command(BaseCommand):
    help = "Add permissions to named roles in existing schools (dry run unless --apply)."

    def add_arguments(self, parser):
        parser.add_argument("--permission", action="append", required=True, dest="permissions",
                            help="Permission codename; repeat for several.")
        parser.add_argument("--role", action="append", required=True, dest="roles",
                            help="Role slug; repeat for several.")
        parser.add_argument("--schema", action="append", dest="schemas",
                            help="Limit to these school schemas; repeat for several. Default: every school.")
        parser.add_argument("--apply", action="store_true", help="Make the changes. Without it, only report.")

    def handle(self, *args, permissions, roles, schemas, apply, **options):
        from roles.models import Permission, Role

        if "owner" in roles:
            raise CommandError("The owner role already passes every permission check; it does not need grants.")

        schools = get_tenant_model().objects.exclude(schema_name="public").order_by("schema_name")
        if schemas:
            schools = schools.filter(schema_name__in=schemas)
            unknown = set(schemas) - set(schools.values_list("schema_name", flat=True))
            if unknown:
                raise CommandError(f"Unknown school schema(s): {', '.join(sorted(unknown))}")

        mode = "APPLY" if apply else "DRY RUN"
        totals = {"added": 0, "already": 0, "skipped_schools": 0}
        for school in schools:
            with tenant_context(school):
                found = {p.codename: p for p in Permission.objects.filter(codename__in=permissions)}
                missing = [c for c in permissions if c not in found]
                if missing:
                    self.stderr.write(f"[{school.schema_name}] SKIPPED: permission(s) not registered "
                                      f"({', '.join(missing)}). Run migrate_schemas for this school first.")
                    totals["skipped_schools"] += 1
                    continue
                with transaction.atomic():
                    for slug in roles:
                        role = Role.objects.filter(slug=slug).first()
                        if role is None:
                            self.stdout.write(f"[{school.schema_name}] role '{slug}' does not exist; skipped")
                            continue
                        held = set(role.permissions.filter(codename__in=permissions).values_list("codename", flat=True))
                        to_add = [found[c] for c in permissions if c not in held]
                        totals["already"] += len(held)
                        if not to_add:
                            self.stdout.write(f"[{school.schema_name}] {slug}: already has all")
                            continue
                        names = ", ".join(p.codename for p in to_add)
                        if apply:
                            role.permissions.add(*to_add)
                        self.stdout.write(f"[{school.schema_name}] {slug}: {'added' if apply else 'would add'} {names}")
                        totals["added"] += len(to_add)

        verb = "added" if apply else "would be added"
        self.stdout.write(f"{mode}: {totals['added']} grant(s) {verb}, {totals['already']} already held, "
                          f"{totals['skipped_schools']} school(s) skipped.")
        if not apply:
            self.stdout.write("Nothing was changed. Re-run with --apply to make these changes.")
