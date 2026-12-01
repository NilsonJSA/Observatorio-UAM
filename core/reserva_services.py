from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone as django_timezone

from .models import ReservaObservacion
from .serializers import ReservaCreacionSerializer


@transaction.atomic
def cancelar_reserva(usuario, reserva_id):

    reserva = get_object_or_404(
        ReservaObservacion.objects.select_for_update(),
        pk=reserva_id,
        usuario=usuario,
    )

    if reserva.estado not in ReservaObservacion.ESTADOS_CON_CUPO:
        raise ValueError(
            "Esta solicitud ya no puede cancelarse."
        )

    ahora = django_timezone.localtime()

    if (
        reserva.fecha < ahora.date()
        or (
            reserva.fecha == ahora.date()
            and reserva.hora_inicio <= ahora.time()
        )
    ):
        raise ValueError(
            "No puedes cancelar una observación que ya comenzó."
        )

    reserva.estado = "cancelada_usuario"

    reserva.save(
        update_fields=["estado", "ultima_modificacion"]
    )

    return reserva

@transaction.atomic
def reprogramar_reserva(usuario, reserva_id, datos):
    with transaction.atomic():
        reserva = get_object_or_404(
            ReservaObservacion.objects.select_for_update(),
            pk=reserva_id,
            usuario=usuario,
        )

        if reserva.estado not in ("1_admin", "aprobada"):
            raise ValueError(
                "Esta solicitud no admite reprogramación."
            )

        ahora = django_timezone.localtime()

        if (
            reserva.fecha < ahora.date()
            or (
                reserva.fecha == ahora.date()
                and reserva.hora_inicio <= ahora.time()
            )
        ):
            raise ValueError(
                "No puedes reprogramar una observación que ya comenzó."
            )

        # Liberar provisionalmente el cupo original.
        # Si algo falla, la transacción revierte este cambio.
        reserva.estado = "reprogramada"
        reserva.save(
            update_fields=["estado", "ultima_modificacion"]
        )

        serializer = ReservaCreacionSerializer(
            data={
                "objetivo": reserva.objetivo,
                "fecha": datos.get("fecha", ""),
                "hora_inicio": datos.get("hora_inicio", ""),
                "hora_fin": datos.get("hora_fin", ""),
                "cantidad_asistentes": reserva.cantidad_asistentes,
                "comentarios": reserva.comentarios or "",
            }
        )

        serializer.is_valid(raise_exception=True)

        nuevos = serializer.validated_data

        if (
            nuevos["fecha"] == reserva.fecha
            and nuevos["hora_inicio"] == reserva.hora_inicio
            and nuevos["hora_fin"] == reserva.hora_fin
        ):
            raise ValueError(
                "Debes seleccionar una fecha u horario diferente."
            )

        return serializer.save(
            usuario=usuario,
            reserva_origen=reserva,
        )
