# Histórico de versões e verificações

[Documentação](../README.md) · [Notas de versão](../../CHANGELOG.md) · [Histórico em JSONL](EVOLUTION_LEDGER.jsonl)

Os documentos desta pasta registram mudanças no código e os resultados obtidos em cada verificação. Os arquivos históricos preservam o nome e a visibilidade do repositório na data de cada registro.

| Versão | Data | Mudança | Registros |
| --- | --- | --- | --- |
| 0.3.0 | 01/09/2026 | [Três Leis, autorização e parada](OMEGA-EVO-20260901-001.md) | [Alterações](changesets/OMEGA_CHANGESET_OMEGA-EVO-20260901-001.json) · [Validação](receipts/SYNC_RECEIPT_OMEGA-EVO-20260901-001.json) |
| 0.2.0 | 31/08/2026 | [Diagnóstico e prevenção de duplicatas](OMEGA-EVO-20260831-001.md) | [Alterações](changesets/OMEGA_CHANGESET_OMEGA-EVO-20260831-001.json) · [Validação](receipts/SYNC_RECEIPT_OMEGA-EVO-20260831-001.json) |
| 0.1.3 | 29/08/2026 | Apresentação e identidade visual | [Alterações](changesets/OMEGA_CHANGESET_OMEGA-EVO-20260829-003.json) · [Validação](receipts/SYNC_RECEIPT_OMEGA-EVO-20260829-003.json) |
| 0.1.2 | 29/08/2026 | [Identificação das alterações e dos comprovantes](COMMIT_SEMANTICS.md) | [Alterações](changesets/OMEGA_CHANGESET_OMEGA-EVO-20260829-002.json) · [Validação](receipts/SYNC_RECEIPT_OMEGA-EVO-20260829-002.json) |
| 0.1.1 | 29/08/2026 | [Reprodução dos testes em outra máquina](OMEGA-EVO-20260829-001.md) | [Alterações](changesets/OMEGA_CHANGESET_OMEGA-EVO-20260829-001.json) · [Validação](receipts/SYNC_RECEIPT_OMEGA-EVO-20260829-001.json) |
| 0.1.0 | 29/08/2026 | Criação da cópia inicial | [Primeiro registro no GitHub](https://github.com/penielneri/omega-private-core/commit/149ec774bb7519cac1b2315711e4aa710581cf66) |

## Falhas e correções registradas

- [31 de agosto](failures/FAILURE_RECEIPT_OMEGA-EVO-20260831-001.json) traz os testes iniciais, as correções e os limites do ambiente de execução.
- [1º de setembro, revisão](failures/FAILURE_RECEIPT_OMEGA-EVO-20260901-001.json) documenta o alcance da revisão independente.
- [1º de setembro, empacotamento](failures/FAILURE_RECEIPT_OMEGA-EVO-20260901-002.json) registra a correção da divergência entre as versões do pacote e do núcleo.

## Manutenção

Registre cada evolução validada em uma linha de `EVOLUTION_LEDGER.jsonl`. Guarde as mudanças em `changesets/`, as verificações de sincronização em `receipts/` e as falhas em `failures/`. Mantenha as referências originais nos comprovantes antigos. Exclua dados pessoais, credenciais, histórico de conversas e conteúdo do ambiente em operação.
