from django.db import migrations

COLUMNS = "ABCDE"

"""Manually creating this migration to get our boxes right.
The 5x5 floor is fixed: A1 is the transfer point, the other 24 cells are storage."""
def create_locations(apps, schema_editor):
    Location = apps.get_model("warehouse", "Location")
    for row in range(1, 6):
        for col in COLUMNS:
            code = f"{col}{row}"
            Location.objects.get_or_create(
                code=code, defaults={"column": col, "row": row, "kind": "transfer" if code == "A1" else "storage"}
            )


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0001_initial")]
    operations = [migrations.RunPython(create_locations, migrations.RunPython.noop)]
