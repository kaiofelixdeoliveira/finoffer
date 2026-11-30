# FinOffer — Contexto do Projeto

## Identificação

| Campo | Valor |
|---|---|
| Nome | FinOffer |
| Tipo | MVP de plataforma financeira fictícia |
| Status | Início do projeto — arquitetura em definição |
| Objetivo estratégico | Laboratório prático: arquitetura de software, sistemas distribuídos, AWS, engenharia de plataforma e engenharia de IA |
| Público-alvo do projeto | Desenvolvedor buscando experiência para posições Staff Software Engineer / Especialista |

## Visão do Produto

O FinOffer simula a disponibilização de ofertas de produtos financeiros personalizadas para clientes de uma instituição financeira. A plataforma permite que clientes consultem produtos, recebam recomendações, verifiquem elegibilidade e solicitem propostas.

O sistema utiliza dados sintéticos e regras de negócio simuladas. **Não está conectado a sistemas bancários reais e não utiliza dados pessoais ou financeiros reais.**

O objetivo principal não é construir um produto comercial completo, mas um MVP tecnicamente consistente que demonstre decisões arquiteturais aplicáveis a sistemas financeiros de alta criticidade.

## Problema de Negócio Simulado

Instituições financeiras possuem diversos produtos e precisam apresentar ofertas relevantes para seus clientes. Uma plataforma de ofertas precisa:

- Consultar produtos disponíveis
- Aplicar regras de elegibilidade
- Recomendar ofertas relevantes
- Registrar interações dos clientes
- Processar solicitações de propostas
- Garantir rastreabilidade das decisões
- Manter consistência dos dados
- Oferecer disponibilidade e desempenho adequados

## Produtos Financeiros Simulados

- Empréstimo pessoal
- Crédito consignado fictício
- Cartão de crédito
- Financiamento
- Produtos de investimento simulados

## Objetivos do MVP

### 3.1 Consulta de Produtos
Consultar produtos financeiros fictícios com informações estruturadas, regras e documentação sintética.

### 3.2 Elegibilidade
Componente determinístico para verificar se um cliente atende às regras de um produto. Independente do LLM. Resultado reproduzível, auditável e testável.

### 3.3 Recomendação
Mecanismo de recomendação capaz de selecionar e ordenar ofertas. Início simples (popularidade ou conteúdo), com evolução para ranking por modelo.

### 3.4 Solicitação de Proposta
Registro, persistência, publicação de evento, processamento assíncrono, atualização de status e auditoria.

### 3.5 Assistente de IA
Assistente para consulta de produtos em linguagem natural via RAG, tools controladas e catálogo. **Não toma decisões financeiras finais.**

## Conceitos Arquiteturais a Praticar

**Fundamentos de Arquitetura de Software**
Características arquiteturais, modularidade, estilos, arquitetura orientada a eventos, decisões arquiteturais, análise de riscos.

**Arquitetura de Software: As Partes Difíceis**
Acoplamento, decomposição, granularidade, ownership de dados, workflows distribuídos, Saga, contratos, trade-offs.

**Designing Data-Intensive Applications**
Transações, replicação, particionamento, consistência, evolução de schemas, processamento de eventos.

**Engenharia de IA**
Avaliação de sistemas de IA, RAG, agentes, tools, otimização de inferência, feedback.

## Critério de Sucesso do MVP

O projeto será considerado bem-sucedido quando possuir:

- [ ] Fluxo funcional de consulta e recomendação
- [ ] Elegibilidade determinística com testes
- [ ] Solicitação e processamento assíncrono de proposta
- [ ] Outbox pattern e idempotência
- [ ] Assistente de IA com tools controladas
- [ ] Testes automatizados
- [ ] Pipeline de CI
- [ ] Infraestrutura AWS como código (Terraform)
- [ ] Deploy documentado
- [ ] Observabilidade básica
- [ ] Multitenancy testado
- [ ] RFCs e ADRs relevantes
- [ ] Documentação suficiente para execução e demonstração

## Princípios de Engenharia

1. Simplicidade antes de complexidade
2. Modularidade antes de microsserviços
3. Decisões baseadas em trade-offs
4. Elegibilidade determinística
5. Dados sintéticos
6. Segurança desde o início
7. Observabilidade desde o início
8. Testes como parte da implementação
9. Infraestrutura reproduzível
10. Controle de custos
11. Documentação objetiva
12. Evolução incremental
