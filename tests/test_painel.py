"""Páginas do Jornalista, do Revisor e do Administrador."""
from datetime import timedelta

import pytest
from django.contrib.auth.models import Group, User
from django.utils import timezone
from wagtail.models import Workflow

from redacao.models import Anuncio, Autor, Capa, Editoria, LeituraHora, Materia, PedidoResposta
from redacao.painel import SITUACOES, por_situacao
from redacao.preparo import preparar

from .test_redacao import autor, capa, foto, midia, nova, usuario  # noqa: F401

pytestmark = pytest.mark.django_db
INICIO, LISTA = "/painel/", "/painel/materias/"


def dela(pessoa, autor, titulo, **extra):
    m = nova(autor, titulo, publicar=False, **extra)
    Materia.objects.filter(pk=m.pk).update(owner=pessoa)
    return Materia.objects.get(pk=m.pk)


def test_nomes_antigos_viram_os_novos_sem_perder_a_equipe():
    antigo = Group.objects.create(name="Repórter")
    pessoa = User.objects.create_user("ana")
    pessoa.groups.add(antigo)
    preparar()
    assert list(pessoa.groups.values_list("name", flat=True)) == ["Jornalista"]
    assert not Group.objects.filter(name__in=["Repórter", "Editor"]).exists()
    assert Workflow.objects.filter(active=True).count() == 1


def test_cada_materia_fica_em_uma_situacao(capa, autor):
    ana, rui = usuario("Jornalista"), usuario("Revisor")
    esperado = {"rascunhos": dela(ana, autor, "Rascunho"), "publicadas": nova(autor, "No ar")}
    esperado["revisao"] = m = dela(ana, autor, "Na fila")
    m.get_workflow().start(m, ana)
    esperado["devolvidas"] = m = dela(ana, autor, "Voltou")
    m.get_workflow().start(m, ana).current_task_state.reject(user=rui, comment="Falta a fonte")
    esperado["agendadas"] = m = dela(ana, autor, "Amanhã")
    m.go_live_at = timezone.now() + timedelta(days=1)
    m.save_revision().publish()
    for situacao in SITUACOES:
        assert list(por_situacao(Materia.objects.all(), situacao)) == [esperado[situacao]]


def test_jornalista_ve_so_o_que_e_seu_com_recado_e_leituras(capa, autor, client):
    ana, rui = usuario("Jornalista"), usuario("Revisor")
    dela(rui, autor, "Segredo do revisor")
    m = dela(ana, autor, "Minha devolvida")
    m.get_workflow().start(m, ana).current_task_state.reject(user=rui, comment="Falta a fonte")
    lida = nova(autor, "Minha lida")
    Materia.objects.filter(pk=lida.pk).update(owner=ana)
    LeituraHora.objects.create(materia=lida, hora=timezone.now(), total=1234)
    client.force_login(ana)
    tela = client.get(INICIO).text
    assert "Falta a fonte" in tela and "Corrigir" in tela and "1.234" in tela
    assert "Segredo do revisor" not in tela and "Manchetes" not in tela and "Equipe" not in tela
    for situacao in SITUACOES:
        assert "Segredo" not in client.get(LISTA, {"situacao": situacao, "minhas": "0"}).text


def test_revisor_aprova_pela_fila_e_publica(capa, autor, client):
    ana, rui = usuario("Jornalista"), usuario("Revisor")
    velha, recente = dela(ana, autor, "Mais velha"), dela(ana, autor, "Mais nova")
    for m in (velha, recente):
        m.get_workflow().start(m, ana)
    client.force_login(rui)
    r = client.get(INICIO)
    assert r.text.index("Mais velha") < r.text.index("Mais nova")
    fila = r.context["fila"] if "fila" in (r.context or {}) else None
    from redacao.painel import _secoes, fila_de_revisao
    fila = fila or fila_de_revisao(rui, _secoes())
    assert client.get(fila[0]["aprovar"]).status_code == 200
    client.post(fila[0]["aprovar"], {"comment": "", "next": INICIO})
    assert Materia.objects.get(pk=velha.pk).live
    client.post(fila[1]["devolver"], {"comment": "Rever título", "next": INICIO})
    assert not Materia.objects.get(pk=recente.pk).live
    client.force_login(ana)
    assert "Rever título" in client.get(INICIO).text


