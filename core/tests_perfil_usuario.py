
from datetime import time, timedelta
from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, RequestFactory
from django.urls import reverse
from django.utils import timezone

from rest_framework.test import APIClient

from .admin import ReservaAdmin
from .models import PerfilUsuario, ReservaObservacion


User = get_user_model()


class RegistroPerfilUsuarioTests(TestCase):

    PASSWORD = "N7!qP4#zL9@rT2"

    def setUp(self):
        self.api_client = APIClient()

    def datos_registro(self, email, tipo_usuario=None):
        datos = {
            "nombre": "Usuario de Prueba",
            "email": email,
            "password": self.PASSWORD,
        }

        if tipo_usuario is not None:
            datos["tipo_usuario"] = tipo_usuario

        return datos

    def comprobar_registro_web(self, email, tipo_usuario):
        response = self.client.post(
            reverse("register"),
            self.datos_registro(email, tipo_usuario),
        )

        self.assertLess(response.status_code, 400)

        usuario = User.objects.get(email=email)

        self.assertEqual(
            usuario.perfil_usuario.tipo_usuario,
            tipo_usuario,
        )

        self.assertTrue(usuario.check_password(self.PASSWORD))

        return usuario

    # PU-01
    def test_registro_estudiante(self):
        self.comprobar_registro_web(
            "estudiante@example.com",
            PerfilUsuario.TipoUsuario.ESTUDIANTE,
        )

    # PU-02
    def test_registro_docente(self):
        self.comprobar_registro_web(
            "docente@example.com",
            PerfilUsuario.TipoUsuario.DOCENTE,
        )

    # PU-03
    def test_registro_investigador_externo(self):
        self.comprobar_registro_web(
            "externo@example.com",
            PerfilUsuario.TipoUsuario.EXTERNO,
        )

    # PU-04
    def test_registro_api_sin_tipo_usuario(self):
        email = "movil@example.com"

        response = self.api_client.post(
            reverse("api-registro"),
            self.datos_registro(email),
            format="json",
        )

        self.assertIn(response.status_code, (200, 201))

        usuario = User.objects.get(email=email)

        self.assertEqual(
            usuario.perfil_usuario.tipo_usuario,
            PerfilUsuario.TipoUsuario.NO_ESPECIFICADO,
        )

    # PU-05
    def test_rechazar_tipo_usuario_invalido(self):
        email = "invalido@example.com"

        datos = self.datos_registro(
            email,
            "administrador",
        )

        response = self.api_client.post(
            reverse("api-registro"),
            datos,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            User.objects.filter(email=email).exists()
        )

        self.client.post(reverse("register"), datos)

        self.assertFalse(
            User.objects.filter(email=email).exists()
        )

    # PU-06
    def test_registro_no_otorga_privilegios(self):
        email = "privilegios@example.com"

        datos = self.datos_registro(
            email,
            PerfilUsuario.TipoUsuario.DOCENTE,
        )

        datos.update({
            "is_staff": True,
            "is_superuser": True,
        })

        response = self.api_client.post(
            reverse("api-registro"),
            datos,
            format="json",
        )

        self.assertIn(response.status_code, (200, 201))

        usuario = User.objects.get(email=email)

        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)

        self.assertEqual(
            usuario.perfil_usuario.tipo_usuario,
            PerfilUsuario.TipoUsuario.DOCENTE,
        )

    # PU-07
    def test_visualizacion_tipo_usuario_en_perfil(self):
        usuario = User.objects.create_user(
            username="perfil@example.com",
            email="perfil@example.com",
            password=self.PASSWORD,
        )

        PerfilUsuario.objects.create(
            usuario=usuario,
            tipo_usuario=PerfilUsuario.TipoUsuario.DOCENTE,
        )

        self.client.force_login(usuario)

        response = self.client.get(reverse("perfil"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Docente")


    # PU-13
    def test_registro_web_con_nombres_y_apellidos(self):
        email = "nombre.web@example.com"

        datos = self.datos_registro(
            email,
            PerfilUsuario.TipoUsuario.ESTUDIANTE,
        )

        datos.update({
            "nombre": "Ana María",
            "apellidos": "Torres López",
        })

        response = self.client.post(
            reverse("register"),
            datos,
        )

        self.assertLess(response.status_code, 400)

        usuario = User.objects.get(email=email)

        self.assertEqual(usuario.first_name, "Ana María")
        self.assertEqual(usuario.last_name, "Torres López")
        self.assertEqual(
            usuario.get_full_name(),
            "Ana María Torres López",
        )

        self.client.force_login(usuario)

        response = self.client.get(reverse("perfil"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ana María Torres López")

    # PU-14
    def test_registro_api_con_nombres_y_apellidos(self):
        email = "nombre.api@example.com"

        datos = self.datos_registro(
            email,
            PerfilUsuario.TipoUsuario.DOCENTE,
        )

        datos.update({
            "nombre": "Juan José",
            "apellidos": "Pérez García",
        })

        response = self.api_client.post(
            reverse("api-registro"),
            datos,
            format="json",
        )

        self.assertIn(response.status_code, (200, 201))

        usuario = User.objects.get(email=email)

        self.assertEqual(usuario.first_name, "Juan José")
        self.assertEqual(usuario.last_name, "Pérez García")
        self.assertEqual(
            usuario.get_full_name(),
            "Juan José Pérez García",
        )

class AdministracionPerfilUsuarioTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.administrador = User.objects.create_superuser(
            username="admin_pruebas",
            email="admin@example.com",
            password="N7!qP4#zL9@rT2",
        )

        cls.estudiante = User.objects.create_user(
            username="ana@example.com",
            email="ana@example.com",
            first_name="Ana",
            last_name="Torres",
        )

        cls.docente = User.objects.create_user(
            username="carlos@example.com",
            email="carlos@example.com",
            first_name="Carlos",
            last_name="Lopez",
        )

        PerfilUsuario.objects.create(
            usuario=cls.estudiante,
            tipo_usuario=PerfilUsuario.TipoUsuario.ESTUDIANTE,
        )

        PerfilUsuario.objects.create(
            usuario=cls.docente,
            tipo_usuario=PerfilUsuario.TipoUsuario.DOCENTE,
        )

        cls.reserva_estudiante = cls.crear_reserva(
            cls.estudiante,
            7,
        )

        cls.reserva_docente = cls.crear_reserva(
            cls.docente,
            8,
        )

    @staticmethod
    def crear_reserva(usuario, dias):
        return ReservaObservacion.objects.create(
            usuario=usuario,
            fecha=timezone.localdate() + timedelta(days=dias),
            hora_inicio=time(19, 0),
            hora_fin=time(20, 0),
            objetivo="luna",
            cantidad_asistentes=2,
        )

    def setUp(self):
        self.factory = RequestFactory()

        self.reserva_admin = ReservaAdmin(
            ReservaObservacion,
            admin.site,
        )

    def crear_request(self, parametros=None):
        request = self.factory.get(
            "/admin/core/reservaobservacion/",
            parametros or {},
        )

        request.user = self.administrador

        return request

    # PU-08
    def test_visualizacion_solicitante_en_admin(self):
        self.assertIn(
            "nombre_solicitante",
            self.reserva_admin.list_display,
        )

        self.assertIn(
            "tipo_usuario_solicitante",
            self.reserva_admin.list_display,
        )

        self.assertEqual(
            self.reserva_admin.nombre_solicitante(
                self.reserva_estudiante
            ),
            "Ana Torres",
        )

        self.assertEqual(
            self.reserva_admin.tipo_usuario_solicitante(
                self.reserva_estudiante
            ),
            "Estudiante",
        )

    # PU-09
    def test_busqueda_reserva_por_nombre(self):
        request = self.crear_request()

        resultados, _ = self.reserva_admin.get_search_results(
            request,
            ReservaObservacion.objects.all(),
            "Ana Torres",
        )

        self.assertSetEqual(
            set(resultados.values_list("pk", flat=True)),
            {self.reserva_estudiante.pk},
        )

    # PU-10
    def test_busqueda_reserva_por_correo(self):
        request = self.crear_request()

        resultados, _ = self.reserva_admin.get_search_results(
            request,
            ReservaObservacion.objects.all(),
            "carlos@example.com",
        )

        self.assertSetEqual(
            set(resultados.values_list("pk", flat=True)),
            {self.reserva_docente.pk},
        )

    # PU-11
    def test_filtrado_por_tipo_usuario(self):
        request = self.crear_request({
            "usuario__perfil_usuario__tipo_usuario__exact": (
                PerfilUsuario.TipoUsuario.DOCENTE
            ),
        })

        listado = self.reserva_admin.get_changelist_instance(
            request
        )

        self.assertSetEqual(
            set(listado.queryset.values_list("pk", flat=True)),
            {self.reserva_docente.pk},
        )

    # PU-12
    def test_compatibilidad_usuarios_antiguos(self):
        usuario = User.objects.create_user(
            username="antiguo@example.com",
            email="antiguo@example.com",
            first_name="Usuario antiguo",
            is_staff=True,
        )

        self.assertFalse(
            PerfilUsuario.objects.filter(
                usuario=usuario
            ).exists()
        )

        reserva = self.crear_reserva(usuario, 9)

        self.assertEqual(
            self.reserva_admin.tipo_usuario_solicitante(reserva),
            "No especificado",
        )

        migracion = import_module(
            "core.migrations.0007_completar_perfiles_usuarios"
        )

        schema_editor = SimpleNamespace(connection=connection)

        # Ejecutar dos veces para comprobar que no duplica perfiles.
        migracion.completar_perfiles(apps, schema_editor)
        migracion.completar_perfiles(apps, schema_editor)

        perfil = PerfilUsuario.objects.get(usuario=usuario)

        self.assertEqual(
            perfil.tipo_usuario,
            PerfilUsuario.TipoUsuario.NO_ESPECIFICADO,
        )

        self.assertEqual(
            PerfilUsuario.objects.filter(usuario=usuario).count(),
            1,
        )

        usuario.refresh_from_db()
        self.estudiante.perfil_usuario.refresh_from_db()

        self.assertEqual(usuario.first_name, "Usuario antiguo")
        self.assertEqual(usuario.email, "antiguo@example.com")
        self.assertTrue(usuario.is_staff)

        self.assertTrue(
            ReservaObservacion.objects.filter(
                pk=reserva.pk,
                usuario=usuario,
            ).exists()
        )

        self.assertEqual(
            self.estudiante.perfil_usuario.tipo_usuario,
            PerfilUsuario.TipoUsuario.ESTUDIANTE,
        )
