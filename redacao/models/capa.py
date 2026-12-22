"""Capa montada pelo editor. A regra de preenchimento fica em consultas.montar_capa."""
from django.db import models
from modelcluster.fields import ParentalKey
from wagtail.admin.panels import FieldPanel, InlinePanel, PageChooserPanel
from wagtail.models import Orderable, Page


class Capa(Page):
    manchete = models.ForeignKey(
        "redacao.Materia", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Vazia: entra a notícia mais recente.",
    )
    max_count = 1
    parent_page_types = ["wagtailcore.Page"]
    subpage_types = ["redacao.Editoria", "redacao.Coluna"]
    template = "redacao/capa.html"
    content_panels = Page.content_panels + [
        PageChooserPanel("manchete"),
        InlinePanel("chamadas", label="Chamada", heading="Chamadas secundárias", max_num=3),
    ]

    class Meta:
        verbose_name = "capa"

    def get_context(self, request, *args, **kwargs):
        from ..consultas import mais_lidas, montar_capa

        contexto = super().get_context(request, *args, **kwargs)
        contexto["capa"] = montar_capa(self)
        contexto["mais_lidas"] = mais_lidas()
        return contexto


class ChamadaCapa(Orderable):
    capa = ParentalKey(Capa, on_delete=models.CASCADE, related_name="chamadas")
    materia = models.ForeignKey("redacao.Materia", on_delete=models.CASCADE, related_name="+")
    panels = [PageChooserPanel("materia")]
