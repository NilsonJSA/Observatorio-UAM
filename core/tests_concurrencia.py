
from concurrent.futures import ThreadPoolExecutor
from datetime import time, timedelta
from threading import Barrier

from django.contrib.auth import get_user_model
from django.db import connection, connections, close_old_connections
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from rest_framework.exceptions import ValidationError

from .models import ReservaObservacion
from .serializers import ReservaCreacionSerializer


@override_settings(WEATHER_MODE="PRUEBAS")
class ConcurrenciaAforoTests(TransactionTestCase):

    def setUp(self):
        User = get_user_model()

        usuario_existente = User.objects.create_user(
            username="concurrencia_existente"
        )

        self.usuario_a = User.objects.create_user(
            username="concurrencia_a"
        )

        self.usuario_b = User.objects.create_user(
            username="concurrencia_b"
        )

        self.fecha = timezone.localdate() + timedelta(days=10)

        ReservaObservacion.objects.create(
            usuario=usuario_existente,
            objetivo="luna",
            fecha=self.fecha,
            hora_inicio=time(19, 0),
            hora_fin=time(20, 0),
            cantidad_asistentes=12,
            estado="aprobada",
        )

    def test_solicitudes_concurrentes_no_superan_aforo(self):
        nombre_bd = str(connection.settings_dict["NAME"])

        if (
            connection.vendor != "sqlite"
            or nombre_bd == ":memory:"
            or "mode=memory" in nombre_bd
        ):
            self.skipTest(
                "Ejecutar con observatorio_uam.settings_pruebas."
            )

        self.assertEqual(
            connection.settings_dict["OPTIONS"].get(
                "transaction_mode"
            ),
            "IMMEDIATE",
        )

        barrera = Barrier(2)

        datos = {
            "objetivo": "saturno",
            "fecha": self.fecha.isoformat(),
            "hora_inicio": "19:00",
            "hora_fin": "20:00",
            "cantidad_asistentes": 3,
        }

        def intentar_reserva(usuario_id):
            close_old_connections()

            try:
                usuario = get_user_model().objects.get(
                    pk=usuario_id
                )

                serializer = ReservaCreacionSerializer(
                    data=datos.copy()
                )

                # Ambos usuarios encuentran inicialmente
                # las mismas tres plazas disponibles.
                serializer.is_valid(raise_exception=True)

                # Sincronizar los hilos antes de guardar.
                barrera.wait(timeout=10)

                try:
                    serializer.save(usuario=usuario)
                    return "aceptada"

                except ValidationError as error:
                    if "cantidad_asistentes" not in error.detail:
                        raise

                    if "Cupo insuficiente" not in str(error.detail):
                        raise

                    return "rechazada"

            finally:
                connections["default"].close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futuros = [
                executor.submit(
                    intentar_reserva,
                    self.usuario_a.pk,
                ),
                executor.submit(
                    intentar_reserva,
                    self.usuario_b.pk,
                ),
            ]

            resultados = [
                futuro.result(timeout=30)
                for futuro in futuros
            ]

        self.assertCountEqual(
            resultados,
            ["aceptada", "rechazada"],
        )

        aforo = ReservaObservacion.obtener_aforo(
            self.fecha,
            time(19, 0),
            time(20, 0),
        )

        self.assertEqual(aforo["ocupados"], 15)
        self.assertEqual(aforo["disponibles"], 0)
        self.assertEqual(
            ReservaObservacion.objects.count(),
            2,
        )

        print("\n--- EVIDENCIA EA-06 ---")
        print("Motor: SQLite en archivo")
        print("Transacciones: IMMEDIATE")
        print("Ocupacion inicial: 12/15")
        print(f"Solicitud A: {resultados[0]}")
        print(f"Solicitud B: {resultados[1]}")
        print(f"Ocupacion final: {aforo['ocupados']}/15")
        print(f"Cupos restantes: {aforo['disponibles']}")
        print("Registros persistidos: 2")
        print("--- FIN EVIDENCIA EA-06 ---")
