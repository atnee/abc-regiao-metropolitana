from django.conf import settings

from .models import Anuncio, Edicao, Editoria


def site(request):
    """Menu e anúncios das páginas públicas. O painel não precisa deles."""
    jornal = settings.NOME_DO_JORNAL
    if request.path.startswith("/painel/"):
        return {"jornal": jornal}
    anuncios = {}
    for anuncio in Anuncio.objects.no_ar().select_related("imagem"):
        anuncios.setdefault(anuncio.espaco, anuncio)
    return {"jornal": jornal, "menu": Editoria.objects.live().public().filter(depth=3).order_by("path"), "edicoes": Edicao.objects.live().public().order_by("path"), "anuncios": anuncios,
            "demonstracao": settings.DEBUG}
