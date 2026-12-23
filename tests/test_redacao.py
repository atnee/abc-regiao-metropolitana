from datetime import timedelta
from io import BytesIO, StringIO

import pytest
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.core.files.images import ImageFile
from django.core.management import CommandError, call_command
from django.utils import timezone
from PIL import Image
from wagtail.actions.publish_page_revision import PublishPagePermissionError
from wagtail.test.utils.form_data import (
    inline_formset, nested_form_data, rich_text, streamfield,
)

from redacao.consultas import filtrar, mais_lidas, montar_capa, montar_secao
from redacao.models import (
    Anuncio, Autor, AutoriaMateria, Capa, Coluna, Edicao, Editoria, Foto, LeituraHora, Lugar, Materia,
    PedidoResposta,
)
from redacao.management.commands.demonstracao import MATERIAS
from redacao.preparo import preparar

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def midia(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def capa():
    return preparar()


@pytest.fixture
def autor():
    return Autor.objects.create(nome="Ana", slug="ana")


def foto(credito="Fulana"):
    b = BytesIO()
    Image.new("RGB", (40, 30), "red").save(b, "PNG")
    b.seek(0)
    return Foto.objects.create(title="Rio", file=ImageFile(b, name="rio.png"), credito=credito)


def nova(autor, titulo="Título", pai=None, publicar=True, **extra):
    pai = pai or Editoria.objects.get(slug="cidade")
    m = Materia(title=titulo, linha_fina="Linha", live=False,
                corpo=[("texto", "<p>Texto sobre castanha</p>")], **extra)
    m.autorias = [AutoriaMateria(autor=autor)] if autor else []
    pai.add_child(instance=m)
    r = m.save_revision()
    if publicar:
        r.publish()
    return Materia.objects.get(pk=m.pk)


def usuario(perfil):
    u = User.objects.create_user(perfil, password="x")
    u.groups.add(Group.objects.get(name=perfil))
    return u


def test_preparo_cria_tudo_e_nao_duplica(capa):
    preparar()
    assert Capa.objects.count() == 1
    assert Editoria.objects.count() == 7
    assert Lugar.objects.filter(regiao=None).count() == 12
    assert Lugar.objects.exclude(regiao=None).count() == 144
    assert set(Group.objects.values_list("name", flat=True)) == {"Jornalista", "Revisor", "Administrador"}


def test_enderecos_sem_acento_e_sem_repeticao(capa, autor):
    assert nova(autor, "Repórter vê açaí").slug == "reporter-ve-acai"
    assert [Autor.objects.create(nome="Zé Conceição").slug for _ in range(2)] == [
        "ze-conceicao", "ze-conceicao-2"
    ]


# O que não pode ser publicado

def test_sem_autor_nao_publica(capa):
    with pytest.raises(ValidationError, match="autor"):
        nova(None)
    assert not Materia.objects.live().exists()


def test_foto_sem_credito_nao_publica(capa, autor):
    with pytest.raises(ValidationError, match="sem crédito"):
        nova(autor, foto=foto("  "))
    corpo = [("foto", {"imagem": foto(""), "legenda": ""})]
    m = nova(autor, "Outra", publicar=False)
    m.corpo = corpo
    with pytest.raises(ValidationError, match="sem crédito"):
        m.save_revision().publish()


def test_conteudo_pago_exige_anunciante_e_mostra_selo(capa, autor, client):
    with pytest.raises(ValidationError, match="anunciante"):
        nova(autor, patrocinado=True)
    m = nova(autor, "Pago", patrocinado=True, anunciante="Loja")
    assert "Conteúdo pago por Loja" in client.get(m.url).text
    assert client.get(f"/api/v1/materias/{m.pk}/").json()["selo"] == "Conteúdo pago por Loja"


def test_opiniao_tem_selo(capa, autor, client):
    coluna = capa.add_child(instance=Coluna(title="Rita", colunista=autor))
    m = nova(autor, "Artigo", pai=coluna)
    assert m.selo == "Opinião" and "Opinião" in client.get(m.url).text


def test_trecho_colorido_escapa_e_ignora_trecho_errado(capa, autor):
    m = nova(autor, "Time <b> vence & sobe", trecho_colorido="vence & sobe")
    assert str(m.titulo_marcado) == "Time &lt;b&gt; <em>vence &amp; sobe</em>"
    m.trecho_colorido = "não existe"
    assert m.titulo_marcado == m.title


# Perfis

def test_reporter_nao_publica_e_editor_publica(capa, autor):
    m = nova(autor, publicar=False)
    with pytest.raises(PublishPagePermissionError):
        m.get_latest_revision().publish(user=usuario("Jornalista"))
    m.get_latest_revision().publish(user=usuario("Revisor"))
    assert Materia.objects.get(pk=m.pk).live


def test_reporter_so_edita_o_que_e_seu(capa, autor):
    reporter = usuario("Jornalista")
    alheia = nova(autor, publicar=False)
    assert not alheia.permissions_for_user(reporter).can_edit()
    alheia.owner = reporter
    alheia.save()
    assert alheia.permissions_for_user(reporter).can_edit()


def test_telas_do_reporter(capa, autor, client):
    client.force_login(usuario("Jornalista"))
    para = Editoria.objects.get(slug="cidade")
    assert client.get("/painel/").status_code == 200
    tela = client.get(f"/painel/pages/add/redacao/materia/{para.pk}/")
    assert tela.status_code == 200 and 'name="patrocinado"' not in tela.text
    assert client.get(f"/painel/pages/add/redacao/editoria/{capa.pk}/").status_code != 200
    assert client.get("/painel/snippets/redacao/pedidoresposta/").status_code != 200


def test_telas_do_editor_e_do_administrador(capa, client):
    para = Editoria.objects.get(slug="cidade")
    client.force_login(usuario("Revisor"))
    assert 'name="patrocinado"' in client.get(f"/painel/pages/add/redacao/materia/{para.pk}/").text
    assert client.get(f"/painel/pages/add/redacao/editoria/{capa.pk}/").status_code == 200
    assert client.get("/painel/snippets/redacao/pedidoresposta/").status_code == 200
    assert client.get("/painel/snippets/redacao/anuncio/").status_code != 200
    client.force_login(usuario("Administrador"))
    assert client.get("/painel/snippets/redacao/anuncio/").status_code == 200
    assert client.get("/painel/users/").status_code == 200


@pytest.mark.parametrize("perfil", ["Jornalista", "Revisor", "Administrador"])
def test_envio_de_foto_exige_credito(capa, client, perfil):
    client.force_login(usuario(perfil))
    b = BytesIO()
    Image.new("RGB", (40, 30)).save(b, "PNG")
    for credito, total in (("", 0), ("Fulana", 1)):
        b.seek(0)
        b.name = "rio.png"
        client.post("/painel/images/add/", {
            "title": "Rio", "file": b, "credito": credito, "collection": 1, "tags": "",
        })
        assert Foto.objects.count() == total


def test_formulario_valida_e_gera_endereco(capa, autor, client):
    client.force_login(usuario("Revisor"))
    rota = f"/painel/pages/add/redacao/materia/{Editoria.objects.get(slug='cidade').pk}/"
    dados = nested_form_data({
        "title": "Repórter no rio", "trecho_colorido": "", "slug": "", "linha_fina": "Linha", "chapeu": "",
        "corpo": streamfield([("texto", rich_text("<p>Olá</p>"))]),
        "autorias": inline_formset([]), "erratas": inline_formset([]),
        "comments": inline_formset([]), "patrocinado": "on", "anunciante": "",
        "assuntos": "", "foto": "", "seo_title": "", "search_description": "",
        "go_live_at": "", "expire_at": "", "action-publish": "1",
    })
    r = client.post(rota, dados)
    assert r.status_code == 200 and "Informe o anunciante" in r.text
    assert not Materia.objects.exists()
    dados |= nested_form_data({
        "anunciante": "Loja", "autorias": inline_formset([{"autor": autor.pk}]),
    })
    assert client.post(rota, dados).status_code == 302
    m = Materia.objects.get()
    assert m.live and m.slug == "reporter-no-rio" and m.selo == "Conteúdo pago por Loja"


def test_revisao_aprovada_publica(capa, autor):
    m = nova(autor, publicar=False)
    estado = m.get_workflow().start(m, usuario("Jornalista"))
    assert not Materia.objects.get(pk=m.pk).live
    editor = usuario("Revisor")
    estado.current_task_state.approve(user=editor)
    assert Materia.objects.get(pk=m.pk).live


def test_agendada_so_sai_na_hora(capa, autor):
    m = nova(autor, publicar=False)
    m.go_live_at = timezone.now() + timedelta(hours=1)
    m.save_revision().publish()
    assert not Materia.objects.get(pk=m.pk).live
    call_command("publish_scheduled")
    assert not Materia.objects.get(pk=m.pk).live
    r = m.get_latest_revision()
    passado = timezone.now() - timedelta(minutes=1)
    r.content["go_live_at"] = passado.isoformat()
    r.approved_go_live_at = passado
    r.save()
    call_command("publish_scheduled")
    assert Materia.objects.get(pk=m.pk).live


# Capa

def test_capa_vazia_se_preenche_sem_repetir(capa, autor, client):
    assert client.get("/").status_code == 200
    ms = [nova(autor, f"N{i}") for i in range(6)]
    nova(autor, "Pago", patrocinado=True, anunciante="Loja")
    d = montar_capa(capa)
    assert d["manchete"] == ms[5]
    assert d["chamadas"] == [ms[4], ms[3], ms[2]]
    bloco = [m.title for m in d["blocos"][0]["materias"]]
    assert bloco == ["N1"]


def test_escolha_do_editor_vale_e_materia_fora_do_ar_e_substituida(capa, autor):
    antiga, nova_ = nova(autor, "Antiga"), nova(autor, "Nova")
    capa.manchete = antiga
    assert montar_capa(capa)["manchete"] == antiga
    antiga.unpublish()
    assert montar_capa(capa)["manchete"] == nova_


def test_editoria_abre_com_a_escolha_do_editor_e_nunca_com_anuncio(capa, autor, client):
    cidade = Editoria.objects.get(slug="cidade")
    antiga = nova(autor, "Antiga")
    outra = nova(autor, "De fora", pai=Editoria.objects.get(slug="esporte"))
    recente = nova(autor, "Recente")
    nova(autor, "Pago", patrocinado=True, anunciante="Loja")
    assert montar_secao(cidade)["manchete"] == recente
    cidade.manchete = antiga
    assert montar_secao(cidade) == {"manchete": antiga, "chamadas": [recente]}
    cidade.manchete = outra  # matéria de outra editoria não vale
    assert montar_secao(cidade)["manchete"] == recente
    assert client.get(cidade.url).status_code == 200


def test_social_fica_dentro_de_cultura(capa, autor, client):
    cultura, social = (Editoria.objects.get(slug=s) for s in ("cultura", "social"))
    assert social.superior == cultura and social.url == "/cultura/social/"
    m = nova(autor, "Baile", pai=social)
    assert m.menu_pk == cultura.pk
    # A matéria aparece nas duas páginas; o menu e a home só têm Cultura.
    for url in ("/cultura/", "/cultura/social/"):
        assert "Baile" in client.get(url).text
    assert list(filtrar(editoria="cultura")) == list(filtrar(editoria="social")) == [m]
    menu = client.get("/").context["menu"]
    assert cultura in menu and social not in menu and len(menu) == 6
    assert not Editoria.can_create_at(social)


def test_carajas_reune_sozinha_as_materias_da_regiao(capa, autor, client):
    carajas = Edicao.objects.get(slug="carajas")
    def com_lugar(titulo, lugar, editoria="cidade", **extra):
        m = nova(autor, titulo, pai=Editoria.objects.get(slug=editoria), **extra)
        m.lugares.set([Lugar.objects.get(slug=lugar)])
        m.save()
        return m
    maraba = com_lugar("De Marabá", "maraba")
    regiao = com_lugar("Da região toda", "regiao-carajas", "economia")
    com_lugar("De Belém", "belem")
    com_lugar("Rascunho de Marabá", "maraba", publicar=False)
    assert set(carajas.materias()) == {maraba, regiao}
    r = client.get("/carajas/")
    assert "De Marabá" in r.text and "De Belém" not in r.text and "Rascunho" not in r.text
    assert "abc-carajas.svg" in r.text and "abc-metropolitana.svg" not in r.text
    # O submenu só traz editorias que têm notícia na região.
    assert [a["nome"] for a in carajas.abas] == ["Tudo", "Cidade", "Economia"]
    so_economia = client.get("/carajas/economia/").text
    assert "Da região toda" in so_economia and "De Marabá" not in so_economia
    assert client.get("/carajas/esporte/").status_code == 404
    assert "<title>Economia | ABC</title>" in client.get("/economia/").text
    # A home mostra o logo principal e a faixa de Carajás; a matéria continua com um endereço só.
    casa = client.get("/")
    assert "abc-metropolitana.svg" in casa.text and "abc-carajas-negativo.svg" in casa.text
    assert maraba.url == "/cidade/de-maraba/"
    assert client.get("/api/v1/edicoes/").json()["resultados"][0]["lugar"] == "regiao-carajas"


# API

def test_api_nao_mostra_rascunho_nem_aceita_escrita(capa, autor, client):
    m = nova(autor, "Segredo", publicar=False)
    PedidoResposta.objects.create(solicitante="Sigiloso", contato="x", pedido="y")
    for rota in ("capa", "materias", "editorias", "lugares", "autores", "mais-lidas", "anuncios"):
        r = client.get(f"/api/v1/{rota}/")
        assert r.status_code == 200 and "Segredo" not in r.text and "Sigiloso" not in r.text
        assert client.post(f"/api/v1/{rota}/").status_code == 405
    assert client.get(f"/api/v1/materias/{m.pk}/").status_code == 404
    assert "Segredo" not in client.get("/api/v1/materias/?busca=segredo").text


def test_edicao_em_rascunho_nao_vaza(capa, autor, client):
    m = nova(autor, "Original")
    m.title = "Alterada"
    m.save_revision()
    assert "Alterada" not in client.get("/api/v1/materias/").text + client.get(m.url).text


def test_filtros_e_pagina_invalida(capa, autor, client):
    m = nova(autor, "Barco")
    m.lugares.set([Lugar.objects.get(slug="soure")])
    m.assuntos.add("polícia")
    m.save()
    assert list(filtrar(lugar="regiao-marajo")) == [m]
    assert list(filtrar(lugar="soure", autor="ana", editoria="cidade", assunto="policia")) == [m]
    assert not filtrar(editoria="inexistente") and not filtrar(lugar="belem")
    for p in ("abc", "-1", "999"):
        assert client.get(f"/api/v1/materias/?pagina={p}").status_code == 200


@pytest.mark.parametrize("termo", ["castanha", "Barco", "barco castanha"])
def test_busca_encontra(capa, autor, termo):
    m = nova(autor, "Barco")
    assert list(filtrar(busca=termo)) == [m]


@pytest.mark.parametrize("termo", ['"', "'; --", "* AND (", "ção", "%", "a" * 500])
def test_busca_estranha_nao_quebra(capa, autor, client, termo):
    nova(autor)
    assert client.get("/busca/", {"q": termo}).status_code == 200


# Links, contagem, anúncios e segurança

def test_link_antigo_redireciona(capa, autor, client, django_capture_on_commit_callbacks):
    m = nova(autor, "Velho")
    antigo = m.url
    m.slug = "novo-endereco"
    with django_capture_on_commit_callbacks(execute=True):
        m.save_revision().publish()
    r = client.get(antigo)
    assert r.status_code == 301 and r.url.endswith("/cidade/novo-endereco/")


def test_mais_lidas_conta_24_horas(capa, autor, client):
    a, b = nova(autor, "A"), nova(autor, "B")
    for _ in range(2):
        client.get(a.url)
    client.get(b.url)
    client.get(b.url, headers={"user-agent": "Googlebot"})
    LeituraHora.objects.create(materia=b, hora=timezone.now() - timedelta(hours=30), total=99)
    assert [(m.title, m.lidas) for m in mais_lidas()] == [("A", 2), ("B", 1)]


def test_anuncio_vencido_sai_do_ar():
    agora = timezone.now()
    base = {"anunciante": "L", "espaco": "topo", "imagem": foto(), "link": "https://e.com"}
    Anuncio.objects.create(**base, inicio=agora - timedelta(2), fim=agora - timedelta(1))
    Anuncio.objects.create(**base, inicio=agora + timedelta(1), fim=agora + timedelta(2))
    assert not Anuncio.objects.no_ar()
    Anuncio.objects.create(**base, fim=agora + timedelta(1))
    assert Anuncio.objects.no_ar().count() == 1


def test_rss_e_mapas(capa, autor, client):
    m = nova(autor, "Notícia & cia")
    nova(autor, "Publi", patrocinado=True, anunciante="Loja")
    assert "Notícia &amp; cia" in client.get("/rss/cidade/").text
    mapa = client.get("/sitemap-noticias.xml").text
    assert m.full_url in mapa and "Publi" not in mapa
    assert client.get("/sitemap.xml").status_code == 200


def test_cinco_senhas_erradas_bloqueiam(capa, client):
    usuario("Revisor")
    dados = {"username": "Revisor", "password": "errada"}
    for _ in range(5):
        r = client.post("/painel/login/", dados)
    assert r.status_code == 429
    assert client.post("/painel/login/", {**dados, "password": "x"}).status_code == 429


def test_demonstracao_completa(client, settings):
    settings.DEBUG = True
    call_command("demonstracao", stdout=StringIO())
    call_command("demonstracao", stdout=StringIO())
    assert Materia.objects.live().count() == len(MATERIAS) + 2
    assert Materia.objects.filter(live=False).count() == 4
    assert client.get("/").status_code == 200
    for m in Materia.objects.live():
        assert client.get(m.url).status_code == 200
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("demonstracao")


def test_carajas_abre_o_menu_e_os_logos_tem_o_mesmo_quadro(capa, client):
    import re
    from pathlib import Path

    casa = client.get("/").text
    menu = re.search(r'aria-label="Editorias">(.*?)</nav>', casa, re.S)[1]
    assert re.findall(r">([^<]+)</a>", menu)[:3] == ["Início", "Carajás", "Cidade"]
    marca = Path(__file__).parent.parent / "redacao/static/redacao/marca"
    for sufixo in ("", "-negativo"):
        quadros = {
            re.search(r'viewBox="([^"]+)"', (marca / f"abc-{nome}{sufixo}.svg").read_text(encoding="utf-8"))[1]
            for nome in ("carajas", "metropolitana")
        }
        assert len(quadros) == 1
