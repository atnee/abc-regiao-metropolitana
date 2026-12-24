from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.templatetags.static import static
from django.urls import path, reverse
from django.utils.html import format_html
from taggit.models import Tag
from wagtail import hooks
from wagtail.admin.menu import MenuItem
from wagtail.admin.panels import FieldPanel
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from . import painel
from .models import Anuncio, Autor, Capa, Coluna, Edicao, Editoria, Lugar, Materia, PedidoResposta
from .preparo import ADMINISTRADOR, JORNALISTA


def _cadastro(modelo, icone, ordem, colunas, filtros=()):
    return type(f"{modelo.__name__}ViewSet", (SnippetViewSet,), {
        "model": modelo, "icon": icone, "menu_order": ordem, "add_to_admin_menu": True,
        "menu_label": str(modelo._meta.verbose_name_plural).capitalize(),
        "list_display": colunas, "list_filter": filtros,
    })


register_snippet(_cadastro(Autor, "user", 410, ["nome", "cargo", "usuario"]))
register_snippet(_cadastro(Lugar, "site", 420, ["nome", "regiao"], ["regiao"]))
register_snippet(_cadastro(
    Anuncio, "pick", 430, ["anunciante", "espaco", "inicio", "fim", "ativo"], ["espaco", "ativo"]
))
register_snippet(_cadastro(
    PedidoResposta, "mail", 440, ["solicitante", "materia", "recebido_em", "situacao"], ["situacao"]
))


class AssuntoViewSet(SnippetViewSet):
    """Permite corrigir ou apagar assuntos. Renomear vale para todas as matérias."""

    model = Tag
    icon, menu_order, add_to_admin_menu = "tag", 425, True
    menu_label = "Assuntos"
    list_display, search_fields, ordering = ["name", "slug"], ["name"], ["name"]
    panels = [FieldPanel("name", heading="Nome"), FieldPanel("slug", heading="Endereço")]


register_snippet(AssuntoViewSet)


# Páginas próprias

@hooks.register("register_admin_urls")
def enderecos():
    return [
        path("escrever/", painel.escrever, name="painel_escrever"),
        path("materias/", painel.materias, name="painel_materias"),
    ]


@hooks.register("construct_homepage_panels")
def pagina_inicial(request, quadros):
    quadros[:] = [painel.PaginaInicial()]


@hooks.register("insert_global_admin_css")
def visual():
    return format_html('<link rel="stylesheet" href="{}">', static("redacao/painel.css"))


# Menu

class ItemEquipe(MenuItem):
    def is_shown(self, request):
        return request.user.has_perm("auth.change_user")


@hooks.register("register_admin_menu_item")
def item_inicio():
    return MenuItem("Início", reverse("wagtailadmin_home"), name="inicio", icon_name="home", order=10)


@hooks.register("register_admin_menu_item")
def item_escrever():
    return MenuItem(
        "Escrever matéria", reverse("painel_escrever"), name="escrever", icon_name="edit", order=20
    )


@hooks.register("register_admin_menu_item")
def item_materias():
    return MenuItem(
        "Matérias", reverse("painel_materias"), name="materias", icon_name="doc-full", order=30
    )


@hooks.register("register_admin_menu_item")
def item_equipe():
    return ItemEquipe(
        "Equipe", reverse("wagtailusers_users:index"), name="equipe", icon_name="group", order=450
    )


ROTULOS = {"images": ("Fotos", 40), "explorer": ("Estrutura do site", 9500)}


@hooks.register("construct_main_menu", order=100)
def menu_por_perfil(request, itens):
    """Cada perfil vê só o que usa. As permissões continuam valendo por trás."""
    tirar = {"help", "documents"}
    if painel.perfil(request.user) != ADMINISTRADOR:
        tirar |= {"reports", "explorer"}
    itens[:] = [i for i in itens if i.name not in tirar]
    for item in itens:
        if item.name in ROTULOS:
            item.label, item.order = ROTULOS[item.name]


@hooks.register("construct_settings_menu", order=100)
def sem_usuarios_repetidos(request, itens):
    itens[:] = [i for i in itens if i.name != "users"]


@hooks.register("construct_reports_menu", order=100)
def relatorios_uteis(request, itens):
    itens[:] = [i for i in itens if i.name in ("locked-pages", "site-history")]


# Travas

@hooks.register("before_create_page")
def so_revisor_cria_secao(request, pai, tipo):
    """Jornalista escreve matérias, mas não cria editorias, colunas nem edições."""
    if tipo in (Editoria, Coluna, Edicao) and not pai.permissions_for_user(request.user).can_publish_subpage():
        raise PermissionDenied


@hooks.register("before_copy_page")
def so_revisor_copia_secao(request, pagina):
    if isinstance(pagina.specific, (Editoria, Coluna, Edicao)):
        if not pagina.get_parent().permissions_for_user(request.user).can_publish_subpage():
            raise PermissionDenied


def _proteger(request, pessoas):
    if not request.user.is_superuser and any(p.is_superuser for p in pessoas):
        raise PermissionDenied


@hooks.register("before_edit_user")
@hooks.register("before_delete_user")
def protege_superusuario(request, pessoa):
    """Sem isto, um administrador trocaria a senha de quem tem acesso total."""
    _proteger(request, [pessoa])


@hooks.register("before_bulk_action")
def protege_em_lote(request, tipo, objetos, acao):
    if acao.models and acao.models[0]._meta.label == "auth.User":
        _proteger(request, objetos)
        # Vários de uma vez também não serve para mudar o próprio perfil.
        if not request.user.is_superuser and request.user in objetos:
            raise PermissionDenied


# Botões da matéria

BOTOES = ["action-page-locked", "action-save-draft", "approve", "action-publish", "action-submit", "reject"]


@hooks.register("construct_page_action_menu", order=100)
def ordem_dos_botoes(itens, request, contexto):
    """Salvar primeiro; ao lado, o passo seguinte de cada perfil."""
    # "Aprovar com comentário" repete o botão de aprovar, e quem publica não envia para revisão.
    vistos = set() if painel.perfil(request.user) == JORNALISTA else {"action-submit"}
    itens[:] = [i for i in itens if not (i.name in vistos or vistos.add(i.name))]
    itens.sort(key=lambda i: BOTOES.index(i.name) if i.name in BOTOES else len(BOTOES))


PASSOS = {"action-submit", "action-publish", "action-restart-workflow", "action-workflow-action"}


@hooks.register("after_create_page")
@hooks.register("after_edit_page")
def volta_ao_inicio(request, pagina):
    """Depois de enviar ou publicar, a pessoa volta à própria página, não à lista técnica."""
    if isinstance(pagina, (Materia, Capa, Editoria, Edicao)) and PASSOS & set(request.POST) and not request.POST.get("next"):
        return redirect("wagtailadmin_home")
