from django.contrib.auth import get_user_model

from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase


class AutenticacionAPITests(APITestCase):

    def setUp(self):
        self.email = "autenticacion@ejemplo.com"
        self.password = "ClavePruebaSegura123!"

        self.usuario = get_user_model().objects.create_user(
            username=self.email,
            email=self.email,
            password=self.password,
        )

    def test_cp01_login_correcto(self):
        respuesta = self.client.post(
            "/api/login/",
            {
                "email": self.email,
                "password": self.password,
            },
            format="json",
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("token", respuesta.data)

        token = Token.objects.get(usuario=self.usuario) if False else Token.objects.get(user=self.usuario)

        self.assertEqual(
            respuesta.data["token"],
            token.key,
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {token.key}"
        )

        respuesta = self.client.get(
            "/api/reservas/mias/"
        )

        self.assertEqual(respuesta.status_code, 200)

    def test_cp02_login_incorrecto(self):
        tokens_antes = Token.objects.count()

        respuesta = self.client.post(
            "/api/login/",
            {
                "email": self.email,
                "password": "Incorrecta123!",
            },
            format="json",
        )

        self.assertEqual(respuesta.status_code, 401)
        self.assertNotIn("token", respuesta.data)
        self.assertEqual(
            Token.objects.count(),
            tokens_antes,
        )

        respuesta = self.client.get(
            "/api/reservas/mias/"
        )

        self.assertEqual(respuesta.status_code, 401)

    def test_rs02_password_almacenado_como_hash(self):
        respuesta = self.client.post(
            "/api/registro/",
            {
                "nombre": "Usuario Seguridad",
                "email": "seguridad@ejemplo.com",
                "password": self.password,
            },
            format="json",
        )

        self.assertEqual(respuesta.status_code, 201)

        usuario = get_user_model().objects.get(
            username="seguridad@ejemplo.com"
        )

        self.assertNotEqual(
            usuario.password,
            self.password,
        )

        self.assertTrue(
            usuario.check_password(self.password)
        )
