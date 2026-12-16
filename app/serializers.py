"""Serializers generados automáticamente a partir de la especificación JSON."""

from rest_framework import serializers

from .models import (
    Pelicula,
    Sala,
    Asiento,
    Sesion,
    Usuario,
    Compra,
    Entrada,
)


class PeliculaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pelicula
        fields = "__all__"


class SalaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sala
        fields = "__all__"


class AsientoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Asiento
        fields = "__all__"


class SesionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sesion
        fields = "__all__"


class UsuarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Usuario
        fields = "__all__"


class CompraSerializer(serializers.ModelSerializer):
    class Meta:
        model = Compra
        fields = "__all__"
        read_only_fields = ['fecha_compra']


class EntradaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Entrada
        fields = "__all__"


# ---------------------------------------------------------------------------
# Serializers anidados de los endpoints de consulta ampliada
# ---------------------------------------------------------------------------


class EntradaAnidadaSerializer(serializers.ModelSerializer):
    """Entrada reducida a los identificadores de sus entidades relacionadas.

    ``sesion`` y ``asiento`` se serializan como claves ajenas, es decir, como
    el identificador numérico del registro relacionado. No se anida ningún
    dato adicional de sesiones, salas o asientos: el detalle se consulta
    desde el frontend con peticiones a /api/sesiones/ y /api/asientos/.
    """

    class Meta:
        model = Entrada
        fields = ["id", "sesion", "asiento", "precio_final"]


class CompraConEntradasSerializer(serializers.ModelSerializer):
    """Compra con sus entradas anidadas."""

    entradas = EntradaAnidadaSerializer(many=True, read_only=True)

    class Meta:
        model = Compra
        fields = ["id", "fecha_compra", "precio_total", "entradas"]


class UsuarioConComprasSerializer(serializers.ModelSerializer):
    """Usuario con sus compras y las entradas asociadas a cada compra."""

    compras = CompraConEntradasSerializer(many=True, read_only=True)

    class Meta:
        model = Usuario
        fields = ["id", "nombre", "apellidos", "email", "rol", "compras"]


class SesionAnidadaSerializer(serializers.ModelSerializer):
    """Sesión reducida al identificador de su sala.

    ``sala`` se serializa como clave ajena (identificador numérico), sin
    anidar los datos de la sala.
    """

    class Meta:
        model = Sesion
        fields = ["id", "sala", "fecha_hora_inicio", "idioma", "subtitulos", "precio_base"]


class PeliculaConSesionesSerializer(serializers.ModelSerializer):
    """Película con sus sesiones anidadas.

    El campo ``sesiones`` es de solo lectura: las operaciones POST, PUT, PATCH
    y DELETE afectan exclusivamente a la entidad Pelicula. Las sesiones se
    crean, modifican y eliminan mediante el endpoint /api/sesiones/.
    """

    sesiones = SesionAnidadaSerializer(many=True, read_only=True)

    class Meta:
        model = Pelicula
        fields = [
            "id",
            "titulo",
            "genero",
            "duracion",
            "clasificacion_edad",
            "resumen",
            "imagen",
            "fecha_estreno",
            "director",
            "activa",
            "sesiones",
        ]
