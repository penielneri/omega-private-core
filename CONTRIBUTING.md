# Como contribuir com o Ômega

[Início](README.md) · [Documentação](docs/README.md) · [Testes](docs/testes.md) · [Segurança](SECURITY.md)

## Preparar uma alteração

1. Use uma cópia local isolada. Para mudanças de versão, siga o padrão de ramificação `evolution/<EVOLUTION_ID>`.
2. Identifique o componente que muda e qual resultado precisa ser preservado. Em correções de comportamento, reproduza o problema com um teste antes de ajustar o código.
3. Use exemplos fictícios. Mantenha credenciais, conversas, bancos de dados, cópias de segurança e registros de uso fora do Git.
4. Rode as três suítes e as verificações do [guia de testes](docs/testes.md). Para mudanças na documentação, confira também os links e execute os exemplos alterados.
5. Abra um pull request com o motivo da mudança, os testes realizados, as limitações conhecidas e como desfazer a alteração. Evite reescrever o histórico da ramificação principal.

## Registrar uma versão

Em mudanças de versão, atualize `OMEGA_VERSION`, `pyproject.toml`, `uv.lock`, o [manifesto](OMEGA_VERSION_MANIFEST.json), as [notas de versão](CHANGELOG.md) e o [histórico](docs/evolution/README.md). Mantenha o [inventário](OMEGA_SOURCE_INVENTORY.json) coerente com os arquivos portáteis da revisão.

## Separar o código publicado do ambiente privado

Os utilitários `scripts/repo_sync.py` e `scripts/reconcile.py` foram criados para uma cópia privada. O primeiro recusa destinos públicos e o segundo só confirma a sincronização em um destino privado. Preserve essa proteção. Para o código público, use o fluxo de revisão do GitHub.

Erros que envolvam dados sensíveis devem seguir as [orientações de segurança](SECURITY.md). Nunca anexe os valores a uma discussão ou a um pedido de alteração.
