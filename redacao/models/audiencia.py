from django.db import models


class LeituraHora(models.Model):
    """Total de leituras por matéria e hora. Não guarda nada sobre o leitor."""

    materia = models.ForeignKey(
        "redacao.Materia", on_delete=models.CASCADE, related_name="leituras"
    )
    hora = models.DateTimeField(db_index=True)
    total = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["materia", "hora"], name="leitura_unica_por_hora")
        ]
