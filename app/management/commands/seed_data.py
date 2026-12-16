"""Datos iniciales de la aplicación (generado automáticamente).

El comando es idempotente: puede ejecutarse varias veces sin duplicar
registros y sin sobrescribir los datos creados posteriormente.

Las películas, salas, asientos y usuarios se declaran en ``SEED_RECORDS``; las
sesiones en ``SESIONES`` (sin solapamientos dentro de una misma sala) y las
compras con sus entradas en ``COMPRAS``, donde los importes se calculan a partir
del precio base de la sesión y del descuento del 15 % aplicable a los usuarios
con rol VIP.
"""

import itertools
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction
from django.utils import timezone

from app.models import (
    Pelicula,
    Sala,
    Asiento,
    Sesion,
    Usuario,
    Compra,
    Entrada,
)


# Películas: (título, género, duración, clasificación, resumen, imagen, fecha de
# estreno, director, activa).
PELICULAS = [
    ("El Cine de Ayer", "Drama", 118, "12", "Una mirada nostálgica a los cines de barrio.", "https://example.com/peliculas/el-cine-de-ayer.jpg", "2026-01-16", "Marta Ferrer", True),
    ("Viaje a Marte", "Ciencia ficción", 132, "12", "La primera expedición tripulada al planeta rojo.", "https://example.com/peliculas/viaje-a-marte.jpg", "2026-02-06", "Diego Salas", True),
    ("La Casa del Lago", "Terror", 101, "16", "El silencio de un lago esconde algo más que agua.", "https://example.com/peliculas/la-casa-del-lago.jpg", "2026-02-20", "Nuria Vidal", False),
    ("Cantando en la Cocina", "Comedia", 94, "7", "Dos hermanos montan un restaurante en familia.", "https://example.com/peliculas/cantando-en-la-cocina.jpg", "2026-03-05", "Pablo Ortega", True),
    ("El Último Verano", "Drama", 107, "12", "Un verano que lo cambia todo en un pueblo costero.", "https://example.com/peliculas/el-ultimo-verano.jpg", "2026-03-19", "Lucía Ibáñez", True),
    ("Código Rojo", "Acción", 115, "16", "Una agente debe desactivar la red que ella misma creó.", "https://example.com/peliculas/codigo-rojo.jpg", "2026-04-02", "Sergio Cabrera", True),
    ("El Jardín Encantado", "Animación", 88, "A", "Un jardín mágico que crece solo de noche.", "https://example.com/peliculas/el-jardin-encantado.jpg", "2026-04-16", "Ana Beltrán", True),
    ("Sombras en el Horizonte", "Suspense", 121, "16", "Un detective investiga desapariciones en la frontera.", "https://example.com/peliculas/sombras-en-el-horizonte.jpg", "2026-05-01", "Raúl Molina", True),
    ("Romance en París", "Romance", 103, "12", "Dos desconocidos coinciden en París durante una huelga.", "https://example.com/peliculas/romance-en-paris.jpg", "2026-05-15", "Clara Ríos", True),
    ("El Perro y la Ciudad", "Aventura", 96, "A", "Un perro callejero recorre la ciudad buscando a su familia.", "https://example.com/peliculas/el-perro-y-la-ciudad.jpg", "2026-06-05", "Javier Peláez", False),
]

# Salas: (número, nombre, tipo).
SALAS = [
    (1, "Sala 1 - Estándar", "2D"),
    (2, "Sala 2 - Gran formato", "3D"),
    (3, "Sala 3 - Pequeña", "2D"),
]

