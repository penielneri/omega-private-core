# Integração local do Agent Reach no Omega

## 1. Identidade e escopo da análise

- **Fonte:** https://github.com/Panniantong/agent-reach
- **Checkout analisado:** `/opt/data/agent-reach`
- **Versão declarada:** `1.5.0`
- **Commit analisado:** `06c202b03400a7d31886bf4399213706da1a0324`
- **Licença declarada:** MIT (`LICENSE` e `pyproject.toml`)
- **Python declarado:** `>=3.10`
- **Composição observada:** 35 arquivos Python no pacote e 34 arquivos Python de teste
- **Status upstream observado:** `Development Status :: 4 - Beta`

Este documento descreve uma incorporação **local, reversível e não-vendorizada**, agora com um MCP read-only ativo no perfil default. O código upstream não foi modificado.

## 2. Fatos observados no Agent Reach

1. O projeto se posiciona como uma camada de capacidade: instala, configura, diagnostica e escolhe backends; ele não pretende ser um wrapper único para leitura.
2. O contrato central é `Channel`, com `name`, `description`, `backends`, `tier`, `can_handle()` e `check()`.
3. `backends` é uma lista ordenada; `active_backend` só deve ser preenchido quando o backend foi realmente verificado.
4. `doctor --json` produz um objeto por canal com `status`, `name`, `message`, `tier`, `backends` e `active_backend`.
5. A versão analisada registra 15 canais: GitHub, Twitter/X, YouTube, Reddit, Facebook, Instagram, Bilibili, Xiaohongshu, LinkedIn, Xiaoyuzhou, V2EX, Xueqiu, RSS, Exa Search e Web.
6. A leitura efetiva é delegada a CLIs, APIs, serviços Jina/Exa ou MCPs upstream; as instruções operacionais estão em `agent_reach/skill/`.
7. O diagnóstico não é puramente local em todos os canais: alguns checks fazem probes de rede de leitura, enquanto outros executam comandos locais de versão ou inspecionam arquivos de configuração.
8. O projeto tem salvaguardas relevantes: modo seguro por padrão no instalador, `--dry-run`, configuração privada, rejeição de symlink em caminhos protegidos, validação de host/URL, redaction de credenciais e não leitura automática de alguns cookies.
9. Os riscos residuais não desaparecem com a integração: dependência de serviços/CLIs upstream, mudanças de plataforma, login/cookies, disponibilidade de rede, custo/limites de terceiros e possível divergência entre `doctor` e o backend no momento da leitura.

## 3. O que foi incorporado ao Omega

Novo adaptador: `src/omega/adapters/agent_reach.py` (`AgentReachCapabilityAdapter`).

Ele fornece:

- registro persistente da capacidade `internet.agent-reach`;
- `health()` local, sem executar processos externos;
- execução explícita e limitada de somente `agent-reach doctor --json`;
- validação estrutural fail-closed do JSON do doctor;
- seleção de backend somente quando o último doctor marcou o canal como `ok` e forneceu `active_backend`;
- eventos `AGENT_REACH_DOCTOR_STARTED` e `AGENT_REACH_DOCTOR_COMPLETED`;
- contagem de chamadas no `ResourceManager`;
- redaction adicional de userinfo/query secrets e sanitização dos payloads persistidos;
- timeout configurável limitado a 60 segundos e saída limitada a 2 MiB;
- `shell=False`, vetor de argumentos e rejeição de shell launchers;
- rejeição de `install`, `configure`, `uninstall`, `skill`, `--system` e `--proxy`;
- allowlist de ambiente filho, sem propagação de variáveis de token, chave, cookie, auth, proxy, sessão ou segredo;
- nenhum escopo de escrita externa.

O `OmegaAdapterContainer` agora expõe e inicializa o adaptador como `capability.agent-reach`. A inicialização registra a capacidade, mas não instala nada, não lê cookies por iniciativa do Omega, não chama rede e não executa o doctor.

Para o processo Hermes ativo, o servidor MCP consolidado está dentro do Omega em `${OMEGA_SOURCE_ROOT}/integrations/agent_reach_mcp/server.py`. Ele expõe, na versão configurada, `agent_reach_status`, `agent_reach_read_url`, `agent_reach_search` e `omega_federation_status`; o último é somente catálogo local bounded dos MCPs/plugins ativos e não executa chamadas externas. O registro foi feito pela superfície suportada `hermes mcp add`; o caminho consolidado anterior foi verificado live e a nova tool aguarda reload autenticado do gateway. O plugin `hermes-omega` continua observer-only quanto a tools/providers, com estado operacional separado em `${HERMES_HOME}/hermes-omega-plugin-state`.

O estado do plugin não fica dentro do checkout: foi migrado para `${HERMES_HOME}/hermes-omega-plugin-state` (`0700`), com `policy.json` e DB `0600`. O histórico de 106 eventos foi preservado; o snapshot live usado na validação final chegou a `125` eventos, sem marcadores do prompt bruto. O bridge do Omega lê esse DB via SQLite `immutable=1`, projeta apenas metadados e o smoke atual verificou `125` eventos aceitos na primeira sincronização e `125` duplicatas na segunda em `HERMES_OMEGA_PLUGIN_BRIDGE_LIVE.json`.

