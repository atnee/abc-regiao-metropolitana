"""Proteções aplicadas a cada visita: endereço real, cabeçalhos e segunda etapa do login."""
from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import urlencode

PAINEL = "/painel/"
# Telas do painel que funcionam antes da segunda etapa.
LIVRES = ("login/", "logout/", "password_reset/", "jsi18n/", "sprite/", "verificacao/")

_BASE = (
    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'; "
)
CSP_PUBLICO = _BASE + "script-src 'self'"
# O painel do Wagtail e a barra de quem está logado usam scripts dentro da página.
CSP_EQUIPE = (
    _BASE + "script-src 'self' 'unsafe-inline'; connect-src 'self' https://releases.wagtail.org"
)


def ip_do_visitante(request):
    """Lê o endereço que o nosso próprio proxy anotou; o resto do cabeçalho pode ser forjado."""
    quantos = settings.PROXIES
    if quantos:
        partes = [p.strip() for p in request.headers.get("X-Forwarded-For", "").split(",")]
        if len(partes) >= quantos and partes[-quantos]:
            return partes[-quantos]
    return request.META.get("REMOTE_ADDR")


class Cabecalhos:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resposta = self.get_response(request)
        equipe = request.path.startswith(PAINEL) or settings.SESSION_COOKIE_NAME in request.COOKIES
        resposta.headers.setdefault(
            "Content-Security-Policy", CSP_EQUIPE if equipe else CSP_PUBLICO
        )
        resposta.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        return resposta


class DuasEtapas:
    """Com a senha certa, mas sem o código do celular, nada do painel abre."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        caminho = request.path
        if (
            settings.DUAS_ETAPAS
            and caminho.startswith(PAINEL)
            and not caminho[len(PAINEL):].startswith(LIVRES)
            and request.user.is_authenticated
            and not request.user.is_verified()
        ):
            return redirect(f"{reverse('verificacao')}?{urlencode({'next': caminho})}")
        return self.get_response(request)
