from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import ReservaObservacion


@override_settings(WEATHER_MODE="PRUEBAS")
class ReprogramacionTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.usuario = User.objects.create_user(
            username="usuario_reprogramacion",
            password="ClavePrueba234!",
        )

        self.otro_usuario = User.objects.create_user(
            username="usuario_ajeno_reprogramacion",
            password="ClavePrueba234!",
        )

        self.fecha = timezone.localdate() + timedelta(days=10)
        self.nueva_fecha = self.fecha + timedelta(days=1)

        self.reserva = ReservaObservacion.objects.create(
            usuario=self.usuario,
            objetivo="saturno",
            fecha=self.fecha,
            hora_inicio=time(19, 0),
            hora_fin=time(20, 0),
            cantidad_asistentes=5,
            estado="1_admin",
        )

        self.url = reverse(
            "reprogramar_reserva",
            args=[self.reserva.pk],
        )

        self.datos = {
            "fecha": self.nueva_fecha.isoformat(),
            "hora_inicio": "20:00",
            "hora_fin": "21:00",
        }

        self.client.force_login(self.usuario)

    def test_reprogramacion_conserva_historial(self):
        respuesta = self.client.post(self.url, self.datos)

        self.assertEqual(respuesta.status_code, 302)

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "reprogramada")

        nueva = ReservaObservacion.objects.get(
            reserva_origen=self.reserva
        )

        self.assertEqual(nueva.estado, "1_admin")
        self.assertEqual(nueva.usuario, self.usuario)
        self.assertEqual(nueva.fecha, self.nueva_fecha)
        self.assertEqual(ReservaObservacion.objects.count(), 2)

        self.assertEqual(
            ReservaObservacion.obtener_aforo(
                self.fecha,
                time(19, 0),
                time(20, 0),
            )["disponibles"],
            15,
        )

        self.assertEqual(
            ReservaObservacion.obtener_aforo(
                self.nueva_fecha,
                time(20, 0),
                time(21, 0),
            )["ocupados"],
            5,
        )

    def test_reprogramacion_aprobada_vuelve_a_revision(self):
        self.reserva.estado = "aprobada"
        self.reserva.save(update_fields=["estado"])

        respuesta = self.client.post(self.url, self.datos)

        self.assertEqual(respuesta.status_code, 302)

        nueva = ReservaObservacion.objects.get(
            reserva_origen=self.reserva
        )

        self.assertEqual(nueva.estado, "1_admin")

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "reprogramada")

    def test_reprogramacion_mismo_dia_con_aforo_completo(self):
        ReservaObservacion.objects.create(
            usuario=self.otro_usuario,
            objetivo="luna",
            fecha=self.fecha,
            hora_inicio=time(19, 0),
            hora_fin=time(21, 0),
            cantidad_asistentes=10,
            estado="1_admin",
        )

        respuesta = self.client.post(
            self.url,
            {
                "fecha": self.fecha.isoformat(),
                "hora_inicio": "19:30",
                "hora_fin": "20:30",
            },
        )

        self.assertEqual(respuesta.status_code, 302)

        self.reserva.refresh_from_db()

        self.assertEqual(
            self.reserva.estado,
            "reprogramada",
        )

        self.assertTrue(
            ReservaObservacion.objects.filter(
                reserva_origen=self.reserva
            ).exists()
        )

        aforo_anterior = ReservaObservacion.obtener_aforo(
            self.fecha,
            time(19, 0),
            time(19, 30),
        )

        aforo_nuevo = ReservaObservacion.obtener_aforo(
            self.fecha,
            time(19, 30),
            time(20, 30),
        )

        self.assertEqual(
            aforo_anterior["ocupados"], 10
        )

        self.assertEqual(
            aforo_nuevo["ocupados"], 15
        )

    def test_aforo_lleno_revierte_reprogramacion(self):
        ReservaObservacion.objects.create(
            usuario=self.otro_usuario,
            objetivo="marte",
            fecha=self.nueva_fecha,
            hora_inicio=time(20, 0),
            hora_fin=time(21, 0),
            cantidad_asistentes=15,
            estado="aprobada",
        )

        respuesta = self.client.post(self.url, self.datos)

        self.assertEqual(respuesta.status_code, 302)

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "1_admin")
        self.assertEqual(ReservaObservacion.objects.count(), 2)
        self.assertEqual(
            ReservaObservacion.obtener_aforo(
                self.fecha,
                time(19, 0),
                time(20, 0),
            )["ocupados"],
            5,
        )

        self.assertEqual(
            ReservaObservacion.obtener_aforo(
                self.nueva_fecha,
                time(20, 0),
                time(21, 0),
            )["ocupados"],
            15,
        )

    def test_no_permite_mismo_horario(self):
        respuesta = self.client.post(
            self.url,
            {
                "fecha": self.fecha.isoformat(),
                "hora_inicio": "19:00",
                "hora_fin": "20:00",
            },
        )

        self.assertEqual(respuesta.status_code, 302)

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "1_admin")
        self.assertEqual(ReservaObservacion.objects.count(), 1)

    def test_no_reprograma_reserva_ajena(self):
        self.client.force_login(self.otro_usuario)

        respuesta = self.client.post(self.url, self.datos)

        self.assertEqual(respuesta.status_code, 404)

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "1_admin")
        self.assertEqual(ReservaObservacion.objects.count(), 1)

    def test_no_reprograma_observacion_pasada(self):
        self.reserva.fecha = timezone.localdate() - timedelta(days=1)
        self.reserva.save(update_fields=["fecha"])

        respuesta = self.client.post(self.url, self.datos)

        self.assertEqual(respuesta.status_code, 302)

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "1_admin")
        self.assertEqual(ReservaObservacion.objects.count(), 1)

    def test_no_reprograma_estados_no_permitidos(self):
        estados = (
            "rechazada",
            "cancelada_usuario",
            "reprogramada",
            "finalizada",
            "reprogramar",
            "2_cartera",
            "3_director",
        )

        for estado in estados:
            with self.subTest(estado=estado):
                self.reserva.estado = estado
                self.reserva.save(update_fields=["estado"])

                respuesta = self.client.post(
                    self.url,
                    self.datos,
                )

                self.assertEqual(respuesta.status_code, 302)

                self.reserva.refresh_from_db()
                self.assertEqual(self.reserva.estado, estado)
                self.assertEqual(
                    ReservaObservacion.objects.count(), 1
                )

    def test_requiere_post_y_autenticacion(self):
        respuesta = self.client.get(self.url)

        self.assertEqual(respuesta.status_code, 405)

        self.client.logout()

        respuesta = self.client.post(self.url, self.datos)

        self.assertEqual(respuesta.status_code, 302)

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.estado, "1_admin")