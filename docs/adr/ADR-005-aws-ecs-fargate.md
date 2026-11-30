# ADR-005 — AWS ECS Fargate como Plataforma de Execução

**Status:** Aceito  
**Data:** 2026-11-30

---

## Contexto

O FinOffer precisa de uma plataforma de execução de containers na AWS que seja gerenciada, escalável e com custo controlado para o ambiente de desenvolvimento.

## Decisão

Adotar **Amazon ECS com AWS Fargate** para execução dos containers da aplicação principal e do worker assíncrono.

Configuração de suporte:
- **ECR** para armazenamento de imagens Docker
- **RDS for PostgreSQL** para banco de dados
- **SQS** para fila de mensagens
- **Secrets Manager** para segredos
- **CloudWatch** para observabilidade

## Alternativas Consideradas

| Alternativa | Prós | Contras | Decisão |
|---|---|---|---|
| ECS Fargate | Sem gestão de servidores, integração AWS nativa, custo proporcional ao uso | Custo por tarefa pode ser alto se sempre ligado | **Escolhido** |
| ECS EC2 | Mais controle, custo menor em alta carga | Gestão de instâncias EC2, patching | Rejeitado para MVP |
| AWS Lambda | Serverless, custo por invocação | Cold start, limites de timeout para worker, complexidade de packaging Python | Rejeitado |
| EKS (Kubernetes) | Flexibilidade máxima | Complexidade operacional excessiva para MVP | Rejeitado |
| App Runner | Simplicidade máxima | Menos controle de rede e integração com SQS | Rejeitado |

## Consequências Positivas

- Sem gestão de servidores (serverless containers)
- Escala automaticamente com base em CPU/memória
- Integração nativa com IAM, Secrets Manager, CloudWatch
- Custo proporcional ao tempo de execução das tasks
- Pipeline de deploy bem documentado (ECR → ECS)

## Consequências Negativas

- Custo pode ser maior que EC2 em cargas contínuas de baixa intensidade
- Cold start de containers ao escalar (mitigado por mínimo de 1 task sempre ativa)
- Necessita VPC configurada corretamente

## Configuração de Custo para MVP

Ambiente de desenvolvimento:
- App: 1 task mínima · 0.25 vCPU · 512 MB
- Worker: 1 task mínima · 0.25 vCPU · 512 MB
- RDS: `db.t3.micro`

Custo estimado de desenvolvimento: revisar mensalmente.

## Referências

- [ARCHITECTURE.md](../ARCHITECTURE.md) — Seção 6
- NFR-10 (controle de custos)
