"""Edições regionais do ABC, como Carajás: páginas próprias dentro do site principal."""
from django.db import models
from django.db.models import Q
from django.utils.functional import cached_property
from wagtail.admin.panels import FieldPanel, PageChooserPanel
from wagtail.contrib.routable_page.models import RoutablePageMixin, path
from wagtail.models import Page

from .materias import Editoria, Listagem, Materia


class Edicao(RoutablePageMixin, Listagem):
    """Reúne sozinha as matérias dos municípios da região. Ninguém publica duas vezes.

    O logo vem do endereço da página: "carajas" usa marca/abc-carajas.svg.
    """

    regiao = models.ForeignKey(
        "redacao.Lugar", null=True, on_delete=models.PROTECT, related_name="+",
        limit_choices_to={"regiao__isnull": True}, verbose_name="região",
        help_text="As matérias ligadas a municípios desta região entram aqui sozinhas.",
    )
    manchete = models.ForeignKey(
        "redacao.Materia", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Abre a página da edição. Vazia: entra a notícia mais recente da região.",
    )
    descricao = models.CharField("descrição", max_length=200, blank=True)

    cor = "vermelho"
    parent_page_types = ["redacao.Capa"]
    subpage_types = []
    template = "redacao/editoria.html"
    content_panels = Page.content_panels + [
        FieldPanel("regiao"), PageChooserPanel("manchete"), FieldPanel("descricao"),
    ]

    class Meta:
        verbose_name = "edição regional"
        verbose_name_plural = "edições regionais"

    # Editoria escolhida no submenu; None mostra todas.
    filtro = None

    @property
    def logo(self):
        return f"redacao/marca/abc-{self.slug}.svg"

    @property
    def logo_negativo(self):
        return f"redacao/marca/abc-{self.slug}-negativo.svg"

    def _da_regiao(self):
        da_regiao = Materia.lugares.through.objects.filter(
            Q(lugar=self.regiao_id) | Q(lugar__regiao=self.regiao_id)
        )
        return Materia.objects.filter(pk__in=da_regiao.values("materia")).no_ar()

    def materias(self):
        qs = self._da_regiao()
        return qs.descendant_of(self.filtro) if self.filtro else qs

    @cached_property
    def _editorias(self):
        return [
            e for e in Editoria.objects.sibling_of(self).live().public().order_by("path")
            if self._da_regiao().descendant_of(e).exists()
        ]

    @property
    def abas(self):
        abas = [{"nome": "Tudo", "url": self.url, "atual": self.filtro is None}]
        return abas + [
            {"nome": e.title, "url": f"{self.url}{e.slug}/", "atual": e == self.filtro}
            for e in self._editorias
        ]

    @path("")
    def tudo(self, request):
        return self.render(request)

    @path("<slug:slug>/")
    def por_editoria(self, request, slug):
        from django.http import Http404

        self.filtro = next((e for e in self._editorias if e.slug == slug), None)
        if not self.filtro:
            raise Http404
        return self.render(request)
