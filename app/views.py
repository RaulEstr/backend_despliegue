"""ViewSets generados automáticamente a partir de la especificación JSON."""

from django.db import IntegrityError
from django.db.models import Prefetch, ProtectedError
from rest_framework import status, viewsets
from rest_framework.response import Response

from .models import (
    Pelicula,
    Sala,
    Asiento,
    Sesion,
    Usuario,
    Compra,
    Entrada,
)
from .serializers import (
    PeliculaSerializer,
    SalaSerializer,
    AsientoSerializer,
    SesionSerializer,
    UsuarioSerializer,
    CompraSerializer,
    EntradaSerializer,
    PeliculaConSesionesSerializer,
    UsuarioConComprasSerializer,
)


class IntegrityAwareModelViewSet(viewsets.ModelViewSet):
    """ViewSet base que traduce los errores de integridad a HTTP 400/409.

    No captura excepciones genéricas: los errores de programación
    inesperados siguen propagándose para que sean visibles.
    """

    def _integrity_response(self, exc):
        detail = str(exc)
        if isinstance(exc, ProtectedError):
            return Response(
                {"detail": "No se puede eliminar el registro porque otros registros dependen de él.", "error": detail},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            {"detail": "La operación viola una restricción de integridad de la base de datos.", "error": detail},
            status=status.HTTP_409_CONFLICT,
        )

    def create(self, request, *args, **kwargs):
        try:
            return super().create(request, *args, **kwargs)
        except IntegrityError as exc:
            return self._integrity_response(exc)

    def update(self, request, *args, **kwargs):
        try:
            return super().update(request, *args, **kwargs)
        except IntegrityError as exc:
            return self._integrity_response(exc)

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError as exc:
            return self._integrity_response(exc)
        except IntegrityError as exc:
            return self._integrity_response(exc)


class PeliculaViewSet(IntegrityAwareModelViewSet):
    queryset = Pelicula.objects.all()
    serializer_class = PeliculaSerializer


class SalaViewSet(IntegrityAwareModelViewSet):
    queryset = Sala.objects.all()
    serializer_class = SalaSerializer


class AsientoViewSet(IntegrityAwareModelViewSet):
    queryset = Asiento.objects.all()
    serializer_class = AsientoSerializer


class SesionViewSet(IntegrityAwareModelViewSet):
    queryset = Sesion.objects.all()
    serializer_class = SesionSerializer


class UsuarioViewSet(IntegrityAwareModelViewSet):
    queryset = Usuario.objects.all()
    serializer_class = UsuarioSerializer


class CompraViewSet(IntegrityAwareModelViewSet):
    queryset = Compra.objects.all()
    serializer_class = CompraSerializer


class EntradaViewSet(IntegrityAwareModelViewSet):
    queryset = Entrada.objects.all()
    serializer_class = EntradaSerializer


# ---------------------------------------------------------------------------
# Endpoints de consulta ampliada
# ---------------------------------------------------------------------------


class UsuarioConComprasViewSet(viewsets.ReadOnlyModelViewSet):
    """Endpoint de solo lectura: usuarios con sus compras y entradas.

    Rutas: GET /api/usuarios-compras/ y GET /api/usuarios-compras/{id}/.
    Al derivar de ReadOnlyModelViewSet, el enrutador no publica las rutas de
    escritura y cualquier POST, PUT, PATCH o DELETE responde HTTP 405.
    """

    serializer_class = UsuarioConComprasSerializer

    def get_queryset(self):
        """Usuarios ordenados por ID con compras y entradas precargadas.

        El orden de las colecciones anidadas se fija con Prefetch para evitar
        el problema de consultas N+1: se ejecutan tres consultas en total
        (usuarios, compras y entradas) sea cual sea el número de registros.
        """
        return (
            Usuario.objects.order_by("id")
            .prefetch_related(
                Prefetch(
                    "compras",
                    queryset=Compra.objects.order_by("-fecha_compra", "-id").prefetch_related(
                        Prefetch("entradas", queryset=Entrada.objects.order_by("id"))
                    ),
                )
            )
        )


class PeliculaConSesionesViewSet(IntegrityAwareModelViewSet):
    """Endpoint CRUD de películas que incluye sus sesiones en las respuestas.

    Rutas: /api/peliculas-sesiones/ y /api/peliculas-sesiones/{id}/.
    Las operaciones de escritura afectan exclusivamente a la entidad Pelicula:
    el campo anidado ``sesiones`` es de solo lectura y se ignora si se envía
    en el cuerpo de la petición. Las sesiones se gestionan con el endpoint
    existente /api/sesiones/.
    """

    serializer_class = PeliculaConSesionesSerializer

    def get_queryset(self):
        """Películas ordenadas por ID con sus sesiones precargadas.

        Las sesiones se ordenan por fecha de inicio ascendente y, en caso de
        empate, por ID ascendente. El Prefetch evita el problema de consultas
        N+1: se ejecutan dos consultas en total (películas y sesiones).
        """
        return Pelicula.objects.order_by("id").prefetch_related(
            Prefetch("sesiones", queryset=Sesion.objects.order_by("fecha_hora_inicio", "id"))
        )
