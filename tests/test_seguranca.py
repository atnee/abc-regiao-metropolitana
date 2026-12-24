from io import BytesIO

import pytest
from django.contrib.auth.models import User
from django.core.files.images import ImageFile
from django.core.management import call_command
from django.test import RequestFactory
from django.urls import reverse
from django_otp.oath import totp
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice
from PIL import Image

from redacao.models import Autor, Editoria, Foto
from redacao.protecao import ip_do_visitante
from redacao.verificacoes import contas_da_demonstracao

from .test_redacao import nova, usuario

pytestmark = pytest.mark.django_db
SENHA = "Invasor-9988-x"


@pytest.fixture
def chefe():
    return User.objects.create_superuser("chefe", "chefe@x.com", "Original-1234-y")


def _ficha(conta, **extra):
    return {"username": conta.username, "email": "novo@x.com", "first_name": "A",
            "last_name": "B", "is_active": "on", **extra}


# Contas

def test_administrador_nao_toma_a_conta_do_superusuario(capa, chefe, client):
    client.force_login(usuario("Administrador"))
    editar = reverse("wagtailusers_users:edit", args=[chefe.pk])
    client.post(editar, _ficha(chefe, password1=SENHA, password2=SENHA))
    client.post(reverse("wagtailusers_users:delete", args=[chefe.pk]))
    lote = reverse("wagtail_bulk_action", args=["auth", "user", "set_active_state"])
    client.post(f"{lote}?id={chefe.pk}", {"mark_as_active": ""})
    chefe.refresh_from_db()
    assert chefe.check_password("Original-1234-y")
    assert chefe.is_superuser and chefe.is_active and chefe.email == "chefe@x.com"


def test_administrador_nao_cria_nem_promove_superusuario(capa, client):
    client.force_login(usuario("Administrador"))
    alvo = usuario("Repórter")
    criar = reverse("wagtailusers_users:add")
    assert client.get(criar).status_code == 200
    client.post(criar, {**_ficha(User(username="outro")), "password1": SENHA,
                        "password2": SENHA, "is_superuser": "on"})
    client.post(reverse("wagtailusers_users:edit", args=[alvo.pk]), _ficha(alvo, is_superuser="on"))
    alvo.refresh_from_db()
    assert alvo.email == "novo@x.com" and not alvo.is_superuser
    assert not User.objects.get(username="outro").is_superuser


def test_superusuario_continua_podendo_promover(capa, chefe, client):
    client.force_login(chefe)
    alvo = usuario("Editor")
    client.post(reverse("wagtailusers_users:edit", args=[alvo.pk]), _ficha(alvo, is_superuser="on"))
    alvo.refresh_from_db()
    assert alvo.is_superuser


@pytest.mark.parametrize("perfil", ["Repórter", "Editor"])
def test_quem_nao_administra_nao_ve_contas(capa, client, perfil):
    client.force_login(usuario(perfil))
    assert client.get(reverse("wagtailusers_users:index")).status_code == 302


def test_reporter_nao_copia_editoria(capa, client):
    client.force_login(usuario("Repórter"))
    cidade = Editoria.objects.get(slug="cidade")
    client.post(reverse("wagtailadmin_pages:copy", args=[cidade.pk]),
                {"new_title": "Falsa", "new_slug": "falsa", "new_parent_page": capa.pk})
    assert not Editoria.objects.filter(slug="falsa").exists()


def test_senha_da_demonstracao_e_denunciada(capa):
    assert contas_da_demonstracao(None) == []
    User.objects.create_user("editor", password="demo-abc-2026")
    assert contas_da_demonstracao(None)[0].id == "redacao.E001"


# Segunda etapa

def _codigo(aparelho, passo=0):
    return f"{totp(aparelho.bin_key, drift=passo):06d}"


def test_segunda_etapa_do_comeco_ao_fim(capa, client, settings):
    settings.DUAS_ETAPAS = True
    conta, tela = usuario("Editor"), reverse("verificacao")
    client.force_login(conta)
    r = client.get("/painel/pages/")
    assert r.status_code == 302 and r.url.startswith(tela)
    assert "data:image/svg+xml" in client.get(tela).content.decode()

    aparelho = TOTPDevice.objects.get(user=conta)
    assert not aparelho.confirmed
    r = client.post(tela, {"codigo": _codigo(aparelho)})
    reserva = r.context["reserva"]
    assert len(reserva) == 8 and client.get("/painel/").status_code == 200

    # Novo login: só a senha não basta, e a chave não é mostrada outra vez.
    client.logout()
    client.force_login(conta)
    assert client.get("/painel/").status_code == 302
    assert "data:image" not in client.get(tela).content.decode()
    r = client.post(tela, {"codigo": reserva[0], "next": "https://golpe.example/"})
    assert r.url == "/painel/" and client.get("/painel/").status_code == 200

    # Código de reserva vale uma vez.
    client.logout()
    client.force_login(conta)
    client.post(tela, {"codigo": reserva[0]})
    assert client.get("/painel/").status_code == 302


