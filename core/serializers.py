from rest_framework import serializers

from .models import ReservaObservacion, PerfilUsuario

from django.utils import timezone

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError

from django.conf import settings

from .weather_client import consultar_condiciones_windy
from .weather_policy import debe_bloquear_por_clima

from django.db import transaction

def validar_fecha_y_horario(datos):
    fecha = datos["fecha"]
    inicio = datos["hora_inicio"]
    fin = datos["hora_fin"]

    if fin <= inicio:
        raise serializers.ValidationError({
            "hora_fin": (
                "La hora final debe ser posterior "
                "a la hora de inicio."
            )
        })

    hoy = timezone.localdate()

    if fecha < hoy:
        raise serializers.ValidationError({
            "fecha":"No se permiten reservas en fechas pasadas."
        })

    if fecha == hoy:
        hora_actual = timezone.localtime().time()

        if inicio <= hora_actual:
            raise serializers.ValidationError({
                "hora_inicio": (
                    "La hora de inicio debe ser futura."
                )
            })
    return datos


class ReservaObservacionSerializer(serializers.ModelSerializer):
    objetivo_display = serializers.CharField(
        source="get_objetivo_display",
        read_only=True
    )

    estado_display = serializers.CharField(
        source = "get_estado_display",
        read_only=True
    )

    class Meta:
        model = ReservaObservacion
        fields = [
            "id",
            "objetivo",
            "objetivo_display",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "cantidad_asistentes",
            "comentarios",
            "estado",
            "estado_display",
            "mensaje_admin",
            "fecha_solicitud",
            "ultima_modificacion",
        ]

        read_only_fields = fields

class ReservaCreacionSerializer(serializers.ModelSerializer):

    cantidad_asistentes = serializers.IntegerField(
        min_value=1,
        max_value=32767,
        required=False,
        default=1,
    )
    class Meta:
        model = ReservaObservacion
        fields = [
            "id",
            "objetivo",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "cantidad_asistentes",
            "comentarios",
        ]
        read_only_fields = ["id"]


    def validate(self, attrs):
        # 1. Conservar las validaciones existentes.
        attrs = validar_fecha_y_horario(attrs)

        error = ReservaObservacion.error_aforo(
            attrs["fecha"],
            attrs.get("cantidad_asistentes", 1),
            attrs["hora_inicio"],
            attrs["hora_fin"],
        )

        if error:
            raise serializers.ValidationError({
                "cantidad_asistentes": error
            })

        # 2. En pruebas o modo de aviso no se bloquean reservas.
        if settings.WEATHER_MODE != "REAL_BLOQUEO":
            return attrs

        # 3. Impedir el uso operativo sin verificaciones.
        fuente_verificada = getattr(
            settings, "WINDY_REAL_VERIFIED", False
        )

        criterios_aprobados = getattr(
            settings, "WEATHER_CRITERIA_APPROVED", False
        )

        if not fuente_verificada or not criterios_aprobados:
            raise serializers.ValidationError({
                "non_field_errors": [
                    "El bloqueo meteorológico no está habilitado "
                    "para operar. La fuente y los criterios "
                    "deben ser verificados por el Observatorio."
                ]
            })

        # 4. Consultar las condiciones de todo el intervalo.
        resultado = consultar_condiciones_windy(
            attrs["fecha"],
            attrs["hora_inicio"],
            attrs["hora_fin"],
        )

        # 5. Aplicar la política meteorológica centralizada.
        if debe_bloquear_por_clima(
            resultado.get("estado"),
            fuente_real_verificada=fuente_verificada,
        ):
            raise serializers.ValidationError({
                "non_field_errors": [
                    "Las condiciones meteorológicas previstas "
                    "son desfavorables para este horario. "
                    "Selecciona otra fecha u horario."
                ]
            })

        # Sin datos o error de pronóstico:
        # no declarar favorable el clima.
        # La solicitud continúa a revisión administrativa.
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        error = ReservaObservacion.error_aforo(
            validated_data["fecha"],
            validated_data.get("cantidad_asistentes", 1),
            validated_data["hora_inicio"],
            validated_data["hora_fin"],
        )

        if error:
            raise serializers.ValidationError({
                "cantidad_asistentes": error
            })

        return super().create(validated_data)

class ConsultaDisponibilidadSerializer(serializers.Serializer):
    fecha = serializers. DateField()
    hora_inicio = serializers.TimeField()
    hora_fin = serializers.TimeField()

    def validate(self, attrs):
        return validar_fecha_y_horario(attrs)

class RegistroUsuarioSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=150)
    apellidos = serializers.CharField(
            max_length=150,
            required=False,
            allow_blank=True,
            default=""
        )
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False
    )

    tipo_usuario = serializers.ChoiceField(
        choices=PerfilUsuario.TipoUsuario.choices,
        required=False,
        default=PerfilUsuario.TipoUsuario.NO_ESPECIFICADO,
    )

    def validate_email(self, value):
        email = value.strip().lower()

        if get_user_model().objects.filter(
            username__iexact=email
        ).exists():
            raise serializers.ValidationError(
                "Este correo ya está registrado."
            )

        return email

    def validate(self, attrs):
        User = get_user_model()

        usuario = User(
            username=attrs["email"],
            email=attrs["email"],
            first_name=attrs["nombre"],
            last_name=attrs.get("apellidos", ""),
        )

        try:
            validate_password(
                attrs["password"],
                user=usuario
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError({
                "password": error.messages
            })

        return attrs

    @transaction.atomic
    def create(self, validated_data):
        User = get_user_model()

        usuario = User.objects.create_user(
            username=validated_data["email"],
            email=validated_data["email"],
            first_name=validated_data["nombre"],
            last_name=validated_data.get("apellidos", ""),
            password=validated_data["password"],
        )

        PerfilUsuario.objects.create(
            usuario=usuario,
            tipo_usuario=validated_data["tipo_usuario"],
        )

        return usuario