# Usuarios: (nombre, apellidos, email, teléfono, fecha de nacimiento, rol).
USUARIOS = [
    ("Admin", "Principal", "admin@cine.example.com", "600000001", "1980-01-15", "ADMIN"),
    ("Laura", "Gómez", "laura.gomez@cine.example.com", "600000002", "1990-05-21", "CLIENTE"),
    ("Carlos", "Ruiz", "carlos.ruiz@cine.example.com", "600000003", "1988-09-02", "CLIENTE"),
    ("Marta", "López", "marta.lopez@cine.example.com", "600000004", "1995-11-30", "CLIENTE"),
    ("Javier", "Sánchez", "javier.sanchez@cine.example.com", "600000005", "1979-03-17", "CLIENTE"),
    ("Elena", "Torres", "elena.torres@cine.example.com", "600000006", "2000-07-08", "CLIENTE"),
    ("Pablo", "Fernández", "pablo.fernandez@cine.example.com", "600000007", "1985-12-24", "VIP"),
    ("Sofía", "Ramírez", "sofia.ramirez@cine.example.com", "600000008", "1992-04-11", "VIP"),
    ("Hugo", "Navarro", "hugo.navarro@cine.example.com", "600000009", "1997-08-19", "VIP"),
]

# Número de filas y de asientos por fila de cada sala.
ASIENTOS_POR_SALA = {1: (7, 10), 2: (12, 12), 3: (5, 8)}

# Sesiones: (número de sala, título de la película, inicio, idioma, subtítulos,
# precio base). Todas duran 3 horas y cada sala tiene como máximo una sesión por
# franja horaria (16:00-19:00, 19:30-22:30 o 17:00-20:00, 20:30-23:30).
SESIONES = [
    (1, "El Cine de Ayer", "2026-06-01 16:00", "Español", False, "7.50"),
    (1, "Viaje a Marte", "2026-06-01 19:30", "Español", True, "8.00"),
    (1, "Cantando en la Cocina", "2026-06-02 16:00", "Español", False, "6.50"),
    (1, "Código Rojo", "2026-06-02 19:30", "Inglés", True, "8.50"),
    (1, "El Jardín Encantado", "2026-06-03 16:00", "Español", False, "6.00"),
    (1, "Sombras en el Horizonte", "2026-06-03 19:30", "Español", False, "7.00"),
    (1, "Romance en París", "2026-06-04 16:00", "Francés", True, "7.00"),
    (1, "El Perro y la Ciudad", "2026-06-04 19:30", "Español", False, "6.00"),
    (2, "Viaje a Marte", "2026-06-01 17:00", "Español", False, "9.50"),
    (2, "El Cine de Ayer", "2026-06-01 20:30", "Español", False, "9.00"),
    (2, "Código Rojo", "2026-06-02 17:00", "Español", False, "9.50"),
    (2, "La Casa del Lago", "2026-06-02 20:30", "Español", True, "8.50"),
    (2, "El Último Verano", "2026-06-03 17:00", "Español", False, "8.00"),
    (2, "Romance en París", "2026-06-03 20:30", "Francés", True, "8.50"),
    (2, "El Jardín Encantado", "2026-06-04 17:00", "Español", False, "7.50"),
    (2, "Sombras en el Horizonte", "2026-06-04 20:30", "Español", False, "9.00"),
    (3, "Cantando en la Cocina", "2026-06-01 18:00", "Español", False, "5.50"),
    (3, "El Último Verano", "2026-06-01 21:00", "Español", True, "5.50"),
    (3, "La Casa del Lago", "2026-06-02 18:00", "Español", True, "6.00"),
    (3, "El Perro y la Ciudad", "2026-06-02 21:00", "Español", False, "5.00"),
]

