"""API da Bibliotheke: Flask + PostgreSQL, em função serverless da Vercel."""
import os, re, math, datetime as dt
from functools import wraps
import jwt, psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, request, jsonify, make_response, g
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
SECRET = os.environ["JWT_SECRET"]
GENEROS = {"Literatura", "História", "Exatas", "Tecnologia", "Educação", "Economia", "Filosofia", "Biologia"}
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class Erro(Exception):
    def __init__(self, msg, code=400):
        self.msg, self.code = msg, code


@app.errorhandler(Erro)
def erro(e):
    return jsonify(error=e.msg), e.code


@app.before_request
def so_json():  # bloqueia formulários de outros sites (CSRF); o cookie também é SameSite=Strict
    if request.method != "GET" and not request.is_json:
        raise Erro("Requisição inválida.", 415)


def q(sql, args=(), one=False):
    if "con" not in g:
        g.con = psycopg2.connect(os.environ["DATABASE_URL"])
    with g.con.cursor(cursor_factory=RealDictCursor) as c:
        c.execute(sql, args)
        if c.description:
            return c.fetchone() if one else c.fetchall()


@app.teardown_request
def fecha(e):
    con = g.pop("con", None)
    if con:
        con.rollback() if e else con.commit()
        con.close()


def body():
    return request.get_json(silent=True) or {}


