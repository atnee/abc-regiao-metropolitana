from django.http import Http404
from django.shortcuts import get_object_or_404, render
from taggit.models import Tag

from .consultas import filtrar, paginar
from .models import Autor, Lugar


def _lista(request, titulo, qs, **extra):
    return render(request, "redacao/lista.html", {
        "titulo": titulo, "pagina": paginar(qs, request.GET.get("pagina")), **extra,
    })


def busca(request):
    termo = request.GET.get("q", "").strip()
    qs = filtrar(busca=termo) if termo else filtrar().none()
    return _lista(request, f"Busca: {termo}" if termo else "Busca", qs, termo=termo)


def por_autor(request, slug):
    autor = get_object_or_404(Autor, slug=slug)
    return _lista(request, autor.nome, filtrar(autor=slug), descricao=autor.biografia)


def por_lugar(request, slug):
    return _lista(request, str(get_object_or_404(Lugar, slug=slug)), filtrar(lugar=slug))


def por_assunto(request, slug):
    assunto = Tag.objects.filter(slug=slug).first()
    if not assunto:
        raise Http404
    return _lista(request, assunto.name.capitalize(), filtrar(assunto=slug))
