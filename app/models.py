"""Modelos generados automáticamente a partir de la especificación JSON."""

from django.db import models
from django.core.validators import MaxValueValidator, MinLengthValidator, MinValueValidator


class Pelicula(models.Model):
    titulo = models.CharField(max_length=255)
    genero = models.CharField(max_length=255)
    duracion = models.PositiveIntegerField()
    clasificacion_edad = models.CharField(max_length=255)
    resumen = models.TextField()
    imagen = models.URLField()
    fecha_estreno = models.DateField()
    director = models.CharField(max_length=255)
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Pelicula"
        verbose_name_plural = "Peliculas"

    def __str__(self):
        return str(self.titulo)


class Sala(models.Model):
    numero = models.PositiveIntegerField(unique=True)
    nombre = models.CharField(max_length=255)
    tipo = models.CharField(max_length=255)

    class Meta:
        verbose_name = "Sala"
        verbose_name_plural = "Salas"

    def __str__(self):
        return str(self.nombre)


class Asiento(models.Model):
    fila = models.CharField(max_length=255)
    numero = models.PositiveIntegerField()
    sala = models.ForeignKey("Sala", on_delete=models.PROTECT, related_name="asientos")

    class Meta:
        verbose_name = "Asiento"
        verbose_name_plural = "Asientos"
        constraints = [
            models.UniqueConstraint(fields=["sala", "fila", "numero"], name="uniq_asiento_sala_fila_numero"),
        ]

    def __str__(self):
        return str(self.fila)


class Sesion(models.Model):
    fecha_hora_inicio = models.DateTimeField()
    idioma = models.CharField(max_length=255)
    subtitulos = models.BooleanField(default=False)
    precio_base = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    pelicula = models.ForeignKey("Pelicula", on_delete=models.PROTECT, related_name="sesiones")
    sala = models.ForeignKey("Sala", on_delete=models.PROTECT, related_name="sesiones")

    class Meta:
        verbose_name = "Sesion"
        verbose_name_plural = "Sesiones"

    def __str__(self):
        return str(self.idioma)


class Usuario(models.Model):
    nombre = models.CharField(max_length=255)
    apellidos = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    telefono = models.CharField(max_length=255)
    fecha_nacimiento = models.DateField()
    rol = models.CharField(max_length=255, choices=[('ADMIN', 'ADMIN'), ('CLIENTE', 'CLIENTE'), ('VIP', 'VIP')], default='CLIENTE')

    class Meta:
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"

    def __str__(self):
        return str(self.nombre)


class Compra(models.Model):
    fecha_compra = models.DateTimeField(auto_now_add=True, blank=True)
    precio_total = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    usuario = models.ForeignKey("Usuario", on_delete=models.PROTECT, related_name="compras")

    class Meta:
        verbose_name = "Compra"
        verbose_name_plural = "Compras"

    def __str__(self):
        return f"Compra #{self.pk}"


class Entrada(models.Model):
    precio_final = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    compra = models.ForeignKey("Compra", on_delete=models.CASCADE, related_name="entradas")
    sesion = models.ForeignKey("Sesion", on_delete=models.PROTECT, related_name="entradas")
    asiento = models.ForeignKey("Asiento", on_delete=models.PROTECT, related_name="entradas")

    class Meta:
        verbose_name = "Entrada"
        verbose_name_plural = "Entradas"
        constraints = [
            models.UniqueConstraint(fields=["sesion", "asiento"], name="uniq_entrada_sesion_asiento"),
        ]

    def __str__(self):
        return f"Entrada #{self.pk}"
