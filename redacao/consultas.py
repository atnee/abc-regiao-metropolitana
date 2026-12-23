"""Regras de leitura usadas pelas páginas e pela API."""
import re
from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import F, Q, Sum
from django.utils import timezone

from .models import Edicao, Editoria, LeituraHora, Materia

POR_PAGINA = 20
CHAMADAS = 3
ULTIMAS = 5


def paginar(qs, numero):
    """Página inválida cai na primeira; além do fim, na última."""
    return Paginator(qs, POR_PAGINA).get_page(numero)


def montar_capa(capa):
    """Junta as escolhas do editor e completa os vazios com as notícias mais recentes.

    Matéria fora do ar é ignorada e nenhuma matéria aparece duas vezes. Opinião e conteúdo
    pago só entram no topo se o editor escolher.
    """
    no_ar = {m.pk: m for m in Materia.objects.no_ar().filter(
        pk__in=[capa.manchete_id, *(c.materia_id for c in capa.chamadas.all())]
    )}
    manchete = no_ar.get(capa.manchete_id)
    chamadas = []
    for chamada in capa.chamadas.all():
        m = no_ar.get(chamada.materia_id)
        if m and m != manchete and m not in chamadas:
            chamadas.append(m)

    usadas = {m.pk for m in [manchete, *chamadas] if m}
    faltam = (manchete is None) + CHAMADAS - len(chamadas)
    recentes = list(Materia.objects.noticias().exclude(pk__in=usadas)[:faltam])
    if manchete is None and recentes:
        manchete = recentes.pop(0)
    chamadas += recentes
    usadas = {m.pk for m in [manchete, *chamadas] if m}

    topo = set(usadas)
    ultimas = list(Materia.objects.noticias().exclude(pk__in=usadas)[:ULTIMAS])
    usadas |= {m.pk for m in ultimas}

    # Na capa, cada editoria entra com uma notícia só; o resto está na página dela.
    blocos = []
    if capa.pk:
        for editoria in Editoria.objects.child_of(capa).live().public():
            no_ar = editoria.materias().filter(patrocinado=False)
            materia = (
                no_ar.exclude(pk__in=usadas).first() or no_ar.exclude(pk__in=topo).first()
                or no_ar.first()
            )
            if materia:
                blocos.append({"editoria": editoria, "materias": [materia]})
    return {"manchete": manchete, "chamadas": chamadas, "blocos": blocos, "ultimas": ultimas}


def noticias_regionais(capa, usadas):
    """Três notícias de cada edição regional, para a faixa da home."""
    usadas = [m.pk for m in usadas if m]
    faixas = []
    for edicao in Edicao.objects.child_of(capa).live().public():
        qs = edicao.materias().filter(patrocinado=False)
        # Evita repetir o topo da home, mas não esconde a edição se só houver essas.
        materias = list(qs.exclude(pk__in=usadas)[:CHAMADAS] or qs[:CHAMADAS])
        if materias:
            faixas.append({"edicao": edicao, "materias": materias})
    return faixas


def montar_secao(secao):
    """Abertura da página de uma editoria ou coluna: manchete e até três destaques."""
    no_ar = secao.materias().filter(patrocinado=False)
    escolhida = getattr(secao, "manchete_id", None)
    manchete = no_ar.filter(pk=escolhida).first() or no_ar.first()
    chamadas = list(no_ar.exclude(pk=manchete.pk)[:CHAMADAS]) if manchete else []
    return {"manchete": manchete, "chamadas": chamadas}


def filtrar(editoria="", lugar="", autor="", assunto="", busca=""):
    qs = Materia.objects.no_ar()
    if editoria:
        pai = Editoria.objects.live().filter(slug=editoria).first()
        qs = qs.descendant_of(pai) if pai else qs.none()
    if lugar:
        # Região inclui as matérias de todos os seus municípios.
        qs = qs.filter(Q(lugares__slug=lugar) | Q(lugares__regiao__slug=lugar))
    if autor:
        qs = qs.filter(autorias__autor__slug=autor)
    if assunto:
        qs = qs.filter(assuntos__slug=assunto)
    if busca:
        # Só palavras: sinais como aspas têm sentido especial em alguns bancos.
        termo = " ".join(re.findall(r"\w+", busca[:100]))
        if not termo:
            return qs.none()
        achadas = Materia.objects.live().search(termo)
        qs = qs.filter(pk__in=[m.pk for m in achadas[:1000]])
    return qs.distinct()


def registrar_leitura(materia, agente=""):
    if any(robo in agente.lower() for robo in ("bot", "crawler", "spider")):
        return
    hora = timezone.now().replace(minute=0, second=0, microsecond=0)
    linha, _ = LeituraHora.objects.get_or_create(materia_id=materia.pk, hora=hora)
    LeituraHora.objects.filter(pk=linha.pk).update(total=F("total") + 1)


def mais_lidas(limite=5, secao=None):
    desde = timezone.now() - timedelta(hours=24)
    qs = Materia.objects.live().public().filter(patrocinado=False, leituras__hora__gte=desde)
    if secao:
        qs = qs.filter(pk__in=secao.materias().values("pk"))
    return list(
        qs.annotate(lidas=Sum("leituras__total")).order_by("-lidas", "-first_published_at")[:limite]
    )
