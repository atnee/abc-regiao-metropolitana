from django.conf import settings

from .models import Anuncio, Editoria


def site(request):
    """Menu e anúncios das páginas públicas. O painel não precisa deles."""
    if request.path.startswith("/painel/"):
        return {}
    anuncios = {}
    for anuncio in Anuncio.objects.no_ar().select_related("imagem"):
        anuncios.setdefault(anuncio.espaco, anuncio)
    return {"menu": Editoria.objects.live().public().filter(depth=3).order_by("path"), "anuncios": anuncios,
            "demonstracao": settings.DEBUG}
