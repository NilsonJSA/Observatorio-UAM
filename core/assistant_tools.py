from datetime import date

from django.utils import timezone
from rest_framework.exceptions import (
    PermissionDenied,
    ValidationError,
)

from .models import ReservaObservacion

import uuid

from django.core import signing
from django.db import transaction, IntegrityError

from .serializers import (
    ReservaCreacionSerializer,
    ConsultaDisponibilidadSerializer,
)

def verificar_usuario(usuario):
    if (
        not usuario.is_authenticated
        or not usuario.is_active
    ):
        raise PermissionDenied(
            "Debes iniciar sesión para realizar esta consulta."
        )

def consultar_cupos(usuario, fecha, hora_inicio, hora_fin):
    verificar_usuario(usuario)

    serializer = ConsultaDisponibilidadSerializer(
        data={
            "fecha": fecha,
            "hora_inicio": hora_inicio,
            "hora_fin": hora_fin,
        }
    )

    serializer.is_valid(raise_exception=True)
    datos = serializer.validated_data

    aforo = ReservaObservacion.obtener_aforo(
        datos["fecha"],
        datos["hora_inicio"],
        datos["hora_fin"],
    )

    return {
        "fecha": datos["fecha"].isoformat(),
        "hora_inicio": datos["hora_inicio"].strftime("%H:%M"),
        "hora_fin": datos["hora_fin"].strftime("%H:%M"),
        "aforo_maximo": aforo["maximo"],
        "cupos_disponibles": aforo["disponibles"],
        "unidad_aforo": "intervalo",
        "requiere_aprobacion": True,
    }

def consultar_mis_reservas(usuario):
    verificar_usuario(usuario)

    reservas = (
        ReservaObservacion.objects
        .filter(usuario=usuario)
        .order_by("-fecha_solicitud", "-pk")
        .values(
            "id",
            "objetivo",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "cantidad_asistentes",
            "estado",
        )[:5]
    )

    objetivos = dict(ReservaObservacion.OBJETIVOS_CHOICES)
    estados = dict(ReservaObservacion.ESTADOS_CHOICES)

    return {
        "reservas": [
            {
                "id": reserva["id"],
                "objetivo": objetivos.get(
                    reserva["objetivo"], "No especificado"
                ),
                "fecha": reserva["fecha"].isoformat(),
                "hora_inicio": reserva["hora_inicio"].strftime("%H:%M"),
                "hora_fin": reserva["hora_fin"].strftime("%H:%M"),
                "cantidad_asistentes": reserva["cantidad_asistentes"],
                "estado": estados.get(
                    reserva["estado"], "Estado desconocido"
                ),
            }
            for reserva in reservas
        ],
        "limite_resultados": 5,
    }


def ejecutar_consulta(usuario, nombre, argumentos):
    verificar_usuario(usuario)

    if not isinstance(argumentos, dict):
        raise ValidationError("Argumentos inválidos.")

    if nombre == "consultar_cupos":
        if set(argumentos) != {
            "fecha",
            "hora_inicio",
            "hora_fin",
        }:
            raise ValidationError(
                "Debes proporcionar la fecha, "
                "la hora de inicio y la hora de finalización."
            )

        return consultar_cupos(
            usuario,
            argumentos["fecha"],
            argumentos["hora_inicio"],
            argumentos["hora_fin"],
        )

    if nombre == "consultar_mis_reservas":
        if argumentos:
            raise ValidationError(
                "Esta consulta no admite argumentos."
            )

        return consultar_mis_reservas(usuario)

    raise PermissionDenied(
        "La operación solicitada no está autorizada."
    )