def test_devolver_exige_comentario(capa, autor, client):
    from django.core.exceptions import PermissionDenied

    from redacao.painel import _secoes, fila_de_revisao
    ana, rui = usuario("Jornalista"), usuario("Revisor")
    m = dela(ana, autor, "Na fila")
    m.get_workflow().start(m, ana)
    endereco = fila_de_revisao(rui, _secoes())[0]["devolver"]
    estado = m.current_workflow_task_state
    client.force_login(rui)
    # Pela fila e, com o mesmo formulário, pela tela de edição.
    for rota in (endereco, f"/painel/pages/workflow/collect_action_data/{m.pk}/reject/{estado.pk}/"):
        for vazio in ("", "   "):
            r = client.post(rota, {"comment": vazio}, headers={"x-requested-with": "XMLHttpRequest"})
            assert "Escreva o que o jornalista precisa mudar." in r.json()["html"]
    client.post(endereco, {"comment": ""})
    with pytest.raises(PermissionDenied):
        estado.task.specific.on_action(estado, rui, "reject")
    estado.refresh_from_db()
    assert estado.status == "in_progress"
    client.post(endereco, {"comment": "Falta a fonte"})
    estado.refresh_from_db()
    assert (estado.status, estado.comment) == ("rejected", "Falta a fonte")


def test_instalacao_antiga_passa_a_exigir_comentario(capa, autor):
    from wagtail.models import GroupApprovalTask, WorkflowTask

    from redacao.models import AprovacaoRevisor
    antiga = GroupApprovalTask.objects.create(name="Aprovação do editor")
    antiga.groups.set(Group.objects.filter(name__in=["Revisor", "Administrador"]))
    WorkflowTask.objects.update(task=antiga)
    AprovacaoRevisor.objects.all().delete()
    ana = usuario("Jornalista")
    m = dela(ana, autor, "Já estava na fila")
    m.get_workflow().start(m, ana)
    preparar()
    preparar()
    etapa = Materia.objects.get(pk=m.pk).current_workflow_task
    assert isinstance(etapa, AprovacaoRevisor) and AprovacaoRevisor.objects.count() == 1
    assert etapa.groups.count() == 2 and not GroupApprovalTask.objects.get(pk=antiga.pk).active


def test_jornalista_nao_aprova_nem_pelo_endereco(capa, autor, client):
    ana, rui = usuario("Jornalista"), usuario("Revisor")
    m = dela(ana, autor, "Na fila")
    m.get_workflow().start(m, ana)
    from redacao.painel import _secoes, fila_de_revisao
    endereco = fila_de_revisao(rui, _secoes())[0]["aprovar"]
    client.force_login(ana)
    client.post(endereco, {"comment": ""})
    assert not Materia.objects.get(pk=m.pk).live


def test_fila_avisa_pendencia_em_vez_de_oferecer_aprovar(capa, autor, client):
    m = dela(usuario("Jornalista"), None, "Sem autor")
    m.get_workflow().start(m, m.owner)
    client.force_login(usuario("Revisor"))
    tela = client.get(INICIO).text
    assert "Falta ao menos um autor." in tela and "/approve/" not in tela


def test_administrador_ve_numeros_anuncios_e_pedidos(capa, autor, client):
    nova(autor, "Hoje")
    PedidoResposta.objects.create(solicitante="Fulano", contato="x", pedido="y")
    PedidoResposta.objects.create(solicitante="Já resolvido", contato="x", pedido="y", situacao="publicado")
    for nome, dias in (("Vence logo", 3), ("Vence longe", 60)):
        Anuncio.objects.create(anunciante=nome, espaco="topo", imagem=foto(), link="https://example.com",
                               fim=timezone.now() + timedelta(days=dias))
    client.force_login(usuario("Administrador"))
    tela = client.get(INICIO).text
    for texto in ("Publicadas hoje", "Fulano", "Vence logo", "Adicionar pessoa"):
        assert texto in tela
    assert "Já resolvido" not in tela and "Vence longe" not in tela
    client.force_login(usuario("Revisor"))
    assert "Publicadas hoje" not in client.get(INICIO).text


