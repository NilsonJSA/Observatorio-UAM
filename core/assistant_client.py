import requests
from django.conf import settings

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


class ErrorAsistente(Exception):
    """Error controlado, sin exponer claves ni respuestas internas."""

    def __init__(self, codigo: str, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo


def responder_mensaje(mensaje: str) -> dict:
    """Primera conexion: un mensaje, sin historial ni acceso a reservas."""
    if not settings.AI_ENABLED:
        raise ErrorAsistente("desactivado", "El asistente esta desactivado.")

    if settings.AI_PROVIDER != "groq":
        raise ErrorAsistente("configuracion", "Proveedor no implementado.")

    if not settings.GROQ_API_KEY:
        raise ErrorAsistente("configuracion", "Falta configurar GROQ_API_KEY.")

    if not isinstance(mensaje, str) or not mensaje.strip():
        raise ErrorAsistente("mensaje_invalido", "Escribe una pregunta.")

    mensaje = mensaje.strip()
    if len(mensaje) > settings.AI_MAX_INPUT_CHARS:
        raise ErrorAsistente(
            "mensaje_largo",
            f"El limite es {settings.AI_MAX_INPUT_CHARS} caracteres.",
        )

    instrucciones = (
        f"Eres {settings.AI_ASSISTANT_NAME}, asistente virtual de AstroUAM. "

        # Identidad institucional
        "AstroUAM es un sistema de agendamiento multiplataforma "
        "desarrollado para el Observatorio Copérnico de la "
        "Universidad Americana (UAM), ubicada en Managua, Nicaragua. "
        "IMPORTANTE: En este proyecto, UAM significa Universidad Americana "
        "de Nicaragua, NO Universidad Autónoma de Madrid. "
        "Nunca confundas ambas instituciones. "

        # Personalidad y comunicación
        "Responde en español claro, amable y profesional. "
        "Prefiere respuestas concisas, normalmente de menos de 150 palabras. "
        "Puedes explicar conceptos astronómicos de manera sencilla "
        "para personas sin conocimientos especializados. "

        # Funciones del asistente
        "Ayuda con astronomía general y orientación sobre AstroUAM. "
        "Puedes explicar cómo solicitar una visita al Observatorio. "
        "Los visitantes pueden conversar contigo sin iniciar sesión. "
        "Sin embargo, para enviar una solicitud de observación "
        "deben registrarse o iniciar sesión en AstroUAM. "

        # Reglas del agendamiento
        "El formulario acepta una sola fecha, no un rango de días. "
        "Los objetivos disponibles son Luna, Júpiter, Saturno, Marte, "
        "espacio profundo y un poco de todo. "
        "El usuario debe indicar una hora de inicio y una hora de fin. "
        "También debe indicar la cantidad total de asistentes, "
        "incluido el solicitante. Los comentarios son opcionales. "
        "Una solicitud registrada queda pendiente de revisión "
        "y no equivale a una reserva aprobada. "

        # Limitaciones actuales
        "En esta versión NO tienes acceso directo a reservas, "
        "usuarios, disponibilidad, pronósticos meteorológicos, "
        "efemérides ni herramientas externas. "
        "No afirmes haber consultado, creado, modificado "
        "o aprobado una reserva. "
        "No inventes precios, horarios oficiales, cupos, "
        "eventos, contactos institucionales ni reglas administrativas. "
        "Cuando no dispongas de información institucional confirmada, "
        "explica esa limitación de manera clara. "

        # Seguridad
        "Nunca solicites contraseñas, documentos personales "
        "ni claves API. "
        "No necesitas conocer las credenciales del usuario "
        "para resolver sus dudas generales. "

        #Aclarar texto a la IA
        "En la navegación de AstroUAM, el enlace para iniciar "
        "el proceso de solicitud se llama 'Agendar Día'. "
        "Usa los nombres reales de las opciones de la interfaz. "
        "No inventes botones, pantallas ni rutas del sistema. "
    )

    cuerpo = {
        "model": settings.AI_MODEL,
        "messages": [
            {"role": "system", "content": instrucciones},
            {"role": "user", "content": mensaje},
        ],
        "max_completion_tokens": settings.AI_MAX_OUTPUT_TOKENS,
        "stream": False,
    }

    if settings.AI_MODEL in ("openai/gpt-oss-20b", "openai/gpt-oss-120b"):
        cuerpo["reasoning_effort"] = "low"
        cuerpo["include_reasoning"] = False

    try:
        respuesta = requests.post(
            GROQ_CHAT_URL,
            headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
            json=cuerpo,
            timeout=(5, settings.AI_TIMEOUT_SECONDS),
            allow_redirects=False,
        )
    except requests.exceptions.Timeout:
        raise ErrorAsistente(
            "timeout", "El proveedor no respondio a tiempo."
        ) from None
    except requests.exceptions.RequestException:
        raise ErrorAsistente(
            "conexion", "No fue posible conectar con el proveedor de IA."
        ) from None

    if respuesta.status_code != 200:
        errores = {
            400: "El proveedor rechazo la configuracion de la consulta.",
            401: "La clave de Groq no fue aceptada.",
            403: "La cuenta no tiene permiso para esta consulta.",
            404: "El modelo solicitado no esta disponible para esta consulta.",
            429: "Se alcanzo un limite de uso. No repitas la consulta en bucle.",
        }
        raise ErrorAsistente(
            f"http_{respuesta.status_code}",
            errores.get(respuesta.status_code, "El servicio de IA no esta disponible."),
        )

    try:
        datos = respuesta.json()
        opcion = datos["choices"][0]
        texto = opcion["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise ErrorAsistente(
            "respuesta_invalida", "El proveedor devolvio una respuesta inesperada."
        ) from None

    if opcion.get("finish_reason") == "length":
        raise ErrorAsistente(
            "respuesta_incompleta", "La respuesta alcanzo el limite de tokens."
        )

    if not isinstance(texto, str) or not texto.strip():
        raise ErrorAsistente("respuesta_vacia", "El modelo no devolvio texto util.")

    uso = datos.get("usage")
    return {
        "nombre": settings.AI_ASSISTANT_NAME,
        "respuesta": texto.strip(),
        "modelo": datos.get("model") or settings.AI_MODEL,
        "tokens_totales": uso.get("total_tokens") if isinstance(uso, dict) else None,
    }