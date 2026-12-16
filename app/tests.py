"""Pruebas automatizadas de la API de gestión de cine.

Las pruebas se ejecutan siempre contra una base de datos de pruebas
independiente que Django crea y destruye automáticamente, por lo que nunca
tocan db.sqlite3 ni los datos cargados con el comando seed_data.

Organización:

* ``UsuariosComprasTests``: endpoint /api/usuarios-compras/.
* ``PeliculasSesionesTests``: endpoint /api/peliculas-sesiones/.
* ``AccesoTests``: ausencia de autenticación y de comprobación de perfiles.
* ``RegresionTests``: los endpoints CRUD originales siguen intactos.
"""

from datetime import date, timedelta

from django.conf import settings
from django.core.management import call_command
from django.db import models
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import (
    Asiento,
    Compra,
    Entrada,
    Pelicula,
    Sala,
    Sesion,
    Usuario,
)

USUARIOS_COMPRAS_URL = "/api/usuarios-compras/"
PELICULAS_SESIONES_URL = "/api/peliculas-sesiones/"


# ---------------------------------------------------------------------------
# Utilidades compartidas
# ---------------------------------------------------------------------------


def crear_pelicula(**overrides):
    """Crea una película válida permitiendo sobrescribir cualquier campo."""
    datos = {
        "titulo": "Película de prueba",
        "genero": "Drama",
        "duracion": 100,
        "clasificacion_edad": "12",
        "resumen": "Resumen de prueba.",
        "imagen": "https://example.com/peliculas/prueba.jpg",
        "fecha_estreno": date(2026, 1, 16),
        "director": "Directora de prueba",
        "activa": True,
    }
    datos.update(overrides)
    return Pelicula.objects.create(**datos)


def crear_sala(numero=1, nombre="Sala de prueba", tipo="2D"):
    return Sala.objects.create(numero=numero, nombre=nombre, tipo=tipo)


def crear_sesion(pelicula, sala, inicio, **overrides):
    """Crea una sesión válida permitiendo sobrescribir cualquier campo."""
    datos = {
        "fecha_hora_inicio": inicio,
        "idioma": "Español",
        "subtitulos": False,
        "precio_base": "7.50",
        "pelicula": pelicula,
        "sala": sala,
    }
    datos.update(overrides)
    return Sesion.objects.create(**datos)


def crear_usuario(email, rol="CLIENTE", **overrides):
    """Crea un usuario válido permitiendo sobrescribir cualquier campo."""
    datos = {
        "nombre": "Nombre",
        "apellidos": "Apellidos",
        "email": email,
        "telefono": "600000000",
        "fecha_nacimiento": date(1990, 1, 1),
        "rol": rol,
    }
    datos.update(overrides)
    return Usuario.objects.create(**datos)


def crear_compra(usuario, total="10.00", fecha=None):
    """Crea una compra.

    ``fecha_compra`` es auto_now_add, así que cuando la prueba necesita una
    fecha concreta se ajusta después con un UPDATE directo.
    """
    compra = Compra.objects.create(usuario=usuario, precio_total=total)
    if fecha is not None:
        Compra.objects.filter(pk=compra.pk).update(fecha_compra=fecha)
        compra.refresh_from_db()
    return compra


def crear_entrada(compra, sesion, asiento, precio="7.50"):
    return Entrada.objects.create(
        compra=compra, sesion=sesion, asiento=asiento, precio_final=precio
    )


def compra_con_entradas(cuerpo_usuario):
    """Devuelve la primera compra del usuario que tenga entradas.

    Las compras se devuelven ordenadas por fecha descendente, así que la
    primera del array puede ser una compra sin entradas.
    """
    return next(
        compra for compra in cuerpo_usuario["compras"] if compra["entradas"]
    )


# ---------------------------------------------------------------------------
# Endpoint /api/usuarios-compras/
# ---------------------------------------------------------------------------


