"""Cópias de segurança do banco e das fotos, em SQLite ou PostgreSQL."""
import os
import shutil
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.utils import timezone


class FalhaNaCopia(Exception):
    pass


def _pasta(*partes):
    pasta = Path(settings.PASTA_COPIAS, *partes)
    pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
    return pasta


def _postgres(programa, *args):
    """A senha vai por variável de ambiente: na linha de comando, outros usuários a veriam."""
    c = connection.settings_dict
    ambiente = {**os.environ, "PGPASSWORD": c["PASSWORD"] or ""}
    if (c.get("OPTIONS") or {}).get("sslmode"):
        ambiente["PGSSLMODE"] = c["OPTIONS"]["sslmode"]
    alvo = [f"--host={c['HOST'] or 'localhost'}", f"--port={c['PORT'] or 5432}",
            f"--username={c['USER']}", f"--dbname={c['NAME']}", "--no-password"]
    return _executar([programa, *alvo, *args], ambiente)


def _executar(comando, ambiente=None):
    try:
        feito = subprocess.run(comando, env=ambiente, capture_output=True, text=True)
    except FileNotFoundError:
        raise FalhaNaCopia(f"Falta instalar o programa {comando[0]}, que vem com o PostgreSQL.")
    if feito.returncode:
        raise FalhaNaCopia(f"{comando[0]}: {feito.stderr.strip()[:500]}")
    return feito.stdout


def _conferir(arquivo):
    """Cópia que não abre não é cópia."""
    if arquivo.suffix == ".sqlite3":
        with closing(sqlite3.connect(arquivo)) as banco:
            try:
                bom = banco.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                bom = bom and banco.execute("SELECT count(*) FROM wagtailcore_page").fetchone()[0]
            except sqlite3.DatabaseError:
                bom = False
    else:
        bom = "TABLE DATA public wagtailcore_page" in _executar(["pg_restore", "--list", str(arquivo)])
    if not bom:
        raise FalhaNaCopia(f"O arquivo {arquivo.name} está danificado ou não é deste sistema.")


def _copiar_novos(origem, destino):
    """Copia só o que falta ou mudou. Nunca apaga no destino: uma foto excluída por engano
    continua na cópia."""
    novos = 0
    for arquivo in Path(origem).rglob("*"):
        if not arquivo.is_file():
            continue
        alvo = Path(destino, arquivo.relative_to(origem))
        if alvo.exists() and alvo.stat().st_size == arquivo.stat().st_size:
            continue
        alvo.parent.mkdir(parents=True, exist_ok=True)
        parcial = alvo.with_name(alvo.name + ".parcial")
        shutil.copy2(arquivo, parcial)
        parcial.replace(alvo)
        novos += 1
    return novos


def copiar():
    pasta = _pasta("banco")
    sqlite = connection.vendor == "sqlite"
    nome = f"abc-{timezone.localtime():%Y-%m-%d-%H%M%S-%f}.{'sqlite3' if sqlite else 'dump'}"
    parcial = pasta / f"parcial-{nome}"
    try:
        if sqlite:
            connection.ensure_connection()
            with closing(sqlite3.connect(parcial)) as destino:
                connection.connection.backup(destino)
        else:
            _postgres("pg_dump", "--format=custom", f"--file={parcial}")
        _conferir(parcial)
        parcial.chmod(0o600)
        final = parcial.replace(pasta / nome)
    finally:
        parcial.unlink(missing_ok=True)
    fotos = _copiar_novos(settings.MEDIA_ROOT, _pasta("midia"))
    # Só depois de uma cópia boa as mais antigas saem.
    for velha in sorted(pasta.glob("abc-*"))[: -max(settings.COPIAS_GUARDADAS, 1)]:
        velha.unlink()
    return final, fotos


def restaurar(arquivo):
    arquivo = Path(arquivo)
    esperado = ".sqlite3" if connection.vendor == "sqlite" else ".dump"
    if not arquivo.is_file() or arquivo.suffix != esperado:
        raise FalhaNaCopia(f"Escolha um arquivo {esperado} da pasta de cópias.")
    _conferir(arquivo)
    if connection.vendor == "sqlite":
        connection.ensure_connection()
        with closing(sqlite3.connect(arquivo)) as origem:
            origem.backup(connection.connection)
    else:
        connection.close()
        _postgres("pg_restore", "--clean", "--if-exists", "--no-owner", "--single-transaction",
                  "--exit-on-error", str(arquivo))
    midia = Path(settings.PASTA_COPIAS, "midia")
    return _copiar_novos(midia, settings.MEDIA_ROOT) if midia.is_dir() else 0
