from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator

from django.core.exceptions import ValidationError
from django.db.models import F

class PerfilUsuario(models.Model):

    class TipoUsuario(models.TextChoices):
        NO_ESPECIFICADO = "no_especificado", "No especificado"
        ESTUDIANTE = "estudiante", "Estudiante"
        DOCENTE = "docente", "Docente"
        EXTERNO = "externo", "Investigador externo"

    usuario = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="perfil_usuario",
    )

    tipo_usuario = models.CharField(
        max_length=20,
        choices=TipoUsuario.choices,
        default=TipoUsuario.NO_ESPECIFICADO,
        verbose_name="Tipo de usuario",
    )

    class Meta:
        verbose_name = "Perfil de usuario"
        verbose_name_plural = "Perfiles de usuarios"

    def __str__(self):
        return (
            f"{self.usuario.username} - "
            f"{self.get_tipo_usuario_display()}"
        )

class ReservaObservacion(models.Model):
    # 1. Opciones del formulario (¿Qué quieren ver?)
    OBJETIVOS_CHOICES = [
        ('luna', 'La Luna (Fases y Cráteres)'),
        ('jupiter', 'Júpiter y lunas galileanas'),
        ('saturno', 'Saturno y sus anillos'),
        ('marte', 'Marte'),
        ('espacio_profundo', 'Espacio Profundo (Nebulosas y Galaxias)'),
        ('todo', 'Un poco de todo (Jornada larga)'),
    ]

    # 2. EL FLUJO DE TRABAJO DE LA UAM (Workflow de Aprobaciones)
    ESTADOS_CHOICES = [
        ('1_admin', 'Paso 1: Revisión Administración'),
        ('2_cartera', 'Paso 2: Revisión Cartera y Cobro'),
        ('3_director', 'Paso 3: Revisión Director del Observatorio'),
        ('aprobada', '✅ Aprobada Definitivamente'),
        ('reprogramar', '⚠️ Cupo Lleno - Requiere Reprogramar'),
        ('rechazada', '❌ Rechazada / Cancelada'),
        ("cancelada_usuario", "Cancelada por el usuario"),
        ('finalizada', '🏁 Observación Finalizada'),
        ("reprogramada", "Reprogramada por el usuario"),
    ]

    AFORO_MAXIMO_SIMULTANEO = 15  # Aforo máximo diario del Observatorio

    ESTADOS_CON_CUPO = (
        "1_admin",
        "2_cartera",
        "3_director",
        "aprobada",
    )

    # 3. Datos del Estudiante / Investigador
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reservas')
    
    # 4. Datos de la Reserva (Lo que viene del HTML que hicimos)
    objetivo = models.CharField(max_length=50, choices=OBJETIVOS_CHOICES)
    fecha = models.DateField()
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    comentarios = models.TextField(blank=True, null=True)
    # Cantidad total de asistentes, incluido el solicitante
    cantidad_asistentes = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        verbose_name="Cantidad de asistentes",
        help_text=(
            "Número total de personas que asistirán "
            "a la observación, incluido el solicitante."
        )
    )

    # 5. Control de Aforo y Aprobación
    # Todo ticket nuevo nace en el Paso 1 automáticamente
    estado = models.CharField(max_length=30, choices=ESTADOS_CHOICES, default='1_admin')

    reserva_origen = models.OneToOneField(
    "self",
    on_delete=models.PROTECT,
    null=True,
    blank=True,
    related_name="solicitud_reprogramada",
    verbose_name="Reserva de origen",
    )

    nova_operacion_id = models.UUIDField(
        null=True,
        blank=True,
        unique=True,
        editable=False,
    )

    # Campo para que el Admin le escriba al usuario por qué debe reprogramar
    mensaje_admin = models.TextField(
        blank=True,
        null=True,
        help_text=(
            "Ej.: 'No hay cupos suficientes en el horario "
            "solicitado. Por favor, selecciona otro horario.'"
        ),
    )

    # Auditoría de tiempo
    fecha_solicitud = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Reserva de Observación'
        verbose_name_plural = 'Reservas de Observaciones'
        ordering = ['-fecha_solicitud'] # Muestra las más nuevas primero

    @staticmethod
    def ocupacion_maxima(reservas, hora_inicio, hora_fin):
        """
        Calcula la máxima ocupación simultánea dentro
        del intervalo solicitado.
        """
        eventos = {}

        for inicio, fin, cantidad in reservas:
            inicio = max(inicio, hora_inicio)
            fin = min(fin, hora_fin)

            if inicio >= fin:
                continue

            eventos[inicio] = eventos.get(inicio, 0) + cantidad
            eventos[fin] = eventos.get(fin, 0) - cantidad

        ocupacion = 0
        maximo = 0

        for instante in sorted(eventos):
            ocupacion += eventos[instante]
            maximo = max(maximo, ocupacion)

        return maximo

    @classmethod
    def obtener_aforo(
        cls, fecha, hora_inicio, hora_fin, *, excluir_id=None
    ):
        if hora_fin <= hora_inicio:
            raise ValueError(
                "La hora final debe ser posterior a la inicial."
            )

        reservas = cls.objects.filter(
            fecha=fecha,
            estado__in=cls.ESTADOS_CON_CUPO,
            hora_inicio__lt=hora_fin,
            hora_fin__gt=hora_inicio,
        ).filter(
            hora_fin__gt=F("hora_inicio"),
        )

        if excluir_id is not None:
            reservas = reservas.exclude(pk=excluir_id)

        ocupados = cls.ocupacion_maxima(
            reservas.order_by().values_list(
                "hora_inicio",
                "hora_fin",
                "cantidad_asistentes",
            ),
            hora_inicio,
            hora_fin,
        )

        return {
            "maximo": cls.AFORO_MAXIMO_SIMULTANEO,
            "ocupados": ocupados,
            "disponibles": max(
                0,
                cls.AFORO_MAXIMO_SIMULTANEO - ocupados,
            ),
        }

    @classmethod
    def error_aforo(
        cls, fecha, cantidad, hora_inicio, hora_fin,
        *, excluir_id=None
    ):
        aforo = cls.obtener_aforo(
            fecha,
            hora_inicio,
            hora_fin,
            excluir_id=excluir_id,
        )

        if cantidad > aforo["disponibles"]:
            return (
                "Cupo insuficiente: quedan "
                f"{aforo['disponibles']} plazas "
                "para el horario seleccionado."
            )

        return None

    def clean(self):
        super().clean()

        if (
            self.estado not in self.ESTADOS_CON_CUPO
            or not self.fecha
            or self.hora_inicio is None
            or self.hora_fin is None
            or self.cantidad_asistentes is None
        ):
            return

        if self.hora_fin <= self.hora_inicio:
            raise ValidationError({
                "hora_fin": (
                    "La hora final debe ser posterior "
                    "a la hora de inicio."
                )
            })

        error = self.error_aforo(
            self.fecha,
            self.cantidad_asistentes,
            self.hora_inicio,
            self.hora_fin,
            excluir_id=self.pk,
        )

        if error:
            raise ValidationError({
                "cantidad_asistentes": error
            })

    def __str__(self):
        return f"Reserva {self.id} | {self.usuario.username} | {self.fecha} - {self.get_estado_display()}"