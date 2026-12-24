from django.core.management.base import BaseCommand, CommandError

from redacao.copias import FalhaNaCopia, copiar, restaurar


class Command(BaseCommand):
    help = "Volta o sistema a uma cópia de segurança. Tudo o que veio depois dela se perde."

    def add_arguments(self, parser):
        parser.add_argument("arquivo")
        parser.add_argument("--confirmo", action="store_true", help="Obrigatório para valer.")
        parser.add_argument(
            "--sem-copia-antes", action="store_true",
            help="Não copia o estado atual antes. Use só se o banco atual estiver perdido.",
        )

    def handle(self, *args, arquivo, confirmo, sem_copia_antes, **opcoes):
        if not confirmo:
            raise CommandError(
                "Isto troca todos os dados atuais pelos da cópia. Repita com --confirmo para valer."
            )
        try:
            if not sem_copia_antes:
                self.stdout.write(f"Estado atual guardado em {copiar()[0]}.")
            fotos = restaurar(arquivo)
        except FalhaNaCopia as erro:
            raise CommandError(str(erro))
        self.stdout.write(self.style.SUCCESS(f"Dados restaurados. Mídia recuperada: {fotos}."))