def test_codigo_errado_trava_as_proximas_tentativas(capa, client, settings):
    settings.DUAS_ETAPAS = True
    conta = usuario("Editor")
    aparelho = TOTPDevice.objects.create(user=conta, name="Celular", confirmed=True)
    client.force_login(conta)
    client.post(reverse("verificacao"), {"codigo": "abc"})
    certo = _codigo(aparelho)
    client.post(reverse("verificacao"), {"codigo": "000000" if certo != "000000" else "111111"})
    client.post(reverse("verificacao"), {"codigo": certo})  # rápido demais: recusado
    assert client.get("/painel/").status_code == 302


def test_celular_perdido(capa):
    conta = usuario("Editor")
    TOTPDevice.objects.create(user=conta, name="Celular", confirmed=True)
    StaticToken.objects.create(device=StaticDevice.objects.create(user=conta, name="r"), token="x")
    call_command("redefinir_verificacao", conta.username, verbosity=0)
    assert not TOTPDevice.objects.filter(user=conta).exists()
    assert not StaticDevice.objects.filter(user=conta).exists()


# Endereço do visitante e cabeçalhos

@pytest.mark.parametrize("proxies,cabecalho,esperado", [
    (0, "6.6.6.6", "10.0.0.1"),
    (1, "6.6.6.6, 200.1.1.1", "200.1.1.1"),
    (2, "6.6.6.6, 200.1.1.1, 172.16.0.1", "200.1.1.1"),
    (1, "", "10.0.0.1"),
])
def test_endereco_forjado_nao_engana_o_bloqueio(settings, proxies, cabecalho, esperado):
    settings.PROXIES = proxies
    pedido = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR=cabecalho)
    assert ip_do_visitante(pedido) == esperado


def test_cabecalhos_de_protecao(capa, client):
    r = client.get("/")
    assert "script-src 'self'" in r["Content-Security-Policy"]
    assert "unsafe-inline" not in r["Content-Security-Policy"].split("script-src")[1]
    assert "geolocation=()" in r["Permissions-Policy"]


def test_robots_e_pagina_inexistente(capa, client, settings):
    settings.DEBUG = False
    texto = client.get("/robots.txt").content.decode()
    assert "Disallow: /painel/" in texto and "sitemap.xml" in texto
    r = client.get("/nao-existe/")
    assert r.status_code == 404 and "Página não encontrada" in r.content.decode()


# Vazamentos

def test_rascunho_nao_entrega_assunto_nem_autor(capa, autor, client):
    sigilo = Autor.objects.create(nome="Repórter Infiltrado")
    m = nova(sigilo, "Apuração", publicar=False)
    m.assuntos.add("operação sigilosa")
    m.save()
    nova(autor, "Pública")
    assert client.get("/assunto/operacao-sigilosa/").status_code == 404
    assert client.get(f"/autor/{sigilo.slug}/").status_code == 404
    nomes = [a["nome"] for a in client.get("/api/v1/autores/").json()["resultados"]]
    assert nomes == ["Ana"]
    m.get_latest_revision().publish()
    assert client.get(f"/autor/{sigilo.slug}/").status_code == 200


def _foto_de_celular(formato, orientacao=6):
    imagem = Image.new("RGB", (60, 40), "red")
    exif = imagem.getexif()
    exif[0x010F], exif[0x0112] = "CelularDaFonte", orientacao
    exif.get_ifd(0x8825).update({1: "S", 2: (1.0, 27.0, 0.0)})
    b = BytesIO()
    imagem.save(b, formato, exif=exif, xmp=b"<x>GPS secreto</x>")
    return b.getvalue()


@pytest.mark.parametrize("formato", ["JPEG", "PNG", "WEBP"])
@pytest.mark.parametrize("orientacao,tamanho", [(1, (60, 40)), (6, (40, 60))])
def test_foto_perde_local_e_aparelho(formato, orientacao, tamanho):
    dados = _foto_de_celular(formato, orientacao)
    assert b"CelularDaFonte" in dados
    f = Foto.objects.create(
        title="x", credito="F", file=ImageFile(BytesIO(dados), name=f"a.{formato.lower()}")
    )
    f.refresh_from_db()
    with f.file.open("rb") as arquivo:
        gravado = arquivo.read()
    assert b"CelularDaFonte" not in gravado and b"GPS secreto" not in gravado
    assert not Image.open(BytesIO(gravado)).getexif()
    assert (f.width, f.height) == tamanho == Image.open(BytesIO(gravado)).size
    assert f.file_size == len(gravado)


def test_foto_enviada_pelo_painel_tambem_e_limpa(capa, client):
    client.force_login(usuario("Repórter"))
    client.post(reverse("wagtailimages:add"), {
        "title": "Rio", "credito": "Fulana", "collection": "1",
        "file": ImageFile(BytesIO(_foto_de_celular("JPEG")), name="rio.jpg"),
    })
    f = Foto.objects.get()
    with f.file.open("rb") as arquivo:
        assert b"CelularDaFonte" not in arquivo.read()
    assert (f.width, f.height) == (40, 60)
