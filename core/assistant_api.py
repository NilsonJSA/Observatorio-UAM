from django.conf import settings
from django.views.decorators.cache import never_cache

from rest_framework import serializers, status
from rest_framework.authentication import (
    SessionAuthentication,
    TokenAuthentication,
)
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from .assistant_client import ErrorAsistente, responder_mensaje

class SesionAsistenteConCSRF(SessionAuthentication):
    """
    Conserva la autenticacion por sesion y comprueba CSRF
    tambien para visitantes que no han iniciado sesion.
    """

    def authenticate(self, request):
        resultado = super().authenticate(request)

        if resultado is None:
            self.enforce_csrf(request)

        return resultado

class MensajeAsistenteSerializer(serializers.Serializer):
    mensaje = serializers.CharField(
        trim_whitespace=True,
        allow_blank=False,
        error_messages={
            "required": "Escribe una pregunta.",
            "blank": "Escribe una pregunta.",
            "invalid": "El mensaje debe ser texto.",
        },
    )

    def validate_mensaje(self, value):
        # No aceptar numeros u objetos como si fueran mensajes.
        if not isinstance(self.initial_data.get("mensaje"), str):
            raise serializers.ValidationError(
                "El mensaje debe ser texto."
            )

        limite = settings.AI_MAX_INPUT_CHARS

        if len(value) > limite:
            raise serializers.ValidationError(
                f"El limite es {limite} caracteres."
            )

        return value

class AsistenteThrottleBase(UserRateThrottle):
    """
    En el entorno local usamos la IP de la conexion.
    No confiamos en cabeceras de IP enviadas por el cliente.
    """

    def get_ident(self, request):
        return request.META.get("REMOTE_ADDR") or "sin-ip"


class AsistenteMinutoThrottle(AsistenteThrottleBase):
    scope = "asistente_minuto"

    def get_rate(self):
        return getattr(settings, "AI_RATE_MINUTE", "5/min")


class AsistenteDiaThrottle(AsistenteThrottleBase):
    scope = "asistente_dia"

    def get_rate(self):
        return getattr(settings, "AI_RATE_DAY", "30/day")

@never_cache
@api_view(["POST"])
@authentication_classes([
    TokenAuthentication,
    SesionAsistenteConCSRF,
])
@permission_classes([AllowAny])
@throttle_classes([
    AsistenteMinutoThrottle,
    AsistenteDiaThrottle,
])

def conversar_asistente(request):
    if not settings.AI_ENABLED:
        return Response(
            {
                "codigo": "desactivado",
                "detail": "El asistente esta desactivado.",
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    serializer = MensajeAsistenteSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        # Solo se envia el texto validado.
        # No se envian cuentas, tokens ni reservas del usuario.
        resultado = responder_mensaje(
            serializer.validated_data["mensaje"]
        )

    except ErrorAsistente as error:
        if error.codigo in ("mensaje_invalido", "mensaje_largo"):
            codigo_http = status.HTTP_400_BAD_REQUEST
            mensaje = str(error)

        elif error.codigo == "timeout":
            codigo_http = status.HTTP_504_GATEWAY_TIMEOUT
            mensaje = (
                "El asistente no respondio a tiempo. "
                "Intenta mas tarde."
            )

        elif error.codigo in (
            "desactivado",
            "configuracion",
            "conexion",
            "http_401",
            "http_403",
            "http_404",
            "http_429",
        ):
            codigo_http = status.HTTP_503_SERVICE_UNAVAILABLE
            mensaje = (
                "El asistente no esta disponible temporalmente."
            )

        else:
            codigo_http = status.HTTP_502_BAD_GATEWAY
            mensaje = (
                "No fue posible obtener una respuesta del asistente."
            )

        return Response(
            {
                "codigo": error.codigo,
                "detail": mensaje,
            },
            status=codigo_http,
        )

    # Exponer solamente los campos necesarios para el chat.
    return Response({
        "nombre": resultado["nombre"],
        "respuesta": resultado["respuesta"],
    })