# Compras: (email del usuario, [(número de sala, inicio de la sesión, fila,
# número de asiento), ...]). Cada compra agrupa entradas de una única sesión y
# los asientos pertenecen siempre a la sala de esa sesión.
COMPRAS = [
    ("laura.gomez@cine.example.com", [(1, "2026-06-01 16:00", "A", 1), (1, "2026-06-01 16:00", "A", 2)]),
    ("carlos.ruiz@cine.example.com", [(2, "2026-06-01 17:00", "C", 5)]),
    ("marta.lopez@cine.example.com", [(3, "2026-06-01 18:00", "A", 1), (3, "2026-06-01 18:00", "A", 2), (3, "2026-06-01 18:00", "A", 3)]),
    ("javier.sanchez@cine.example.com", [(2, "2026-06-01 20:30", "A", 1), (2, "2026-06-01 20:30", "A", 2)]),
    ("elena.torres@cine.example.com", [(1, "2026-06-02 16:00", "B", 4)]),
    ("pablo.fernandez@cine.example.com", [(2, "2026-06-02 17:00", "B", 1), (2, "2026-06-02 17:00", "B", 2)]),
    ("sofia.ramirez@cine.example.com", [(2, "2026-06-02 20:30", "D", 3), (2, "2026-06-02 20:30", "D", 4)]),
    ("hugo.navarro@cine.example.com", [(1, "2026-06-03 16:00", "E", 7), (1, "2026-06-03 16:00", "E", 8), (1, "2026-06-03 16:00", "E", 9)]),
    ("laura.gomez@cine.example.com", [(1, "2026-06-04 19:30", "C", 3), (1, "2026-06-04 19:30", "C", 4)]),
    ("carlos.ruiz@cine.example.com", [(3, "2026-06-02 21:00", "C", 6), (3, "2026-06-02 21:00", "C", 7)]),
]

# Descuento aplicado a los usuarios con rol VIP.
DESCUENTO_VIP = Decimal("0.15")

# Campos de cada entidad, en el orden en que aparecen en las tablas de arriba.
CAMPOS = {
    "Pelicula": ["titulo", "genero", "duracion", "clasificacion_edad", "resumen", "imagen", "fecha_estreno", "director", "activa"],
    "Sala": ["numero", "nombre", "tipo"],
    "Usuario": ["nombre", "apellidos", "email", "telefono", "fecha_nacimiento", "rol"],
}

# Claves naturales de cada entidad, usadas para no duplicar registros.
CLAVES = {
    "Pelicula": ["titulo"],
    "Sala": ["numero"],
    "Asiento": ["sala", "fila", "numero"],
    "Usuario": ["email"],
}

# Tipos de los campos anteriores, para convertir los literales de texto.
TIPOS = {
    "Pelicula": {"titulo": "string", "genero": "string", "duracion": "positive_integer", "clasificacion_edad": "string", "resumen": "text", "imagen": "url", "fecha_estreno": "date", "director": "string", "activa": "boolean"},
    "Sala": {"numero": "positive_integer", "nombre": "string", "tipo": "string"},
    "Asiento": {"fila": "string", "numero": "positive_integer"},
    "Usuario": {"nombre": "string", "apellidos": "string", "email": "email", "telefono": "string", "fecha_nacimiento": "date", "rol": "string"},
}

# Relación con la sala, necesaria para localizar cada asiento por su número.
RELACION_SALA = {"sala": {"model": "Sala", "key": ["numero"], "relations": {}, "types": TIPOS["Sala"]}}


def _filas(entidad, tabla):
    """Convierte una tabla de tuplas en registros con el nombre de cada campo."""
    campos = CAMPOS[entidad]
    return [dict(zip(campos, fila)) for fila in tabla]


SEED_RECORDS = [
    {
        "model": "Pelicula",
        "values": {},
        "rows": _filas("Pelicula", PELICULAS),
        "lookup": CLAVES["Pelicula"],
        "relations": {},
        "types": TIPOS["Pelicula"],
    },
    {
        "model": "Sala",
        "values": {},
        "rows": _filas("Sala", SALAS),
        "lookup": CLAVES["Sala"],
        "relations": {},
        "types": TIPOS["Sala"],
    },
    {
        "model": "Asiento",
        "values": {"sala": 1},
        "repeat": {"fila": [chr(ord("A") + i) for i in range(ASIENTOS_POR_SALA[1][0])], "numero": list(range(1, ASIENTOS_POR_SALA[1][1] + 1))},
        "lookup": CLAVES["Asiento"],
        "relations": RELACION_SALA,
        "types": TIPOS["Asiento"],
    },
    {
        "model": "Asiento",
        "values": {"sala": 2},
        "repeat": {"fila": [chr(ord("A") + i) for i in range(ASIENTOS_POR_SALA[2][0])], "numero": list(range(1, ASIENTOS_POR_SALA[2][1] + 1))},
        "lookup": CLAVES["Asiento"],
        "relations": RELACION_SALA,
        "types": TIPOS["Asiento"],
    },
    {
        "model": "Asiento",
        "values": {"sala": 3},
        "repeat": {"fila": [chr(ord("A") + i) for i in range(ASIENTOS_POR_SALA[3][0])], "numero": list(range(1, ASIENTOS_POR_SALA[3][1] + 1))},
        "lookup": CLAVES["Asiento"],
        "relations": RELACION_SALA,
        "types": TIPOS["Asiento"],
    },
    {
        "model": "Usuario",
        "values": {},
        "rows": _filas("Usuario", USUARIOS),
        "lookup": CLAVES["Usuario"],
        "relations": {},
        "types": TIPOS["Usuario"],
    },
]


