"""Abre a demonstração do O Paraense neste computador. Uso: python iniciar.py"""
import os
import subprocess
import sys
import threading
import venv
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
AMBIENTE = RAIZ / ".venv"
PYTHON = AMBIENTE / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ENDERECO = "http://localhost:8000"


def main():
    if sys.version_info < (3, 10):
        sys.exit("É preciso Python 3.10 ou mais novo. Baixe em https://www.python.org/downloads/")
    ambiente = {**os.environ, "DJANGO_DEBUG": "1", "PYTHONUTF8": "1"}
    ambiente.pop("DATABASE_URL", None)  # a demonstração usa sempre o banco local

    def rodar(*args):
        subprocess.run([str(PYTHON), *args], cwd=RAIZ, env=ambiente, check=True)

    try:
        marca = AMBIENTE / "requisitos.txt"
        requisitos = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
        if not PYTHON.exists() or not marca.exists() or marca.read_text(encoding="utf-8") != requisitos:
            print("Instalando dependências (só na primeira vez)...")
            if not PYTHON.exists():
                venv.create(AMBIENTE, with_pip=True)
            rodar("-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                  "-r", "requirements.txt")
            marca.write_text(requisitos, encoding="utf-8")
        rodar("manage.py", "migrate", "--verbosity", "0")
        rodar("manage.py", "preparar")  # perfis e revisão, também em quem já tinha o sistema
        rodar("manage.py", "demonstracao")
    except subprocess.CalledProcessError:
        sys.exit("A preparação falhou. A mensagem acima mostra o motivo.")

    agendador = subprocess.Popen([str(PYTHON), "manage.py", "agendador"], cwd=RAIZ, env=ambiente)
    print(f"\nSite:   {ENDERECO}\nPainel: {ENDERECO}/painel/\nPara encerrar: Ctrl+C\n")
    if "--sem-navegador" not in sys.argv:
        threading.Timer(3, webbrowser.open, [ENDERECO]).start()
    try:
        rodar("manage.py", "runserver", "--noreload", "8000")
    except (KeyboardInterrupt, subprocess.CalledProcessError):
        pass
    finally:
        agendador.terminate()


if __name__ == "__main__":
    main()
