from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0006_user_matrix_user_id"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="user",
            name="matrix_user_id",
        ),
    ]
