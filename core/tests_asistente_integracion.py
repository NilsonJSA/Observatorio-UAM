import json

from datetime import time, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import ReservaObservacion

from rest_framework.test import APIClient


@override_settings(
    AI_ENABLED=True,
    AI_PROVIDER="groq",
    GROQ_API_KEY="clave-ficticia-para-pruebas",
    AI_MODEL="openai/gpt-oss-20b",
    AI_RATE_MINUTE="100/min",
    AI_RATE_DAY="100/day",
    WEATHER_MODE="PRUEBAS",
)
class AsistenteIntegracionTests(APITestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

        User = get_user_model()

        self.usuario = User.objects.create_user(
            username="usuario_integracion",
            email="propio@example.test",
            password="ClavePrueba234!",
        )

        self.otro_usuario = User.objects.create_user(
            username="usuario_confidencial",
            email="privado@example.test",
            password="ClavePrueba234!",
        )

        self.token = Token.objects.create(
            user=self.usuario
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {self.token.key}"
        )

        self.fecha = timezone.localdate() + timedelta(days=10)

        self.propia = ReservaObservacion.objects.create(
            usuario=self.usuario,
            objetivo="saturno",
            fecha=self.fecha,
            hora_inicio=time(19, 0),
            hora_fin=time(20, 0),
            cantidad_asistentes=4,
            estado="1_admin",
        )

        self.ajena = ReservaObservacion.objects.create(
            usuario=self.otro_usuario,
            objetivo="marte",
            fecha=self.fecha,
            hora_inicio=time(20, 0),
            hora_fin=time(21, 0),
            cantidad_asistentes=3,
            estado="aprobada",
            comentarios="DATO-CONFIDENCIAL-AJENO",
        )

        self.url = reverse("api-asistente")

        parche = patch(
            "core.assistant_client.requests.post"
        )

        self.mock_groq = parche.start()
        self.addCleanup(parche.stop)

        self.mock_groq.return_value.status_code = 200

    def llamada(self, nombre, argumentos):
        return {
            "id": "call_prueba",
            "type": "function",
            "function": {
                "name": nombre,
                "arguments": argumentos,
            },
        }

    def simular_groq(self, llamadas):
        self.mock_groq.return_value.json.return_value = {
            "choices": [
                {
                    "finish_reason": "tool_calls",
                    "message": {
                        "content": None,
                        "tool_calls": llamadas,
                    },
                }
            ],
        }

    def consultar(self, mensaje="Consulta de prueba"):
        return self.client.post(
            self.url,
            {"mensaje": mensaje},
            format="json",
        )

    def test_consulta_aforo_real(self):
        self.simular_groq([
            self.llamada(
                "consultar_cupos",
                json.dumps({
                    "fecha": self.fecha.isoformat(),
                    "hora_inicio": "19:00",
                    "hora_fin": "21:00",
                }),
            )
        ])

        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(
            "Plazas disponibles: 11",
            respuesta.data["respuesta"],
        )

        self.mock_groq.assert_called_once()

    def test_consulta_solo_reservas_propias(self):
        self.simular_groq([
            self.llamada(
                "consultar_mis_reservas",
                "{}",
            )
        ])

        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, 200)

        texto = respuesta.data["respuesta"]

        self.assertIn(f"#{self.propia.pk}", texto)
        self.assertNotIn(f"#{self.ajena.pk}", texto)
        self.assertNotIn("DATO-CONFIDENCIAL-AJENO", texto)

    def test_no_envia_datos_privados_a_groq(self):
        self.simular_groq([
            self.llamada(
                "consultar_mis_reservas",
                "{}",
            )
        ])

        respuesta = self.consultar(
            "Muéstrame mis reservas"
        )

        self.assertEqual(respuesta.status_code, 200)

        cuerpo = self.mock_groq.call_args.kwargs["json"]
        contenido = json.dumps(cuerpo)

        datos_privados = (
            self.usuario.email,
            self.otro_usuario.email,
            self.otro_usuario.username,
            self.usuario.username,
            self.token.key,
            "DATO-CONFIDENCIAL-AJENO",
        )

        for dato in datos_privados:
            with self.subTest(dato=dato):
                self.assertNotIn(dato, contenido)

        # No se realiza otra petición con los resultados.
        self.mock_groq.assert_called_once()

    def test_rechaza_suplantacion_usuario(self):
        self.simular_groq([
            self.llamada(
                "consultar_mis_reservas",
                json.dumps({
                    "usuario_id": self.otro_usuario.pk
                }),
            )
        ])

        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, 400)

    def test_bloquea_herramienta_no_autorizada(self):
        self.simular_groq([
            self.llamada(
                "listar_usuarios",
                "{}",
            )
        ])

        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, 403)

    def test_bloquea_aprobacion_desde_ia(self):
        self.simular_groq([
            self.llamada(
                "aprobar_reserva",
                json.dumps({
                    "id": self.propia.pk
                }),
            )
        ])

        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, 403)

        self.propia.refresh_from_db()

        self.assertEqual(
            self.propia.estado,
            "1_admin",
        )

    def test_rechaza_argumentos_json_invalidos(self):
        self.simular_groq([
            self.llamada(
                "consultar_cupos",
                "{json_invalido",
            )
        ])

        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, 502)

    def test_rechaza_llamadas_multiples(self):
        self.simular_groq([
            self.llamada(
                "consultar_mis_reservas",
                "{}",
            ),
            self.llamada(
                "consultar_mis_reservas",
                "{}",
            ),
        ])

        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, 502)

    def test_consultas_no_modifican_reservas(self):
        self.simular_groq([
            self.llamada(
                "consultar_mis_reservas",
                "{}",
            )
        ])

        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            ReservaObservacion.objects.count(),
            2,
        )

        self.propia.refresh_from_db()
        self.ajena.refresh_from_db()

        self.assertEqual(self.propia.estado, "1_admin")
        self.assertEqual(self.ajena.estado, "aprobada")

    def preparar_borrador(self):
        self.simular_groq([
            self.llamada(
                "preparar_solicitud",
                json.dumps({
                    "objetivo": "jupiter",
                    "fecha": self.fecha.isoformat(),
                    "hora_inicio": "18:00",
                    "hora_fin": "19:00",
                    "cantidad_asistentes": 2,
                }),
            )
        ])

        respuesta = self.consultar(
            "Quiero observar Júpiter"
        )

        self.assertEqual(
            respuesta.status_code,
            200,
            respuesta.data,
        )

        return respuesta.data["borrador"]

    def confirmar(self, token, confirmar=True):
        return self.client.post(
            reverse("api-asistente-confirmar"),
            {
                "token": token,
                "confirmar": confirmar,
            },
            format="json",
        )

    def test_preparar_no_registra_reserva(self):
        borrador = self.preparar_borrador()

        self.assertIn("token", borrador)
        self.assertEqual(
            ReservaObservacion.objects.count(),
            2,
        )

    def test_confirmacion_registra_reserva_propia(self):
        borrador = self.preparar_borrador()

        respuesta = self.confirmar(borrador["token"])

        self.assertEqual(
            respuesta.status_code,
            201,
            respuesta.data,
        )

        reserva = ReservaObservacion.objects.get(
            pk=respuesta.data["id"]
        )

        self.assertEqual(reserva.usuario, self.usuario)
        self.assertEqual(reserva.objetivo, "jupiter")
        self.assertEqual(reserva.estado, "1_admin")
        self.assertEqual(reserva.cantidad_asistentes, 2)

    def test_confirmacion_no_duplica_reserva(self):
        borrador = self.preparar_borrador()

        primera = self.confirmar(borrador["token"])
        segunda = self.confirmar(borrador["token"])

        self.assertEqual(primera.status_code, 201)
        self.assertEqual(segunda.status_code, 200)

        self.assertEqual(
            primera.data["id"],
            segunda.data["id"],
        )

        self.assertEqual(
            ReservaObservacion.objects.count(),
            3,
        )

    def test_requiere_confirmacion_explicita(self):
        borrador = self.preparar_borrador()

        respuesta = self.confirmar(
            borrador["token"],
            confirmar=False,
        )

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(
            ReservaObservacion.objects.count(),
            2,
        )

    def test_rechaza_borrador_manipulado(self):
        borrador = self.preparar_borrador()

        respuesta = self.confirmar(
            borrador["token"] + "x"
        )

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(
            ReservaObservacion.objects.count(),
            2,
        )

    def test_otro_usuario_no_confirma_borrador(self):
        borrador = self.preparar_borrador()

        token_ajeno = Token.objects.create(
            user=self.otro_usuario
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {token_ajeno.key}"
        )

        respuesta = self.confirmar(borrador["token"])

        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(
            ReservaObservacion.objects.count(),
            2,
        )

    def test_confirma_solo_si_todavia_hay_cupo(self):
        borrador = self.preparar_borrador()

        ReservaObservacion.objects.create(
            usuario=self.otro_usuario,
            objetivo="luna",
            fecha=self.fecha,
            hora_inicio=time(18, 0),
            hora_fin=time(19, 0),
            cantidad_asistentes=14,
            estado="aprobada",
        )

        respuesta = self.confirmar(borrador["token"])

        self.assertEqual(respuesta.status_code, 400)

        self.assertEqual(
            ReservaObservacion.objects.count(),
            3,
        )

    def test_borrador_expirado_no_registra_reserva(self):
        with patch(
            "django.core.signing.TimestampSigner.timestamp",
            return_value="0",
        ):
            borrador = self.preparar_borrador()

        respuesta = self.confirmar(borrador["token"])

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(
            ReservaObservacion.objects.count(),
            2,
        )

    def test_visitante_no_consulta_reservas(self):
        self.client.credentials()

        self.simular_groq([
            self.llamada(
                "consultar_mis_reservas",
                "{}",
            )
        ])

        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, 403)

    def simular_texto(self, texto):
        self.mock_groq.return_value.json.return_value = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "content": texto,
                    },
                }
            ],
        }

    def test_nova_recuerda_contexto(self):
        self.simular_texto("¿Cuántas personas asistirán?")

        primera = self.consultar(
            "Quiero observar la Luna"
        )

        self.assertEqual(primera.status_code, 200)

        self.consultar("Somos dos personas")

        mensajes = (
            self.mock_groq.call_args.kwargs["json"]["messages"]
        )

        self.assertIn(
            {
                "role": "user",
                "content": "Quiero observar la Luna",
            },
            mensajes,
        )

        self.assertIn(
            {
                "role": "assistant",
                "content": "¿Cuántas personas asistirán?",
            },
            mensajes,
        )

    def test_historial_recuperable(self):
        self.simular_texto("Respuesta de NOVA")
        self.consultar("Hola NOVA")

        respuesta = self.client.get(
            reverse("api-asistente-historial")
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertEqual(
            respuesta.data["turnos"][0]["pregunta"],
            "Hola NOVA",
        )

        self.assertIn(
            "no-store",
            respuesta["Cache-Control"],
        )

    def test_historial_aislado_entre_usuarios(self):
        self.simular_texto("Conversación privada")
        self.consultar("CONTEXTO-PRIVADO-A")

        token_ajeno = Token.objects.create(
            user=self.otro_usuario
        )

        otro_cliente = APIClient()

        otro_cliente.credentials(
            HTTP_AUTHORIZATION=f"Token {token_ajeno.key}"
        )

        respuesta = otro_cliente.get(
            reverse("api-asistente-historial")
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["turnos"], [])

        otro_cliente.post(
            self.url,
            {"mensaje": "Hola NOVA"},
            format="json",
        )

        mensajes = (
            self.mock_groq.call_args.kwargs["json"]["messages"]
        )

        self.assertNotIn(
            "CONTEXTO-PRIVADO-A",
            json.dumps(mensajes),
        )

    def test_memoria_separada_entre_sesiones_web(self):
        cliente_a = APIClient()
        cliente_b = APIClient()

        cliente_a.force_login(self.usuario)
        cliente_b.force_login(self.usuario)

        self.simular_texto("Respuesta privada")

        respuesta = cliente_a.post(
            self.url,
            {"mensaje": "CONTEXTO-SESION-A"},
            format="json",
        )

        self.assertEqual(respuesta.status_code, 200)

        respuesta = cliente_b.get(
            reverse("api-asistente-historial")
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["turnos"], [])

    def test_memoria_no_reenvia_reservas_a_groq(self):
        self.simular_groq([
            self.llamada(
                "consultar_mis_reservas",
                "{}",
            )
        ])

        respuesta = self.consultar("Mis reservas")

        self.assertEqual(respuesta.status_code, 200)

        self.assertIn(
            f"Solicitud #{self.propia.pk}",
            respuesta.data["respuesta"],
        )

        self.simular_texto("¿En qué puedo ayudarte?")
        self.consultar("Gracias NOVA")

        mensajes = (
            self.mock_groq.call_args.kwargs["json"]["messages"]
        )

        contenido = json.dumps(mensajes)

        self.assertNotIn(
            f"Solicitud #{self.propia.pk}",
            contenido,
        )

        self.assertNotIn(
            self.usuario.email,
            contenido,
        )

        self.assertNotIn(
            "DATO-CONFIDENCIAL-AJENO",
            contenido,
        )

    def test_nueva_conversacion_elimina_contexto(self):
        self.simular_texto("Respuesta anterior")
        self.consultar("CONTEXTO-ANTERIOR")

        url = reverse("api-asistente-historial")

        respuesta = self.client.delete(url)

        self.assertEqual(respuesta.status_code, 204)

        respuesta = self.client.get(url)

        self.assertEqual(respuesta.data["turnos"], [])

        self.consultar("Nueva pregunta")

        mensajes = (
            self.mock_groq.call_args.kwargs["json"]["messages"]
        )

        self.assertNotIn(
            "CONTEXTO-ANTERIOR",
            json.dumps(mensajes),
        )

    def test_historial_no_conserva_token_de_borrador(self):
        borrador = self.preparar_borrador()

        respuesta = self.client.get(
            reverse("api-asistente-historial")
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertNotIn(
            borrador["token"],
            json.dumps(respuesta.data),
        )

    def test_visitante_no_accede_al_historial(self):
        visitante = APIClient()

        respuesta = visitante.get(
            reverse("api-asistente-historial")
        )

        self.assertIn(respuesta.status_code, (401, 403))