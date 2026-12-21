# Como verificar o Ômega

[Início](../README.md) · [Documentação](README.md) · [Resultados no GitHub](https://github.com/penielneri/omega-private-core/actions/workflows/quality.yml)

## Preparar o ambiente

Use uma cópia do repositório com Python 3.11 a 3.13. Na raiz do projeto, crie um ambiente separado para os testes.

**Linux e macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install "pytest>=8"
```

**Windows com PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install "pytest>=8"
```

## Executar as verificações

Com o ambiente ativo, execute cada comando na raiz. Os caminhos do código estão configurados em [pyproject.toml](../pyproject.toml).

```bash
python -m pytest -q
python -m pytest agents/hermes_omega_plugin/tests -q
python -m pytest experiments/audit-core/tests -q
python scripts/sanitize.py .
python scripts/version.py .
```

| Conjunto | O que observar | Referência da versão 0.3.0 |
| --- | --- | ---: |
| Núcleo e controles | Dependências, recuperação, memória, segurança e privacidade | 105 testes |
| Plugin do Hermes | Eventos, reinício e falha simulada do modelo | 17 testes |
| Auditoria | Classificação de evidências, histórico e reversão | 29 testes |

Os [54 casos das Três Leis](safety/THREE_LAWS_VALIDATION.md) integram o primeiro conjunto. As três execuções somam 151 testes na [validação de setembro](evolution/receipts/SYNC_RECEIPT_OMEGA-EVO-20260901-001.json).

O comando `sanitize.py` reúne as verificações de credenciais, dados pessoais e memória privada. Ele relata achados por tipo e localização. Revise as alterações antes de publicar. O comando `version.py` confere o formato da versão.

## Conferir apenas o núcleo sem instalar dependências

Em Linux ou macOS, execute a partir da raiz do repositório.

```bash
PYTHONPATH=omega/runtime-core/src python3 -m unittest discover -s tests/runtime-core -q
PYTHONPATH=omega/runtime-core/src python3 -m unittest discover -s tests/three_laws -q
```

Esses dois comandos cobrem 47 testes do núcleo e 54 das regras de segurança. Os quatro testes adicionais de [controles do repositório](../tests/test_controls.py) fazem parte da execução com pytest.

## Interpretar os resultados

- **Recuperação** testa uma interrupção entre tarefas locais. Uma operação externa interrompida pode exigir conferência no serviço de destino.
- **Plugin** pode concluir uma missão de teste com uma resposta local predeterminada. A qualidade de uma resposta real exige avaliação própria.
- **Auditoria** usa dados sintéticos. O [gabarito dos nove casos](../experiments/audit-core/benchmarks/holdout/private_oracle.json) acompanha o código para permitir repetição. Para avaliar casos inéditos, prepare uma amostra independente.
- **Integrações externas** têm requisitos separados. A [automação do GitHub](../.github/workflows/quality.yml) testa o código local e não ativa serviços no Hermes.