# Entidades cargadas en modo automático (ninguna en esta aplicación).
AUTO_ENTITIES = [
]


def _model(name):
    """Modelo Django a partir de su nombre."""
    return globals()[name]


def _load_sesiones():
    """Crea las sesiones indicadas en ``SESIONES`` y devuelve cuántas crea.

    Cada sala tiene como máximo una sesión por franja, de modo que no hay
    solapamientos entre sesiones de una misma sala.
    """
    created = 0
    for sala_numero, titulo, inicio, idioma, subtitulos, precio in SESIONES:
        try:
            sala = Sala.objects.get(numero=sala_numero)
            pelicula = Pelicula.objects.get(titulo=titulo)
        except (Sala.DoesNotExist, Pelicula.DoesNotExist) as exc:
            raise CommandError(
                f"No se puede crear la sesión de '{titulo}' en la sala "
                f"{sala_numero}: {exc}"
            )
        fecha_hora = _coerce(inicio, "datetime")
        if Sesion.objects.filter(sala=sala, fecha_hora_inicio=fecha_hora).exists():
            continue
        Sesion.objects.create(
            fecha_hora_inicio=fecha_hora,
            idioma=idioma,
            subtitulos=subtitulos,
            precio_base=_coerce(precio, "decimal"),
            pelicula=pelicula,
            sala=sala,
        )
        created += 1
    return created


def _precio_entrada(usuario, precio_base):
    """Precio de la entrada: precio base con el descuento VIP si corresponde."""
    precio = Decimal(precio_base)
    if usuario.rol == "VIP":
        precio = precio * (Decimal("1") - DESCUENTO_VIP)
    return precio.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _load_compras():
    """Crea las compras con sus entradas y devuelve cuántos registros crea.

    Cada compra agrupa entradas de una única sesión y cada asiento pertenece a
    la sala de esa sesión. El importe de la compra es la suma del precio de sus
    entradas, aplicando el descuento VIP cuando corresponde.
    """
    created = 0
    for email, asientos in COMPRAS:
        try:
            usuario = Usuario.objects.get(email=email)
        except Usuario.DoesNotExist:
            raise CommandError(f"No existe el usuario '{email}' de la compra.")

        sesiones = []
        for sala_numero, inicio, _fila, _numero in asientos:
            fecha_hora = _coerce(inicio, "datetime")
            try:
                sesion = Sesion.objects.get(
                    sala__numero=sala_numero, fecha_hora_inicio=fecha_hora
                )
            except Sesion.DoesNotExist:
                raise CommandError(
                    f"No existe la sesión de la sala {sala_numero} que empieza "
                    f"el {inicio}."
                )
            sesiones.append(sesion)

        if len({sesion.pk for sesion in sesiones}) != 1:
            raise CommandError(
                f"La compra de '{email}' mezcla entradas de varias sesiones."
            )
        sesion = sesiones[0]

        reservados = []
        for sala_numero, _inicio, fila, numero in asientos:
            try:
                asiento = Asiento.objects.get(
                    sala__numero=sala_numero, fila=fila, numero=numero
                )
            except Asiento.DoesNotExist:
                raise CommandError(
                    f"No existe el asiento {fila}{numero} de la sala "
                    f"{sala_numero}."
                )
            if asiento.sala_id != sesion.sala_id:
                raise CommandError(
                    f"El asiento {fila}{numero} no pertenece a la sala "
                    f"{sala_numero} de la sesión."
                )
            reservados.append(asiento)

        if Entrada.objects.filter(
            sesion=sesion, asiento__in=[a.pk for a in reservados]
        ).exists():
            continue

        precios = [_precio_entrada(usuario, sesion.precio_base) for _ in reservados]
        compra = Compra.objects.create(
            precio_total=sum(precios, Decimal("0.00")), usuario=usuario
        )
        created += 1
        for asiento, precio in zip(reservados, precios):
            Entrada.objects.create(
                precio_final=precio, compra=compra, sesion=sesion, asiento=asiento
            )
            created += 1
    return created


