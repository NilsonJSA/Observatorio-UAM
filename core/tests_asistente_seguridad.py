from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from django.utils import timezone

from rest_framework.exceptions import (
    PermissionDenied,
    ValidationError,
)

from .models import ReservaObservacion
from .assistant_tools import ejecutar_consulta


class SeguridadAsistenteTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.usuario = User.objects.create_user(
            username="usuario_nova",
            email="usuario@example.test",
            password="ClavePrueba234!",
        )

        cls.otro_usuario = User.objects.create_user(
            username="usuario_privado",
            email="privado@example.test",
            password="ClavePrueba234!",
        )

        cls.admin = User.objects.create_superuser(
            username="admin_nova",
            email="admin@example.test",
            password="ClaveAdmin234!",
        )

        cls.fecha = timezone.localdate() + timedelta(days=10)

        cls.reserva_propia = ReservaObservacion.objects.create(
            usuario=cls.usuario,
            objetivo="saturno",
            fecha=cls.fecha,
            hora_inicio=time(19, 0),
            hora_fin=time(20, 0),
            cantidad_asistentes=4,
            estado="1_admin",
            comentarios="Comentario privado propio",
        )

        cls.reserva_ajena = ReservaObservacion.objects.create(
            usuario=cls.otro_usuario,
            objetivo="marte",
            fecha=cls.fecha,
            hora_inicio=time(20, 0),
            hora_fin=time(21, 0),
            cantidad_asistentes=2,
            estado="aprobada",
            comentarios="SECRETO-AJENO",
            mensaje_admin="MENSAJE-PRIVADO",
        )

    def test_consulta_cupos_solo_datos_agregados(self):
        resultado = ejecutar_consulta(
            self.usuario,
            "consultar_cupos",
            {
                "fecha": self.fecha.isoformat(),
                "hora_inicio": "19:00",
                "hora_fin": "21:00",
            },
        )

        self.assertEqual(resultado["aforo_maximo"], 15)
        self.assertEqual(resultado["cupos_disponibles"], 11)
        self.assertEqual(resultado["unidad_aforo"], "intervalo")

        self.assertEqual(
            set(resultado),
            {
                "fecha",
                "hora_inicio",
                "hora_fin",
                "aforo_maximo",
                "cupos_disponibles",
                "unidad_aforo",
                "requiere_aprobacion",
            },
        )

    def test_solo_devuelve_reservas_propias(self):
        resultado = ejecutar_consulta(
            self.usuario,
            "consultar_mis_reservas",
            {},
        )

        reservas = resultado["reservas"]

        self.assertEqual(len(reservas), 1)
        self.assertEqual(
            reservas[0]["id"],
            self.reserva_propia.pk,
        )

        self.assertNotEqual(
            reservas[0]["id"],
            self.reserva_ajena.pk,
        )

    def test_no_expone_campos_sensibles(self):
        resultado = ejecutar_consulta(
            self.usuario,
            "consultar_mis_reservas",
            {},
        )

        self.assertEqual(
            set(resultado["reservas"][0]),
            {
                "id",
                "objetivo",
                "fecha",
                "hora_inicio",
                "hora_fin",
                "cantidad_asistentes",
                "estado",
            },
        )

    def test_visitante_no_consulta_datos(self):
        operaciones = (
            (
                "consultar_cupos",
                {"fecha": self.fecha.isoformat()},
            ),
            (
                "consultar_mis_reservas",
                {},
            ),
        )

        for nombre, argumentos in operaciones:
            with self.subTest(nombre=nombre):
                with self.assertRaises(PermissionDenied):
                    ejecutar_consulta(
                        AnonymousUser(),
                        nombre,
                        argumentos,
                    )

    def test_no_permite_suplantar_usuario(self):
        with self.assertRaises(ValidationError):
            ejecutar_consulta(
                self.usuario,
                "consultar_mis_reservas",
                {"usuario_id": self.otro_usuario.pk},
            )

    def test_no_permite_operaciones_administrativas(self):
        operaciones = (
            "listar_usuarios",
            "ejecutar_sql",
            "aprobar_reserva",
            "obtener_contrasenas",
        )

        for nombre in operaciones:
            with self.subTest(nombre=nombre):
                with self.assertRaises(PermissionDenied):
                    ejecutar_consulta(
                        self.admin,
                        nombre,
                        {},
                    )

    def test_admin_no_obtiene_reservas_ajenas(self):
        resultado = ejecutar_consulta(
            self.admin,
            "consultar_mis_reservas",
            {},
        )

        self.assertEqual(resultado["reservas"], [])

    def test_fecha_pasada_o_invalida(self):
        fechas = (
            "fecha-invalida",
            "2026-02-30",
            (
                timezone.localdate() - timedelta(days=1)
            ).isoformat(),
        )

        for fecha in fechas:
            with self.subTest(fecha=fecha):
                with self.assertRaises(ValidationError):
                    ejecutar_consulta(
                        self.usuario,
                        "consultar_cupos",
                        {
                            "fecha": fecha,
                            "hora_inicio": "19:00",
                            "hora_fin": "20:00",
                        },
                    )

    def test_consulta_cupos_requiere_intervalo(self):
        with self.assertRaises(ValidationError):
            ejecutar_consulta(
                self.usuario,
                "consultar_cupos",
                {"fecha": self.fecha.isoformat()},
            )