"""Contas da equipe. Só um superusuário cria, altera ou apaga outro superusuário."""
from wagtail.users.views.users import CreateView, EditView, UserViewSet


class _SemPromocao:
    def get_form(self, *args, **kwargs):
        form = super().get_form(*args, **kwargs)
        campo = form.fields.get("is_superuser")
        if campo and not self.request.user.is_superuser:
            # Desativado, o Django ignora o que vier no envio, mesmo forjado.
            campo.disabled = True
            campo.help_text = "Só um superusuário pode mudar isto."
        return form


class Criar(_SemPromocao, CreateView):
    pass


class Editar(_SemPromocao, EditView):
    pass


class UsuarioViewSet(UserViewSet):
    add_view_class = Criar
    edit_view_class = Editar
