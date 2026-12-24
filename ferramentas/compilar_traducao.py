"""Gera os .mo a partir dos .po em redacao/locale, sem precisar do gettext instalado."""
import ast
import struct
from pathlib import Path

for po in (Path(__file__).resolve().parents[1] / "redacao" / "locale").rglob("*.po"):
    textos, chave = {}, None
    for linha in po.read_text(encoding="utf-8").splitlines():
        if linha.startswith("msgid "):
            chave = ast.literal_eval(linha[6:])
        elif linha.startswith("msgstr "):
            textos[chave] = ast.literal_eval(linha[7:])
    pares = [(k.encode(), v.encode()) for k, v in sorted(textos.items(), key=lambda p: p[0].encode())]
    n, tabelas, dados = len(pares), [], b""
    inicio = 28 + 16 * n
    for lado in (0, 1):
        for par in pares:
            tabelas.append(struct.pack("<II", len(par[lado]), inicio + len(dados)))
            dados += par[lado] + b"\0"
    cabecalho = struct.pack("<7I", 0x950412DE, 0, n, 28, 28 + 8 * n, 0, inicio)
    po.with_suffix(".mo").write_bytes(cabecalho + b"".join(tabelas) + dados)
    print(po.name, n)