### Catálogo federado dos componentes ativos

O adapter `src/omega/adapters/federation.py` registra nove componentes no registry local do Omega: quatro MCPs e quatro plugins ativos, mais um registro bundled desabilitado mantido para rollback. O catálogo pode ser consultado pela tool `omega_federation_status` e está em `integrations/agent_reach_mcp/omega_federation_catalog.json`.

| Componente | Estado observado | Fronteira Omega |
|---|---|---|
| `mcp.gbrain` | `CONFIGURED_READ_ONLY_FILTER_PENDING_RESTART` | filtro nativo configurado para `recall/entity/context_pack/delta`; verificação efetiva aguarda restart |
| `mcp.haesd-oracle` | `PASS_READ_ONLY` | três tools read-only; promoção `HOLD` |
| `mcp.n8n` | `BLOCKED_EXTERNAL_404` | oito tools read-only selecionadas; activation/deactivation/logs não promovidos |
| `mcp.omega-agent-reach` | `PASS_READ_ONLY` | quatro tools bounded, incluindo o catálogo federado |
| `plugin.email-platform` | `DISABLED_OPERATOR_SELECTED` | retido somente para rollback; IMAP/SMTP não executados |
| `plugin.email-secure-hostinger` | `PASS_PLUGIN_DOCTOR_EXTERNAL_EFFECT_NOT_PROBED` | registro efetivo; profile scope `2/2` e manifest `7` entradas; não houve conexão ou envio |
| `plugin.hermes-omega` | `PASS_METADATA_ONLY` | bridge observer-only e estado bounded |
| `plugin.raft-platform` | `DISABLED_OPERATOR_SELECTED` | nenhuma capability safe; wake/read/send retidos para rollback; manifest tinha warnings de hooks |
| `plugin.security-guidance` | `PASS_PLUGIN_DOCTOR_LOCAL_HOOK_WITH_WARNINGS` | warning local não bloqueante |

A integração federada prova registro, provenance e gates locais. Não significa que os componentes externos foram copiados, que todos os endpoints estão operacionais ou que seus efeitos foram autorizados. O filtro nativo de tools do gbrain está configurado para leitura, mas aguarda verificação após restart; Raft está desabilitado e não possui capability safe no catálogo; e o plugin `hermes-omega` deve permanecer um-profile-per-process até a verificação do override contextual no loader real.

## 4. Separação de integração

| Camada | Estado |
|---|---|
| Fonte upstream identificada e fixada por commit | `VERIFIED_LOCAL_CHECKOUT` |
| Adaptador Omega | `IMPLEMENTED_LOCAL_OVERLAY` |
| Registro/capability health local | `TESTED_LOCAL` |
| Catálogo federado de MCPs/plugins | `PASS_LOCAL_CATALOG`; 9 componentes, sem execução externa |
| Chamada bounded ao `doctor --json` | `TESTED_WITH_INDEPENDENT_FIXTURE` |
| Leitura/busca externa pelo Omega | `ACTIVE_READ_ONLY_MCP`; tools bounded e caller-driven |
| Instalação/configuração de dependências | `PARTIAL_LOCAL`; venv Agent Reach, MCP SDK, mcporter, gh user-local, config yt-dlp, fallback V2EX→Exa e adapters opt-in preparados |
| Cookies/tokens | `NOT_PROPAGATED` pelo Omega; o doctor delegado pode inspecionar seus próprios arquivos locais de credenciais/configuração |
| Integração no processo Hermes ativo | `EXISTING_AGENT_REACH_APPLIED`; catálogo federado configurado, reload da nova tool pendente |
| Promoção para produção/claims semânticos | `HOLD_EXTERNAL_EVIDENCE` |

Para uso local, defina `AGENT_REACH_ROOT` ou passe `source_root`. No perfil default ativo, o MCP usa `/opt/data/.venvs/agent-reach-1.5.0/bin/python` e `${OMEGA_SOURCE_ROOT}/integrations/agent_reach_mcp/server.py`; a configuração está em `/opt/data/config.yaml`. A ponte não assume que o pacote esteja instalado no Python do Omega.

Rotas opcionais, sempre explícitas: `OMEGA_V2EX_EXA_FALLBACK_ENABLED=1` habilita `site:v2ex.com` via Exa quando a página não é verificável; `OMEGA_EXA_REST_ENABLED=1` + `EXA_API_KEY` habilitam Exa REST direto; `OMEGA_YTDLP_COOKIES_FROM_BROWSER` ou `OMEGA_YTDLP_COOKIES_FILE` habilitam retry YouTube somente após configurar uma origem local de credencial. Nenhuma dessas origens é criada automaticamente pelo Omega.

## 5. Evidência de verificação

