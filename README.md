# Coletor RPA + API

Robô **RPA em Python + Selenium** que percorre um catálogo web, extrai os dados de cada produto e os publica numa **API FastAPI** com Postgres, histórico de preços e registro de cada execução. Tudo sobe com um `docker compose up`, inclusive o navegador (Selenium Grid com noVNC para assistir o robô trabalhando).

> A fonte é [books.toscrape.com](https://books.toscrape.com), um site **feito para treino de scraping**. Preços e notas de lá são fictícios.

```mermaid
flowchart LR
    subgraph compose["docker compose"]
        direction LR
        rpa["rpa<br/>robô Selenium<br/>(roda e sai)"]
        runner["rpa-runner<br/>python -m rpa serve<br/>:9000 (profile runner)"]
        selenium["selenium<br/>standalone-chrome<br/>:4444 · noVNC :7900"]
        api["api<br/>FastAPI + Alembic<br/>:8000"]
        db[("db<br/>postgres:16")]
    end
    site(["books.toscrape.com"])
    painel(["painel-robos<br/>(orquestrador)"])

    rpa -- "WebDriver remoto" --> selenium
    runner -- "WebDriver remoto" --> selenium
    selenium -- "HTTPS" --> site
    rpa -- "POST /runs · /ingest/books<br/>X-API-Key, retry + backoff" --> api
    runner -- "idem" --> api
    painel -- "POST /jobs · GET /jobs/{id}" --> runner
    api -- "SQLAlchemy 2" --> db
```

## O robô em ação

O GIF abaixo foi montado com os screenshots que o **próprio robô** salvou durante uma coleta real (modo `RPA_RECORD_DIR`). Em vermelho, os elementos que ele leu em cada página.

![Robô navegando por categorias e páginas de detalhe](docs/rpa.gif)

Saída real de uma coleta com `MAX_PAGES=4`: log estruturado em JSON, aqui formatado em colunas por `scripts/render_terminal.py`.

![Log da primeira execução](docs/rpa-run.svg)

Rodando de novo, nada é duplicado: os 63 livros voltam como `unchanged`.

![Log da segunda execução](docs/rpa-rerun.svg)

## O que faz

- **Robô (`rpa/`)**: abre a home, lista as 50 categorias, percorre a paginação de cada uma e abre o detalhe de cada livro. Extrai título, preço (`Decimal`), disponibilidade e estoque (`int`), nota de 1 a 5, categoria, UPC, descrição e URL da imagem. Envia lotes para a API e registra a execução (`run`) com as contagens de novos, alterados e inalterados.
- **API (`api/`)**: recebe os lotes com **upsert idempotente por UPC**, guarda o **histórico de preço** (só quando o preço muda) e oferece busca com filtros, detalhe com histórico, categorias e indicadores.
- **Runner HTTP**: `python -m rpa serve` expõe o robô para ser disparado e acompanhado por outro sistema (job em background, progresso e últimas 200 linhas de log).

## Imagens da API

`GET /books` executado no Swagger (`/docs`), com filtro de categoria e a resposta real do servidor:

![Swagger com GET /books e resposta real](docs/swagger.png)

`GET /stats` depois das duas execuções acima:

![Resposta de GET /stats](docs/stats.png)

<details>
<summary>Visão geral do Swagger</summary>

![Swagger: visão geral](docs/swagger-overview.png)

</details>

> Todas as imagens são geradas por execução real: `scripts/screenshots.py` (Playwright + Pillow) e `scripts/render_terminal.py` (`rich`). O workflow **Screenshots** (`workflow_dispatch`) refaz tudo com o compose e publica as imagens como artifact.

## Como rodar

### Com Docker (recomendado)

```bash
cp .env.example .env                         # ajuste API_KEY e a senha do banco
docker compose up -d --build --wait db api selenium
docker compose run --rm rpa                  # uma coleta (MAX_PAGES do .env) e sai
curl -s localhost:8000/stats
```

- Swagger: <http://localhost:8000/docs>
- Assistir o robô navegando: <http://localhost:7900> (noVNC, sem senha), com `HEADLESS=false`.
- Coleta completa (cerca de 1000 livros): `docker compose run --rm -e MAX_PAGES=0 rpa`.
- Runner HTTP: `docker compose --profile runner up -d rpa-runner` (porta 9000).

### Local, sem Docker

Requer Python 3.12+ e Chrome (o Selenium Manager baixa o Chrome e o chromedriver se não encontrar).

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q

export DATABASE_URL=sqlite:///./coletor.db API_KEY=dev-key
alembic upgrade head
uvicorn api.main:app --reload &

API_URL=http://localhost:8000 MAX_PAGES=2 python -m rpa run
```

### Configuração do robô (variáveis de ambiente)

| Variável | Padrão | Descrição |
|---|---|---|
| `API_URL` | `http://localhost:8000` | Endereço da API |
| `API_KEY` | `dev-key` | Enviada no header `X-API-Key` |
| `SELENIUM_URL` | vazio | Selenium remoto (ex.: `http://selenium:4444`). Vazio = Chrome local via Selenium Manager |
| `MAX_PAGES` | vazio | Páginas de listagem **no total**; `0` ou vazio = todas |
| `BATCH_SIZE` | `50` | Livros por lote enviado à API |
| `HEADLESS` | `true` | Chrome sem janela |
| `RPA_RECORD_DIR` | vazio | Se definido, salva um screenshot por página visitada |
| `CHROME_BINARY` | vazio | Caminho de um Chrome/Chromium específico (dev local) |

## Endpoints

Leitura é aberta; escrita exige `X-API-Key`. Erros sempre no formato `{"error": {"code", "message", "details"}}`.

| Método e rota | Descrição |
|---|---|
| `GET /health` | Saúde da API **e do banco** (`503` se o banco cair) |
| `POST /ingest/books` (chave) | Lote de livros, upsert por UPC; devolve `new`/`updated`/`unchanged` |
| `POST /runs` (chave) | Abre uma execução |
| `PATCH /runs/{id}` (chave) | Atualiza contadores ou finaliza (`success`/`failed`, com `error`) |
| `GET /runs` | Execuções, mais recentes primeiro |
| `GET /books` | Filtros `categoria`, `preco_min`, `preco_max`, `nota_min`, `em_estoque`, `busca`; paginação `page`/`page_size` com `total` |
| `GET /books/{upc}` | Detalhe com `price_history` |
| `GET /categories` | Categorias com contagem e preço médio |
| `GET /stats` | Totais, preços, distribuição de notas, top 5 categorias e último run |

```bash
# livros de Mystery com nota >= 4 e em estoque, 5 por página
curl -s 'localhost:8000/books?categoria=mystery&nota_min=4&em_estoque=true&page_size=5'

# detalhe com histórico de preço
curl -s localhost:8000/books/a22124811bfa8350

# ingestão manual (o robô faz isso em lotes)
curl -s -X POST localhost:8000/ingest/books \
  -H 'X-API-Key: dev-key' -H 'content-type: application/json' \
  -d '{"books":[{"upc":"x1","title":"Teste","price":"10.50","availability":"In stock (3 available)",
       "stock":3,"rating":4,"category":"Travel"}]}'
# {"received":1,"new":1,"updated":0,"unchanged":0}

# sem chave
curl -s -X POST localhost:8000/runs
# {"error":{"code":"unauthorized","message":"API key ausente ou inválida (header X-API-Key).","details":null}}
```

### Runner HTTP (contrato estável, usado pelo painel-robos)

```bash
curl -s -X POST localhost:9000/jobs -H 'content-type: application/json' -d '{"params": {"max_pages": 1}}'
# 202 {"job_id":"9f1c...","status":"queued"}      (409 se já houver um job rodando)

curl -s localhost:9000/jobs/9f1c...
# {"job_id":"9f1c...","status":"running","started_at":"...","finished_at":null,
#  "items_collected":12,"progress":0.6,"logs":["{...json...}", ...],"error":null}

curl -s localhost:9000/health   # {"status":"ok"}
```

`status` passa por `queued → running → success | failed`; `logs` traz as últimas 200 linhas do log do robô.

## Decisões técnicas

- **Parser separado da navegação.** `rpa/parser.py` tem só funções puras sobre HTML, testadas com páginas **reais** salvas em `tests/fixtures/`. Os Page Objects (`rpa/pages.py`) só abrem a página, esperam o elemento certo (`WebDriverWait`, nada de `sleep`) e entregam o HTML ao parser. Quando o layout do site mudar, o teste do parser quebra antes do robô em produção.
- **Idempotência por hash de conteúdo.** Cada livro recebe um SHA-256 do conteúdo canônico (preço normalizado, chaves ordenadas). UPC novo é `new`; hash diferente é `updated`; hash igual é `unchanged` e não gera escrita. Reprocessar um lote, ou a coleta inteira, é seguro. O `UNIQUE(upc)` é a última barreira contra duplicatas em escrita concorrente (vira `409`, que o robô repete).
- **Histórico de preço só na mudança.** `price_history` ganha uma linha na criação e quando o preço muda, com o `run_id` que observou a mudança. Mudar só a descrição conta como `updated`, sem poluir o histórico.
- **Camadas na API.** `routers` (HTTP e validação) → `services` (regras) → `repositories` (SQLAlchemy). Os services não conhecem HTTP e os repositórios não conhecem regra de negócio. Erros de domínio (`NotFound`, `Conflict`...) viram respostas padronizadas num único lugar (`api/errors.py`).
- **Retry com backoff exponencial e jitter** no cliente do robô: repete falhas de rede, `5xx` e `429` (`0,5 s · 2^n` + jitter), mas **não** repete `401` ou `422`, porque repetir não resolveria. Um livro com HTML inesperado é registrado no log e pulado; a coleta continua.
- **Run sempre fechado.** Mesmo se o navegador ou a API caírem no meio, o robô tenta um `PATCH /runs/{id}` com `status=failed` e a mensagem de erro, e sai com código 1 (o compose e o CI enxergam a falha).
- **Runner com 1 job por vez.** Navegador é recurso caro e o Selenium standalone tem uma sessão; um segundo `POST /jobs` recebe `409` em vez de entrar numa fila invisível. Os logs do job são capturados por um handler com `deque(maxlen=200)`.
- **Containers.** Dockerfiles multi-stage (venv no primeiro estágio), usuário não-root, `exec` no entrypoint para o uvicorn receber sinais, `alembic upgrade head` antes de subir a API e `depends_on: condition: service_healthy` em toda a cadeia (`db` → `api` → `rpa`, `selenium` → `rpa`).
- **Dinheiro é `Decimal`** do parser ao banco (`NUMERIC(10,2)`); só vira número no JSON de saída.
- **Log estruturado em JSON**, uma linha por evento, pronto para Loki, ELK ou CloudWatch.

## Estrutura

| Caminho | Responsabilidade |
|---|---|
| `rpa/parser.py` | Extração pura sobre HTML (categorias, listagem, detalhe) |
| `rpa/pages.py` | Page Objects (Selenium) e gravação de screenshots |
| `rpa/robot.py` | Orquestração: categorias → páginas → detalhe → lotes |
| `rpa/client.py` | Cliente da API com retry e backoff |
| `rpa/runner.py` | Runner HTTP (`/jobs`) |
| `api/routers/` · `api/services/` · `api/repositories/` | Camadas da API |
| `api/models.py` · `migrations/` | Modelos SQLAlchemy e migration Alembic versionada |
| `scripts/` | Geração das imagens do README |

## Testes

```bash
pytest -q                                                             # SQLite
DATABASE_URL=postgresql+psycopg://user:senha@localhost/coletor_test pytest -q   # Postgres
```

![pytest](docs/pytest.svg)

- **API**: ingestão idempotente (2 envios não duplicam), classificação `new`/`updated`/`unchanged`, histórico de preço, filtros, paginação, auth, CORS, stats e erros padronizados.
- **Migration**: `alembic upgrade head` gera exatamente o esquema dos modelos e o `downgrade` desfaz.
- **Parser**: páginas reais de books.toscrape.com em `tests/fixtures/`.
- **Robô ponta a ponta sem navegador**: um WebDriver falso serve as fixtures, e os lotes vão para a API de verdade; inclui a falha que marca o run como `failed`.
- **Cliente**: backoff exponencial, erros que não devem ser repetidos e esgotamento de tentativas.
- **Runner**: ciclo de vida do job, `409` com job em andamento, limite de 200 linhas de log e job com falha.

No CI (GitHub Actions), o job `test` roda a suíte contra SQLite **e** contra um Postgres de serviço; o job `compose-smoke` sobe `db`, `api` e `selenium`, roda o robô com `MAX_PAGES=1` e confere em `/stats` que há livros.

## Limitações e próximos passos

- Os jobs do runner ficam em memória: reiniciar o container perde o histórico (os runs continuam na API). Para vários robôs, o próximo passo é uma fila (Redis/RQ ou Celery) e um Selenium Grid com mais nós.
- A coleta é sequencial. Dá para paralelizar por categoria com várias sessões do Grid, respeitando um limite de taxa para não sobrecarregar o site.
- Não há agendamento embutido; em produção, um cron, um Kubernetes CronJob ou o próprio painel dispara o `rpa`.

## Licença

MIT