def _expand(values, repeat):
    """Producto cartesiano de los patrones repetitivos de un registro."""
    if not repeat:
        yield dict(values)
        return
    keys = list(repeat)
    options = [[(key, value) for value in repeat[key]] for key in keys]
    for combination in itertools.product(*options):
        row = dict(values)
        row.update(dict(combination))
        yield row


def _coerce(value, field_type):
    """Convierte un valor literal al tipo Python que espera el campo."""
    if value is None or not isinstance(value, str):
        return value
    text = value.strip()
    if field_type == "date":
        return date.fromisoformat(text)
    if field_type == "time":
        return time.fromisoformat(text)
    if field_type == "datetime":
        parsed = datetime.fromisoformat(text)
        if timezone.is_naive(parsed):
            parsed = timezone.make_aware(parsed)
        return parsed
    if field_type == "duration":
        hours, minutes, seconds = (text.split(":") + ["0", "0"])[:3]
        return timedelta(hours=int(hours), minutes=int(minutes), seconds=int(seconds))
    if field_type == "decimal":
        return Decimal(text)
    if field_type in {"integer", "positive_integer"}:
        return int(text)
    if field_type == "float":
        return float(text)
    if field_type == "boolean":
        return text.lower() in {"1", "true", "si", "sí", "yes"}
    return value


def _lookup_for(spec, value, prefix=""):
    """Filtro (con sintaxis ``campo__subcampo``) para localizar el registro."""
    keys = spec["key"]
    if isinstance(value, dict):
        lookup = {}
        for key in keys:
            if key not in value:
                continue
            nested = spec["relations"].get(key)
            if nested is not None:
                lookup.update(_lookup_for(nested, value[key], f"{prefix}{key}__"))
            else:
                lookup[f"{prefix}{key}"] = _coerce(
                    value[key], spec.get("types", {}).get(key, "string")
                )
        return lookup
    if not keys:
        raise CommandError(
            f"No se puede localizar {spec['model']} a partir de {value!r}: "
            "la entidad no tiene clave natural."
        )
    return {
        f"{prefix}{keys[0]}": _coerce(value, spec.get("types", {}).get(keys[0], "string"))
    }


def _resolve_relations(row, relations):
    """Sustituye las claves naturales por los objetos relacionados."""
    resolved = dict(row)
    for field, spec in relations.items():
        if field not in resolved:
            continue
        value = resolved[field]
        if value is None or isinstance(value, models.Model):
            continue
        model = _model(spec["model"])
        lookup = _lookup_for(spec, value)
        try:
            resolved[field] = model.objects.get(**lookup)
        except model.DoesNotExist:
            raise CommandError(
                f"No existe {spec['model']} con {lookup}. "
                "Revisa los datos iniciales: los registros referenciados deben "
                "crearse antes."
            )
        except model.MultipleObjectsReturned:
            raise CommandError(
                f"Hay más de un {spec['model']} con {lookup}. "
                "Define una clave natural más específica."
            )
    return resolved


