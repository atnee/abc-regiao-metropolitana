"""Cadastros de apoio: fotos, autores e lugares."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils.text import slugify
from wagtail.admin.panels import FieldPanel
from wagtail.contrib.redirects.models import Redirect
from wagtail.images.models import AbstractImage, AbstractRendition, Image
from wagtail.search import index

from ..fotos import sem_dados_ocultos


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

    def save(self, *args, **kwargs):
        if self.file and not self.file._committed:
            limpa = sem_dados_ocultos(self.file)
            if limpa is not self.file:
                self.file = limpa
                self._set_image_file_metadata()
        super().save(*args, **kwargs)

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
    """Preenche o endereço a partir do nome e redireciona o antigo quando ele muda."""

    rota = ""  # começo do endereço público, como "autor"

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
        antigo = type(self).objects.filter(pk=self.pk).values_list("slug", flat=True).first()
        super().save(*args, **kwargs)
        if antigo and antigo != self.slug:
            novo = f"/{self.rota}/{self.slug}/"
            Redirect.objects.filter(old_path=Redirect.normalise_path(novo)).delete()
            Redirect.objects.update_or_create(
                old_path=Redirect.normalise_path(f"/{self.rota}/{antigo}/"), site=None,
                defaults={"redirect_link": novo, "is_permanent": True},
            )


class Autor(index.Indexed, ComEndereco):
    rota = "autor"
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

    rota = "lugar"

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
        constraints = [
            models.UniqueConstraint(
                Lower("nome"), "regiao", name="municipio_unico_na_regiao",
                violation_error_message="Este município já existe nesta região.",
            ),
            models.UniqueConstraint(
                Lower("nome"), condition=Q(regiao__isnull=True), name="regiao_unica",
                violation_error_message="Esta região já existe.",
            ),
        ]

    def clean(self):
        """São só dois níveis: região e município."""
        if not self.regiao_id:
            return
        if self.regiao_id == self.pk or self.regiao.regiao_id:
            raise ValidationError({"regiao": "Escolha uma região, não um município."})
        if self.pk and self.municipios.exists():
            raise ValidationError(
                {"regiao": "Este lugar é uma região com municípios e não pode ficar dentro de outra."}
            )

    @property
    def tipo(self):
        return "municipio" if self.regiao_id else "regiao"

    def __str__(self):
        return self.nome if self.regiao_id else f"Região {self.nome}"
