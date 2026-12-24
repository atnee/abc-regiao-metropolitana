from django.db import migrations


class Migration(migrations.Migration):
    """Junta as duas linhas de mudanças: a edição regional e o painel da redação."""

    dependencies = [
        ("redacao", "0004_edicao_regional"),
        ("redacao", "0005_devolver_com_comentario"),
    ]

    operations = []