@pytest.mark.parametrize("perfil,tem,nao_tem", [
    ("Jornalista", ["escrever", "materias"], ["explorer", "equipe", "reports", "anuncio"]),
    ("Revisor", ["escrever", "materias"], ["explorer", "equipe", "reports", "anuncio"]),
    ("Administrador", ["escrever", "equipe", "explorer"], ["help"]),
])
def test_menu_por_perfil(capa, client, rf, perfil, tem, nao_tem):
    from wagtail.admin.menu import admin_menu
    pedido = rf.get(INICIO)
    pedido.user = usuario(perfil)
    nomes = " ".join(i.name for i in admin_menu.menu_items_for_request(pedido))
    assert all(n in nomes for n in tem) and not any(n in nomes for n in nao_tem)


def test_escrever_abre_formulario_ja_assinado(capa, client):
    ana = usuario("Jornalista")
    assinatura = Autor.objects.create(nome="Ana", usuario=ana)
    client.force_login(ana)
    tela = client.get("/painel/escrever/")
    cidade = Editoria.objects.get(slug="cidade")
    rota = f"/painel/pages/add/redacao/materia/{cidade.pk}/"
    assert rota in tela.text
    formulario = client.get(rota)
    assert formulario.context["form"].formsets["autorias"].forms[0].initial["autor"] == assinatura.pk
    for aba in ("Texto", "Foto", "Detalhes"):
        assert aba in formulario.text


def test_paragrafo_vazio_nao_conta_como_texto(capa, autor):
    m = nova(autor, publicar=False)
    m.corpo = [("texto", "<p> </p>")]
    assert "Falta o texto da matéria." in m.pendencias()


@pytest.mark.parametrize("perfil,passo,ausente", [
    ("Jornalista", 'name="action-submit"', 'name="action-publish"'),
    ("Revisor", 'name="action-publish"', 'name="action-submit"'),
])
def test_passo_seguinte_fica_a_vista(capa, client, perfil, passo, ausente):
    client.force_login(usuario(perfil))
    tela = client.get(f"/painel/pages/add/redacao/materia/{Editoria.objects.get(slug='cidade').pk}/").text
    botoes = tela[tela.index('class="op-botoes"'):]
    assert "Salvar rascunho" in botoes and passo in botoes and ausente not in tela


def test_depois_de_enviar_ou_publicar_volta_ao_inicio(capa, autor, client):
    from wagtail.test.utils.form_data import nested_form_data, rich_text, streamfield
    cidade = Editoria.objects.get(slug="cidade")
    rota = f"/painel/pages/add/redacao/materia/{cidade.pk}/"
    for perfil, passo, no_ar in (("Jornalista", "action-submit", False), ("Revisor", "action-publish", True)):
        client.force_login(usuario(perfil))
        dados = nested_form_data({
            "title": f"De {perfil}", "slug": perfil.lower(), "linha_fina": "x",
            "corpo": streamfield([("texto", rich_text("<p>Oi</p>"))]),
            "autorias": {"TOTAL_FORMS": 1, "INITIAL_FORMS": 0, "MIN_NUM_FORMS": 0, "MAX_NUM_FORMS": 1000,
                         "0": {"autor": autor.pk, "ORDER": 1, "id": ""}},
            "comments": {"TOTAL_FORMS": 0, "INITIAL_FORMS": 0, "MIN_NUM_FORMS": 0, "MAX_NUM_FORMS": 1000},
            "erratas": {"TOTAL_FORMS": 0, "INITIAL_FORMS": 0, "MIN_NUM_FORMS": 0, "MAX_NUM_FORMS": 1000},
            passo: passo,
        })
        r = client.post(rota, dados)
        assert r.status_code == 302, (r.context["form"].errors, {
            n: (f.errors, f.non_form_errors()) for n, f in r.context["form"].formsets.items()})
        assert r.url == INICIO
        assert Materia.objects.get(slug=perfil.lower()).live is no_ar


