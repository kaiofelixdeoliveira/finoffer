# Configuração do Ambiente

## Pré-requisitos

- Python 3.12+
- Docker + Docker Compose
- `uv` (gerenciador de pacotes)
- `make`

## Instalação

```bash
# 1. Clone o repositório
git clone https://github.com/kaiofelixdeoliveira/finoffer.git
cd finoffer

# 2. Instale as dependências (incluindo dev)
make install-dev

# 3. Configure as variáveis de ambiente
cp .env.example .env
# edite .env com suas configurações locais
```

## Variáveis de ambiente

Nunca commite o `.env`. As variáveis principais estão documentadas em `.env.example`.

| Variável | Descrição |
|----------|-----------|
| `DATABASE_URL` | URL async do PostgreSQL (`postgresql+asyncpg://...`) |
| `DATABASE_URL_SYNC` | URL sync para Alembic (`postgresql+psycopg2://...`) |
| `REDIS_URL` | URL do Redis |
| `SQS_QUEUE_URL` | URL da fila SQS (opcional no dev local) |
| `OTEL_ENABLED` | Habilitar OpenTelemetry (`false` por padrão) |

## Subir banco e Redis localmente

```bash
make docker-up
```

Isso sobe PostgreSQL 16 e Redis 7 via Docker Compose.

## Executar migrations

```bash
make migrate
```

> **Atenção:** Alembic usa `DATABASE_URL_SYNC` (psycopg2), nunca o URL asyncpg.

## Rodar a API

```bash
make run
# API disponível em http://localhost:8000
# Docs em http://localhost:8000/docs
```

## Rodar o worker

```bash
make run-worker
```

## Testes

```bash
# Testes unitários (sem banco)
make test

# Testes de integração (requer make docker-up)
make test-integration

# Com cobertura
make test-cov
```

## Qualidade de código

```bash
make lint       # ruff check
make typecheck  # mypy strict
make check      # lint + typecheck em sequência
make format     # ruff format + fix auto
```

## Pitfalls conhecidos

- Usar `postgresql+asyncpg://` no Alembic quebra as migrations — use sempre o URL psycopg2.
- Testes de integração falham silenciosamente se o `make docker-up` não estiver rodando.
- `tenant_id` não pode vir do request body — apenas de `get_tenant_id()` em `src/finoffer/dependencies.py`.