def num(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        raise Erro("Dado inválido.")


def senha_ok(s):
    return len(s) >= 8 and re.search(r"\d", s) and re.search(r"[A-Za-z]", s)


def reply(data, uid=None):
    r = make_response(jsonify(data))
    if uid:
        tk = jwt.encode({"uid": uid, "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)}, SECRET, "HS256")
        r.set_cookie("tk", tk, max_age=7200, httponly=True, secure=True, samesite="Strict")
    return r


def auth(f):
    @wraps(f)
    def w(*a, **k):
        try:
            uid = jwt.decode(request.cookies.get("tk", ""), SECRET, ["HS256"])["uid"]
        except Exception:
            raise Erro("Sessão expirada. Entre novamente.", 401)
        return f(uid, *a, **k)
    return w


# ---------- Recomendação: afinidade por gênero e autor + interesses + popularidade ----------
def recs(u, loans, favs, views, n=5):
    books = q("SELECT id,autor,genero,popularidade FROM livros")
    by = {b["id"]: b for b in books}
    g_, a_ = {}, {}

    def add(i, w):
        b = by.get(int(i))
        if b:
            g_[b["genero"]] = g_.get(b["genero"], 0) + w
            a_[b["autor"]] = a_.get(b["autor"], 0) + w

    for l in loans: add(l["b"], 3)
    for i in favs: add(i, 2)
    for i, c in views.items(): add(i, min(c, 3))
    for x in u["interesses"] or []: g_[x] = g_.get(x, 0) + 2
    ativos = {l["b"] for l in loans if not l["ret"]}
    out = []
    for b in books:
        if b["id"] in ativos: continue
        sg, sa = g_.get(b["genero"], 0), a_.get(b["autor"], 0) * 1.5
        why = (f"Porque você se interessou por {b['autor']}" if sa > 0 and sa >= sg
               else f"Baseado no seu interesse em {b['genero']}" if sg > 0 else "Popular entre os leitores")
        out.append((sg + sa + math.log(1 + b["popularidade"]) * .4, {"id": b["id"], "why": why}))
    return [x for _, x in sorted(out, key=lambda t: -t[0])[:n]]


def state(uid):
    u = q("SELECT * FROM usuarios WHERE id=%s", (uid,), True)
    loans = q("""SELECT id, livro_id AS b, (EXTRACT(EPOCH FROM prazo)*1000)::bigint AS due, renovado AS renewed,
                 (EXTRACT(EPOCH FROM devolucao)*1000)::bigint AS ret FROM emprestimos WHERE usuario_id=%s ORDER BY id""", (uid,))
    favs = [r["livro_id"] for r in q("SELECT livro_id FROM favoritos WHERE usuario_id=%s", (uid,))]
    views = {r["livro_id"]: r["qtd"] for r in q("SELECT livro_id,qtd FROM visualizacoes WHERE usuario_id=%s", (uid,))}
    avail = {r["id"]: r["n"] for r in q("""SELECT l.id, l.exemplares-COUNT(e.id)::int AS n FROM livros l
             LEFT JOIN emprestimos e ON e.livro_id=l.id AND e.devolucao IS NULL GROUP BY l.id""")}
    user = {"email": u["email"], "loans": loans, "favs": favs, "views": views,
            "p": {"nome": u["nome"], "inst": u["instituicao"], "curso": u["curso"], "mat": u["matricula"],
                  "sem": u["semestre"], "int": u["interesses"] or []},
            "prefs": {"t": u["tema"], "acc": u["cor"]}}
    user["admin"] = u["papel"] == "admin"
    books = q("SELECT * FROM livros ORDER BY id")
    return {"user": user, "avail": avail, "recs": recs(u, loans, favs, views), "books": books}


# ---------- Conta ----------
@app.post("/api/register")
def register():
    d = body()
    email, senha = str(d.get("email", "")).strip().lower(), str(d.get("senha", ""))
    if not EMAIL.match(email): raise Erro("Digite um e-mail válido.")
    if not senha_ok(senha): raise Erro("A senha precisa ter 8 caracteres ou mais, com letras e números.")
    if q("SELECT 1 FROM usuarios WHERE email=%s", (email,), True):
        raise Erro("Este e-mail já tem cadastro. Entre com sua senha.", 409)
    nome = (str(d.get("nome") or "").strip() or email.split("@")[0])[:60]
    uid = q("INSERT INTO usuarios(email,senha_hash,nome) VALUES(%s,%s,%s) RETURNING id",
            (email, generate_password_hash(senha), nome), True)["id"]
    return reply(state(uid), uid)


@app.post("/api/login")
def login():
    d = body()
    u = q("SELECT * FROM usuarios WHERE email=%s", (str(d.get("email", "")).strip().lower(),), True)
    if u and u["bloqueado_ate"] and u["bloqueado_ate"] > dt.datetime.now(dt.timezone.utc):
        raise Erro("Muitas tentativas. Tente de novo em 15 minutos.", 429)
    if not u or not check_password_hash(u["senha_hash"], str(d.get("senha", ""))):
        if u:  # 5 erros seguidos bloqueiam a conta por 15 minutos
            q("""UPDATE usuarios SET
                 bloqueado_ate = CASE WHEN tentativas+1>=5 THEN now()+interval '15 minutes' END,
                 tentativas = CASE WHEN tentativas+1>=5 THEN 0 ELSE tentativas+1 END WHERE id=%s""", (u["id"],))
        raise Erro("E-mail ou senha incorretos.", 401)
    q("UPDATE usuarios SET tentativas=0 WHERE id=%s", (u["id"],))
    return reply(state(u["id"]), u["id"])


@app.post("/api/logout")
def logout():
    r = make_response(jsonify(ok=True))
    r.delete_cookie("tk")
    return r


@app.get("/api/state")
@auth
def get_state(uid):
    return reply(state(uid), uid)


@app.put("/api/me")
@auth
def put_me(uid):
    d = body()
    p, pr = d.get("p") or {}, d.get("prefs") or {}
    cols = {"nome": ("nome", 60), "inst": ("instituicao", 80), "curso": ("curso", 80), "mat": ("matricula", 20), "sem": ("semestre", 2)}
    sets, vals = [], []
    for k, (c, n) in cols.items():
        if k in p:
            v = str(p[k]).strip()[:n]
            if k == "nome" and not v: continue
            sets.append(f"{c}=%s"); vals.append(v)
    if isinstance(p.get("int"), list):
        sets.append("interesses=%s"); vals.append([x for x in p["int"] if x in GENEROS])
    if pr.get("t") in ("light", "dark"):
        sets.append("tema=%s"); vals.append(pr["t"])
    if re.fullmatch(r"#[0-9a-fA-F]{6}", str(pr.get("acc", ""))):
        sets.append("cor=%s"); vals.append(pr["acc"])
    if sets: q(f"UPDATE usuarios SET {', '.join(sets)} WHERE id=%s", (*vals, uid))
    return reply(state(uid))


@app.post("/api/password")
@auth
def password(uid):
    s = str(body().get("senha", ""))
    if not senha_ok(s): raise Erro("Use 8 caracteres ou mais, com letras e números.")
    q("UPDATE usuarios SET senha_hash=%s WHERE id=%s", (generate_password_hash(s), uid))
    return reply({"ok": True})


# ---------- Empréstimos (14 dias, 1 renovação de 7 dias, limite de 5) ----------
@app.post("/api/loans")
@auth
def emprestar(uid):
    bid = num(body().get("book_id"))
    livro = q("SELECT exemplares FROM livros WHERE id=%s FOR UPDATE", (bid,), True)  # trava contra corrida
    if not livro: raise Erro("Livro não encontrado.", 404)
    ativos = q("SELECT livro_id FROM emprestimos WHERE usuario_id=%s AND devolucao IS NULL", (uid,))
    if len(ativos) >= 5: raise Erro("Limite de 5 empréstimos ativos.")
    if any(a["livro_id"] == bid for a in ativos): raise Erro("Você já está com este livro.")
    em_uso = q("SELECT COUNT(*) AS n FROM emprestimos WHERE livro_id=%s AND devolucao IS NULL", (bid,), True)["n"]
    if em_uso >= livro["exemplares"]: raise Erro("Sem exemplares no momento.")
    q("INSERT INTO emprestimos(usuario_id,livro_id,prazo) VALUES(%s,%s,now()+interval '14 days')", (uid, bid))
    return reply(state(uid))


@app.post("/api/loans/<int:lid>/return")
@auth
def devolver(uid, lid):
    if not q("UPDATE emprestimos SET devolucao=now() WHERE id=%s AND usuario_id=%s AND devolucao IS NULL RETURNING id", (lid, uid), True):
        raise Erro("Empréstimo não encontrado.", 404)
    return reply(state(uid))


@app.post("/api/loans/<int:lid>/renew")
@auth
def renovar(uid, lid):
    if not q("""UPDATE emprestimos SET prazo=prazo+interval '7 days', renovado=TRUE
                WHERE id=%s AND usuario_id=%s AND devolucao IS NULL AND NOT renovado AND prazo>now() RETURNING id""", (lid, uid), True):
        raise Erro("Não foi possível renovar: o prazo venceu ou o livro já foi renovado.")
    return reply(state(uid))


# ---------- Favoritos e visualizações (alimentam as recomendações) ----------
@app.post("/api/favorites/<int:bid>")
@auth
def favoritar(uid, bid):
    q("""WITH d AS (DELETE FROM favoritos WHERE usuario_id=%s AND livro_id=%s RETURNING 1)
         INSERT INTO favoritos SELECT %s,%s WHERE NOT EXISTS (SELECT 1 FROM d)""", (uid, bid, uid, bid))
    return reply(state(uid))


@app.post("/api/views/<int:bid>")
@auth
def visualizar(uid, bid):
    q("""INSERT INTO visualizacoes VALUES(%s,%s,1) ON CONFLICT (usuario_id,livro_id)
         DO UPDATE SET qtd=visualizacoes.qtd+1""", (uid, bid))
    return "", 204


# ---------- Assistente virtual ----------
IGNORA = {"livro", "livros", "quero", "sobre", "algum", "alguma", "preciso", "procuro", "tem", "tenho", "busca",
          "buscar", "encontrar", "gostaria", "mostre", "qual", "quais", "você", "voce", "para", "com"}


def tempo(s):
    s = abs(int(s))
    return f"{s // 86400}d {s % 86400 // 3600}h"


@app.post("/api/chat")
@auth
def chat(uid):
    t = str(body().get("msg", "")).strip()[:300].lower()
    if not t: raise Erro("Escreva uma mensagem.")
    r = lambda s: reply({"reply": s})

    if re.match(r"(oi|ol[aá]|bom dia|boa tarde|boa noite)\b", t):
        nome = q("SELECT nome FROM usuarios WHERE id=%s", (uid,), True)["nome"].split()[0]
        return r(f"Olá, {nome}! Posso buscar livros, mostrar seus prazos e fazer indicações. O que você precisa?")
    if re.search(r"como.*(emprest|pegar)|emprestar", t):
        return r('Abra um livro no Acervo e clique em "Emprestar". O prazo é de 14 dias, com uma renovação de 7 dias. O limite é de 5 livros por vez.')
    if re.search(r"como.*devol", t):
        return r('No Dashboard, ache o livro em "Empréstimos e prazos" e clique em "Devolver". Entregue também o exemplar físico no balcão.')
    if re.search(r"hor[aá]rio|aberta|funciona", t):
        return r("A biblioteca funciona de segunda a sexta, das 8h às 20h, e aos sábados, das 8h às 12h.")
    if re.search(r"site|fonte|artigo|confi[aá]v", t):
        return r('Veja a aba "Sites de estudo" no Acervo: SciELO, Periódicos CAPES, BDTD, Domínio Público, Khan Academy e Google Acadêmico.')
    if re.search(r"prazo|devol|vence|atras", t):
        rows = q("""SELECT l.titulo, e.prazo < now() AS atraso, EXTRACT(EPOCH FROM (e.prazo - now()))::bigint AS s
                    FROM emprestimos e JOIN livros l ON l.id = e.livro_id
                    WHERE e.usuario_id=%s AND e.devolucao IS NULL ORDER BY e.prazo""", (uid,))
        if not rows: return r("Você não tem empréstimos ativos.")
        return r("Seus prazos: " + "; ".join(f"{x['titulo']} ({tempo(x['s'])} {'de atraso' if x['atraso'] else 'restantes'})" for x in rows) + ".")
    if re.search(r"favorit", t):
        rows = q("SELECT l.titulo FROM favoritos f JOIN livros l ON l.id=f.livro_id WHERE f.usuario_id=%s", (uid,))
        return r("Seus favoritos: " + "; ".join(x["titulo"] for x in rows) + "." if rows else "Você ainda não favoritou nenhum livro.")
    if re.search(r"recomend|sugest|indic", t):
        rc = state(uid)["recs"][:3]
        nomes = {x["id"]: x["titulo"] for x in q("SELECT id,titulo FROM livros WHERE id=ANY(%s)", ([x["id"] for x in rc],))}
        return r("Para você: " + "; ".join(f"{nomes[x['id']]} ({x['why'][0].lower() + x['why'][1:]})" for x in rc) + ".")

    palavras = [w for w in re.findall(r"\w+", t) if len(w) > 3 and w not in IGNORA][:5]
    if palavras:  # busca no acervo (parametrizada)
        filtro = " OR ".join(["(l.titulo||' '||l.autor||' '||l.genero||' '||l.editora||' '||l.topicos) ILIKE %s"] * len(palavras))
        rows = q(f"""SELECT l.titulo, l.autor, l.exemplares - (SELECT COUNT(*) FROM emprestimos e
                     WHERE e.livro_id=l.id AND e.devolucao IS NULL) AS n FROM livros l WHERE {filtro} LIMIT 4""",
                 tuple(f"%{w}%" for w in palavras))
        if rows:
            return r("Encontrei: " + "; ".join(f"{x['titulo']} ({x['autor']}, {'disponível' if x['n'] > 0 else 'indisponível'})" for x in rows) + ".")
    return r("Não achei isso no acervo. Posso ajudar com busca de livros, prazos de devolução, indicações, como emprestar e horários.")
    def admin(f):
    @wraps(f)
    @auth
    def w(uid, *a, **k):
        if q("SELECT papel FROM usuarios WHERE id=%s", (uid,), True)["papel"] != "admin":
            raise Erro("Acesso restrito.", 403)
        return f(*a, **k)
    return w


@app.get("/api/admin")
@admin
def painel():
    return jsonify(q("""SELECT e.id, u.nome, u.email, l.titulo, e.prazo < now() AS atraso,
        to_char(e.prazo, 'DD/MM/YYYY') AS prazo FROM emprestimos e
        JOIN usuarios u ON u.id=e.usuario_id JOIN livros l ON l.id=e.livro_id
        WHERE e.devolucao IS NULL ORDER BY e.prazo"""))


@app.post("/api/admin/loans/<int:lid>/return")
@admin
def baixa(lid):
    q("UPDATE emprestimos SET devolucao=now() WHERE id=%s AND devolucao IS NULL", (lid,))
    return jsonify(ok=True)


@app.post("/api/admin/books")
@admin
def novo_livro():
    d = body()
    titulo, autor, link = (str(d.get(k) or "").strip() for k in ("titulo", "autor", "link"))
    if not titulo or not autor or d.get("genero") not in GENEROS:
        raise Erro("Preencha título, autor e assunto.")
    if link and not link.startswith("https://"):
        raise Erro("O link deve começar com https://")
    q("""INSERT INTO livros (id,titulo,autor,editora,genero,ano,exemplares,link)
         SELECT COALESCE(MAX(id),0)+1,%s,%s,%s,%s,%s,%s,%s FROM livros""",
      (titulo, autor, str(d.get("editora") or "").strip(), d["genero"],
       num(d.get("ano")), max(1, num(d.get("exemplares"))), link or None))
    return jsonify(ok=True)