def test_entrada_em_portugues(capa, client):
    tela = client.get("/painel/login/").text
    assert "Senha" in tela and "Password" not in tela


# Equipe

def pessoa(**extra):
    return {"username": "bia", "first_name": "Bia", "last_name": "Souza", "email": "b@exemplo.invalid",
            "password1": "rio-guama-77", "password2": "rio-guama-77", "perfil": "Jornalista", **extra}


def test_administrador_cria_troca_e_desativa(capa, client):
    client.force_login(usuario("Administrador"))
    assert client.post("/painel/users/new/", pessoa()).status_code == 302
    bia = User.objects.get(username="bia")
    assert bia.groups.get().name == "Jornalista" and bia.autor.nome == "Bia Souza"
    rota = f"/painel/users/edit/{bia.pk}/"
    dados = pessoa(perfil="Revisor", password1="", password2="")
    assert client.post(rota, {**dados, "is_active": "on"}).status_code == 302
    assert bia.groups.get().name == "Revisor"
    client.post(rota, dados)
    bia.refresh_from_db()
    assert not bia.is_active and Autor.objects.filter(usuario=bia).count() == 1


def test_lista_da_equipe_mostra_o_perfil(capa, client):
    usuario("Revisor")
    client.force_login(usuario("Administrador"))
    tela = client.get("/painel/users/").text
    assert "Perfil" in tela and "Revisor" in tela and "Nível de acesso" not in tela


def test_ninguem_vira_superusuario_pelo_painel(capa, client):
    adm = usuario("Administrador")
    dono = User.objects.create_superuser("dono", password="x")
    client.force_login(adm)
    client.post("/painel/users/new/", pessoa(is_superuser="on"))
    assert not User.objects.get(username="bia").is_superuser
    client.post(f"/painel/users/edit/{dono.pk}/", pessoa(username="dono"))
    client.post(f"/painel/users/delete/{dono.pk}/")
    client.post(f"/painel/bulk/auth/user/set_active_state/?id={dono.pk}", {"mark_as_active": ""})
    dono.refresh_from_db()
    assert dono.is_active and dono.check_password("x")
    assert "dono" not in client.get("/painel/users/").text


def test_ninguem_muda_o_proprio_perfil(capa, client):
    adm = usuario("Administrador")
    client.force_login(adm)
    rota = f"/painel/users/edit/{adm.pk}/"
    assert "perfil" not in client.get(rota).context["form"].fields
    client.post(rota, pessoa(username="Administrador", perfil="Jornalista", password1="", password2=""))
    assert adm.groups.get().name == "Administrador"


@pytest.mark.parametrize("perfil", ["Jornalista", "Revisor"])
def test_equipe_e_so_do_administrador(capa, client, perfil):
    client.force_login(usuario(perfil))
    for rota in ("/painel/users/", "/painel/users/new/"):
        assert client.get(rota).status_code != 200


def test_instalacao_com_o_nome_antigo_vira_abc_sem_perder_nada(capa, autor, client):
    from wagtail.models import Site

    from redacao.models import Edicao
    from redacao.preparo import preparar

    Edicao.objects.get(slug="carajas").delete()
    capa = Capa.objects.get()
    capa.title = capa.draft_title = "O Paraense"
    capa.save()
    Site.objects.update(site_name="O Paraense")
    materias = Materia.objects.count()
    preparar()
    capa = Capa.objects.get()
    assert (capa.title, capa.draft_title) == ("ABC", "ABC")
    assert Site.objects.get().site_name == "ABC"
    assert Edicao.objects.filter(slug="carajas", live=True).count() == 1
    assert Materia.objects.count() == materias
    # Uma edição retirada depois disso não volta a cada abertura.
    Edicao.objects.all().delete()
    preparar()
    assert not Edicao.objects.exists()


def test_revisor_troca_a_manchete_de_carajas_pelo_painel(capa):
    from redacao.painel import manchetes

    assert "Carajás" in [m["nome"] for m in manchetes()]
