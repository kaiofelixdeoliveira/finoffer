---
id: 7
type: story
title: "Qualidade contínua e métricas por tenant"
parent: epic-ai-assistant
covers: ["R7"]
after: [2, 6]
hitl: false
risk: medium
refined: true
---

# AIA-07 — Qualidade contínua e métricas por tenant

## Description

Reaproveita a observabilidade do R8 (`shared/metrics.py`, OpenTelemetry) para medir o assistente por tenant: chamadas ao LLM por resultado, tokens (entrada/saída), latência, custo estimado e sessões. Adiciona um portão de qualidade que compara o relatório do harness (AIA-02) com limiares injetados.

## Requirements

1. Métricas `finoffer.assistant.*` com rótulos apenas `tenant_id`, `model`, `outcome`, `direction`; nenhum conteúdo de prompt, resposta ou dado do cliente (C-PII).
2. Custo calculado com tarifas injetadas (`TokenPricing`); sem tabela de preços embutida, pois o modelo depende do ADR de seleção (AIA-03).
3. `quality_gate.evaluate(report, thresholds)`: falha se qualquer métrica violar o limiar ou estiver ausente. Os limiares vêm do ADR (AIA-03), não são inventados aqui.
4. Com telemetria desligada, gravar é no-op.

## Integração pendente (depende de outras threads)

- AIA-02: mapear o relatório real do harness para os nomes de métrica do portão e rodar o gate em CI com o mock.
- AIA-06: chamar `record_llm_call` e `record_session` no fluxo do chat, sem passar texto.
- AIA-03: registrar tarifas e limiares aceitos.

## Constraints

C-PII, C-TENANT (tenant só de `get_tenant_id()`), C-NOPROVIDER, sem AWS.
