"""Cria a estrutura inicial. Pode rodar quantas vezes quiser sem duplicar nada."""
import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.db import transaction
from django.utils.text import slugify
from wagtail.models import (
    Collection, GroupApprovalTask, GroupCollectionPermission, GroupPagePermission, Page, Site,
    TaskState, Workflow, WorkflowPage, WorkflowTask,
)

from .models import AprovacaoRevisor, Capa, Edicao, Editoria, Lugar

# Nomes, ordem e cores do projeto gráfico impresso.
EDITORIAS = [
    ("Cidade", "vermelho"), ("Política", "azul"), ("Economia", "roxo"),
    ("Internacional", "azul"), ("Esporte", "verde"), ("Cultura", "laranja"),
]
# Páginas que vivem dentro de uma editoria.
SUBEDITORIAS = [("Cultura", "Social", "laranja")]
JORNALISTA, REVISOR, ADMINISTRADOR = "Jornalista", "Revisor", "Administrador"
# Nomes usados até a versão 1: quem já tem o sistema instalado não perde a equipe.
NOMES_ANTIGOS = {"Repórter": JORNALISTA, "Editor": REVISOR}
REVISAO, APROVACAO = "revisão", "Aprovação do revisor"
NOME_ANTIGO = "O Paraense"  # o jornal mudou de nome em dezembro de 2026
# O site principal é o da Região Metropolitana; as edições regionais ficam dentro dele.
EDICOES = [("Carajás", "regiao-carajas")]

PAGINAS = {
    JORNALISTA: ["add_page"],
    REVISOR: ["add_page", "change_page", "publish_page", "lock_page", "unlock_page"],
}
PAGINAS[ADMINISTRADOR] = PAGINAS[REVISOR] + ["bulk_delete_page"]
# O Wagtail confere as permissões de foto pelo modelo original dele, "image".
FOTOS = {
    JORNALISTA: ["add_image", "choose_image"],
    REVISOR: ["add_image", "choose_image", "change_image"],
    ADMINISTRADOR: ["add_image", "choose_image", "change_image", "delete_image"],
}


def _todas(modelo, app="redacao"):
    return [f"{app}.{acao}_{modelo}" for acao in ("add", "change", "delete", "view")]


GERAIS = {JORNALISTA: ["wagtailadmin.access_admin"]}
GERAIS[REVISOR] = GERAIS[JORNALISTA] + [
    "redacao.marcar_conteudo_pago", *_todas("autor"), *_todas("lugar"), *_todas("pedidoresposta"),
    *_todas("tag", "taggit"),
]
GERAIS[ADMINISTRADOR] = GERAIS[REVISOR] + [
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


def _edicoes(capa):
    for nome, regiao in EDICOES:
        capa.add_child(instance=Edicao(
            title=nome, slug=slugify(nome), regiao=Lugar.objects.get(slug=regiao)
        ))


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
        _edicoes(capa)
        for dentro_de, nome, cor in SUBEDITORIAS:
            Editoria.objects.get(title=dentro_de).add_child(
                instance=Editoria(title=nome, slug=slugify(nome), cor=cor)
            )
    elif capa.title == NOME_ANTIGO:
        # Instalação de antes da mudança de nome: troca uma vez só, sem mexer nas matérias.
        capa = capa.get_latest_revision_as_object()
        capa.title = settings.NOME_DO_JORNAL
        capa.save_revision().publish()
        Site.objects.filter(site_name=NOME_ANTIGO).update(site_name=settings.NOME_DO_JORNAL)
        capa = Capa.objects.get(pk=capa.pk)
        if not Edicao.objects.exists():
            _edicoes(capa)
    return Capa.objects.get(pk=capa.pk)


def _perfis(capa):
    for antigo, novo in NOMES_ANTIGOS.items():
        if not Group.objects.filter(name=novo).exists():
            Group.objects.filter(name=antigo).update(name=novo)
    acervo = Collection.get_first_root_node()
    grupos = {}
    for nome in (JORNALISTA, REVISOR, ADMINISTRADOR):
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
    Workflow.objects.filter(name="Revisão do editor").update(name=REVISAO)
    fluxo, criado = Workflow.objects.get_or_create(name=REVISAO)
    if criado:
        etapa = AprovacaoRevisor.objects.create(name=APROVACAO)
        etapa.groups.set([grupos[REVISOR], grupos[ADMINISTRADOR]])
        WorkflowTask.objects.create(workflow=fluxo, task=etapa, sort_order=0)
        WorkflowPage.objects.update_or_create(page=capa, defaults={"workflow": fluxo})
        # O fluxo de fábrica fica ligado à raiz e não deve concorrer com o nosso.
        WorkflowPage.objects.filter(page__depth=1).delete()
        Workflow.objects.exclude(pk=fluxo.pk).update(active=False)

    # Instalações antigas usam a etapa de fábrica, que deixa devolver sem comentário.
    for antiga in GroupApprovalTask.objects.filter(workflow_tasks__workflow=fluxo):
        nova = AprovacaoRevisor.objects.create(name=APROVACAO)
        nova.groups.set(antiga.groups.all())
        WorkflowTask.objects.filter(workflow=fluxo, task=antiga).update(task=nova)
        TaskState.objects.filter(task=antiga).update(task=nova)
        GroupApprovalTask.objects.filter(pk=antiga.pk).update(active=False)


@transaction.atomic
def preparar():
    _lugares()
    capa = _paginas()
    _revisao(capa, _perfis(capa))
    return capa
