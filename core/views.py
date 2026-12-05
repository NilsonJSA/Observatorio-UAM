from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required

import requests
from django.http import JsonResponse
from django.conf import settings
from datetime import datetime, timezone, timedelta
from .models import ReservaObservacion

from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import (
    ReservaCreacionSerializer,
    RegistroUsuarioSerializer,
)

from django.utils import timezone as django_timezone

from math import isfinite

from .weather_client import consultar_condiciones_windy

from django.db import transaction
from django.views.decorators.http import require_POST

from rest_framework.exceptions import ValidationError as DRFValidationError

from .reserva_services import (
    cancelar_reserva,
    reprogramar_reserva,
)

# Tu vista home queda igual
def home(request):
    return render(request, 'core/index.html')

# Vista de Inicio de Sesión
def login_view(request):
    if request.method == "POST":

        identificador = request.POST.get(
            "email", ""
        ).strip()

        contrasena = request.POST.get(
            "password", ""
        )

        usuario = authenticate(
            request,
            username=identificador,
            password=contrasena,
        )

        if usuario is not None and usuario.is_active:

            login(request, usuario)

            # Acceso al panel administrativo.
            if usuario.is_staff and usuario.is_superuser:
                return redirect("admin:index")

            # Acceso normal de investigadores.
            return redirect("home")

        messages.error(
            request,
            "Usuario, correo o contraseña incorrectos."
        )

    return render(request, "core/login.html")

# Vista de Registro
def register_view(request):
    if request.method == "POST":
        serializer = RegistroUsuarioSerializer(
            data={
                "nombre": request.POST.get("nombre", ""),
                "apellidos": request.POST.get("apellidos", ""),
                "email": request.POST.get("email", ""),
                "password": request.POST.get("password", ""),
                "tipo_usuario": request.POST.get(
                    "tipo_usuario", "no_especificado"
                ),
            }
        )
        if serializer.is_valid():
            serializer.save()
            messages.success(
                request,
                "¡Cuenta creada correctamente! "
                "Ahora puedes iniciar sesión."
            )
            return redirect("login")
        for campo, errores in serializer.errors.items():
            for error in errores:
                messages.error(
                    request,
                    f"{campo}: {error}"
                )
    return render(
        request,
        "core/register.html",
        {
            "nombre_previo": (
                request.POST.get("nombre", "")
                if request.method == "POST" else ""
            ),
            "apellidos_previos": (
                request.POST.get("apellidos", "")
                if request.method == "POST" else ""
            ),
            "email_previo": (
                request.POST.get("email", "")
                if request.method == "POST" else ""
            ),
            "tipo_usuario_previo": request.POST.get(
                "tipo_usuario", "no_especificado"
            ),
        },
    )

# Tu vista agendar 2.0
@login_required(login_url='login')
def agendar_view(request):

    if request.method == 'POST':

        serializer = ReservaCreacionSerializer(
            data=request.POST
        )

        if serializer.is_valid():

            serializer.save(
                usuario=request.user
            )

            messages.success(
                request,
                "Tu reserva ha sido registrada correctamente. "
                "Está pendiente de revisión administrativa."
            )

            return redirect('perfil')

        for campo, errores in serializer.errors.items():
            for error in errores:
                messages.error(
                    request,
                    f"{campo}: {error}"
                )

    return render(
        request,
        "core/agendar.html",
        {
            "fecha_minima": django_timezone.localdate().isoformat(),
            "datos_formulario": (
                request.POST if request.method == "POST" else {}
            ),
            "modo_clima": settings.WEATHER_MODE,
            "bloqueo_clima_habilitado": (
                getattr(settings, "WINDY_REAL_VERIFIED", False)
                and getattr(settings, "WEATHER_CRITERIA_APPROVED", False)
            ),
        },
    )

# Vista para Cerrar Sesión
def logout_view(request):
    logout(request)
    messages.info(request, "Has cerrado sesión exitosamente. ¡Vuelve pronto!")
    return redirect('home')

# Vista del Perfil (El decorador asegura que solo entren usuarios logueados)
@login_required
def perfil_view(request):
    # Traemos SOLO las reservas del usuario que está logueado
    mis_reservas = ReservaObservacion.objects.filter(usuario=request.user).order_by('-fecha_solicitud')

    context = {
        'reservas': mis_reservas,
        "ahora": django_timezone.localtime(),
    }
    return render(request, 'core/perfil.html', context)

@login_required(login_url="login")
@require_POST
def cancelar_reserva_view(request, reserva_id):

    try:
        cancelar_reserva(
            request.user,
            reserva_id,
        )

    except ValueError as error:
        messages.error(request, str(error))

    else:
        messages.success(
            request,
            "Solicitud cancelada. Las plazas han sido liberadas."
        )

    return redirect("perfil")

