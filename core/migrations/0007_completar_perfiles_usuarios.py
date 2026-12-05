from django.db import migrations


def completar_perfiles(apps, schema_editor):
    User = apps.get_model("auth", "User")
    PerfilUsuario = apps.get_model(
        "core", "PerfilUsuario"
    )

    db_alias = schema_editor.connection.alias

    usuarios = User.objects.using(db_alias).all()

    for usuario in usuarios:
        PerfilUsuario.objects.using(db_alias).get_or_create(
            usuario_id=usuario.pk,
            defaults={
                "tipo_usuario": "no_especificado",
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_perfil_usuario"),
    ]

    operations = [
        migrations.RunPython(
            completar_perfiles,
            migrations.RunPython.noop,
        ),
    ]