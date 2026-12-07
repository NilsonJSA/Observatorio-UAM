
from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import ReservaObservacion


class CancelacionReservaTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.usuario = User.objects.create_user(
            username="usuario_cancelacion",
            password="ClavePrueba234!",
        )

        self.otro_usuario = User.objects.create_user(
            username="usuario_ajeno_cancelacion",
            password="ClavePrueba234!",
        )

        self.reserva = ReservaObservacion.objects.create(
            usuario=self.usuario,
            objetivo="saturno",
            fecha=timezone.localdate() + timedelta(days=5),
            hora_inicio=time(19, 0),
            hora_fin=time(20, 0),
            cantidad_asistentes=5,
            estado="1_admin",
        )

        self.url = reverse(
            "cancelar_reserva",
            args=[self.reserva.pk],
        )

        self.client.force_login(self.usuario)

    def test_usuario_cancela_reserva_pendiente(self):
        respuesta = self.client.post(self.url)

        self.assertEqual(respuesta.status_code, 302)

        self.reserva.refresh_from_db()
        self.assertEqual(
            self.reserva.estado,
            "cancelada_usuario",
        )

        self.assertEqual(
            ReservaObservacion.objects.count(),
            1,
        )

        aforo = ReservaObservacion.obtener_aforo(
            self.reserva.fecha,
            self.reserva.hora_inicio,
            self.reserva.hora_fin,
        )
        self.assertEqual(aforo["disponibles"], 15)

    def test_usuario_cancela_reserva_aprobada(self):
        self.reserva.estado = "aprobada"
        self.reserva.save(update_fields=["estado"])

        respuesta = self.client.post(self.url)

        self.assertEqual(respuesta.status_code, 302)

        self.reserva.refresh_from_db()
        self.assertEqual(
            self.reserva.estado,
            "cancelada_usuario",
        )

    def test_no_puede_cancelar_reserva_ajena(self):
        self.client.force_login(self.otro_usuario)

        respuesta = self.client.post(self.url)

        self.assertEqual(respuesta.status_code, 404)

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "1_admin")

    def test_cancelacion_requiere_login(self):
        self.client.logout()

        respuesta = self.client.post(self.url)

        self.assertEqual(respuesta.status_code, 302)

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "1_admin")

    def test_cancelacion_no_permite_get(self):
        respuesta = self.client.get(self.url)

        self.assertEqual(respuesta.status_code, 405)

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "1_admin")

    def test_no_cancela_observacion_pasada(self):
        self.reserva.fecha = (
            timezone.localdate() - timedelta(days=1)
        )
        self.reserva.save(update_fields=["fecha"])

        respuesta = self.client.post(self.url)

        self.assertEqual(respuesta.status_code, 302)

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "1_admin")

    def test_no_cancela_estados_cerrados(self):
        estados = (
            "rechazada",
            "reprogramar",
            "cancelada_usuario",
            "finalizada",
        )

        for estado in estados:
            with self.subTest(estado=estado):
                self.reserva.estado = estado
                self.reserva.save(update_fields=["estado"])

                respuesta = self.client.post(self.url)

                self.assertEqual(
                    respuesta.status_code, 302
                )

                self.reserva.refresh_from_db()
                self.assertEqual(
                    self.reserva.estado, estado
                )
