"""Rutas generadas automáticamente a partir de la especificación JSON."""

from rest_framework.routers import DefaultRouter

from .views import (
    PeliculaViewSet,
    SalaViewSet,
    AsientoViewSet,
    SesionViewSet,
    UsuarioViewSet,
    CompraViewSet,
    EntradaViewSet,
    UsuarioConComprasViewSet,
    PeliculaConSesionesViewSet,
)

router = DefaultRouter()
router.register(r"peliculas", PeliculaViewSet, basename="pelicula")
router.register(r"salas", SalaViewSet, basename="sala")
router.register(r"asientos", AsientoViewSet, basename="asiento")
router.register(r"sesiones", SesionViewSet, basename="sesion")
router.register(r"usuarios", UsuarioViewSet, basename="usuario")
router.register(r"compras", CompraViewSet, basename="compra")
router.register(r"entradas", EntradaViewSet, basename="entrada")
router.register(r"usuarios-compras", UsuarioConComprasViewSet, basename="usuario-compra")
router.register(r"peliculas-sesiones", PeliculaConSesionesViewSet, basename="pelicula-sesion")

urlpatterns = router.urls
