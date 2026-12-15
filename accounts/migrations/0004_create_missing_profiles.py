# Mavjud foydalanuvchilar uchun profil yaratadi (admin xodimlar o'qituvchi sifatida)

from django.conf import settings
from django.db import migrations


def create_profiles(apps, schema_editor):
    app_label, model_name = settings.AUTH_USER_MODEL.split(".")
    User = apps.get_model(app_label, model_name)
    Profile = apps.get_model("accounts", "Profile")
    for user in User.objects.filter(profile__isnull=True):
        Profile.objects.create(user=user, role="teacher" if user.is_staff else "student")


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_profile"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(create_profiles, migrations.RunPython.noop),
    ]
