"""Anúncios e pedidos de resposta."""
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from wagtail.admin.panels import FieldPanel, FieldRowPanel, PageChooserPanel


class AnuncioQuerySet(models.QuerySet):
    def no_ar(self):
        agora = timezone.now()
        return self.filter(Q(fim__gt=agora), ativo=True, inicio__lte=agora)


class Anuncio(models.Model):
    class Espaco(models.TextChoices):
        TOPO = "topo", "Topo da página"
        LATERAL = "lateral", "Lateral"
        MATERIA = "materia", "Fim da matéria"

    anunciante = models.CharField(max_length=120)
    espaco = models.CharField("espaço", max_length=10, choices=Espaco.choices)
    imagem = models.ForeignKey("redacao.Foto", on_delete=models.PROTECT, related_name="+")
    link = models.URLField()
    inicio = models.DateTimeField("início", default=timezone.now)
    fim = models.DateTimeField(help_text="Sai do ar sozinho nesta data.")
    ativo = models.BooleanField(default=True)

    objects = AnuncioQuerySet.as_manager()
    panels = [
        FieldPanel("anunciante"), FieldPanel("espaco"), FieldPanel("imagem"),
        FieldPanel("link"),
        FieldRowPanel([FieldPanel("inicio"), FieldPanel("fim")]), FieldPanel("ativo"),
    ]

    class Meta:
        ordering = ["-inicio"]
        verbose_name = "anúncio"
        constraints = [
            models.CheckConstraint(
                condition=Q(fim__gt=models.F("inicio")), name="anuncio_fim_depois_do_inicio",
                violation_error_message="O fim precisa ser depois do início.",
            )
        ]

    def clean(self):
        if self.inicio and self.fim and self.fim <= self.inicio:
            raise ValidationError({"fim": "O fim precisa ser depois do início."})

    def __str__(self):
        return f"{self.anunciante} ({self.get_espaco_display()})"


class PedidoResposta(models.Model):
    class Situacao(models.TextChoices):
        RECEBIDO = "recebido", "Recebido"
        ANALISE = "analise", "Em análise"
        PUBLICADO = "publicado", "Resposta publicada"
        RECUSADO = "recusado", "Recusado"

    solicitante = models.CharField(max_length=150)
    contato = models.CharField(max_length=150)
    materia = models.ForeignKey(
        "redacao.Materia", null=True, on_delete=models.SET_NULL, related_name="+",
        verbose_name="matéria",
    )
    pedido = models.TextField()
    recebido_em = models.DateTimeField(default=timezone.now)
    situacao = models.CharField(
        "situação", max_length=10, choices=Situacao.choices, default=Situacao.RECEBIDO
    )
    providencia = models.TextField("providência", blank=True)

    panels = [
        FieldPanel("solicitante"), FieldPanel("contato"), PageChooserPanel("materia"),
        FieldPanel("pedido"), FieldPanel("recebido_em"), FieldPanel("situacao"),
        FieldPanel("providencia"),
    ]

    class Meta:
        ordering = ["-recebido_em"]
        verbose_name = "pedido de resposta"
        verbose_name_plural = "pedidos de resposta"

    def __str__(self):
        return f"{self.solicitante} ({self.get_situacao_display()})"
