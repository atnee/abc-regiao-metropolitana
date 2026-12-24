from datetime import timedelta

from django.conf import settings
from django.contrib.syndication.views import Feed
from django.db.models import Max
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from wagtail.contrib.sitemaps import Sitemap

from .consultas import completar
from .models import Editoria, Materia


class Ultimas(Feed):
    title = settings.NOME_DO_JORNAL
    link = "/"
    description = "Últimas notícias do Pará"

    def items(self):
        return completar(Materia.objects.noticias()[:30])

    def item_title(self, item):
        return f"[{item.selo}] {item.title}" if item.selo else item.title

    def item_description(self, item):
        return item.linha_fina

    def item_link(self, item):
        return item.full_url

    def item_pubdate(self, item):
        return item.first_published_at

    def item_author_name(self, item):
        return ", ".join(a.nome for a in item.autores)


class PorEditoria(Ultimas):
    def get_object(self, request, slug):
        return get_object_or_404(Editoria.objects.live().public(), slug=slug)

    def title(self, obj):
        return f"{settings.NOME_DO_JORNAL}: {obj.title}"

    def link(self, obj):
        return obj.full_url

    def items(self, obj):
        return completar(obj.materias()[:30])


def sitemap_noticias(request):
    """Mapa do Google Notícias: só jornalismo das últimas 48 horas."""
    desde = timezone.now() - timedelta(hours=48)
    return render(
        request, "redacao/sitemap_noticias.xml",
        {"materias": Materia.objects.noticias().filter(first_published_at__gte=desde)[:1000]},
        content_type="application/xml",
    )


class MapaDoSite(Sitemap):
    """Dividido em partes: com milhares de matérias, um arquivo só demoraria demais."""

    limit = 1000

    def get_latest_lastmod(self):
        return self.items().aggregate(ultima=Max("last_published_at"))["ultima"]


MAPAS = {"paginas": MapaDoSite}