class UsuariosComprasTests(APITestCase):
    """Pruebas del endpoint de solo lectura usuarios → compras → entradas."""

    @classmethod
    def setUpTestData(cls):
        cls.sala = crear_sala()
        cls.pelicula = crear_pelicula()
        cls.asiento_1 = Asiento.objects.create(fila="A", numero=1, sala=cls.sala)
        cls.asiento_2 = Asiento.objects.create(fila="A", numero=2, sala=cls.sala)
        cls.asiento_3 = Asiento.objects.create(fila="A", numero=3, sala=cls.sala)
        cls.sesion = crear_sesion(cls.pelicula, cls.sala, timezone.now())

        # Usuario 1: dos compras, la primera con dos entradas y la segunda sin
        # entradas. Sirve para comprobar el orden de compras y el caso de
        # compra sin entradas.
        cls.usuario_1 = crear_usuario("ane@example.com", rol="CLIENTE", nombre="Ane")
        cls.compra_antigua = crear_compra(
            cls.usuario_1, total="18.00", fecha=timezone.now() - timedelta(days=5)
        )
        cls.compra_reciente = crear_compra(
            cls.usuario_1, total="9.00", fecha=timezone.now() - timedelta(days=1)
        )
        cls.entrada_1 = crear_entrada(cls.compra_antigua, cls.sesion, cls.asiento_1, "9.00")
        cls.entrada_2 = crear_entrada(cls.compra_antigua, cls.sesion, cls.asiento_2, "9.00")

        # Usuario 2: sin compras.
        cls.usuario_2 = crear_usuario("sin.compras@example.com", rol="VIP", nombre="Bea")

        # Usuario 3: un usuario ADMIN con una compra y una entrada.
        cls.usuario_3 = crear_usuario("admin@example.com", rol="ADMIN", nombre="Carla")
        cls.compra_admin = crear_compra(cls.usuario_3, total="7.50")
        cls.entrada_admin = crear_entrada(
            cls.compra_admin, cls.sesion, cls.asiento_3, "7.50"
        )

    # -- Consultas ---------------------------------------------------------

    def test_listado_devuelve_todos_los_usuarios_ordenados_por_id(self):
        respuesta = self.client.get(USUARIOS_COMPRAS_URL)

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertIsInstance(respuesta.json(), list)
        ids = [usuario["id"] for usuario in respuesta.json()]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(
            ids, [self.usuario_1.id, self.usuario_2.id, self.usuario_3.id]
        )

    def test_listado_incluye_todos_los_perfiles(self):
        respuesta = self.client.get(USUARIOS_COMPRAS_URL)

        perfiles = {usuario["rol"] for usuario in respuesta.json()}
        self.assertEqual(perfiles, {"CLIENTE", "VIP", "ADMIN"})

    def test_detalle_devuelve_un_unico_usuario(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        cuerpo = respuesta.json()
        self.assertIsInstance(cuerpo, dict)
        self.assertEqual(cuerpo["id"], self.usuario_1.id)
        self.assertEqual(cuerpo["nombre"], "Ane")

    def test_usuario_con_varias_compras(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")

        compras = respuesta.json()["compras"]
        self.assertEqual(len(compras), 2)
        self.assertEqual(
            {compra["id"] for compra in compras},
            {self.compra_antigua.id, self.compra_reciente.id},
        )

    def test_compra_con_varias_entradas(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")

        compra = next(
            c for c in respuesta.json()["compras"] if c["id"] == self.compra_antigua.id
        )
        self.assertEqual(len(compra["entradas"]), 2)
        self.assertEqual(
            {entrada["id"] for entrada in compra["entradas"]},
            {self.entrada_1.id, self.entrada_2.id},
        )

    def test_usuario_sin_compras_devuelve_array_vacio(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_2.id}/")

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.json()["compras"], [])

    def test_compra_sin_entradas_devuelve_array_vacio(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")

        compra = next(
            c for c in respuesta.json()["compras"] if c["id"] == self.compra_reciente.id
        )
        self.assertEqual(compra["entradas"], [])

    def test_no_existen_compras_huerfanas(self):
        """El modelo no permite compras sin usuario (clave ajena obligatoria).

        Se comprueba la restricción del modelo y que el endpoint devuelve
        exactamente las compras que tienen usuario, sin asignar ninguna a un
        usuario artificial.
        """
        campo = Compra._meta.get_field("usuario")
        self.assertFalse(campo.null)
        self.assertIsInstance(campo, models.ForeignKey)

        respuesta = self.client.get(USUARIOS_COMPRAS_URL)
        compras_devueltas = sum(len(u["compras"]) for u in respuesta.json())
        self.assertEqual(compras_devueltas, Compra.objects.count())

    def test_usuario_inexistente_devuelve_404(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}999999/")

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_sin_usuarios_devuelve_array_vacio(self):
        # Las compras usan PROTECT sobre Usuario, así que se eliminan primero
        # (sus entradas se borran en cascada).
        Compra.objects.all().delete()
        Usuario.objects.all().delete()

        respuesta = self.client.get(USUARIOS_COMPRAS_URL)

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.json(), [])

    # -- Ordenación --------------------------------------------------------

    def test_compras_ordenadas_por_fecha_descendente(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")

        ids = [compra["id"] for compra in respuesta.json()["compras"]]
        self.assertEqual(ids, [self.compra_reciente.id, self.compra_antigua.id])

    def test_compras_con_la_misma_fecha_se_ordenan_por_id_descendente(self):
        fecha = timezone.now() - timedelta(days=2)
        primera = crear_compra(self.usuario_2, total="5.00", fecha=fecha)
        segunda = crear_compra(self.usuario_2, total="6.00", fecha=fecha)

        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_2.id}/")

        ids = [compra["id"] for compra in respuesta.json()["compras"]]
        self.assertEqual(ids, [segunda.id, primera.id])

    def test_entradas_ordenadas_por_id_ascendente(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")

        compra = next(
            c for c in respuesta.json()["compras"] if c["id"] == self.compra_antigua.id
        )
        ids = [entrada["id"] for entrada in compra["entradas"]]
        self.assertEqual(ids, sorted(ids))

    # -- Estructura de la respuesta ---------------------------------------

    def test_estructura_json_de_cada_nivel(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")
        cuerpo = respuesta.json()

        self.assertEqual(
            set(cuerpo.keys()),
            {"id", "nombre", "apellidos", "email", "rol", "compras"},
        )
        compra = compra_con_entradas(cuerpo)
        self.assertEqual(
            set(compra.keys()), {"id", "fecha_compra", "precio_total", "entradas"}
        )
        entrada = compra["entradas"][0]
        self.assertEqual(
            set(entrada.keys()), {"id", "sesion", "asiento", "precio_final"}
        )

    def test_tipos_de_datos_de_la_respuesta(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")
        cuerpo = respuesta.json()

        self.assertIsInstance(cuerpo["id"], int)
        self.assertIsInstance(cuerpo["nombre"], str)
        self.assertIsInstance(cuerpo["apellidos"], str)
        self.assertIsInstance(cuerpo["email"], str)
        self.assertIsInstance(cuerpo["rol"], str)
        self.assertIsInstance(cuerpo["compras"], list)

        compra = compra_con_entradas(cuerpo)
        self.assertIsInstance(compra["id"], int)
        self.assertIsInstance(compra["fecha_compra"], str)
        self.assertIsInstance(compra["precio_total"], str)
        self.assertIsInstance(compra["entradas"], list)

        entrada = compra["entradas"][0]
        self.assertIsInstance(entrada["id"], int)
        self.assertIsInstance(entrada["sesion"], int)
        self.assertIsInstance(entrada["asiento"], int)
        self.assertIsInstance(entrada["precio_final"], str)

    def test_sesion_y_asiento_son_identificadores_sin_objetos_anidados(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")

        entrada = compra_con_entradas(respuesta.json())["entradas"][0]
        self.assertEqual(entrada["sesion"], self.sesion.id)
        self.assertEqual(entrada["asiento"], self.asiento_1.id)

    def test_formato_decimal_y_fecha(self):
        respuesta = self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")
        compra = compra_con_entradas(respuesta.json())

        self.assertRegex(compra["precio_total"], r"^\d+\.\d{2}$")
        self.assertRegex(compra["entradas"][0]["precio_final"], r"^\d+\.\d{2}$")
        # Formato ISO 8601 en UTC, igual que en el endpoint /api/compras/.
        self.assertRegex(compra["fecha_compra"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")

    def test_correspondencia_entre_usuarios_compras_y_entradas(self):
        respuesta = self.client.get(USUARIOS_COMPRAS_URL)

        for usuario in respuesta.json():
            for compra in usuario["compras"]:
                self.assertEqual(
                    Compra.objects.get(pk=compra["id"]).usuario_id, usuario["id"]
                )
                for entrada in compra["entradas"]:
                    self.assertEqual(
                        Entrada.objects.get(pk=entrada["id"]).compra_id, compra["id"]
                    )

    # -- Métodos no permitidos --------------------------------------------

    def test_post_en_el_listado_devuelve_405(self):
        respuesta = self.client.post(USUARIOS_COMPRAS_URL, {}, format="json")

        self.assertEqual(respuesta.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_put_patch_delete_en_el_detalle_devuelven_405(self):
        url = f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/"

        self.assertEqual(
            self.client.put(url, {}, format="json").status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
        self.assertEqual(
            self.client.patch(url, {}, format="json").status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
        self.assertEqual(
            self.client.delete(url).status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )

    def test_los_metodos_rechazados_no_modifican_los_datos(self):
        self.client.post(USUARIOS_COMPRAS_URL, {"nombre": "X"}, format="json")
        self.client.delete(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")

        self.assertEqual(Usuario.objects.count(), 3)
        self.assertEqual(Compra.objects.count(), 3)

    # -- Optimización de consultas ----------------------------------------

    def test_listado_no_provoca_consultas_n_mas_1(self):
        """El número de consultas no depende del volumen de datos."""
        with self.assertNumQueries(3):
            self.client.get(USUARIOS_COMPRAS_URL)

        # Se añaden más usuarios, compras y entradas: siguen siendo 3 consultas.
        for indice in range(5):
            usuario = crear_usuario(f"extra{indice}@example.com")
            compra = crear_compra(usuario, total="5.00")
            asiento = Asiento.objects.create(
                fila="B", numero=indice + 1, sala=self.sala
            )
            crear_entrada(compra, self.sesion, asiento, "5.00")

        with self.assertNumQueries(3):
            self.client.get(USUARIOS_COMPRAS_URL)

    def test_detalle_no_provoca_consultas_n_mas_1(self):
        with self.assertNumQueries(3):
            self.client.get(f"{USUARIOS_COMPRAS_URL}{self.usuario_1.id}/")


# ---------------------------------------------------------------------------
# Endpoint /api/peliculas-sesiones/
# ---------------------------------------------------------------------------


class PeliculasSesionesTests(APITestCase):
    """Pruebas del endpoint CRUD de películas con sus sesiones anidadas."""

    @classmethod
    def setUpTestData(cls):
        cls.sala_1 = crear_sala(numero=1, nombre="Sala 1", tipo="2D")
        cls.sala_2 = crear_sala(numero=2, nombre="Sala 2", tipo="3D")

        cls.pelicula_activa = crear_pelicula(titulo="Interstellar", activa=True)
        cls.pelicula_inactiva = crear_pelicula(titulo="Película retirada", activa=False)
        cls.pelicula_sin_sesiones = crear_pelicula(titulo="Película sin sesiones")

        ahora = timezone.now()
        # Sesiones desordenadas a propósito: la respuesta debe ordenarlas por
        # fecha de inicio ascendente.
        cls.sesion_futura = crear_sesion(
            cls.pelicula_activa, cls.sala_2, ahora + timedelta(days=3), idioma="Inglés"
        )
        cls.sesion_pasada = crear_sesion(
            cls.pelicula_activa, cls.sala_1, ahora - timedelta(days=3)
        )
        cls.sesion_proxima = crear_sesion(
            cls.pelicula_activa, cls.sala_1, ahora + timedelta(days=1)
        )

    def cuerpo_pelicula_valido(self, **overrides):
        datos = {
            "titulo": "Nueva película",
            "genero": "Aventura",
            "duracion": 120,
            "clasificacion_edad": "16",
            "resumen": "Resumen de la nueva película.",
            "imagen": "https://example.com/peliculas/nueva.jpg",
            "fecha_estreno": "2026-03-01",
            "director": "Directora Nueva",
            "activa": True,
        }
        datos.update(overrides)
        return datos

    # -- Lectura -----------------------------------------------------------

    def test_listado_devuelve_todas_las_peliculas_ordenadas_por_id(self):
        respuesta = self.client.get(PELICULAS_SESIONES_URL)

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertIsInstance(respuesta.json(), list)
        ids = [pelicula["id"] for pelicula in respuesta.json()]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(len(ids), 3)

    def test_listado_incluye_peliculas_activas_e_inactivas(self):
        respuesta = self.client.get(PELICULAS_SESIONES_URL)

        estados = {pelicula["activa"] for pelicula in respuesta.json()}
        self.assertEqual(estados, {True, False})

    def test_detalle_devuelve_una_unica_pelicula(self):
        respuesta = self.client.get(f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/")

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        cuerpo = respuesta.json()
        self.assertIsInstance(cuerpo, dict)
        self.assertEqual(cuerpo["id"], self.pelicula_activa.id)
        self.assertEqual(cuerpo["titulo"], "Interstellar")

    def test_pelicula_con_varias_sesiones(self):
        respuesta = self.client.get(f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/")

        sesiones = respuesta.json()["sesiones"]
        self.assertEqual(len(sesiones), 3)
        self.assertEqual(
            {sesion["id"] for sesion in sesiones},
            {self.sesion_pasada.id, self.sesion_proxima.id, self.sesion_futura.id},
        )

    def test_pelicula_sin_sesiones_devuelve_array_vacio(self):
        respuesta = self.client.get(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_sin_sesiones.id}/"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.json()["sesiones"], [])

    def test_incluye_sesiones_pasadas_y_futuras(self):
        respuesta = self.client.get(f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/")

        ids = [sesion["id"] for sesion in respuesta.json()["sesiones"]]
        self.assertIn(self.sesion_pasada.id, ids)
        self.assertIn(self.sesion_futura.id, ids)

    def test_pelicula_inexistente_devuelve_404(self):
        respuesta = self.client.get(f"{PELICULAS_SESIONES_URL}999999/")

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_sin_peliculas_devuelve_array_vacio(self):
        # Las sesiones usan PROTECT sobre Pelicula, así que se eliminan primero.
        Sesion.objects.all().delete()
        Pelicula.objects.all().delete()

        respuesta = self.client.get(PELICULAS_SESIONES_URL)

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.json(), [])

    def test_sesiones_ordenadas_por_fecha_y_luego_por_id(self):
        respuesta = self.client.get(f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/")

        sesiones = respuesta.json()["sesiones"]
        fechas = [sesion["fecha_hora_inicio"] for sesion in sesiones]
        self.assertEqual(fechas, sorted(fechas))
        self.assertEqual(
            [sesion["id"] for sesion in sesiones],
            [self.sesion_pasada.id, self.sesion_proxima.id, self.sesion_futura.id],
        )

    def test_sesiones_con_la_misma_fecha_se_ordenan_por_id_ascendente(self):
        inicio = timezone.now() + timedelta(days=10)
        primera = crear_sesion(self.pelicula_sin_sesiones, self.sala_1, inicio)
        segunda = crear_sesion(self.pelicula_sin_sesiones, self.sala_2, inicio)

        respuesta = self.client.get(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_sin_sesiones.id}/"
        )

        self.assertEqual(
            [sesion["id"] for sesion in respuesta.json()["sesiones"]],
            [primera.id, segunda.id],
        )

    # -- Estructura de la respuesta ---------------------------------------

    def test_estructura_json_de_cada_nivel(self):
        respuesta = self.client.get(f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/")
        cuerpo = respuesta.json()

        self.assertEqual(
            set(cuerpo.keys()),
            {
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
            },
        )
        sesion = cuerpo["sesiones"][0]
        self.assertEqual(
            set(sesion.keys()),
            {"id", "sala", "fecha_hora_inicio", "idioma", "subtitulos", "precio_base"},
        )

    def test_tipos_de_datos_de_la_respuesta(self):
        respuesta = self.client.get(f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/")
        cuerpo = respuesta.json()

        self.assertIsInstance(cuerpo["id"], int)
        self.assertIsInstance(cuerpo["titulo"], str)
        self.assertIsInstance(cuerpo["genero"], str)
        self.assertIsInstance(cuerpo["duracion"], int)
        self.assertIsInstance(cuerpo["clasificacion_edad"], str)
        self.assertIsInstance(cuerpo["resumen"], str)
        self.assertIsInstance(cuerpo["imagen"], str)
        self.assertIsInstance(cuerpo["fecha_estreno"], str)
        self.assertIsInstance(cuerpo["director"], str)
        self.assertIsInstance(cuerpo["activa"], bool)
        self.assertIsInstance(cuerpo["sesiones"], list)

        sesion = cuerpo["sesiones"][0]
        self.assertIsInstance(sesion["id"], int)
        self.assertIsInstance(sesion["sala"], int)
        self.assertIsInstance(sesion["fecha_hora_inicio"], str)
        self.assertIsInstance(sesion["idioma"], str)
        self.assertIsInstance(sesion["subtitulos"], bool)
        self.assertIsInstance(sesion["precio_base"], str)

    def test_sala_es_un_identificador_sin_objeto_anidado(self):
        respuesta = self.client.get(f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/")

        sesion = respuesta.json()["sesiones"][0]
        self.assertIn(sesion["sala"], {self.sala_1.id, self.sala_2.id})

    def test_no_se_devuelve_informacion_de_asientos_ni_entradas(self):
        respuesta = self.client.get(f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/")

        sesion = respuesta.json()["sesiones"][0]
        for campo in ("asientos", "entradas", "ocupacion", "disponibilidad", "compras"):
            self.assertNotIn(campo, sesion)

    def test_formato_decimal_y_fecha(self):
        respuesta = self.client.get(f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/")
        sesion = respuesta.json()["sesiones"][0]

        self.assertRegex(sesion["precio_base"], r"^\d+\.\d{2}$")
        self.assertRegex(sesion["fecha_hora_inicio"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        self.assertRegex(respuesta.json()["fecha_estreno"], r"^\d{4}-\d{2}-\d{2}$")

    def test_correspondencia_entre_peliculas_y_sesiones(self):
        respuesta = self.client.get(PELICULAS_SESIONES_URL)

        for pelicula in respuesta.json():
            for sesion in pelicula["sesiones"]:
                self.assertEqual(
                    Sesion.objects.get(pk=sesion["id"]).pelicula_id, pelicula["id"]
                )

    # -- Escritura: POST ---------------------------------------------------

    def test_post_crea_una_pelicula_y_devuelve_201(self):
        respuesta = self.client.post(
            PELICULAS_SESIONES_URL, self.cuerpo_pelicula_valido(), format="json"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        cuerpo = respuesta.json()
        self.assertEqual(cuerpo["titulo"], "Nueva película")
        self.assertEqual(cuerpo["sesiones"], [])
        self.assertTrue(Pelicula.objects.filter(titulo="Nueva película").exists())

    def test_post_ignora_el_campo_sesiones_y_no_crea_sesiones(self):
        sesiones_antes = Sesion.objects.count()
        datos = self.cuerpo_pelicula_valido(
            sesiones=[
                {
                    "sala": self.sala_1.id,
                    "fecha_hora_inicio": "2026-04-01T18:00:00Z",
                    "idioma": "Español",
                    "subtitulos": False,
                    "precio_base": "8.00",
                }
            ]
        )

        respuesta = self.client.post(PELICULAS_SESIONES_URL, datos, format="json")

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(respuesta.json()["sesiones"], [])
        self.assertEqual(Sesion.objects.count(), sesiones_antes)

    def test_post_con_datos_invalidos_devuelve_400(self):
        respuesta = self.client.post(
            PELICULAS_SESIONES_URL, {"titulo": "Incompleta"}, format="json"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Pelicula.objects.filter(titulo="Incompleta").exists())

    def test_post_con_duracion_negativa_devuelve_400(self):
        respuesta = self.client.post(
            PELICULAS_SESIONES_URL,
            self.cuerpo_pelicula_valido(duracion=-5),
            format="json",
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_post_con_imagen_invalida_devuelve_400(self):
        respuesta = self.client.post(
            PELICULAS_SESIONES_URL,
            self.cuerpo_pelicula_valido(imagen="no-es-una-url"),
            format="json",
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    # -- Escritura: PUT y PATCH -------------------------------------------

    def test_put_modifica_completamente_la_pelicula(self):
        datos = self.cuerpo_pelicula_valido(titulo="Título modificado", activa=False)

        respuesta = self.client.put(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/", datos, format="json"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.pelicula_activa.refresh_from_db()
        self.assertEqual(self.pelicula_activa.titulo, "Título modificado")
        self.assertFalse(self.pelicula_activa.activa)

    def test_put_conserva_las_sesiones_existentes(self):
        sesiones_antes = list(
            Sesion.objects.filter(pelicula=self.pelicula_activa).values_list(
                "id", flat=True
            )
        )

        respuesta = self.client.put(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/",
            self.cuerpo_pelicula_valido(titulo="Otro título"),
            format="json",
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            list(
                Sesion.objects.filter(pelicula=self.pelicula_activa).values_list(
                    "id", flat=True
                )
            ),
            sesiones_antes,
        )
        self.assertEqual(
            {sesion["id"] for sesion in respuesta.json()["sesiones"]}, set(sesiones_antes)
        )

    def test_put_ignora_el_campo_sesiones(self):
        sesiones_antes = Sesion.objects.count()
        datos = self.cuerpo_pelicula_valido(
            sesiones=[
                {
                    "sala": self.sala_1.id,
                    "fecha_hora_inicio": "2026-05-01T18:00:00Z",
                    "idioma": "Español",
                    "subtitulos": False,
                    "precio_base": "8.00",
                }
            ]
        )

        respuesta = self.client.put(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/", datos, format="json"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(Sesion.objects.count(), sesiones_antes)
        self.assertEqual(len(respuesta.json()["sesiones"]), 3)

    def test_put_con_datos_invalidos_devuelve_400(self):
        respuesta = self.client.put(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/",
            {"titulo": "Solo el título"},
            format="json",
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_patch_modifica_parcialmente_la_pelicula(self):
        respuesta = self.client.patch(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/",
            {"activa": False},
            format="json",
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.pelicula_activa.refresh_from_db()
        self.assertFalse(self.pelicula_activa.activa)
        self.assertEqual(self.pelicula_activa.titulo, "Interstellar")

    def test_patch_conserva_las_sesiones_y_devuelve_la_pelicula_completa(self):
        respuesta = self.client.patch(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/",
            {"director": "Nueva dirección"},
            format="json",
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        cuerpo = respuesta.json()
        self.assertEqual(cuerpo["director"], "Nueva dirección")
        self.assertEqual(len(cuerpo["sesiones"]), 3)
        self.assertEqual(Sesion.objects.filter(pelicula=self.pelicula_activa).count(), 3)

    def test_patch_ignora_el_campo_sesiones(self):
        respuesta = self.client.patch(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/",
            {"sesiones": []},
            format="json",
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(len(respuesta.json()["sesiones"]), 3)
        self.assertEqual(Sesion.objects.filter(pelicula=self.pelicula_activa).count(), 3)

    def test_patch_con_datos_invalidos_devuelve_400(self):
        respuesta = self.client.patch(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/",
            {"duracion": -1},
            format="json",
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_put_y_patch_sobre_una_pelicula_inexistente_devuelven_404(self):
        self.assertEqual(
            self.client.put(
                f"{PELICULAS_SESIONES_URL}999999/",
                self.cuerpo_pelicula_valido(),
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.patch(
                f"{PELICULAS_SESIONES_URL}999999/", {"activa": False}, format="json"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    # -- Escritura: DELETE ------------------------------------------------

    def test_delete_elimina_una_pelicula_sin_sesiones_y_devuelve_204(self):
        respuesta = self.client.delete(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_sin_sesiones.id}/"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(
            Pelicula.objects.filter(pk=self.pelicula_sin_sesiones.pk).exists()
        )

    def test_delete_de_una_pelicula_con_sesiones_devuelve_409_sin_error_500(self):
        respuesta = self.client.delete(
            f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("detail", respuesta.json())
        self.assertTrue(Pelicula.objects.filter(pk=self.pelicula_activa.pk).exists())
        self.assertEqual(Sesion.objects.filter(pelicula=self.pelicula_activa).count(), 3)

    def test_delete_de_una_pelicula_inexistente_devuelve_404(self):
        respuesta = self.client.delete(f"{PELICULAS_SESIONES_URL}999999/")

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    # -- Optimización de consultas ----------------------------------------

    def test_listado_no_provoca_consultas_n_mas_1(self):
        with self.assertNumQueries(2):
            self.client.get(PELICULAS_SESIONES_URL)

        for indice in range(5):
            pelicula = crear_pelicula(titulo=f"Extra {indice}")
            crear_sesion(pelicula, self.sala_1, timezone.now() + timedelta(days=indice))

        with self.assertNumQueries(2):
            self.client.get(PELICULAS_SESIONES_URL)

    def test_detalle_no_provoca_consultas_n_mas_1(self):
        with self.assertNumQueries(2):
            self.client.get(f"{PELICULAS_SESIONES_URL}{self.pelicula_activa.id}/")


# ---------------------------------------------------------------------------
# Acceso: sin autenticación ni comprobación de perfiles
# ---------------------------------------------------------------------------


class AccesoTests(APITestCase):
    """El backend no implementa autenticación ni autorización real."""

    @classmethod
    def setUpTestData(cls):
        cls.sala = crear_sala()
        cls.pelicula = crear_pelicula()
        cls.sesion = crear_sesion(cls.pelicula, cls.sala, timezone.now())
        cls.usuario = crear_usuario("acceso@example.com")
        cls.compra = crear_compra(cls.usuario)
        cls.asiento = Asiento.objects.create(fila="A", numero=1, sala=cls.sala)
        crear_entrada(cls.compra, cls.sesion, cls.asiento)

    def cuerpo_pelicula_valido(self, **overrides):
        datos = {
            "titulo": "Sin credenciales",
            "genero": "Drama",
            "duracion": 90,
            "clasificacion_edad": "7",
            "resumen": "Resumen.",
            "imagen": "https://example.com/peliculas/sin-credenciales.jpg",
            "fecha_estreno": "2026-06-01",
            "director": "Dirección",
            "activa": True,
        }
        datos.update(overrides)
        return datos

    def test_la_configuracion_no_declara_autenticacion(self):
        rest_framework = settings.REST_FRAMEWORK

        self.assertNotIn("DEFAULT_AUTHENTICATION_CLASSES", rest_framework)
        self.assertEqual(
            rest_framework["DEFAULT_PERMISSION_CLASSES"],
            ["rest_framework.permissions.AllowAny"],
        )

    def test_usuarios_compras_admite_get_sin_credenciales(self):
        respuesta = self.client.get(USUARIOS_COMPRAS_URL)

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

    def test_peliculas_sesiones_admite_todas_las_operaciones_sin_credenciales(self):
        creacion = self.client.post(
            PELICULAS_SESIONES_URL, self.cuerpo_pelicula_valido(), format="json"
        )
        self.assertEqual(creacion.status_code, status.HTTP_201_CREATED)
        identificador = creacion.json()["id"]

        self.assertEqual(
            self.client.get(f"{PELICULAS_SESIONES_URL}{identificador}/").status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.put(
                f"{PELICULAS_SESIONES_URL}{identificador}/",
                self.cuerpo_pelicula_valido(),
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.patch(
                f"{PELICULAS_SESIONES_URL}{identificador}/",
                {"activa": False},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.delete(f"{PELICULAS_SESIONES_URL}{identificador}/").status_code,
            status.HTTP_204_NO_CONTENT,
        )

    def test_no_se_comprueba_el_perfil_del_usuario_que_realiza_la_peticion(self):
        """Cabeceras de perfil simuladas no alteran el comportamiento."""
        cabeceras = {
            "HTTP_X_USUARIO_ID": str(self.usuario.id),
            "HTTP_X_PERFIL": "CLIENTE",
        }

        self.assertEqual(
            self.client.get(USUARIOS_COMPRAS_URL, **cabeceras).status_code,
            status.HTTP_200_OK,
        )
        # Un perfil CLIENTE simulado tampoco bloquea las operaciones de escritura.
        respuesta = self.client.post(
            PELICULAS_SESIONES_URL,
            self.cuerpo_pelicula_valido(titulo="Perfil CLIENTE"),
            format="json",
            **cabeceras,
        )
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)

    def test_los_endpoints_no_solicitan_credenciales(self):
        """Sin cabecera Authorization la respuesta no es 401 ni 403."""
        for url in (USUARIOS_COMPRAS_URL, PELICULAS_SESIONES_URL):
            respuesta = self.client.get(url)
            self.assertNotIn(
                respuesta.status_code,
                (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
            )


# ---------------------------------------------------------------------------
# Regresión: los endpoints originales siguen funcionando igual
# ---------------------------------------------------------------------------


class RegresionTests(APITestCase):
    """Comprueba que la ampliación no altera el comportamiento anterior."""

    @classmethod
    def setUpTestData(cls):
        cls.sala = crear_sala()
        cls.pelicula = crear_pelicula()
        cls.sesion = crear_sesion(cls.pelicula, cls.sala, timezone.now())
        cls.asiento = Asiento.objects.create(fila="A", numero=1, sala=cls.sala)
        cls.usuario = crear_usuario("regresion@example.com")
        cls.compra = crear_compra(cls.usuario)
        cls.entrada = crear_entrada(cls.compra, cls.sesion, cls.asiento)

    def test_los_siete_endpoints_originales_siguen_respondiendo(self):
        rutas = [
            "/api/peliculas/",
            "/api/salas/",
            "/api/asientos/",
            "/api/sesiones/",
            "/api/usuarios/",
            "/api/compras/",
            "/api/entradas/",
        ]

        for ruta in rutas:
            with self.subTest(ruta=ruta):
                respuesta = self.client.get(ruta)
                self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
                self.assertIsInstance(respuesta.json(), list)

    def test_los_endpoints_originales_admiten_escritura(self):
        respuesta = self.client.post(
            "/api/salas/",
            {"numero": 99, "nombre": "Sala nueva", "tipo": "2D"},
            format="json",
        )

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)

    def test_la_estructura_de_respuesta_de_peliculas_no_ha_cambiado(self):
        respuesta = self.client.get(f"/api/peliculas/{self.pelicula.id}/")

        self.assertEqual(
            set(respuesta.json().keys()),
            {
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
            },
        )
        self.assertNotIn("sesiones", respuesta.json())

    def test_la_estructura_de_respuesta_de_usuarios_no_ha_cambiado(self):
        respuesta = self.client.get(f"/api/usuarios/{self.usuario.id}/")

        self.assertEqual(
            set(respuesta.json().keys()),
            {
                "id",
                "nombre",
                "apellidos",
                "email",
                "telefono",
                "fecha_nacimiento",
                "rol",
            },
        )
        self.assertNotIn("compras", respuesta.json())

    def test_la_estructura_de_respuesta_de_compras_no_ha_cambiado(self):
        respuesta = self.client.get(f"/api/compras/{self.compra.id}/")

        self.assertEqual(
            set(respuesta.json().keys()),
            {"id", "fecha_compra", "precio_total", "usuario"},
        )

    def test_la_estructura_de_respuesta_de_entradas_no_ha_cambiado(self):
        respuesta = self.client.get(f"/api/entradas/{self.entrada.id}/")

        self.assertEqual(
            set(respuesta.json().keys()),
            {"id", "precio_final", "compra", "sesion", "asiento"},
        )

    def test_las_validaciones_anteriores_siguen_funcionando(self):
        # Email duplicado en Usuario.
        respuesta = self.client.post(
            "/api/usuarios/",
            {
                "nombre": "Duplicado",
                "apellidos": "Prueba",
                "email": "regresion@example.com",
                "telefono": "600000000",
                "fecha_nacimiento": "1990-01-01",
                "rol": "CLIENTE",
            },
            format="json",
        )
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

        # Número de sala duplicado.
        respuesta = self.client.post(
            "/api/salas/",
            {"numero": self.sala.numero, "nombre": "Otra", "tipo": "2D"},
            format="json",
        )
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

        # Precio base negativo.
        respuesta = self.client.post(
            "/api/sesiones/",
            {
                "fecha_hora_inicio": "2026-07-01T18:00:00Z",
                "idioma": "Español",
                "subtitulos": False,
                "precio_base": "-1.00",
                "pelicula": self.pelicula.id,
                "sala": self.sala.id,
            },
            format="json",
        )
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_las_restricciones_de_integridad_se_mantienen(self):
        # Sala con asientos asociados: PROTECT.
        respuesta = self.client.delete(f"/api/salas/{self.sala.id}/")
        self.assertEqual(respuesta.status_code, status.HTTP_409_CONFLICT)

        # Película con sesiones asociadas: PROTECT.
        respuesta = self.client.delete(f"/api/peliculas/{self.pelicula.id}/")
        self.assertEqual(respuesta.status_code, status.HTTP_409_CONFLICT)

        # Sesión con entradas asociadas: PROTECT.
        respuesta = self.client.delete(f"/api/sesiones/{self.sesion.id}/")
        self.assertEqual(respuesta.status_code, status.HTTP_409_CONFLICT)

        self.assertTrue(Sala.objects.filter(pk=self.sala.pk).exists())
        self.assertTrue(Pelicula.objects.filter(pk=self.pelicula.pk).exists())
        self.assertTrue(Sesion.objects.filter(pk=self.sesion.pk).exists())

    def test_la_raiz_de_la_api_incluye_los_nuevos_recursos(self):
        respuesta = self.client.get("/api/")

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        claves = set(respuesta.json().keys())
        self.assertTrue(
            {
                "peliculas",
                "salas",
                "asientos",
                "sesiones",
                "usuarios",
                "compras",
                "entradas",
                "usuarios-compras",
                "peliculas-sesiones",
            }.issubset(claves)
        )


class MigracionesTests(TestCase):
    """Comprueba que la ampliación no requiere migraciones nuevas."""

    def test_no_hay_migraciones_pendientes(self):
        try:
            call_command("makemigrations", "--check", "--dry-run", verbosity=0)
        except SystemExit as exc:  # pragma: no cover - solo si hay cambios
            self.fail(f"Se han detectado migraciones pendientes (SystemExit {exc.code}).")
