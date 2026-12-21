# Sua primeira missão

[Início](../README.md) · [Documentação](README.md) · [Testes](testes.md)

Vamos simular a geração de um relatório com três valores fictícios. O processo será interrompido logo após a coleta. Ao reabrir o banco, queremos ver o total de 60 e uma única coleta.

## Preparar

Na raiz do repositório, use Python 3.11, 3.12 ou 3.13. A demonstração usa uma pasta temporária que o Python remove ao final. Não há acesso à rede nem chamadas a um modelo de IA.

Salve o exemplo em `missao.py` na raiz da sua cópia local.

```python
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent / "omega/runtime-core/src"))
from omega import HERMESOmegaRuntime, SimulatedCrash


def demonstrar(banco):
    chamadas = []

    def coletar(tarefa, estado):
        chamadas.append("coleta")
        return {"valores": [10, 20, 30]}

    def somar(tarefa, estado):
        chamadas.append("soma")
        total = sum(tarefa["inputs"]["valores"])
        if total != 60:
            raise ValueError("A soma diverge do resultado esperado")
        return {"total": total}

    inicial = HERMESOmegaRuntime(str(banco))
    inicial.boot()
    fluxo = inicial.orchestrator
    missao = fluxo.create_mission("Somar valores", "Conferido", ["Total de 60"])
    fluxo.add_task(missao, "coleta", "Obter os valores")
    fluxo.add_task(missao, "soma", "Conferir a soma", dependencies=["coleta"])
    acoes = {"coleta": coletar, "soma": somar}

    try:
        fluxo.run_mission(missao, acoes, crash_after_task="coleta")
    except SimulatedCrash:
        print("Interrupção simulada após a coleta.")

    retomado = HERMESOmegaRuntime(str(banco))
    if retomado.recovery.recover()["status"] != "RECOVERED":
        raise RuntimeError("Não foi possível recuperar o progresso")
    resultado = retomado.orchestrator.run_mission(missao, acoes)
    if resultado["status"] != "COMPLETED" or chamadas != ["coleta", "soma"]:
        raise RuntimeError("Confira o estado da missão e a ordem das tarefas")
    soma = retomado.orchestrator.get_task(missao, "soma")
    print("Total", soma["outputs"]["total"])
    print("Coletas realizadas", chamadas.count("coleta"))


with TemporaryDirectory() as pasta:
    demonstrar(Path(pasta) / "demo.sqlite3")
```

Execute `python3 missao.py` no Linux ou no macOS. No Windows, use `python missao.py`.

```text
Interrupção simulada após a coleta.
Total 60
Coletas realizadas 1
```

## Entender o resultado

O Ômega registra a saída de `coleta` antes da interrupção. Ao retomar, a tarefa `soma` recebe esses valores porque depende diretamente de `coleta`. A lista de chamadas permite conferir se houve repetição.

A própria função `somar` rejeita um valor incorreto. O núcleo considera que uma tarefa terminou quando a função devolve um dicionário sem gerar erro. Devolver apenas `{"verified": False}` pode deixar o fluxo prosseguir.

A interrupção deste exemplo acontece entre etapas locais. Se houver uma queda durante uma ação externa, como enviar uma mensagem, confirme o resultado no serviço de destino antes de repetir a operação.

[Ver o teste de recuperação](../tests/runtime-core/test_runtime_core.py) · [Consultar a implementação](../omega/runtime-core/src/omega/recovery.py)