def _clamp(value, field):
    """Ajusta un valor a las restricciones declaradas del campo."""
    min_value = field.get("min_value")
    max_value = field.get("max_value")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if isinstance(min_value, (int, float)) and value < min_value:
            value = min_value
        if isinstance(max_value, (int, float)) and value > max_value:
            value = max_value
    if isinstance(value, str):
        min_length = field.get("min_length")
        max_length = field.get("max_length")
        if isinstance(min_length, int) and len(value) < min_length:
            value = (value * (min_length // max(len(value), 1) + 1))[:min_length]
        if isinstance(max_length, int) and len(value) > max_length:
            value = value[:max_length]
    return value


def _auto_value(field, index):
    """Valor determinista y coherente con el tipo y las restricciones del campo."""
    choices = field.get("choices")
    if choices:
        return choices[(index - 1) % len(choices)]

    field_type = field.get("type", "string")
    if field_type in {"integer", "positive_integer"}:
        value = index
    elif field_type == "decimal":
        value = Decimal(index)
    elif field_type == "float":
        value = float(index)
    elif field_type == "boolean":
        value = index % 2 == 1
    elif field_type == "date":
        value = date(2026, 1, 1) + timedelta(days=index - 1)
    elif field_type == "time":
        value = (datetime(2026, 1, 1, 9, 0) + timedelta(hours=index - 1)).time()
    elif field_type == "datetime":
        value = timezone.make_aware(datetime(2026, 1, 1, 9, 0) + timedelta(hours=index - 1))
    elif field_type == "duration":
        value = timedelta(hours=index)
    elif field_type == "email":
        value = f"{field['name']}{index}@example.com"
    elif field_type == "url":
        value = f"https://example.com/{field['name']}/{index}"
    else:
        label = field.get("label", field["name"])
        max_length = field.get("max_length")
        if isinstance(max_length, int) and max_length < len(label) + 3:
            # Con un max_length corto se usa una etiqueta compacta para que el
            # valor no quede truncado a medias.
            label = label[: max(max_length - 2, 1)]
        value = f"{label} {index}"
    return _clamp(value, field)


def _auto_relation(relation, index):
    """Registro relacionado que corresponde al índice, en orden de creación."""
    model = _model(relation["model"])
    total = model.objects.count()
    if total == 0:
        raise CommandError(
            f"No hay registros de {relation['model']} para relacionar. "
            "Revisa el orden de los datos iniciales."
        )
    return model.objects.order_by("pk")[(index - 1) % total]


def _auto_row(spec, index):
    """Fila de datos determinista para el índice indicado."""
    row = {field["name"]: _auto_value(field, index) for field in spec["fields"]}
    for field, relation in spec["relations"].items():
        row[field] = _auto_relation(relation, index)
    return row


class Command(BaseCommand):
    help = "Carga los datos iniciales sin duplicar registros ni sobrescribir datos."

    def handle(self, *args, **options):
        created = 0
        with transaction.atomic():
            for spec in SEED_RECORDS:
                created += self._load_records(spec)
            for spec in AUTO_ENTITIES:
                created += self._load_auto(spec)

            if Sesion.objects.count() == 0:
                created += _load_sesiones()
            if Compra.objects.count() == 0:
                created += _load_compras()

        if created:
            self.stdout.write(
                self.style.SUCCESS(f"Datos iniciales cargados: {created} registros nuevos.")
            )
        else:
            self.stdout.write("Los datos iniciales ya estaban cargados; no se ha cambiado nada.")

    def _store(self, spec, row):
        """Crea el registro si no existe. Nunca sobrescribe datos existentes."""
        model = _model(spec["model"])
        row = _resolve_relations(row, spec["relations"])
        row = {
            key: _coerce(value, spec["types"].get(key, "string"))
            for key, value in row.items()
        }
        lookup = {key: row[key] for key in spec["lookup"] if key in row}
        defaults = {key: value for key, value in row.items() if key not in lookup}
        if model.objects.filter(**lookup).exists():
            # El registro ya existe: no se toca, para no sobrescribir datos que
            # el alumnado haya podido modificar después.
            return 0
        model.objects.create(**row)
        return 1

    def _load_records(self, spec):
        created = 0
        for row in spec.get("rows") or _expand(spec["values"], spec.get("repeat")):
            created += self._store(spec, row)
        return created

    def _load_auto(self, spec):
        created = 0
        for index in range(1, spec["count"] + 1):
            created += self._store(spec, _auto_row(spec, index))
        return created