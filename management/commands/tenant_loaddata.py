import json
import os
import tempfile
import traceback
from collections import defaultdict

from django.apps import apps
from django.core.management.commands.loaddata import Command as LoadDataCommand
from django.db import DEFAULT_DB_ALIAS, models, transaction
from django.db.models import PROTECT, ForeignKey
from django_multitenant.utils import unset_current_tenant

from superapp.apps.multi_tenant.contexts import get_tenant_model
from superapp.apps.multi_tenant.middleware import set_current_tenant
from superapp.apps.multi_tenant.models import AppAwareTenantModel


class Command(LoadDataCommand):
    help = "Loads the data for a specific tenant with support for tenant ID remapping"

    def add_arguments(self, parser):
        super().add_arguments(parser)
        parser.add_argument(
            "--tenant-pk",
            "--tenant",
            dest="tenant_pk",
            required=True,
            help="The primary key of the tenant to load data for",
        )
        parser.add_argument(
            "--no-cleanup", action="store_true", help="Skip cleaning up existing tenant data before import"
        )
        parser.add_argument("--debug", action="store_true", help="Enable debug mode for detailed output")

    def handle(self, *args, **options):
        tenant_pk = options.get("tenant_pk")
        cleanup = not options.get("no_cleanup", False)
        debug = options.get("debug", False)
        exclude = options.get("exclude", [])
        using = options.get("database", DEFAULT_DB_ALIAS)

        # Clear any existing tenant first
        unset_current_tenant()

        tenant_model = get_tenant_model()

        # Process each fixture file
        fixture_paths = args
        if not fixture_paths:
            self.stdout.write(
                self.style.WARNING("No fixture files specified. Please provide at least one fixture file path.")
            )
            unset_current_tenant()
            return None

        temp_fixtures = []
        try:
            # with transaction.atomic(using=using):
            # Clean up existing tenant data if requested (do this only once)
            if cleanup:
                self._cleanup_tenant_data(
                    tenant_model=tenant_model, tenant_id=int(tenant_pk), exclude=exclude, using=using
                )

            # Try to get the tenant by tenant_pk
            tenant, created = tenant_model.objects.get_or_create(pk=int(tenant_pk), defaults={})

            # Process each fixture file
            for fixture_path in fixture_paths:
                if not os.path.exists(fixture_path):
                    self.stdout.write(self.style.ERROR(f"Fixture file {fixture_path} does not exist"))
                    continue
                # Process the fixture file
                temp_fixture = self._process_fixture(
                    fixture_path=fixture_path,
                    tenant_model=tenant_model,
                    tenant_pk=int(tenant_pk),
                    debug=debug,
                    using=using,
                )

                if temp_fixture:
                    temp_fixtures.append(temp_fixture)

            self.stdout.write(self.style.SUCCESS(f"Setting current tenant with pk {tenant_pk}"))
            set_current_tenant(tenant)

            # Load the data with signals disabled except for tenant signals
            self.stdout.write(self.style.SUCCESS("Loading data..."))
            result = super().handle(*temp_fixtures, **options)

            self.stdout.write(self.style.SUCCESS(f"Successfully loaded data for tenant with pk {tenant_pk}"))

            return result

        finally:
            # Clean up temporary files
            for temp_fixture in temp_fixtures:
                try:
                    if os.path.exists(temp_fixture):
                        os.remove(temp_fixture)
                except Exception as e:
                    self.stdout.write(self.style.WARNING(f"Could not remove temporary file {temp_fixture}: {e}"))

            # Clean up tenant context
            unset_current_tenant()

    def _process_fixture(self, fixture_path, tenant_model, tenant_pk, debug, using=DEFAULT_DB_ALIAS):
        """
        Process a fixture file:
        1. Load the fixture data
        2. Identify the tenant objects and their original ID
        3. If overriding tenant ID, update all references
        4. Clean up existing tenant data if requested
        5. Create a temporary fixture file with modified data

        Returns the path to the temporary fixture file
        """
        try:
            # Load the fixture data
            with open(fixture_path) as f:
                fixture_data = json.load(f)

            # Find the tenant model name
            tenant_model_name = f"{tenant_model._meta.app_label}.{tenant_model._meta.model_name}"

            # Find tenant objects in the fixture
            tenant_objects = [obj for obj in fixture_data if obj["model"].lower() == tenant_model_name.lower()]

            # If no tenant objects found, just return the original fixture
            if not tenant_objects:
                self.stdout.write(f"No {tenant_model_name} objects found in fixture {fixture_path}")
                return fixture_path

            # Get the first tenant object (there could be multiple)
            tenant_data = tenant_objects[0]
            original_tenant_id = tenant_data["pk"]

            self.stdout.write(f"Found tenant with ID {original_tenant_id} in fixture {fixture_path}")

            # Always remap to the specified tenant_pk
            if original_tenant_id != tenant_pk:
                self.stdout.write(f"Remapping tenant ID from {original_tenant_id} to {tenant_pk}")
                self._remap_tenant_id(
                    fixture_data=fixture_data,
                    tenant_model=tenant_model,
                    original_id=original_tenant_id,
                    new_id=tenant_pk,
                    debug=debug,
                    using=using,
                )

            # Create a temporary fixture file with modified data
            fd, temp_fixture = tempfile.mkstemp(suffix=".json", prefix="tenant_loaddata_")
            os.close(fd)

            with open(temp_fixture, "w") as f:
                json.dump(fixture_data, f)

            self.stdout.write(f"Created temporary fixture file: {temp_fixture}")

            return temp_fixture

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error processing fixture {fixture_path}: {e}"))
            raise e

    def _remap_tenant_id(self, fixture_data, tenant_model, original_id, new_id, debug, using=DEFAULT_DB_ALIAS):
        """
        Remap all references to the original tenant ID to the new ID and
        update primary keys for objects where tenant field is updated
        """
        # Track id mappings for each model {model_name: {old_id: new_id, ...}, ...}
        id_mappings = defaultdict(dict)

        # Track max IDs for each model to generate new ones
        max_ids = defaultdict(int)

        # First pass: Find the max ID for each model to use when generating new PKs
        for obj in fixture_data:
            model_name = obj["model"].lower()
            # Fetch the max PK from the database
            try:
                app_label, model_class_name = model_name.split(".")
                model_class = apps.get_model(app_label, model_class_name)
                db_max_id = model_class.objects.using(using).aggregate(max_id=models.Max("pk"))["max_id"] or 0
                max_ids[model_name] = max(max_ids[model_name], obj["pk"], db_max_id)
            except (ValueError, LookupError):
                # If we can't get the model, just use the max from the fixture
                max_ids[model_name] = max(max_ids[model_name], obj["pk"])
                self.stdout.write(self.style.WARNING(f"Couldn't get model for {model_name}, using fixture max only"))

        # First, update the tenant objects themselves
        tenant_model_name = f"{tenant_model._meta.app_label}.{tenant_model._meta.model_name}".lower()

        # Step 1: Find the tenant model objects and update their IDs
        for obj in fixture_data:
            if obj["model"].lower() == tenant_model_name:
                if obj["pk"] == original_id:
                    # Update the tenant object ID
                    if debug:
                        self.stdout.write(f"Updating tenant ID from {original_id} to {new_id}")
                    id_mappings[tenant_model_name][original_id] = new_id
                    obj["pk"] = new_id

        # Step 2: Identify models extending AppAwareTenantModel and their tenant field names
        tenant_aware_models = {}
        for model in apps.get_models():
            if issubclass(model, AppAwareTenantModel):
                model_name = f"{model._meta.app_label}.{model._meta.model_name}".lower()

                # Get the tenant field name from TenantMeta
                tenant_field_name = None
                if hasattr(model, "TenantMeta") and hasattr(model.TenantMeta, "tenant_field_name"):
                    tenant_field_name = model.TenantMeta.tenant_field_name
                    tenant_aware_models[model_name] = tenant_field_name
                    if debug:
                        self.stdout.write(
                            f"Found tenant-aware model: {model_name} with tenant field: {tenant_field_name}"
                        )

        # Step 3: Update tenant field references and create new PKs for tenant-aware models
        for obj in fixture_data:
            model_name = obj["model"].lower()

            # Check if this is a tenant-aware model
            tenant_field = tenant_aware_models.get(model_name)
            if tenant_field:
                tenant_field = tenant_field.replace("_id", "")
            if tenant_field and tenant_field in obj.get("fields", {}):
                current_tenant_id = obj["fields"][tenant_field]

                # If this object references the original tenant ID
                if current_tenant_id == original_id:
                    # Update the tenant field to the new ID
                    obj["fields"][tenant_field] = new_id

                    # Generate a new PK for this object as it's now part of a different tenant
                    # This helps avoid primary key collisions in tenant-aware models
                    old_pk = obj["pk"]
                    max_ids[model_name] += 1
                    new_pk = max_ids[model_name]

                    # Store the ID mapping
                    id_mappings[model_name][old_pk] = new_pk

                    # Update the object's PK
                    obj["pk"] = new_pk
                    if debug:
                        self.stdout.write(f"Remapped {model_name} PK from {old_pk} to {new_pk} (tenant field updated)")

        # Now update any foreign key references to the remapped IDs
        for obj in fixture_data:
            fields = obj.get("fields", {})
            model_name = obj["model"].lower()

            # Check each field for potential FK references
            for field_name, field_value in list(fields.items()):
                # Skip None values
                if field_value is None:
                    continue

                # Check if the field references a model with remapped IDs
                for ref_model, id_map in id_mappings.items():
                    # Get app_label and model for potential FK relationship check
                    try:
                        app_label, model_class_name = model_name.split(".")
                        model_class = apps.get_model(app_label, model_class_name)

                        # Check if this field is an FK to the reference model
                        field = model_class._meta.get_field(field_name)

                        if isinstance(field, ForeignKey):
                            related_model_name = (
                                f"{field.related_model._meta.app_label}.{field.related_model._meta.model_name}".lower()
                            )

                            if related_model_name == ref_model and field_value in id_map:
                                # This field references a remapped object
                                old_val = field_value
                                new_val = id_map[field_value]
                                fields[field_name] = new_val
                                if debug:
                                    self.stdout.write(
                                        f"Updated FK in {model_name}.{field_name} from {old_val} to {new_val}"
                                    )
                    except Exception as e:
                        # Skip this field if we can't determine the relationship
                        self.stdout.write(self.style.WARNING(f"Couldn't check FK for {model_name}.{field_name}: {e}"))

    def _cleanup_tenant_data(self, tenant_model, tenant_id, exclude=None, using=DEFAULT_DB_ALIAS):
        """
        Clean up existing tenant data before import by deleting all tenant-related objects

        Args:
            tenant_model: The tenant model class
            tenant_id: ID of the tenant to clean up
            exclude: List of model names to exclude from cleanup (format: 'app_label.model_name')
            using: Database alias to use
        """
        if exclude is None:
            exclude = []
        try:
            # Check if tenant exists
            try:
                tenant = tenant_model.objects.using(using).get(pk=tenant_id)
                self.stdout.write(f"Found existing tenant with ID {tenant_id}, cleaning up...")
            except tenant_model.DoesNotExist:
                self.stdout.write(f"No existing tenant with ID {tenant_id}, skipping cleanup")
                return

            # Check if the tenant model itself is excluded
            tenant_model_name = f"{tenant_model._meta.app_label}.{tenant_model._meta.model_name}".lower()
            if tenant_model_name.lower() in [model.lower() for model in exclude]:
                self.stdout.write(f"Tenant model {tenant_model_name} is in exclude list, skipping deletion")
                return

            # Handle protected relationships before deletion
            with transaction.atomic(using=using):
                # Find all protected relationships to the tenant
                self._handle_protected_relationships(tenant_model, tenant_id, exclude, using)

                # Now delete the tenant, which will cascade to all related objects
                self.stdout.write(f"Deleting tenant {tenant_id}")
                tenant_model.objects.using(using).filter(pk=tenant_id).delete()

                self.stdout.write(
                    self.style.SUCCESS(f"Successfully deleted tenant {tenant_id} and all related objects")
                )

        except Exception as e:
            tb = traceback.format_exc()
            self.stdout.write(self.style.ERROR(f"Exception during cleanup:\n{tb}"))
            self.stdout.write(self.style.ERROR(f"Error during cleanup: {e}"))

    def _handle_protected_relationships(self, tenant_model, tenant_id, exclude=[], using=DEFAULT_DB_ALIAS):
        """
        Handle protected relationships to the tenant by nullifying foreign keys
        or deleting referencing objects.

        Args:
            tenant_model: The tenant model class
            tenant_id: ID of the tenant
            exclude: List of model names to exclude from handling (format: 'app_label.model_name')
            using: Database alias to use
        """
        # Get all models in the project
        all_models = apps.get_models()

        # First, find all models directly related to the tenant model
        direct_related_models = []
        for model in all_models:
            # Check if model is in exclude list
            model_name = f"{model._meta.app_label}.{model._meta.model_name}".lower()
            if model_name.lower() in [ex.lower() for ex in exclude]:
                self.stdout.write(f"Skipping excluded model: {model_name}")
                continue

            for field in model._meta.fields:
                if isinstance(field, ForeignKey) and field.related_model == tenant_model:
                    direct_related_models.append((model, field.name))

        # For each directly related model, find objects related to this tenant
        for model, field_name in direct_related_models:
            related_objects = model.objects.using(using).filter(**{field_name: tenant_id})

            if not related_objects.exists():
                continue

            self.stdout.write(f"Found {related_objects.count()} {model.__name__} objects related to tenant {tenant_id}")

            # Find all models that have protected FKs to this model
            for other_model in all_models:
                # Check if other_model is in the exclude list
                other_model_name = f"{other_model._meta.app_label}.{other_model._meta.model_name}".lower()
                if other_model_name.lower() in [ex.lower() for ex in exclude]:
                    self.stdout.write(f"Skipping excluded model in protected relationships: {other_model_name}")
                    continue

                for field in other_model._meta.fields:
                    if (
                        isinstance(field, ForeignKey)
                        and field.remote_field.on_delete == PROTECT
                        and field.related_model == model
                    ):
                        # This field is a protected FK to our model
                        self.stdout.write(
                            f"Found protected relationship: {other_model.__name__}.{field.name} -> {model.__name__}"
                        )

                        # For each related object, find and handle referencing objects
                        for related_obj in related_objects:
                            referencing_objects = other_model.objects.using(using).filter(**{field.name: related_obj})

                            if referencing_objects.exists():
                                if field.null:
                                    # If the field is nullable, set it to NULL
                                    self.stdout.write(
                                        f"Setting {referencing_objects.count()} {other_model.__name__}.{field.name} references to NULL"
                                    )
                                    referencing_objects.update(**{field.name: None})
                                else:
                                    # If the field is not nullable, delete the referencing objects
                                    self.stdout.write(
                                        f"Deleting {referencing_objects.count()} {other_model.__name__} objects that reference {model.__name__}"
                                    )
                                    referencing_objects.delete()
