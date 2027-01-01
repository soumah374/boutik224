"""BE-076 : forme comparée des vitrines existantes, par lots validés un à un (hors transaction),
pour ne tenir que peu de lignes à la fois. Rejouable : seules les lignes sans forme sont reprises.
"""

from django.db import migrations

BACKFILL = """
DO $$
DECLARE done integer;
BEGIN
    LOOP
        UPDATE shops_shop SET name_key = boutik_name_key(name)
        WHERE id IN (SELECT id FROM shops_shop WHERE name_key IS NULL ORDER BY id LIMIT 1000);
        GET DIAGNOSTICS done = ROW_COUNT;
        EXIT WHEN done = 0;
        COMMIT;
    END LOOP;
END $$
"""


class Migration(migrations.Migration):
    atomic = False

    dependencies = [("shops", "0011_name_search_functions")]

    operations = [
        migrations.RunSQL(
            ["SET lock_timeout = '5s'", BACKFILL, "RESET lock_timeout"],
            migrations.RunSQL.noop,
        )
    ]
