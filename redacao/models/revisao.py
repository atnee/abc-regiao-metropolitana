from django import forms
from django.core.exceptions import PermissionDenied
from wagtail.forms import TaskStateCommentForm
from wagtail.models import AbstractGroupApprovalTask


class DevolucaoForm(TaskStateCommentForm):
    comment = forms.CharField(
        label="O que precisa mudar?",
        help_text="O jornalista vai ler este recado na página dele.",
        widget=forms.Textarea({"rows": 4}),
        error_messages={"required": "Escreva o que o jornalista precisa mudar."},
    )


class AprovacaoRevisor(AbstractGroupApprovalTask):
    """Aprovação em que devolver exige dizer o motivo."""

    def get_form_for_action(self, action):
        return DevolucaoForm if action == "reject" else super().get_form_for_action(action)

    def on_action(self, task_state, user, action_name, **kwargs):
        # A janela já exige o comentário; isto vale para quem tentar sem passar por ela.
        if action_name == "reject" and not (kwargs.get("comment") or "").strip():
            raise PermissionDenied("Devolver exige um comentário.")
        return super().on_action(task_state, user, action_name, **kwargs)

    class Meta:
        verbose_name = "aprovação do revisor"
        verbose_name_plural = "aprovações do revisor"
