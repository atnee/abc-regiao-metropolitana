"""Põe a versão no endereço dos logos e do visual da prévia (abc-carajas.svg?v=1a2b3c4d).

O navegador guarda esses arquivos por alguns minutos. Com o endereço novo a cada
mudança, ninguém vê o logo antigo. O gerar_previa.py já chama isto no final.
"""
import hashlib
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"


def versionar(pasta=DOCS):
    pagina = pasta / "index.html"

    def novo(m):
        # Sem \r, a versão é a mesma no Windows e no Linux.
        dados = (pasta / m[2]).read_bytes().replace(b"\r", b"")
        return f'{m[1]}="{m[2]}?v={hashlib.sha256(dados).hexdigest()[:8]}"'

    html = pagina.read_text(encoding="utf-8")
    html, total = re.subn(r'\b(src|href|data-l)="([\w-]+\.(?:svg|css))(?:\?v=\w+)?"', novo, html)
    pagina.write_text(html, encoding="utf-8", newline="\n")
    return total


if __name__ == "__main__":
    print(versionar(), "endereços com versão")
