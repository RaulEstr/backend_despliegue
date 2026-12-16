"""Registro de modelos en el admin generado automáticamente."""

from django.contrib import admin

from .models import (
    Pelicula,
    Sala,
    Asiento,
    Sesion,
    Usuario,
    Compra,
    Entrada,
)


admin.site.register(Pelicula)
admin.site.register(Sala)
admin.site.register(Asiento)
admin.site.register(Sesion)
admin.site.register(Usuario)
admin.site.register(Compra)
admin.site.register(Entrada)
