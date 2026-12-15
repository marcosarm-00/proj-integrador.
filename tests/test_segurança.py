import os, sys, uuid
import jwt, pytest

os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]  # nunca o banco real
os.environ["JWT_SECRET"] = "chave-apenas-para-testes-com-mais-de-32-caracteres"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))
from index import app

SENHA = "Senha1234"


def cliente():
    c = app.test_client()
    c.environ_base["wsgi.url_scheme"] = "https"  # o cookie só trafega em HTTPS
    return c


@pytest.fixture
def conta():
    c, email = cliente(), f"teste-{uuid.uuid4().hex}@exemplo.com"
    r = c.post("/api/register", json={"email": email, "senha": SENHA})
    assert r.status_code == 200
    return c, email, r


@pytest.mark.parametrize("rota", ["/api/state", "/api/admin"])
def test_sem_login_e_bloqueado(rota):
    assert cliente().get(rota).status_code == 401


def test_token_falsificado():
    c = cliente()
    falso = jwt.encode({"uid": 1}, "outra-chave-inventada-com-mais-de-32-caracteres", "HS256")
    c.set_cookie("tk", falso)
    assert c.get("/api/state").status_code == 401


def test_usuario_comum_nao_administra(conta):
    c = conta[0]
    assert c.get("/api/admin").status_code == 403
    assert c.post("/api/admin/books", json={}).status_code == 403


def test_formulario_de_outro_site():
    r = cliente().post("/api/login", data={"email": "a@a.com"})
    assert r.status_code == 415


def test_senha_fraca():
    r = cliente().post("/api/register", json={"email": "x@exemplo.com", "senha": "123"})
    assert r.status_code == 400


def test_sql_injection_no_login():
    r = cliente().post("/api/login", json={"email": "' OR 1=1 --", "senha": "x"})
    assert r.status_code == 401


def test_bloqueio_apos_5_erros(conta):
    dados = {"email": conta[1], "senha": "errada123"}
    for _ in range(5):
        assert cliente().post("/api/login", json=dados).status_code == 401
    assert cliente().post("/api/login", json=dados).status_code == 429


def test_cookie_protegido(conta):
    cookie = conta[2].headers["Set-Cookie"]
    for marca in ("HttpOnly", "Secure", "SameSite=Strict"):
        assert marca in cookie
