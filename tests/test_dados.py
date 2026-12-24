from datetime import timedelta
from io import StringIO
from pathlib import Path

import pytest
from axes.models import AccessLog
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from taggit.models import Tag

from redacao.consultas import resumir_leituras
from redacao.models import Anuncio, Autor, LeituraHora, Lugar, Materia
from redacao.models.materias import assuntos_sem_repeticao

from .test_redacao import foto, nova, usuario


@pytest.mark.django_db
def test_assunto_nao_se_repete_por_acento_ou_maiuscula(capa, autor):
    nova(autor).assuntos.add("polícia")
    m = nova(autor, "Outra")
    m.assuntos.add("polícia")
    m.save()
    assert assuntos_sem_repeticao(["Policia", "POLÍCIA", "saude", "Saúde", "!"]) == ["polícia", "saude"]


@pytest.mark.django_db
def test_editor_corrige_assunto(capa, client):
    Tag.objects.create(name="futbol", slug="futbol")
    client.force_login(usuario("Revisor"))
    assert "futbol" in client.get("/painel/snippets/taggit/tag/").content.decode()
    client.logout()
    client.force_login(usuario("Jornalista"))
    assert client.get("/painel/snippets/taggit/tag/").status_code == 302


@pytest.mark.django_db
def test_lugares_tem_so_dois_niveis_e_nao_se_repetem(capa):
    regiao, belem = Lugar.objects.get(slug="regiao-carajas"), Lugar.objects.get(slug="belem")
    for errado in (regiao, belem):
        regiao.regiao = errado
        with pytest.raises(ValidationError):
            regiao.full_clean()
    with pytest.raises(ValidationError):
        Lugar(nome="BELÉM".title(), regiao=belem.regiao).full_clean()
    with pytest.raises(IntegrityError), transaction.atomic():
        Lugar.objects.create(nome="Belém", regiao=belem.regiao)


@pytest.mark.django_db
def test_banco_recusa_anuncio_que_termina_antes_de_comecar():
    agora = timezone.now()
    with pytest.raises(IntegrityError), transaction.atomic():
        Anuncio.objects.create(anunciante="X", espaco="topo", imagem=foto(), link="https://x.com",
                               inicio=agora, fim=agora - timedelta(days=1))


@pytest.mark.django_db
def test_endereco_antigo_de_autor_redireciona(capa, autor, client):
    nova(autor)
    for novo in ("ana-souza", "ana", "ana-lima"):  # vai, volta e muda de novo
        autor.slug = novo
        autor.save()
    assert client.get("/autor/ana-lima/").status_code == 200
    for antigo in ("ana", "ana-souza"):
        r = client.get(f"/autor/{antigo}/", follow=True)
        assert r.status_code == 200 and r.redirect_chain[-1][0] == "/autor/ana-lima/"


@pytest.mark.django_db
def test_foto_apagada_nao_derruba_a_materia(capa, autor, client):
    f, m = foto(), nova(autor)
    m.corpo = [("texto", "<p>Texto</p>"), ("foto", {"imagem": f, "legenda": ""})]
    m.save_revision().publish()
    f.delete()
    assert client.get(m.url).status_code == 200
    assert client.get(f"/api/v1/materias/{m.pk}/").status_code == 200
    with pytest.raises(ValidationError, match="apagada do acervo"):
        Materia.objects.get(pk=m.pk).save_revision().publish()


@pytest.mark.django_db
@pytest.mark.parametrize("url", ["/", "/cidade/", "/api/v1/materias/", "/api/v1/capa/", "/rss/"])
def test_consultas_nao_crescem_com_as_materias(capa, autor, client, url):
    def contar():
        client.get(url)
        with CaptureQueriesContext(connection) as c:
            assert client.get(url).status_code == 200
        return len(c)

    for i in range(10):
        nova(autor, f"A{i}", foto=foto())
    antes = contar()
    for i in range(10):
        nova(autor, f"B{i}", foto=foto())
    assert contar() <= antes + 2


@pytest.mark.django_db
def test_leituras_antigas_viram_total_do_dia(capa, autor):
    a, b = nova(autor, "A"), nova(autor, "B")
    dia = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=40)
    for hora, total in ((0, 1), (9, 5), (23, 7)):
        LeituraHora.objects.create(materia=a, hora=dia + timedelta(hours=hora), total=total)
    LeituraHora.objects.create(materia=b, hora=dia + timedelta(hours=9), total=2)
    LeituraHora.objects.create(materia=a, hora=timezone.now(), total=3)
    assert resumir_leituras() == 1 and resumir_leituras() == 0
    assert list(a.leituras.order_by("hora").values_list("total", flat=True)) == [13, 3]
    assert b.leituras.get().total == 2


@pytest.mark.django_db
def test_manutencao_apaga_so_registro_velho():
    for dias in (10, 400):
        registro = AccessLog.objects.create(username="x", ip_address="1.1.1.1")
        AccessLog.objects.filter(pk=registro.pk).update(
            attempt_time=timezone.now() - timedelta(days=dias)
        )
    call_command("manutencao", stdout=StringIO())
    assert AccessLog.objects.count() == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_copia_e_restauracao(capa, autor, settings, tmp_path):
    f = foto()
    m = nova(autor, "Antes", foto=f)
    settings.COPIAS_GUARDADAS = 3
    call_command("copiar", stdout=StringIO())
    copia = next(Path(settings.PASTA_COPIAS, "banco").glob("abc-*"))

    Materia.objects.filter(pk=m.pk).update(title="Estragado")
    Autor.objects.create(nome="Veio depois")
    Path(f.file.path).unlink()
    with pytest.raises(CommandError, match="confirmo"):
        call_command("restaurar", str(copia))
    assert Materia.objects.get(pk=m.pk).title == "Estragado"
    call_command("restaurar", str(copia), "--confirmo", stdout=StringIO())
    assert Materia.objects.get(pk=m.pk).title == "Antes"
    assert not Autor.objects.filter(nome="Veio depois").exists()
    assert Path(f.file.path).exists()
    # O estado de antes da restauração também foi guardado.
    assert len(list(copia.parent.glob("abc-*"))) == 2

    falsa = copia.with_name("abc-9999" + copia.suffix)
    falsa.write_bytes(b"lixo")
    with pytest.raises(CommandError):
        call_command("restaurar", str(falsa), "--confirmo", "--sem-copia-antes")
    assert Materia.objects.get(pk=m.pk).title == "Antes"


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_copias_antigas_saem(capa, settings):
    settings.COPIAS_GUARDADAS = 2
    pasta = Path(settings.PASTA_COPIAS, "banco")
    pasta.mkdir(parents=True)
    for dia in ("01", "02", "03"):
        (pasta / f"abc-2020-01-{dia}-030000.sqlite3").touch()
    call_command("copiar", stdout=StringIO())
    nomes = sorted(p.name for p in pasta.iterdir())
    assert len(nomes) == 2 and nomes[0].startswith("abc-2020-01-03")
