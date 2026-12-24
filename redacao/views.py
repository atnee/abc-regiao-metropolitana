from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render

from .consultas import assuntos_publicos, autores_publicos, filtrar, paginar
from .models import Lugar


def _lista(request, titulo, qs, **extra):
    return render(request, "redacao/lista.html", {
        "titulo": titulo, "pagina": paginar(qs, request.GET.get("pagina")), **extra,
    })


def busca(request):
    termo = request.GET.get("q", "").strip()
    qs = filtrar(busca=termo) if termo else filtrar().none()
    return _lista(request, "Busca", qs, termo=termo, mostrar_busca=True)


def por_autor(request, slug):
    autor = get_object_or_404(autores_publicos(), slug=slug)
    return _lista(request, autor.nome, filtrar(autor=slug), descricao=autor.biografia)


def por_lugar(request, slug):
    return _lista(request, str(get_object_or_404(Lugar, slug=slug)), filtrar(lugar=slug))


def por_assunto(request, slug):
    assunto = get_object_or_404(assuntos_publicos(), slug=slug)
    return _lista(request, assunto.name.capitalize(), filtrar(assunto=slug))


def robots(request):
    linhas = ["User-agent: *"]
    if settings.DEBUG:
        linhas.append("Disallow: /")
    else:
        linhas += [
            "Disallow: /painel/", "Disallow: /busca/", "Disallow: /api/", "",
            f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}",
            f"Sitemap: {request.build_absolute_uri('/sitemap-noticias.xml')}",
        ]
    return HttpResponse("\n".join(linhas) + "\n", content_type="text/plain; charset=utf-8")
