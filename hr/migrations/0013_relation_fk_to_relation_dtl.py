from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    """Relations of family members and next of kin point at the Relation master that Masters > Relation maintains (mst_relation_dtl, same ids 1-11), so a relation added there can be used."""

    dependencies = [
        ("core", "0137_area_of_interest_skill_category"),
        ("hr", "0012_certificate_institute_fk"),
    ]

    operations = [
        migrations.AlterField(
            model_name="fsrelationdtl",
            name="relation",
            field=models.ForeignKey(db_column="relation_id", on_delete=django.db.models.deletion.PROTECT, related_name="+", to="core.mstrelationdtl"),
        ),
        migrations.AlterField(
            model_name="mstfskindtl",
            name="relation",
            field=models.ForeignKey(db_column="relation_id", on_delete=django.db.models.deletion.PROTECT, related_name="+", to="core.mstrelationdtl"),
        ),
    ]
