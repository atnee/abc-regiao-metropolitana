"""Cadastros de apoio: fotos, autores e lugares."""
from django.conf import settings
from django.db import models
from django.utils.text import slugify
from wagtail.admin.panels import FieldPanel
from wagtail.images.models import AbstractImage, AbstractRendition, Image
from wagtail.search import index


class Foto(AbstractImage):
    """Imagem do acervo. O crédito é obrigatório já no envio."""

    credito = models.CharField(
        "crédito", max_length=150, help_text="Fotógrafo e veículo ou agência."
    )
    legenda = models.CharField(max_length=250, blank=True)

    admin_form_fields = (
        "title", "file", "credito", "legenda", "description",
        "collection", "tags",
        "focal_point_x", "focal_point_y", "focal_point_width", "focal_point_height",
    )
    search_fields = Image.search_fields + [
        index.SearchField("credito"), index.SearchField("legenda"),
    ]

    class Meta(AbstractImage.Meta):
        verbose_name = "foto"
        verbose_name_plural = "fotos"

    @property
    def assinatura(self):
        """'Foto: Fulana', ou o próprio crédito quando já diz que é arte."""
        proprio = self.credito.lower().startswith(("ilustração", "arte", "infográfico"))
        return self.credito if proprio else f"Foto: {self.credito}"

    @property
    def tem_credito(self):
        return bool(self.credito.strip())


class FotoVersao(AbstractRendition):
    image = models.ForeignKey(Foto, on_delete=models.CASCADE, related_name="renditions")

    class Meta:
        unique_together = (("image", "filter_spec", "focal_point_key"),)


class ComEndereco(models.Model):
    """Preenche o endereço a partir do nome quando ele fica vazio."""

    slug = models.SlugField(
        "endereço", unique=True, blank=True, help_text="Deixe vazio para gerar pelo nome."
    )

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.nome)[:40] or "item"
            self.slug, n = base, 2
            while type(self).objects.filter(slug=self.slug).exclude(pk=self.pk).exists():
                self.slug, n = f"{base}-{n}", n + 1
        super().save(*args, **kwargs)


class Autor(index.Indexed, ComEndereco):
    nome = models.CharField(max_length=120)
    cargo = models.CharField(max_length=120, blank=True)
    biografia = models.TextField(blank=True)
    email = models.EmailField("e-mail", blank=True)
    foto = models.ForeignKey(
        "redacao.Foto", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="autor", verbose_name="conta no painel",
        help_text="As matérias que esta pessoa começar já saem assinadas por este autor.",
    )

    panels = [
        FieldPanel(c) for c in ("nome", "slug", "cargo", "biografia", "email", "foto", "usuario")
    ]
    search_fields = [index.SearchField("nome"), index.AutocompleteField("nome")]

    class Meta:
        ordering = ["nome"]
        verbose_name = "autor"
        verbose_name_plural = "autores"

    def __str__(self):
        return self.nome


class Lugar(index.Indexed, ComEndereco):
    """Região de integração (sem região acima) ou município."""

    nome = models.CharField(max_length=80)
    regiao = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT,
        related_name="municipios", limit_choices_to={"regiao__isnull": True},
        verbose_name="região", help_text="Deixe vazio se este lugar for uma região.",
    )

    panels = [FieldPanel(c) for c in ("nome", "slug", "regiao")]
    search_fields = [index.SearchField("nome"), index.AutocompleteField("nome")]

    class Meta:
        ordering = ["nome"]
        verbose_name = "lugar"
        verbose_name_plural = "lugares"

    @property
    def tipo(self):
        return "municipio" if self.regiao_id else "regiao"

    def __str__(self):
        return self.nome if self.regiao_id else f"Região {self.nome}"
