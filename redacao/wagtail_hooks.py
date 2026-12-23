from django.core.exceptions import PermissionDenied
from wagtail import hooks
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from .models import Anuncio, Autor, Coluna, Edicao, Editoria, Lugar, PedidoResposta


def _cadastro(modelo, icone, ordem, colunas, filtros=()):
    return type(f"{modelo.__name__}ViewSet", (SnippetViewSet,), {
        "model": modelo, "icon": icone, "menu_order": ordem, "add_to_admin_menu": True,
        "menu_label": str(modelo._meta.verbose_name_plural).capitalize(),
        "list_display": colunas, "list_filter": filtros,
    })


register_snippet(_cadastro(Autor, "user", 210, ["nome", "cargo"]))
register_snippet(_cadastro(Lugar, "site", 220, ["nome", "regiao"], ["regiao"]))
register_snippet(_cadastro(
    Anuncio, "pick", 230, ["anunciante", "espaco", "inicio", "fim", "ativo"], ["espaco", "ativo"]
))
register_snippet(_cadastro(
    PedidoResposta, "mail", 240, ["solicitante", "materia", "recebido_em", "situacao"], ["situacao"]
))


@hooks.register("before_create_page")
def so_editor_cria_secao(request, pai, tipo):
    """Repórter escreve matérias, mas não cria editorias, colunas nem edições."""
    if tipo in (Editoria, Coluna, Edicao) and not pai.permissions_for_user(request.user).can_publish_subpage():
        raise PermissionDenied