@login_required(login_url="login")
@require_POST
def reprogramar_reserva_view(request, reserva_id):
    try:
        nueva = reprogramar_reserva(
            request.user,
            reserva_id,
            request.POST,
        )

    except ValueError as error:
        messages.error(request, str(error))

    except DRFValidationError as error:
        if isinstance(error.detail, dict):
            for campo, errores in error.detail.items():
                if not isinstance(errores, (list, tuple)):
                    errores = [errores]

                for mensaje in errores:
                    messages.error(
                        request,
                        f"{campo}: {mensaje}",
                    )
        else:
            messages.error(request, str(error.detail))

    else:
        messages.success(
            request,
            f"Solicitud reprogramada correctamente. "
            f"La nueva reserva #{nueva.pk} está pendiente "
            "de aprobación administrativa.",
        )

    return redirect("perfil")

#Api del clima
# #UAM google maps 12.108975711245238, -86.25688407914218
#UAM Windy 12.109, -86.257

def consultar_clima_api(request):
    fecha = request.GET.get("fecha")
    hora = request.GET.get("hora", "18:00")
    hora_fin = request.GET.get("hora_fin") or None

    if not fecha:
        return JsonResponse({
            "estado": "esperando_fecha",
            "mensaje": "Esperando fecha..."
        })

    # Consulta centralizada: Windy + evaluación meteorológica.
    resultado = consultar_condiciones_windy(
        fecha,
        hora,
        hora_fin,
    )

    estado = resultado.get("estado", "error_servicio")

    # Condiciones que se pudieron evaluar.
    if estado in ("favorable", "desfavorable"):

        nubosidad = resultado["nubosidad"]
        lluvia = resultado["precipitacion_3h"]

        modo = settings.WEATHER_MODE

        fuente_verificada = getattr(
            settings, "WINDY_REAL_VERIFIED", False
        )

        criterios_aprobados = getattr(
            settings, "WEATHER_CRITERIA_APPROVED", False
        )

        bloqueo_habilitado = (
            fuente_verificada and criterios_aprobados
        )

        favorable = estado == "favorable"

        indicadores = (
            "favorables" if favorable else "desfavorables"
        )

        medicion = (
            f"{nubosidad}% de nubosidad y "
            f"{lluvia} mm de precipitación "
            "acumulada en tres horas."
        )

        if modo == "PRUEBAS":
            mensaje = (
                f"🧪 Datos meteorológicos de prueba: {medicion} "
                f"Indicadores {indicadores}. "
                "El resultado meteorológico no limita el envío. "
                "Puedes enviar tu solicitud para revisión administrativa."
            )

        elif modo == "REAL_BLOQUEO":

            if not bloqueo_habilitado:
                mensaje = (
                    f"⚠️ Evaluación meteorológica: {medicion} "
                    f"Indicadores {indicadores}. "
                    "El agendamiento requiere la verificación "
                    "de la fuente y la aprobación de los criterios "
                    "meteorológicos."
                )

            elif favorable:
                mensaje = (
                    f"✅ Condiciones meteorológicas favorables: "
                    f"{medicion} "
                    "Puedes enviar tu solicitud para revisión "
                    "administrativa. Esto no constituye una aprobación."
                )

            else:
                mensaje = (
                    f"⛔ Condiciones meteorológicas desfavorables: "
                    f"{medicion} "
                    "Selecciona otra fecha u horario."
                )

        else:
            icono = "ℹ️" if favorable else "⚠️"

            mensaje = (
                f"{icono} Evaluación meteorológica: {medicion} "
                f"Indicadores {indicadores}."
            )

            if not bloqueo_habilitado:
                mensaje += (
                    " Información orientativa, "
                    "sin validación operativa."
                )

            if favorable:
                mensaje += (
                    " Puedes enviar tu solicitud para revisión "
                    "administrativa. Esto no constituye una aprobación."
                )
            else:
                mensaje += (
                    " Se recomienda seleccionar otro horario, "
                    "aunque puedes enviar tu solicitud "
                    "para revisión administrativa."
                )

        return JsonResponse({
            "estado": estado,
            "mensaje": mensaje,
            "nubosidad": nubosidad,
            "precipitacion_3h": lluvia,
            "muestras_evaluadas": resultado[
                "muestras_evaluadas"
            ],
        })

    # Respuestas cuando no se pudo evaluar el clima.
    mensajes = {
        "formato_invalido": (
            "⚠️ Formato de fecha u hora inválido."
        ),
        "sin_datos": (
            "⚠️ Información meteorológica incompleta. "
            "No es posible evaluar las condiciones."
        ),
        "fuera_de_rango": (
            "ℹ️ No hay pronóstico disponible para "
            "la fecha y el horario seleccionados."
        ),
        "error_configuracion": (
            "El servicio meteorológico no está configurado."
        ),
        "error_servicio": (
            "No fue posible consultar el servicio meteorológico."
        ),
    }

    mensaje = resultado.get(
        "mensaje",
        mensajes.get(
            estado,
            "No fue posible evaluar las condiciones."
        )
    )

    if estado == "formato_invalido":
        codigo_http = 400
    elif estado in ("error_servicio", "error_configuracion"):
        codigo_http = resultado.get("codigo_http", 503)
    else:
        codigo_http = 200

    return JsonResponse(
        {
            "estado": estado,
            "mensaje": mensaje,
        },
        status=codigo_http,
    )
