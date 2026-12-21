<p align="center">
  <img src="docs/assets/omega-logo.svg" width="720" alt="OMEGA · Python e SQLite">
</p>

<p align="center">
  <a href="https://github.com/penielneri/omega-private-core/actions/workflows/quality.yml"><img src="https://github.com/penielneri/omega-private-core/actions/workflows/quality.yml/badge.svg?branch=main" alt="Testes e verificações no GitHub"></a>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/vers%C3%A3o-0.3.0-675ac0" alt="Versão 0.3.0"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.11%20a%203.13-236698" alt="Python de 3.11 a 3.13"></a>
</p>

<p align="center">
  <a href="docs/primeira-missao.md">Primeira missão</a> ·
  <a href="docs/README.md">Documentação</a> ·
  <a href="ARCHITECTURE.md">Arquitetura</a> ·
  <a href="CONTRIBUTING.md">Contribuir</a> ·
  <a href="README.en.md">English</a>
</p>

# Ômega

O Ômega organiza o trabalho de agentes de IA em etapas. Ele registra cada decisão, verifica permissões antes de executar uma tarefa e salva o progresso em SQLite. O núcleo funciona localmente com a biblioteca padrão do Python.

Imagine que um agente já tenha coletado os dados de um relatório quando o processo é interrompido. Ao reabrir o mesmo banco e retomar a missão, o Ômega encontra a coleta concluída e segue para a análise. O [exemplo de recuperação](docs/primeira-missao.md) mostra como conferir se cada etapa foi executada uma única vez.

## Experimente no seu computador

Use Python 3.11, 3.12 ou 3.13. O diagnóstico local dispensa conta, chave de API e instalação do Hermes.

```bash
git clone https://github.com/penielneri/omega-private-core.git
cd omega-private-core
PYTHONPATH=omega/runtime-core/src python3 -m omega --db omega-demo.sqlite3 --boot
```

No Windows, depois de entrar na pasta, execute no PowerShell.

```powershell
$env:PYTHONPATH = "omega/runtime-core/src"
python -m omega --db omega-demo.sqlite3 --boot
```

Procure `READY` no campo `status` e `HEALTHY` em `health.status`. O comando cria um banco local de demonstração. Use um arquivo separado dos seus dados reais.

## Como uma missão funciona

```mermaid
flowchart TD
    M["Objetivo e tarefas"] --> D{"Dependências concluídas?"}
    D -->|Sim| S{"Ação autorizada?"}
    D -->|Não| B["Aguardar outra etapa ou registrar impedimento"]
    S -->|Não| P["Bloquear e registrar o motivo"]
    S -->|Sim| T["Executar a tarefa"]
    T --> C["Salvar o resultado e o ponto de recuperação"]
    C --> Q{"Restam tarefas?"}
    Q -->|Sim| D
    Q -->|Não| F["Concluir o fluxo"]
```

Quem integra o Ômega define as tarefas e como validar o resultado. **Uma missão concluída indica que o fluxo terminou.** A aplicação ainda precisa conferir se a resposta atende ao objetivo.

## O que está disponível

| Componente | O que faz | Alcance |
| --- | --- | --- |
| [Missões](omega/runtime-core/src/omega/orchestrator.py) | Ordena as etapas por dependência e prioridade. | Execução local, uma tarefa por vez. |
| [Recuperação](docs/runtime-core/recovery.md) | Retoma o trabalho após uma pausa entre etapas. | Requer o mesmo banco e uma nova chamada de execução. |
| [Memória](omega/runtime-core/src/omega/adapters/memory.py) | Busca por palavras, preserva a origem e evita duplicatas. | O GBrain é uma integração opcional. |
| [Três Leis](docs/safety/THREE_LAWS_VALIDATION.md) | Verifica riscos e permissões e respeita ordens de parada. | A identificação do operador cabe à aplicação. |
| [Hermes](agents/hermes_omega_plugin/README.md) | Observa eventos e oferece uma missão experimental de quatro etapas. | Ativação explícita no ambiente do Hermes. |
| [Agent Reach](integrations/agent_reach_mcp/README.md) | Consulta canais, páginas e resultados de pesquisa. | Somente leitura. A disponibilidade depende dos serviços externos. |

## Testes e limites

A [validação da versão 0.3.0](docs/evolution/receipts/SYNC_RECEIPT_OMEGA-EVO-20260901-001.json) registra 105 testes do núcleo e dos controles, 17 do plugin e 29 da auditoria experimental. Os 54 testes das Três Leis estão incluídos nos 105.

O repositório reúne código, documentação e testes. Os relatórios de integração descrevem o ambiente observado na época. A operação conjunta dos 18 módulos históricos e a proteção de todas as ferramentas do Hermes instalado continuam sem validação.

- [Executar os testes e conferir os resultados](docs/testes.md)
- [Entender o que mudou em cada versão](docs/evolution/README.md)
- [Consultar as regras de segurança](SECURITY.md) e [privacidade](PRIVACY.md)
- [Ler como os experimentos são avaliados](GOVERNANCE.md)
