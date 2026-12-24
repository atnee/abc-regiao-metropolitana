from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from taggit.models import Tag
from wagtail import hooks
from wagtail.admin.panels import FieldPanel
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


class AssuntoViewSet(SnippetViewSet):
    """Permite corrigir ou apagar assuntos. Renomear vale para todas as matérias."""

    model = Tag
    icon, menu_order, add_to_admin_menu = "tag", 225, True
    menu_label = "Assuntos"
    list_display, search_fields, ordering = ["name", "slug"], ["name"], ["name"]
    panels = [FieldPanel("name", heading="Nome"), FieldPanel("slug", heading="Endereço")]


register_snippet(AssuntoViewSet)


@hooks.register("before_create_page")
def so_editor_cria_secao(request, pai, tipo):
    """Repórter escreve matérias, mas não cria editorias, colunas nem edições."""
    if tipo in (Editoria, Coluna, Edicao) and not pai.permissions_for_user(request.user).can_publish_subpage():
        raise PermissionDenied


@hooks.register("before_copy_page")
def so_editor_copia_secao(request, pagina):
    if isinstance(pagina.specific, (Editoria, Coluna, Edicao)):
        if not pagina.get_parent().permissions_for_user(request.user).can_publish_subpage():
            raise PermissionDenied


@hooks.register("before_edit_user")
@hooks.register("before_delete_user")
def protege_superusuario(request, usuario):
    """Sem isto, um administrador trocaria a senha do superusuário e tomaria o sistema."""
    if usuario.is_superuser and not request.user.is_superuser:
        raise PermissionDenied


@hooks.register("before_bulk_action")
def protege_superusuario_em_lote(request, acao, objetos, tela):
    for objeto in objetos:
        if isinstance(objeto, get_user_model()):
            protege_superusuario(request, objeto)