- **Pesquisa upstream:** HEAD público continua `06c202b`; issue `#623` confirma falso positivo Exa no doctor, issue `#566` mantém YouTube/auth como pendência, PR `#647` (Exa REST) está aberto/não mesclado e PRs V2EX `#536/#565/#537` estão fechados. Registro: `artifacts/agent_reach_integration/HERMES_AGENT_REACH_UPSTREAM_RESEARCH_001.json`.
- **Agent Reach upstream:** `bash test.sh` concluído com sucesso; `586 passed in 19.12s`.
- **Omega antes da integração:** 31 testes locais passaram.
- **Contrato novo em RED:** o teste falhou inicialmente com `ModuleNotFoundError` para o adaptador ausente.
- **Omega após a integração:** 45 testes locais passaram.
- **Smoke real do adaptador:** `PASS_LOCAL`, 15 canais observados e 4 canais plenamente `ok`; o resultado está em `artifacts/agent_reach_integration/HERMES_AGENT_REACH_LIVE_SMOKE.json`.
- **Servidor MCP Omega Agent Reach:** 39 testes locais passaram; handshake/discovery `PASS` com 4 tools server-side.
- **Manifesto consolidado Omega:** `HERMES_AGENT_REACH_INTEGRATION_MANIFEST.sha256.json` fechado com `39` entradas, incluindo adapter, bridge, MCP release, catálogo federado, auditoria e evidências; autoexclusão verificada.
- **Leitura/busca externa real:** GitHub via Jina/API pública, Bilibili API e Exa via mcporter passaram em smoke; V2EX passou no caminho live via fallback `site:v2ex.com` do Exa; YouTube search e o vídeo de controle passaram com `--ignore-no-formats-error`, mas vídeos arbitrários ainda podem exigir cookies/anti-bot.
- **Integração live/configurada:** `hermes mcp test omega-agent-reach` descobriu 4 tools e o smoke configurado retornou o catálogo de 9 componentes. O gateway default continua PID `589610`, com a quarta tool e os gates nativos gbrain/Raft aguardando restart autenticado; não houve chamada externa decorrente do catálogo.
- **Qualidade semântica bounded inicial:** `INCONCLUSIVE`, 4 casos, transporte/schema `0.5`, recall de anchors independentes `0.8`; `example.com` e V2EX foram retidos como não verificáveis. Artefato: `artifacts/agent_reach_integration/HERMES_AGENT_REACH_SEMANTIC_FIDELITY.json`.
- **Holdout semântico independente:** `HERMES-OMEGA-SEMANTIC-HOLDOUT-001` executado com `10` casos públicos, candidato isolado por processo/HOME/CWD, oracle carregado somente após cada predição; `4/4` casos semanticamente pontuados passaram e anchor recall foi `1.0`. O resultado global permanece `INCONCLUSIVE` por V2EX `UNVERIFIED_EXTERNAL_CONTENT`, Bilibili com oracle externo bloqueado, GitHub/Jina inconclusivo e Exa sem configuração/oracle independente no processo isolado; YouTube metadata foi classificado estruturalmente, sem claim semântico. O caminho live separado V2EX→Exa foi validado com a configuração do gateway. Artefato: `artifacts/agent_reach_integration/HERMES_OMEGA_SEMANTIC_HOLDOUT_001.json`.
- **Falhas de instrumento preservadas:** os artefatos `*_INVALID_*.json` no diretório `artifacts/agent_reach_integration/` registram preflights, manifests stale, composição lazy, oracle V2EX e smoke externo sem serem contados como evidência de produto; o holdout válido permanece separado em `HERMES_OMEGA_SEMANTIC_HOLDOUT_001.json`.
- **Sintaxe:** `python3 -m compileall -q src tests scripts` passou.

Esses resultados demonstram comportamento local do adaptador. Eles não demonstram qualidade semântica dos canais, disponibilidade contínua da Internet, correção dos CLIs upstream, ganho de desempenho, produção ou autonomia do Omega.

## 6. Decisão e rollback

**Decisão:** `ACTIVE_READ_ONLY_MCP` para o perfil default + `HOLD_EXTERNAL_EVIDENCE` para promoção e claims semânticos amplos. O caminho vivo está aplicado, mas os canais autenticados e a qualidade semântica geral continuam bloqueados ou não demonstrados.

Rollback do MCP: executar `hermes mcp remove omega-agent-reach`, recarregar/reiniciar o gateway pelo caminho suportado e verificar que o processo MCP desapareceu; se necessário, restaurar o backup `/opt/data/backups/config-before-omega-agent-reach-20260827T212037Z.yaml` somente após confirmar que não existem alterações concorrentes. Rollback do slice local: remover `src/omega/adapters/agent_reach.py`, `tests/test_agent_reach_adapter.py`, este documento e retirar o import/registro correspondente em `src/omega/adapters/__init__.py` e `src/omega/adapters/container.py`. As alterações pré-existentes do worktree devem ser preservadas e não fazem parte desse rollback.

Próxima ação depende de interação: disponibilizar um perfil/arquivo YouTube acessível ao gateway, se quiser fechar metadata; opcionalmente fornecer uma chave Exa pelo fluxo local oculto para testar REST direto. Para os demais canais autenticados, escolher individualmente quais logins são autorizados. A confiabilidade longitudinal continua exigindo coleta de resultados/latência ao longo do tempo, não apenas mais testes sintéticos.
