"""Limpeza de fotos no envio."""
from io import BytesIO

from django.core.files.images import ImageFile
from PIL import Image, ImageOps

FORMATOS = {"JPEG": "JPEG", "MPO": "JPEG", "PNG": "PNG", "WEBP": "WEBP"}
OCULTOS = ("exif", "xmp", "XML:com.adobe.xmp", "photoshop", "comment")


def sem_dados_ocultos(arquivo):
    """Tira local, data e aparelho gravados na foto. O GPS pode entregar uma fonte.

    Devolve o mesmo arquivo quando não há nada a tirar.
    """
    arquivo.seek(0)
    imagem = Image.open(arquivo)
    formato = FORMATOS.get(imagem.format)
    exif = imagem.getexif()
    tem_texto = bool(getattr(imagem, "text", None)) if imagem.format == "PNG" else False
    if (
        not formato
        or getattr(imagem, "is_animated", False) and imagem.format != "MPO"
        or not (exif or tem_texto or any(imagem.info.get(c) for c in OCULTOS))
    ):
        arquivo.seek(0)
        return arquivo

    opcoes = {}
    if imagem.info.get("icc_profile"):
        opcoes["icc_profile"] = imagem.info["icc_profile"]
    girada = exif.get(0x0112, 1) != 1
    if formato == "JPEG":
        # Sem girar, mantém a compressão original e não perde qualidade visível.
        opcoes["quality"] = "keep" if imagem.format == "JPEG" and not girada else 95
    elif formato == "WEBP":
        opcoes["quality"] = 95
    imagem.load()
    if girada:
        imagem = ImageOps.exif_transpose(imagem)
    for chave in list(imagem.info):
        if chave not in ("transparency", "dpi", "gamma"):
            del imagem.info[chave]
    saida = BytesIO()
    imagem.save(saida, formato, **opcoes)
    saida.seek(0)
    return ImageFile(saida, name=arquivo.name)
