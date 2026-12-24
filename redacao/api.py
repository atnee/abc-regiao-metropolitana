"""API pública, somente leitura. Só entrega o que já está publicado."""
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import path
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_safe

from .consultas import autores_publicos, completar, filtrar, mais_lidas, montar_capa, paginar
from .models import Anuncio, Capa, Edicao, Editoria, Lugar, Materia


def _foto(request, foto, corte="fill-1200x675|format-webp"):
    if not foto:
        return None
    versao = foto.get_rendition(corte)
    return {
        "url": request.build_absolute_uri(versao.url),
        "largura": versao.width, "altura": versao.height,
        "credito": foto.credito, "legenda": foto.legenda,
        "texto_alternativo": foto.description or foto.title,
    }


def _resumo(request, m):
    return {
        "id": m.pk, "titulo": m.title, "chapeu": m.chapeu, "linha_fina": m.linha_fina,
        "url": m.get_full_url(request), "trecho_colorido": m.trecho_colorido,
        "secao": {"nome": m.secao.title, "slug": m.secao.slug, "cor": m.secao.cor},
        "selo": m.selo, "opiniao": m.opiniao, "conteudo_pago": m.patrocinado,
        "anunciante": m.anunciante if m.patrocinado else "",
        "autores": [{"nome": a.nome, "slug": a.slug} for a in m.autores],
        "publicada_em": m.first_published_at, "atualizada_em": m.last_published_at,
        "foto": _foto(request, m.foto),
    }


@require_safe
@cache_control(public=True, max_age=60)
def capa(request):
    dados = montar_capa(get_object_or_404(Capa.objects.live()))
    resumo = lambda m: _resumo(request, m)  # noqa: E731
    return JsonResponse({
        "manchete": resumo(dados["manchete"]) if dados["manchete"] else None,
        "chamadas": [resumo(m) for m in dados["chamadas"]],
        "blocos": [
            {"editoria": b["editoria"].title, "slug": b["editoria"].slug,
             "materias": [resumo(m) for m in b["materias"]]}
            for b in dados["blocos"]
        ],
        "ultimas": [resumo(m) for m in dados["ultimas"]],
    })


@require_safe
@cache_control(public=True, max_age=60)
def materias(request):
    filtros = {c: request.GET.get(c, "") for c in ("editoria", "lugar", "autor", "assunto", "busca")}
    pagina = paginar(filtrar(**filtros), request.GET.get("pagina"))
    return JsonResponse({
        "total": pagina.paginator.count, "pagina": pagina.number,
        "paginas": pagina.paginator.num_pages,
        "resultados": [_resumo(request, m) for m in pagina],
    })


@require_safe
@cache_control(public=True, max_age=60)
def materia(request, pk):
    m = get_object_or_404(Materia.objects.no_ar(), pk=pk)
    return JsonResponse({
        **_resumo(request, m),
        "corpo_html": str(m.corpo.render_as_block()),
        "lugares": [{"nome": l.nome, "slug": l.slug, "tipo": l.tipo} for l in m.lugares.all()],
        "assuntos": [{"nome": t.name, "slug": t.slug} for t in m.assuntos.all()],
        "erratas": [
            {"estava_errado": e.estava_errado, "correcao": e.correcao, "data": e.data}
            for e in m.erratas.all()
        ],
    })


@require_safe
@cache_control(public=True, max_age=60)
def listas(request, qual):
    dados = {
        "editorias": lambda: [
            {"nome": e.title, "slug": e.slug, "descricao": e.descricao, "cor": e.cor,
             "dentro_de": e.superior.slug if e.superior else None}
            for e in Editoria.objects.live().public().order_by("path")
        ],
        # Matérias de uma edição: /materias/?lugar=<lugar>
        "edicoes": lambda: [
            {"nome": e.title, "slug": e.slug, "lugar": e.regiao.slug}
            for e in Edicao.objects.live().public().select_related("regiao").order_by("path")
        ],
        "lugares": lambda: [
            {"nome": l.nome, "slug": l.slug, "tipo": l.tipo,
             "regiao": l.regiao.slug if l.regiao else None}
            for l in Lugar.objects.select_related("regiao")
        ],
        "autores": lambda: [
            {"nome": a.nome, "slug": a.slug, "cargo": a.cargo, "biografia": a.biografia,
             "foto": _foto(request, a.foto, "fill-400x400|format-webp")}
            for a in autores_publicos().select_related("foto")
        ],
        "mais-lidas": lambda: [_resumo(request, m) for m in completar(mais_lidas())],
        "anuncios": lambda: [
            {"anunciante": a.anunciante, "espaco": a.espaco, "link": a.link,
             "imagem": _foto(request, a.imagem, "max-1200x1200|format-webp")}
            for a in Anuncio.objects.no_ar().select_related("imagem")
        ],
    }[qual]()
    return JsonResponse({"resultados": dados})


urlpatterns = [
    path("capa/", capa, name="api-capa"),
    path("materias/", materias, name="api-materias"),
    path("materias/<int:pk>/", materia, name="api-materia"),
    *[
        path(f"{nome}/", listas, {"qual": nome}, name=f"api-{nome}")
        for nome in ("editorias", "edicoes", "lugares", "autores", "mais-lidas", "anuncios")
    ],
]
