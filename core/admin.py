
from django import forms
from django.contrib import admin

from .models import ReservaObservacion


class DecisionReservaForm(forms.ModelForm):
    class Meta:
        model = ReservaObservacion
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if "estado" not in self.fields:
            return

        if self.instance.pk:
            # Solo se permiten estas decisiones.
            self.fields["estado"].choices = [
                ("1_admin", "Pendiente de revisión"),
                ("aprobada", "Aprobar solicitud"),
                ("rechazada", "Rechazar solicitud"),
            ]
        else:
            # Toda solicitud nueva comienza pendiente.
            self.fields["estado"].choices = [
                ("1_admin", "Pendiente de revisión"),
            ]

    def clean(self):
        datos = super().clean()

        if (
            self.instance.pk
            and self.instance.estado == "1_admin"
            and datos.get("estado") == "rechazada"
            and not (datos.get("mensaje_admin") or "").strip()
        ):
            self.add_error(
                "mensaje_admin",
                "Indica el motivo del rechazo.",
            )

        return datos

@admin.register(ReservaObservacion)
class ReservaAdmin(admin.ModelAdmin):
    form = DecisionReservaForm

    list_display = (
        "id",
        "usuario",
        "nombre_solicitante",
        "tipo_usuario_solicitante",
        "fecha",
        "cantidad_asistentes",
        "estado",
    )
    list_filter = ("estado", "fecha", "usuario__perfil_usuario__tipo_usuario")

    search_fields = (
        "usuario__username",
        "usuario__first_name",
        "usuario__last_name",
        "usuario__email",
    )

    list_select_related = (
        "usuario",
        "usuario__perfil_usuario",
    )
    @admin.display(description="Nombre del solicitante")
    def nombre_solicitante(self, obj):
        return obj.usuario.get_full_name() or obj.usuario.username

    @admin.display(description="Tipo de usuario")
    def tipo_usuario_solicitante(self, obj):
        perfil = getattr(
            obj.usuario,
            "perfil_usuario",
            None,
        )

        if perfil is None:
            return "No especificado"

        return perfil.get_tipo_usuario_display()

    fields = (
        "usuario",
        "objetivo",
        "fecha",
        "hora_inicio",
        "hora_fin",
        "cantidad_asistentes",
        "comentarios",
        "estado",
        "mensaje_admin",
    )

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()

        campos_reserva = (
            "usuario",
            "objetivo",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "cantidad_asistentes",
            "comentarios",
        )

        # Consultar el estado guardado, no el temporal
        # que Django modifica al validar el formulario.
        estado_guardado = (
            ReservaObservacion.objects
            .filter(pk=obj.pk)
            .values_list("estado", flat=True)
            .first()
        )

        if estado_guardado == "1_admin":
            return campos_reserva

        # Una decisión final no puede modificarse.
        return campos_reserva + (
            "estado",
            "mensaje_admin",
        )


    # En el prototipo, solo la cuenta superusuario
    # del director puede gestionar estas solicitudes.
    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False
