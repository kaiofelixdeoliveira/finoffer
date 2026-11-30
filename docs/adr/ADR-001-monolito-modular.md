# ADR-001 — Monólito Modular com Worker Assíncrono como Estilo Arquitetural Inicial

**Status:** Aceito  
**Data:** 2026-11-30

---

## Contexto

O FinOffer está em fase inicial. É necessário escolher um estilo arquitetural que permita desenvolvimento rápido, demonstração de conceitos de sistemas distribuídos e evolução incremental sem complexidade operacional prematura.

## Decisão

Adotar **monólito modular** para a aplicação principal, com um **worker assíncrono separado** para processamento de propostas.

A aplicação principal expõe uma API REST (FastAPI). O worker consome mensagens do SQS e processa propostas de forma independente.

## Alternativas Consideradas

| Alternativa | Motivo de Rejeição |
|---|---|
| Microsserviços desde o início | Complexidade operacional prematura; sem justificativa de escala ou ownership de dados; aumenta tempo de setup sem benefício claro no MVP |
| Monólito simples (sem módulos) | Não demonstra conceitos de modularidade e limites de domínio; dificulta evolução futura |
| Event-driven puro | Complexidade de rastreabilidade e debugging desnecessária neste estágio |

## Consequências Positivas

- Desenvolvimento mais rápido no MVP
- Menor complexidade operacional (menos serviços para orquestrar)
- Demonstra modularidade e limites de domínio sem overhead de rede entre serviços
- Facilita refatoração e extração futura de módulos
- Reduz custo de infraestrutura inicial

## Consequências Negativas

- Escala da aplicação como um todo (não por módulo)
- Risco de acoplamento indevido entre módulos se limites não forem respeitados
- Necessita disciplina de código para manter módulos isolados

## Trade-offs

O monólito modular é uma escolha deliberada de simplicidade. Os módulos são projetados com interfaces bem definidas para facilitar extração futura. A separação do worker em um processo independente demonstra o padrão de processamento assíncrono sem microsserviços.

## Critérios para Revisão

Revisar esta decisão quando houver justificativa baseada em: escalabilidade independente, ownership de dados distintos, isolamento operacional, deploy independente, limites de domínio evidentes ou requisitos de confiabilidade específicos.

Ver [RFC-001](../rfc/RFC-001-extracao-microsservicos.md) para os critérios de extração.

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 1
- [RFC-001](../rfc/RFC-001-extracao-microsservicos.md)
