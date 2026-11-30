# ADR-004 — Python + FastAPI como Stack Principal da Aplicação

**Status:** Aceito  
**Data:** 2026-11-30

---

## Contexto

É necessário escolher a linguagem e o framework para a aplicação principal do FinOffer, considerando os requisitos de integração com bibliotecas de IA (LangGraph, scikit-learn) e a meta de P95 ≤ 200 ms para consultas de oferta.

## Decisão

Adotar **Python 3.12+** com **FastAPI** como stack principal.

Componentes adicionais:
- **Pydantic v2** — validação de schemas e contratos de API
- **SQLAlchemy 2.x** — ORM com suporte a async
- **Alembic** — migrações de banco
- **Pytest** — testes automatizados
- **OpenTelemetry SDK for Python** — instrumentação

## Alternativas Consideradas

| Alternativa | Prós | Contras | Decisão |
|---|---|---|---|
| Python + FastAPI | Ecossistema de IA nativo, async nativo, alta adoção | GIL limita CPU-bound parallelism | **Escolhido** |
| Python + Django | ORM maduro, admin | Overhead desnecessário para API-first | Rejeitado |
| Go + Gin | Alto desempenho, baixo footprint | Ecossistema de IA limitado; LangGraph não disponível | Rejeitado |
| Java + Spring Boot | Maturidade, ecossistema | Curva de aprendizado, integração com bibliotecas de IA mais complexa | Rejeitado |

## Consequências Positivas

- Integração nativa com LangGraph, scikit-learn, bibliotecas de embedding
- FastAPI tem excelente desempenho para APIs REST (async ASGI)
- Tipagem estática com Pydantic reduz erros em runtime
- Ecossistema rico para engenharia de IA

## Consequências Negativas

- GIL limita paralelismo CPU-bound (mitigado por async para I/O-bound)
- Consumo de memória maior que Go
- Performance de CPU inferior a linguagens compiladas

## Trade-offs

Para o FinOffer, o gargalo esperado é I/O (banco de dados, SQS, chamadas de LLM) — não CPU. FastAPI com async/await é adequado para essa carga. A integração nativa com LangGraph e scikit-learn é um benefício decisivo.

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 6
- NFR-01 (P95 ≤ 200 ms)
