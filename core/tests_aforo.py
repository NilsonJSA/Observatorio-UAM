from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import ReservaObservacion

from rest_framework.exceptions import ValidationError as DRFValidationError
from .serializers import ReservaCreacionSerializer


@override_settings(WEATHER_MODE="PRUEBAS")
class AforoTests(APITestCase):

    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="prueba_aforo",
            password="ClavePrueba234!",
        )

        self.client.force_authenticate(user=self.usuario)

        self.fecha = timezone.localdate() + timedelta(days=10)

        self.datos = {
            "objetivo": "saturno",
            "fecha": self.fecha.isoformat(),
            "hora_inicio": "19:00",
            "hora_fin": "20:00",
            "cantidad_asistentes": 1,
        }

    def crear_existente(
        self,
        cantidad,
        estado="1_admin",
        *,
        inicio=time(19, 0),
        fin=time(20, 0),
    ):
        return ReservaObservacion.objects.create(
            usuario=self.usuario,
            objetivo="luna",
            fecha=self.fecha,
            hora_inicio=inicio,
            hora_fin=fin,
            cantidad_asistentes=cantidad,
            estado=estado,
        )

    def test_bloquea_al_completar_quince(self):
        self.crear_existente(10)

        primera = self.client.post(
            "/api/reservas/",
            {**self.datos, "cantidad_asistentes": 5},
            format="json",
        )

        segunda = self.client.post(
            "/api/reservas/",
            self.datos,
            format="json",
        )

        self.assertEqual(primera.status_code, 201)
        self.assertEqual(segunda.status_code, 400)
        self.assertEqual(
            ReservaObservacion.objects.count(), 2
        )

    def test_solo_cuentan_estados_activos(self):
        self.crear_existente(10, "2_cartera")
        self.crear_existente(3, "aprobada")
        self.crear_existente(15, "rechazada")
        self.crear_existente(15, "reprogramar")
        self.crear_existente(15, "finalizada")

        respuesta = self.client.post(
            "/api/reservas/",
            {**self.datos, "cantidad_asistentes": 2},
            format="json",
        )

        self.assertEqual(respuesta.status_code, 201)

    def test_formulario_web_respeta_el_aforo(self):
        self.crear_existente(15)

        cliente = Client()
        cliente.force_login(self.usuario)

        respuesta = cliente.post(
            "/agendar/",
            self.datos,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Cupo insuficiente")
        self.assertEqual(
            ReservaObservacion.objects.count(), 1
        )

    def test_disponibilidad_informa_plazas(self):
        self.crear_existente(11)

        respuesta = self.client.get(
            "/api/disponibilidad/",
            {
                "fecha": self.fecha.isoformat(),
                "hora_inicio": "19:00",
                "hora_fin": "20:00",
            },
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.data["aforo_maximo"], 15
        )
        self.assertEqual(
            respuesta.data["asistentes_comprometidos"], 11
        )
        self.assertEqual(
            respuesta.data["cupos_disponibles"], 4
        )
        self.assertNotIn("usuario", respuesta.data)

    def test_validacion_del_modelo(self):
        self.crear_existente(14)

        nueva = ReservaObservacion(
            usuario=self.usuario,
            objetivo="saturno",
            fecha=self.fecha,
            hora_inicio=time(19, 0),
            hora_fin=time(20, 0),
            cantidad_asistentes=2,
        )

        with self.assertRaises(ValidationError):
            nueva.full_clean()

    def test_fechas_independientes(self):
        self.crear_existente(15)

        respuesta = self.client.post(
            "/api/reservas/",
            {
                **self.datos,
                "fecha": (
                    self.fecha + timedelta(days=1)
                ).isoformat(),
                "cantidad_asistentes": 15,
            },
            format="json",
        )

        self.assertEqual(respuesta.status_code, 201)

    def test_admin_no_supera_aforo(self):
        self.crear_existente(14)

        administrador = get_user_model().objects.create_superuser(
            username="admin_aforo",
            email="admin_aforo@example.com",
            password="ClavePrueba234!",
        )

        cliente = Client()
        cliente.force_login(administrador)

        respuesta = cliente.post(
            "/admin/core/reservaobservacion/add/",
            {
                "usuario": self.usuario.pk,
                "objetivo": "saturno",
                "fecha": self.fecha.isoformat(),
                "hora_inicio": "19:30",
                "hora_fin": "20:30",
                "cantidad_asistentes": "2",
                "estado": "1_admin",
                "comentarios": "",
                "mensaje_admin": "",
                "_save": "Guardar",
            },
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Cupo insuficiente")
        self.assertEqual(
            ReservaObservacion.objects.count(), 1
        )

    def test_dos_solicitudes_no_superan_aforo(self):
        # Solo quedan tres plazas.
        self.crear_existente(12)

        datos = {
            **self.datos,
            "cantidad_asistentes": 3,
        }

        primera = ReservaCreacionSerializer(data=datos)
        segunda = ReservaCreacionSerializer(data=datos)

        # Ambas comprueban disponibilidad antes de guardar.
        self.assertTrue(primera.is_valid(), primera.errors)
        self.assertTrue(segunda.is_valid(), segunda.errors)

        # La primera ocupa las tres plazas restantes.
        primera.save(usuario=self.usuario)

        # La segunda debe volver a comprobar el aforo.
        with self.assertRaises(DRFValidationError):
            segunda.save(usuario=self.usuario)

        aforo = ReservaObservacion.obtener_aforo(
            self.fecha,
            time(19, 0),
            time(20,0),
        )

        self.assertEqual(aforo["ocupados"], 15)
        self.assertEqual(aforo["disponibles"], 0)
        self.assertEqual(
            ReservaObservacion.objects.count(), 2
        )

    def cliente_director(self):
        director = get_user_model().objects.create_superuser(
            username="director_prueba",
            email="director@example.com",
            password="ClavePrueba234!",
        )

        cliente = Client()
        cliente.force_login(director)
        return cliente

    def test_director_aprueba_solicitud(self):
        reserva = self.crear_existente(5)

        respuesta = self.cliente_director().post(
            f"/admin/core/reservaobservacion/{reserva.pk}/change/",
            {
                "estado": "aprobada",
                "mensaje_admin": "Solicitud autorizada.",
                "_save": "Guardar",
            },
        )

        self.assertEqual(respuesta.status_code, 302)

        reserva.refresh_from_db()
        self.assertEqual(reserva.estado, "aprobada")
        self.assertEqual(
            ReservaObservacion.obtener_aforo(
                self.fecha,
                time(19, 0),
                time(20, 0),
            )["ocupados"],
            5,
        )

    def test_director_rechaza_y_libera_aforo(self):
        reserva = self.crear_existente(10)

        respuesta = self.cliente_director().post(
            f"/admin/core/reservaobservacion/{reserva.pk}/change/",
            {
                "estado": "rechazada",
                "mensaje_admin": "Fecha no autorizada.",
                "_save": "Guardar",
            },
        )

        self.assertEqual(respuesta.status_code, 302)

        reserva.refresh_from_db()
        self.assertEqual(reserva.estado, "rechazada")
        self.assertEqual(
            ReservaObservacion.obtener_aforo(
                self.fecha,
                time(19, 0),
                time(20, 0),
            )["disponibles"],
            15,
        )

    def test_rechazo_requiere_motivo(self):
        reserva = self.crear_existente(5)

        respuesta = self.cliente_director().post(
            f"/admin/core/reservaobservacion/{reserva.pk}/change/",
            {
                "estado": "rechazada",
                "mensaje_admin": "",
                "_save": "Guardar",
            },
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(
            respuesta,
            "Indica el motivo del rechazo.",
        )

        reserva.refresh_from_db()
        self.assertEqual(reserva.estado, "1_admin")

    def test_empleado_no_puede_aprobar(self):
        reserva = self.crear_existente(3)

        empleado = get_user_model().objects.create_user(
            username="empleado_prueba",
            password="ClavePrueba234!",
            is_staff=True,
        )

        cliente = Client()
        cliente.force_login(empleado)

        respuesta = cliente.post(
            f"/admin/core/reservaobservacion/{reserva.pk}/change/",
            {
                "estado": "aprobada",
                "mensaje_admin": "",
                "_save": "Guardar",
            },
        )

        self.assertEqual(respuesta.status_code, 403)

        reserva.refresh_from_db()
        self.assertEqual(reserva.estado, "1_admin")

    def test_intervalo_vacio_tiene_quince_cupos(self):
        respuesta = self.client.get(
            "/api/disponibilidad/",
            {
                "fecha": self.fecha.isoformat(),
                "hora_inicio": "19:00",
                "hora_fin": "20:00",
            },
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.data["aforo_maximo"], 15
        )
        self.assertEqual(
            respuesta.data["asistentes_comprometidos"], 0
        )
        self.assertEqual(
            respuesta.data["cupos_disponibles"], 15
        )


    def test_horarios_consecutivos_misma_fecha(self):
        self.crear_existente(15)

        respuesta = self.client.post(
            "/api/reservas/",
            {
                **self.datos,
                "hora_inicio": "20:00",
                "hora_fin": "21:00",
                "cantidad_asistentes": 15,
            },
            format="json",
        )

        self.assertEqual(respuesta.status_code, 201)

        self.assertEqual(
            ReservaObservacion.objects.count(), 2
        )

        aforo = ReservaObservacion.obtener_aforo(
            self.fecha,
            time(20, 0),
            time(21, 0),
        )

        self.assertEqual(aforo["ocupados"], 15)
        self.assertEqual(aforo["disponibles"], 0)


    def test_aforo_solapamiento_parcial(self):
        self.crear_existente(
            3,
            inicio=time(18, 30),
            fin=time(20, 0),
        )

        self.crear_existente(
            1,
            inicio=time(19, 0),
            fin=time(20, 30),
        )

        escenarios = (
            (time(18, 30), time(19, 0), 12),
            (time(19, 0), time(20, 0), 11),
            (time(20, 0), time(20, 30), 14),
        )

        for inicio, fin, esperado in escenarios:
            with self.subTest(inicio=inicio, fin=fin):
                aforo = ReservaObservacion.obtener_aforo(
                    self.fecha,
                    inicio,
                    fin,
                )

                self.assertEqual(
                    aforo["disponibles"],
                    esperado,
                )

        rechazada = self.client.post(
            "/api/reservas/",
            {
                **self.datos,
                "cantidad_asistentes": 12,
            },
            format="json",
        )

        self.assertEqual(rechazada.status_code, 400)

        aceptada = self.client.post(
            "/api/reservas/",
            {
                **self.datos,
                "cantidad_asistentes": 11,
            },
            format="json",
        )

        self.assertEqual(aceptada.status_code, 201)


    def test_no_suma_reservas_que_no_coinciden(self):
        self.crear_existente(
            8,
            inicio=time(18, 0),
            fin=time(19, 0),
        )

        self.crear_existente(
            7,
            inicio=time(19, 0),
            fin=time(20, 0),
        )

        aforo = ReservaObservacion.obtener_aforo(
            self.fecha,
            time(18, 0),
            time(20, 0),
        )

        self.assertEqual(aforo["ocupados"], 8)
        self.assertEqual(aforo["disponibles"], 7)

        respuesta = self.client.post(
            "/api/reservas/",
            {
                **self.datos,
                "hora_inicio": "18:00",
                "hora_fin": "20:00",
                "cantidad_asistentes": 7,
            },
            format="json",
        )

        self.assertEqual(respuesta.status_code, 201)

        aforo_final = ReservaObservacion.obtener_aforo(
            self.fecha,
            time(18, 0),
            time(20, 0),
        )

        self.assertEqual(aforo_final["ocupados"], 15)
        self.assertEqual(aforo_final["disponibles"], 0)