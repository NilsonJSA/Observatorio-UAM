from django.core.cache import cache
from django.utils.crypto import salted_hmac
from rest_framework.authtoken.models import Token


MEMORIA_DURACION = 1800
MEMORIA_MAX_TURNOS = 6


def clave_memoria(request):
    usuario = request.user

    if not usuario.is_authenticated or not usuario.is_active:
        return None

    if isinstance(request.auth, Token):
        origen = f"token:{request.auth.key}"
    else:
        sesion = request.session.session_key

        if not sesion:
            return None

        origen = f"sesion:{sesion}"

    identificador = salted_hmac(
        "astrouam.nova.memoria",
        f"{usuario.pk}:{origen}",
        algorithm="sha256",
    ).hexdigest()

    return f"nova:memoria:v1:{identificador}"


def leer_historial(clave):
    if clave is None:
        return []

    return cache.get(clave, [])


def guardar_turno(clave, pregunta, respuesta, contexto=None):
    if clave is None:
        return

    turnos = leer_historial(clave)

    turnos.append({
        "pregunta": pregunta[:1500],
        "respuesta": respuesta[:8000],
        "contexto": (
            respuesta if contexto is None else contexto
        )[:2000],
    })

    cache.set(
        clave,
        turnos[-MEMORIA_MAX_TURNOS:],
        timeout=MEMORIA_DURACION,
    )


def contexto_para_modelo(clave):
    mensajes = []

    for turno in leer_historial(clave):
        mensajes.extend([
            {
                "role": "user",
                "content": turno["pregunta"],
            },
            {
                "role": "assistant",
                "content": turno["contexto"],
            },
        ])

    return mensajes


def historial_visible(clave):
    return [
        {
            "pregunta": turno["pregunta"],
            "respuesta": turno["respuesta"],
        }
        for turno in leer_historial(clave)
    ]


def borrar_memoria(clave):
    if clave is not None:
        cache.delete(clave)