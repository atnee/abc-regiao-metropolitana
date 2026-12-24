"""Cria a estrutura inicial. Pode rodar quantas vezes quiser sem duplicar nada."""
import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.db import transaction
from django.utils.text import slugify
from wagtail.models import (
    Collection, GroupApprovalTask, GroupCollectionPermission, GroupPagePermission, Page, Site,
    Workflow, WorkflowPage, WorkflowTask,
)

from .models import Capa, Edicao, Editoria, Lugar

# Nomes, ordem e cores do projeto gráfico impresso.
EDITORIAS = [
    ("Cidade", "vermelho"), ("Política", "azul"), ("Economia", "roxo"),
    ("Internacional", "azul"), ("Esporte", "verde"), ("Cultura", "laranja"),
]
# Páginas que vivem dentro de uma editoria.
SUBEDITORIAS = [("Cultura", "Social", "laranja")]
# O site principal é o da Região Metropolitana; as edições regionais ficam dentro dele.
EDICOES = [("Carajás", "regiao-carajas")]
REPORTER, EDITOR, ADMINISTRADOR = "Repórter", "Editor", "Administrador"

PAGINAS = {
    REPORTER: ["add_page"],
    EDITOR: ["add_page", "change_page", "publish_page", "lock_page", "unlock_page"],
}
PAGINAS[ADMINISTRADOR] = PAGINAS[EDITOR] + ["bulk_delete_page"]
# O Wagtail confere as permissões de foto pelo modelo original dele, "image".
FOTOS = {
    REPORTER: ["add_image", "choose_image"],
    EDITOR: ["add_image", "choose_image", "change_image"],
    ADMINISTRADOR: ["add_image", "choose_image", "change_image", "delete_image"],
}


def _todas(modelo, app="redacao"):
    return [f"{app}.{acao}_{modelo}" for acao in ("add", "change", "delete", "view")]


GERAIS = {REPORTER: ["wagtailadmin.access_admin"]}
GERAIS[EDITOR] = GERAIS[REPORTER] + [
    "redacao.marcar_conteudo_pago", *_todas("autor"), *_todas("lugar"), *_todas("pedidoresposta"),
    *_todas("tag", "taggit"),
]
GERAIS[ADMINISTRADOR] = GERAIS[EDITOR] + [
    *_todas("anuncio"), *_todas("user", "auth"), *_todas("redirect", "wagtailredirects"),
]


def _permissao(nome):
    app, codigo = nome.split(".")
    return Permission.objects.get(content_type__app_label=app, codename=codigo)


def _lugares():
    arquivo = Path(__file__).parent / "dados" / "lugares.json"
    for regiao, municipios in json.loads(arquivo.read_text(encoding="utf-8")).items():
        # O prefixo separa, por exemplo, a região Marajó de futuros lugares homônimos.
        pai, _ = Lugar.objects.get_or_create(
            slug=f"regiao-{slugify(regiao)}", defaults={"nome": regiao}
        )
        for nome in municipios:
            Lugar.objects.get_or_create(slug=slugify(nome), defaults={"nome": nome, "regiao": pai})


def _paginas():
    capa = Capa.objects.first()
    if not capa:
        raiz = Page.objects.get(depth=1)
        capa = raiz.add_child(instance=Capa(title=settings.NOME_DO_JORNAL, slug="capa"))
        site = Site.objects.filter(is_default_site=True).first() or Site(
            hostname="localhost", port=8000, is_default_site=True
        )
        antiga = site.root_page if site.root_page_id else None
        site.root_page, site.site_name = capa, settings.NOME_DO_JORNAL
        site.save()
        if antiga and antiga.pk != capa.pk and not antiga.get_children().exists():
            antiga.delete()  # página de boas-vindas do Wagtail
        for nome, cor in EDITORIAS:
            capa.add_child(instance=Editoria(title=nome, slug=slugify(nome), cor=cor))
        for nome, regiao in EDICOES:
            capa.add_child(instance=Edicao(
                title=nome, slug=slugify(nome), regiao=Lugar.objects.get(slug=regiao)
            ))
        for dentro_de, nome, cor in SUBEDITORIAS:
            Editoria.objects.get(title=dentro_de).add_child(
                instance=Editoria(title=nome, slug=slugify(nome), cor=cor)
            )
    return Capa.objects.get(pk=capa.pk)


def _perfis(capa):
    acervo = Collection.get_first_root_node()
    grupos = {}
    for nome in (REPORTER, EDITOR, ADMINISTRADOR):
        grupo, _ = Group.objects.get_or_create(name=nome)
        grupo.permissions.add(*[_permissao(p) for p in GERAIS[nome]])
        for codigo in PAGINAS[nome]:
            GroupPagePermission.objects.get_or_create(
                group=grupo, page=capa, permission=_permissao(f"wagtailcore.{codigo}")
            )
        for codigo in FOTOS[nome]:
            GroupCollectionPermission.objects.get_or_create(
                group=grupo, collection=acervo, permission=_permissao(f"wagtailimages.{codigo}")
            )
        grupos[nome] = grupo
    # Grupos de fábrica do Wagtail: saem se ninguém os usa, para não confundir.
    Group.objects.filter(name__in=["Editors", "Moderators"], user__isnull=True).delete()
    return grupos


def _revisao(capa, grupos):
    fluxo, criado = Workflow.objects.get_or_create(name="Revisão do editor")
    if criado:
        etapa = GroupApprovalTask.objects.create(name="Aprovação do editor")
        etapa.groups.set([grupos[EDITOR], grupos[ADMINISTRADOR]])
        WorkflowTask.objects.create(workflow=fluxo, task=etapa, sort_order=0)
        WorkflowPage.objects.update_or_create(page=capa, defaults={"workflow": fluxo})
        # O fluxo de fábrica fica ligado à raiz e não deve concorrer com o nosso.
        WorkflowPage.objects.filter(page__depth=1).delete()
        Workflow.objects.exclude(pk=fluxo.pk).update(active=False)


@transaction.atomic
def preparar():
    _lugares()
    capa = _paginas()
    _revisao(capa, _perfis(capa))
    return capa
