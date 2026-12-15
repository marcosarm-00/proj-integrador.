-- Bibliotheke · PostgreSQL (Neon, Supabase, etc.). Rode uma vez no editor SQL do provedor.
CREATE TABLE IF NOT EXISTS usuarios (
  id SERIAL PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  senha_hash TEXT NOT NULL,
  nome TEXT NOT NULL,
  instituicao TEXT DEFAULT '', curso TEXT DEFAULT '', matricula TEXT DEFAULT '', semestre TEXT DEFAULT '',
  interesses TEXT[] DEFAULT '{}',
  tema TEXT DEFAULT 'light', cor TEXT DEFAULT '#f5c542',
  tentativas INT DEFAULT 0, bloqueado_ate TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS livros (
  id INT PRIMARY KEY, titulo TEXT NOT NULL, autor TEXT NOT NULL, editora TEXT, genero TEXT NOT NULL,
  ano INT, exemplares INT DEFAULT 1, popularidade INT DEFAULT 0, resumo TEXT, topicos TEXT
);
CREATE TABLE IF NOT EXISTS emprestimos (
  id SERIAL PRIMARY KEY,
  usuario_id INT REFERENCES usuarios(id) ON DELETE CASCADE,
  livro_id INT REFERENCES livros(id),
  retirada TIMESTAMPTZ DEFAULT now(), prazo TIMESTAMPTZ NOT NULL,
  devolucao TIMESTAMPTZ, renovado BOOLEAN DEFAULT FALSE
);
CREATE UNIQUE INDEX IF NOT EXISTS um_emprestimo_ativo ON emprestimos(usuario_id, livro_id) WHERE devolucao IS NULL;
CREATE TABLE IF NOT EXISTS favoritos (
  usuario_id INT REFERENCES usuarios(id) ON DELETE CASCADE, livro_id INT REFERENCES livros(id),
  PRIMARY KEY (usuario_id, livro_id)
);
CREATE TABLE IF NOT EXISTS visualizacoes (
  usuario_id INT REFERENCES usuarios(id) ON DELETE CASCADE, livro_id INT REFERENCES livros(id),
  qtd INT DEFAULT 1, PRIMARY KEY (usuario_id, livro_id)
);

-- Acervo inicial
INSERT INTO livros (id,titulo,autor,editora,genero,ano,exemplares,popularidade,resumo,topicos) VALUES
(1,'Dom Casmurro','Machado de Assis','Penguin-Companhia','Literatura',1899,3,95,'Bentinho narra a dúvida sobre a fidelidade de Capitu, em um clássico do Realismo brasileiro.','Narrador não confiável;Realismo;Ciúme'),
(2,'Memórias Póstumas de Brás Cubas','Machado de Assis','Penguin-Companhia','Literatura',1881,2,80,'Um defunto autor conta a própria vida com ironia e humor ácido.','Ironia;Sátira social;Realismo'),
(3,'Vidas Secas','Graciliano Ramos','Record','Literatura',1938,4,85,'A luta de uma família de retirantes no sertão nordestino.','Regionalismo;Seca;Desigualdade'),
(4,'Grande Sertão: Veredas','Guimarães Rosa','Nova Fronteira','Literatura',1956,2,60,'Riobaldo relata sua vida de jagunço e o pacto com o diabo.','Linguagem inventiva;Sertão;Amor'),
(5,'Sapiens','Yuval Noah Harari','L&PM','História',2011,5,98,'Uma história da humanidade, da Revolução Cognitiva aos dias atuais.','Revolução Agrícola;Mitos coletivos;Ciência'),
(6,'Casa-Grande & Senzala','Gilberto Freyre','Global','História',1933,2,55,'Estudo clássico sobre a formação da sociedade brasileira, escrito por um pernambucano.','Formação social;Nordeste;Miscigenação'),
(7,'Cálculo, Vol. 1','James Stewart','Cengage','Exatas',2016,6,70,'Limites, derivadas e integrais com exercícios graduais.','Limites;Derivadas;Integrais'),
(8,'Curso de Física Básica, Vol. 1','H. Moysés Nussenzveig','Blucher','Exatas',2013,4,65,'Mecânica explicada com rigor e clareza para a graduação.','Leis de Newton;Energia;Gravitação'),
(9,'Algoritmos: Teoria e Prática','Thomas Cormen','GEN LTC','Tecnologia',2012,3,88,'A referência sobre estruturas de dados e análise de algoritmos.','Ordenação;Grafos;Complexidade'),
(10,'Código Limpo','Robert C. Martin','Alta Books','Tecnologia',2009,4,90,'Práticas para escrever software legível e fácil de manter.','Nomes claros;Funções pequenas;Testes'),
(11,'Python Fluente','Luciano Ramalho','Novatec','Tecnologia',2023,3,86,'Python idiomático: estruturas de dados, funções e programação orientada a objetos.','Estruturas de dados;Iteradores;Async'),
(12,'Pedagogia do Oprimido','Paulo Freire','Paz e Terra','Educação',1968,4,92,'Obra central do educador pernambucano sobre educação libertadora.','Educação popular;Diálogo;Consciência crítica'),
(13,'Metodologia do Trabalho Científico','Antônio Joaquim Severino','Cortez','Educação',2016,5,75,'Guia para fichamentos, resumos, artigos e monografias.','ABNT;Pesquisa;Redação acadêmica'),
(14,'A Riqueza das Nações','Adam Smith','Martins Fontes','Economia',1776,2,50,'Fundamentos da economia clássica: divisão do trabalho e livre mercado.','Divisão do trabalho;Mercado;Valor'),
(15,'O Mundo de Sofia','Jostein Gaarder','Companhia das Letras','Filosofia',1991,3,89,'Um romance que apresenta a história da filosofia ocidental.','Filosofia grega;Iluminismo;Ética'),
(16,'A Origem das Espécies','Charles Darwin','Martin Claret','Biologia',1859,2,72,'A teoria da evolução por seleção natural.','Seleção natural;Adaptação;Evolução')
ON CONFLICT (id) DO NOTHING;
