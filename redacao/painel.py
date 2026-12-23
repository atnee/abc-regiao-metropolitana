"""Páginas do painel: o que cada perfil vê ao entrar e as listas de matérias."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from wagtail.admin.ui.components import Component
from wagtail.models import Page, TaskState, WorkflowState, get_default_page_content_type

from .models import Anuncio, Capa, Coluna, Edicao, Editoria, LeituraHora, Materia, PedidoResposta
from .preparo import ADMINISTRADOR, JORNALISTA, REVISOR

SITUACOES = {
    "devolvidas": "Devolvidas",
    "rascunhos": "Rascunhos",
    "revisao": "Em revisão",
    "agendadas": "Agendadas",
    "publicadas": "Publicadas",
}
POR_BLOCO = 5


def perfil(user):
    """O perfil mais alto da pessoa. Superusuário vê o painel do administrador."""
    if user.is_superuser:
        return ADMINISTRADOR
    nomes = set(user.groups.values_list("name", flat=True))
    return next((p for p in (ADMINISTRADOR, REVISOR) if p in nomes), JORNALISTA)


def _em_fluxo(status):
    estados = WorkflowState.objects.filter(
        status=status, base_content_type=get_default_page_content_type()
    )
    return [int(pk) for pk in estados.values_list("object_id", flat=True)]


def por_situacao(materias, situacao):
    em_revisao = _em_fluxo(WorkflowState.STATUS_IN_PROGRESS)
    devolvidas = _em_fluxo(WorkflowState.STATUS_NEEDS_CHANGES)
    materias = materias.annotate_approved_schedule()
    if situacao == "publicadas":
        return materias.filter(live=True).order_by("-first_published_at", "-pk")
    if situacao == "agendadas":
        return materias.filter(_approved_schedule=True).order_by("go_live_at", "pk")
    if situacao == "revisao":
        filtradas = materias.filter(pk__in=em_revisao)
    elif situacao == "devolvidas":
        filtradas = materias.filter(pk__in=devolvidas)
    else:
        filtradas = materias.filter(live=False, _approved_schedule=False).exclude(
            pk__in=em_revisao + devolvidas
        )
    return filtradas.order_by("-latest_revision_created_at", "-pk")


def _secoes():
    """Editorias e colunas pelo caminho, para não buscar a seção de cada matéria."""
    return {
        p.path: p for modelo in (Editoria, Coluna) for p in modelo.objects.all()
    }


def montar_itens(materias, user, secoes=None):
    secoes = _secoes() if secoes is None else secoes
    itens = []
    for m in materias:
        pode_editar = m.permissions_for_user(user).can_edit()
        itens.append({
            "materia": m,
            "titulo": m.draft_title or m.title,
            "secao": secoes.get(m.path[:-m.steplen]),
            "editar": reverse("wagtailadmin_pages:edit", args=[m.pk]) if pode_editar else "",
            "leituras": getattr(m, "total_leituras", None),
        })
    return itens


def _comentarios(itens):
    """Junta a cada devolvida o recado e o nome de quem devolveu."""
    estados = WorkflowState.objects.filter(
        status=WorkflowState.STATUS_NEEDS_CHANGES,
        base_content_type=get_default_page_content_type(),
        object_id__in=[str(i["materia"].pk) for i in itens],
    ).select_related("current_task_state__finished_by")
    por_pagina = {e.object_id: e.current_task_state for e in estados}
    for item in itens:
        item["devolucao"] = por_pagina.get(str(item["materia"].pk))
    return itens


def _com_leituras(materias):
    return materias.annotate(total_leituras=Coalesce(Sum("leituras__total"), 0))


def bloco(materias, situacao, user, secoes):
    achadas = por_situacao(materias, situacao)
    if situacao == "publicadas":
        achadas = _com_leituras(achadas)
    itens = montar_itens(achadas[:POR_BLOCO], user, secoes)
    if situacao == "devolvidas":
        _comentarios(itens)
    return {
        "chave": situacao, "nome": SITUACOES[situacao], "itens": itens,
        "total": achadas.count(),
    }


def fila_de_revisao(user, secoes):
    """O que espera esta pessoa, do mais antigo para o mais novo."""
    estados = (
        TaskState.objects.reviewable_by(user)
        .select_related("revision__user", "task")
        .order_by("started_at")
    )
    fila = []
    for estado in estados:
        materia = estado.revision.content_object
        if not isinstance(materia, Materia):
            continue
        rascunho = estado.revision.as_object()

        def acao(nome):
            return reverse("wagtailadmin_pages:workflow_action", args=[materia.pk, nome, estado.pk])

        fila.append({
            "titulo": rascunho.title,
            "linha_fina": rascunho.linha_fina,
            "secao": secoes.get(materia.path[:-materia.steplen]),
            "enviada_por": estado.revision.user,
            "desde": estado.started_at,
            "no_ar": materia.live,
            "pendencias": rascunho.pendencias(),
            "ler": reverse("wagtailadmin_pages:workflow_preview", args=[materia.pk, estado.task_id]),
            "editar": reverse("wagtailadmin_pages:edit", args=[materia.pk]),
            "devolver": acao("reject"),
            "aprovar": acao("approve"),
        })
    return fila


def manchetes():
    capa = Capa.objects.select_related("manchete").first()
    editorias = Editoria.objects.live().select_related("manchete").order_by("path")
    edicoes = Edicao.objects.live().select_related("manchete").order_by("path")
    return [
        {
            "nome": "Página inicial" if p == capa else p.title,
            "cor": getattr(p, "cor", "vermelho"),
            "manchete": p.manchete if p.manchete and p.manchete.live else None,
            "editar": reverse("wagtailadmin_pages:edit", args=[p.pk]),
        }
        for p in ([capa] if capa else []) + [*editorias, *edicoes]
    ]


def _hoje():
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


def numeros_do_dia():
    hoje = _hoje()
    return [
        ("Publicadas hoje", Materia.objects.live().filter(first_published_at__gte=hoje).count(), "publicadas"),
        ("Leituras hoje", LeituraHora.objects.filter(hora__gte=hoje).aggregate(t=Sum("total"))["t"] or 0, ""),
        ("Em revisão", por_situacao(Materia.objects.all(), "revisao").count(), "revisao"),
        ("Agendadas", por_situacao(Materia.objects.all(), "agendadas").count(), "agendadas"),
    ]


def _administracao(user):
    agora = timezone.now()
    contexto = {"numeros": numeros_do_dia()}
    contexto["mais_lidas"] = (
        Materia.objects.live()
        .annotate(total_leituras=Sum("leituras__total", filter=Q(leituras__hora__gte=_hoje())))
        .filter(total_leituras__gt=0).order_by("-total_leituras", "-pk")[:POR_BLOCO]
    )
    contexto["equipe"] = [
        {"pessoa": p, "perfil": perfil(p)}
        for p in visiveis_para(user).filter(is_active=True).order_by("first_name", "username")
    ]
    contexto["anuncios"] = Anuncio.objects.no_ar().filter(
        fim__lte=agora + timedelta(days=7)
    ).order_by("fim")
    contexto["anuncios_no_ar"] = Anuncio.objects.no_ar().count()
    contexto["pedidos"] = PedidoResposta.objects.filter(
        situacao__in=[PedidoResposta.Situacao.RECEBIDO, PedidoResposta.Situacao.ANALISE]
    ).order_by("recebido_em")
    return contexto


def visiveis_para(user):
    """Contas de superusuário só aparecem para outro superusuário."""
    pessoas = get_user_model().objects.all()
    return pessoas if user.is_superuser else pessoas.filter(is_superuser=False)


class PaginaInicial(Component):
    """Substitui os quadros padrão do Wagtail na entrada do painel."""

    name, order = "redacao", 10
    template_name = "redacao/painel/inicio.html"

    def get_context_data(self, parent_context):
        user = parent_context["request"].user
        papel = perfil(user)
        secoes = _secoes()
        minhas = Materia.objects.filter(owner=user)
        contexto = {"user": user, "perfil": papel, "revisa": papel != JORNALISTA}
        if papel == JORNALISTA:
            contexto["blocos"] = [bloco(minhas, s, user, secoes) for s in SITUACOES]
            return contexto
        contexto["fila"] = fila_de_revisao(user, secoes)
        contexto["blocos"] = [bloco(Materia.objects.all(), "agendadas", user, secoes)]
        contexto["meus"] = bloco(minhas, "rascunhos", user, secoes)
        contexto["manchetes"] = manchetes()
        if papel == ADMINISTRADOR:
            contexto |= _administracao(user)
        return contexto


def _lugares_para_escrever(user):
    for pagina in sorted(_secoes().values(), key=lambda p: (isinstance(p, Coluna), p.path)):
        if pagina.live and pagina.permissions_for_user(user).can_add_subpage():
            yield pagina


def escrever(request):
    """Pergunta só a editoria e abre o formulário da matéria."""
    paginas = list(_lugares_para_escrever(request.user))
    if not paginas:
        raise PermissionDenied
    return render(request, "redacao/painel/escrever.html", {
        "editorias": [p for p in paginas if isinstance(p, Editoria)],
        "colunas": [p for p in paginas if isinstance(p, Coluna)],
    })


def materias(request):
    """O jornalista vê as suas; revisor e administrador, as de todos."""
    revisa = perfil(request.user) != JORNALISTA
    lista = Materia.objects.all()
    so_minhas = not revisa or request.GET.get("minhas") == "1"
    if so_minhas:
        lista = lista.filter(owner=request.user)
    situacao = request.GET.get("situacao", "")
    if situacao not in SITUACOES:
        situacao = "publicadas"
    lista = por_situacao(lista, situacao)
    busca = request.GET.get("busca", "").strip()
    if busca:
        lista = lista.filter(Q(title__icontains=busca) | Q(draft_title__icontains=busca))
    if situacao == "publicadas":
        lista = _com_leituras(lista)
    pagina = Paginator(lista.select_related("owner"), 20).get_page(request.GET.get("pagina"))
    itens = montar_itens(pagina, request.user)
    if situacao == "devolvidas":
        _comentarios(itens)
    return render(request, "redacao/painel/materias.html", {
        "situacoes": SITUACOES, "situacao": situacao, "busca": busca, "pagina": pagina,
        "itens": itens, "revisa": revisa, "so_minhas": so_minhas,
    })