def formatear_consulta(nombre, resultado):

    if nombre == "consultar_cupos":
        fecha = date.fromisoformat(
            resultado["fecha"]
        ).strftime("%d/%m/%Y")

        inicio = resultado["hora_inicio"]
        fin = resultado["hora_fin"]
        disponibles = resultado["cupos_disponibles"]
        maximo = resultado["aforo_maximo"]

        return (
            f"**Disponibilidad para el {fecha}**\n\n"
            f"- Horario: {inicio} a {fin}.\n"
            f"- Capacidad máxima simultánea: {maximo} visitantes.\n"
            f"- Plazas disponibles: {disponibles}.\n\n"
            "Los cupos corresponden a todo el intervalo "
            "seleccionado y están sujetos a cambios. "
            "Las solicitudes requieren aprobación administrativa."
        )

    if nombre == "consultar_mis_reservas":
        reservas = resultado["reservas"]

        if not reservas:
            return "Todavía no tienes solicitudes de observación."

        lineas = [
            "**Tus solicitudes más recientes**",
            "",
        ]

        for reserva in reservas:
            fecha = date.fromisoformat(
                reserva["fecha"]
            ).strftime("%d/%m/%Y")

            lineas.extend([
                f"**Solicitud #{reserva['id']}**",
                f"- Objetivo: {reserva['objetivo']}",
                f"- Fecha: {fecha}",
                (
                    f"- Horario: {reserva['hora_inicio']} "
                    f"a {reserva['hora_fin']}"
                ),
                (
                    f"- Asistentes: "
                    f"{reserva['cantidad_asistentes']}"
                ),
                f"- Estado: {reserva['estado']}",
                "",
            ])

        lineas.append(
            "Puedes consultar más detalles en tu perfil."
        )

        return "\n".join(lineas)

    raise PermissionDenied(
        "La operación solicitada no está autorizada."
    )

BORRADOR_SALT = "astrouam.nova.reserva.v1"
BORRADOR_DURACION = 600


def preparar_solicitud(usuario, argumentos):
    verificar_usuario(usuario)

    campos = {
        "objetivo",
        "fecha",
        "hora_inicio",
        "hora_fin",
        "cantidad_asistentes",
    }

    if (
        not isinstance(argumentos, dict)
        or set(argumentos) != campos
    ):
        raise ValidationError(
            "Debes proporcionar todos los datos de la solicitud."
        )

    if type(argumentos["cantidad_asistentes"]) is not int:
        raise ValidationError(
            "La cantidad de asistentes debe ser un número entero."
        )

    serializer = ReservaCreacionSerializer(
        data=argumentos
    )

    serializer.is_valid(raise_exception=True)

    datos = serializer.validated_data

    datos_borrador = {
        "objetivo": datos["objetivo"],
        "fecha": datos["fecha"].isoformat(),
        "hora_inicio": datos["hora_inicio"].strftime("%H:%M"),
        "hora_fin": datos["hora_fin"].strftime("%H:%M"),
        "cantidad_asistentes": datos["cantidad_asistentes"],
    }

    contenido = {
        "usuario": str(usuario.pk),
        "operacion": str(uuid.uuid4()),
        "datos": datos_borrador,
    }

    token = signing.dumps(
        contenido,
        salt=BORRADOR_SALT,
    )

    return {
        "token": token,
        "datos": datos_borrador,
        "expira_segundos": BORRADOR_DURACION,
    }


def confirmar_solicitud(usuario, token):
    verificar_usuario(usuario)

    if not isinstance(token, str) or len(token) > 4096:
        raise ValidationError("Borrador inválido.")

    try:
        contenido = signing.loads(
            token,
            salt=BORRADOR_SALT,
            max_age=BORRADOR_DURACION,
        )

    except signing.SignatureExpired:
        raise ValidationError(
            "La solicitud de confirmación expiró. "
            "Pide a NOVA que prepare otra."
        ) from None

    except signing.BadSignature:
        raise ValidationError(
            "La solicitud de confirmación no es válida."
        ) from None

    if contenido["usuario"] != str(usuario.pk):
        raise PermissionDenied(
            "Esta solicitud no pertenece a tu cuenta."
        )

    operacion = uuid.UUID(contenido["operacion"])

    try:
        with transaction.atomic():

            existente = ReservaObservacion.objects.filter(
                nova_operacion_id=operacion,
                usuario=usuario,
            ).first()

            if existente:
                return existente, False

            serializer = ReservaCreacionSerializer(
                data=contenido["datos"]
            )

            serializer.is_valid(raise_exception=True)

            reserva = serializer.save(
                usuario=usuario,
                nova_operacion_id=operacion,
            )

            return reserva, True

    except IntegrityError:
        existente = ReservaObservacion.objects.filter(
            nova_operacion_id=operacion,
            usuario=usuario,
        ).first()

        if existente:
            return existente, False

        raise