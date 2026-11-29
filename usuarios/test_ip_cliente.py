"""Testes do IP confiável (item 7): o log e o django-axes usam a mesma fonte
e não confiam em X-Forwarded-For, que o cliente consegue forjar."""

from axes.models import AccessAttempt
from django.contrib.auth import get_user_model
from django.test import Client, RequestFactory, SimpleTestCase, TestCase, override_settings

from usuarios.utils import obter_ip_cliente

SENHA_CERTA = "SenhaCorreta#2026"

CONFIG = dict(
    SECURE_SSL_REDIRECT=False,
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)


class ObterIpClienteTests(SimpleTestCase):
    """A função em si, sem banco de dados."""

    def setUp(self):
        self.fabrica = RequestFactory()

    def test_usa_cf_connecting_ip_quando_presente(self):
        req = self.fabrica.get("/", REMOTE_ADDR="10.0.0.1", HTTP_CF_CONNECTING_IP="203.0.113.7")
        self.assertEqual(obter_ip_cliente(req), "203.0.113.7")

    def test_cf_connecting_ip_vence_x_forwarded_for(self):
        req = self.fabrica.get(
            "/",
            REMOTE_ADDR="10.0.0.1",
            HTTP_CF_CONNECTING_IP="203.0.113.7",
            HTTP_X_FORWARDED_FOR="1.2.3.4",
        )
        self.assertEqual(obter_ip_cliente(req), "203.0.113.7")

    def test_x_forwarded_for_forjado_e_ignorado(self):
        req = self.fabrica.get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="1.2.3.4")
        self.assertEqual(obter_ip_cliente(req), "10.0.0.1")

    def test_sem_cabecalhos_usa_remote_addr(self):
        req = self.fabrica.get("/", REMOTE_ADDR="10.0.0.1")
        self.assertEqual(obter_ip_cliente(req), "10.0.0.1")

    def test_sem_requisicao_devolve_none(self):
        self.assertIsNone(obter_ip_cliente(None))


@override_settings(**CONFIG, AXES_LOCKOUT_PARAMETERS=["username", "ip_address"])
class IpNoAxesTests(TestCase):
    """O django-axes registra e bloqueia usando o IP confiável."""

    def setUp(self):
        User = get_user_model()
        for email in ("a@example.com", "b@example.com"):
            User.objects.create_user(username=email, email=email, password=SENHA_CERTA)

    def _login(self, email, senha, ip="10.0.0.1", **cabecalhos):
        return Client(REMOTE_ADDR=ip, **cabecalhos).post("/account/login/", {
            "login_view-current_step": "auth",
            "auth-username": email,
            "auth-password": senha,
        })

    def _ips_registrados(self):
        return set(AccessAttempt.objects.values_list("ip_address", flat=True))

    def test_x_forwarded_for_forjado_nao_vira_o_ip_registrado_no_axes(self):
        self._login("a@example.com", "errada", HTTP_X_FORWARDED_FOR="1.2.3.4")
        self.assertEqual(self._ips_registrados(), {"10.0.0.1"})

    def test_cf_connecting_ip_vira_o_ip_registrado_no_axes(self):
        self._login("a@example.com", "errada", HTTP_CF_CONNECTING_IP="203.0.113.7")
        self.assertEqual(self._ips_registrados(), {"203.0.113.7"})

    @override_settings(AXES_LOCKOUT_PARAMETERS=["ip_address"])
    def test_girar_x_forwarded_for_nao_burla_o_bloqueio_por_ip(self):
        for i in range(5):
            self._login("a@example.com", "errada", HTTP_X_FORWARDED_FOR=f"198.51.100.{i}")
        resposta = self._login("b@example.com", SENHA_CERTA, HTTP_X_FORWARDED_FOR="198.51.100.99")
        self.assertEqual(resposta.status_code, 429)

    @override_settings(AXES_LOCKOUT_PARAMETERS=["ip_address"])
    def test_ip_diferente_nao_e_bloqueado(self):
        for _ in range(5):
            self._login("a@example.com", "errada", ip="10.0.0.1")
        resposta = self._login("b@example.com", SENHA_CERTA, ip="10.0.0.2")
        self.assertEqual(resposta.status_code, 302)