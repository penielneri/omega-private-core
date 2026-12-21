# Documentação do Ômega

[Início](../README.md) · [English](../README.en.md) · [Contribuir](../CONTRIBUTING.md)

## Por onde começar

| Quero entender | Onde começar |
| --- | --- |
| Como uma tarefa sobrevive a uma interrupção | [Primeira missão](primeira-missao.md) |
| O que os testes comprovam | [Guia de testes](testes.md) |
| O que está disponível em cada versão | [Histórico de versões](evolution/README.md) |
| Como o núcleo se conecta ao Hermes | [Arquitetura](../ARCHITECTURE.md) e [limites das integrações](runtime-core/omega-component-boundary.md) |
| Como o projeto protege dados | [Privacidade](../PRIVACY.md) e [segurança](../SECURITY.md) |

## Código e decisões

| Área | Documentação | Implementação |
| --- | --- | --- |
| Inicialização e estados | [Estados possíveis](runtime-core/state-machine.md) | [Núcleo](../omega/runtime-core/src/omega/runtime.py) |
| Missões e tarefas | [Arquitetura de execução](runtime-core/runtime-architecture.md) | [Orquestrador](../omega/runtime-core/src/omega/orchestrator.py) |
| Histórico de operações | [Eventos](runtime-core/event-model.md) e [cadastros](runtime-core/registries.md) | [Persistência em SQLite](../omega/runtime-core/src/omega/persistence.py) |
| Continuidade | [Como retomar uma missão](runtime-core/recovery.md) | [Recuperação](../omega/runtime-core/src/omega/recovery.py) |
| Três Leis | [Política](../omega/safety/THREE_LAWS_POLICY.md), [arquitetura](safety/THREE_LAWS_ARCHITECTURE.md) e [testes](safety/THREE_LAWS_VALIDATION.md) | [Decisão de segurança](../omega/runtime-core/src/omega/safety/three_laws.py) |
| Integrações | [Hermes](../agents/hermes_omega_plugin/README.md), [Agent Reach](../integrations/agent_reach_mcp/README.md) e [GBrain](../integrations/gbrain/README.md) | [Adaptadores](../omega/runtime-core/src/omega/adapters/) |
| Experimentos | [Critérios de aprovação](../GOVERNANCE.md) | [Auditoria](../experiments/audit-core/) |

## Como ler os registros históricos

O nome `omega-private-core` vem da origem do projeto como uma cópia privada para desenvolvimento e recuperação. As referências a um ambiente ativo, caminhos locais, versões de componentes e horários descrevem observações feitas na época de cada teste. Consulte [a origem do código](SOURCE_MIRROR.md) para entender o que está incluído.

A [auditoria de 22 de agosto de 2026](../experiments/audit-core/HERMES_OMEGA_2_INITIALIZATION_REPORT.md) encontrou evidências de testes locais de 18 módulos. O [catálogo](../experiments/audit-core/architecture/source_catalog.json) aponta para arquivos do ambiente original. A distribuição atual inclui a estrutura de auditoria e os testes portáteis. Para repetir a auditoria integral, seriam necessários os arquivos externos e os dados de comparação da época.

O nome *HERMES OMEGA 2.0* identifica aquela iniciativa experimental. A versão deste núcleo é indicada em [OMEGA_VERSION](../OMEGA_VERSION).
