# Omega Agent Reach MCP

Servidor MCP stdio read-only para expor capacidades do Agent Reach ao Hermes.

## Ferramentas

- `agent_reach_status` — diagnóstico de canais/backends; não instala nem configura.
- `agent_reach_read_url` — leitura bounded de URL pública via Jina Reader, RSS/feedparser, yt-dlp metadata, V2EX ou Xueqiu quando a rota é identificável.
- `agent_reach_search` — pesquisa read-only em GitHub (CLI ou API pública), YouTube, Bilibili, V2EX, Xueqiu, Exa/mcporter e backends OpenCLI/rdt quando disponíveis.
- `omega_federation_status` — catálogo local bounded de todos os MCPs/plugins ativos, com estado, capabilities e gates de efeito.

Todo conteúdo externo é marcado como não confiável. Nenhuma ferramenta de instalação, configuração, publicação, envio ou modificação está exposta.

## Runtime pinado

- Agent Reach: `1.5.0`
- Commit: `06c202b03400a7d31886bf4399213706da1a0324`
- MCP SDK: `>=1.0,<2` (a API `mcp.server.fastmcp` foi removida no MCP 2.x)
- Python: `/opt/data/.venvs/agent-reach-1.5.0/bin/python`
- Server: `${OMEGA_SOURCE_ROOT}/integrations/agent_reach_mcp/server.py`

O servidor é registrado no perfil ativo por `mcp_servers.omega-agent-reach` em `/opt/data/config.yaml`, usando o comando suportado `hermes mcp add`.

## Segurança e limites

- transporte apenas stdio;
- `shell=False` em subprocessos;
- ambiente filho allowlisted; credenciais ambient não são propagadas;
- URLs privadas, localhost, userinfo e query parameters sensíveis são rejeitados;
- respostas HTTP limitadas a 2 MiB;
- saída de comandos limitada a 200.000 caracteres;
- resultados limitados a 20 itens e 100.000 caracteres;
- timeout padrão de 45 segundos;
- leitura social com login depende de backend/credencial explicitamente existente;
- `OMEGA_V2EX_EXA_FALLBACK_ENABLED=1` permite fallback read-only para `site:v2ex.com` via Exa quando a busca de página não é verificável;
- `OMEGA_EXA_REST_ENABLED=1` só ativa a rota REST se `EXA_API_KEY` também estiver explicitamente presente no processo; sem ambos, o caminho mcporter permanece inalterado;
- `OMEGA_YTDLP_COOKIES_FROM_BROWSER=chrome[:Profile]` é o seletor explícito para retry YouTube local; nenhum cookie é extraído automaticamente;
- `OMEGA_YTDLP_COOKIES_FILE=/caminho/absoluto` permite um arquivo local privado (`0600`); o Omega não lê nem persiste o conteúdo, apenas passa o caminho ao yt-dlp;
- Jina com marcador de snapshot cacheado é retornado como `UNVERIFIED_EXTERNAL_CONTENT`, não como sucesso;
- busca V2EX só é aceita quando o conteúdo contém sinal de todos os termos do query; a API pública não fornece busca textual estruturada;
- YouTube search pode funcionar sem login, mas metadados de vídeo podem exigir cookies por anti-bot;
- o plugin `hermes-omega` continua observador e sem tools/provider/network.

## Testes

```bash
PYTHONDONTWRITEBYTECODE=1 \
  /opt/data/.venvs/agent-reach-1.5.0/bin/python \
  -m unittest discover -s tests -p 'test_*.py' -v

PYTHONDONTWRITEBYTECODE=1 \
  /opt/data/.venvs/agent-reach-1.5.0/bin/python protocol_smoke.py

PYTHONDONTWRITEBYTECODE=1 \
  /opt/data/.venvs/agent-reach-1.5.0/bin/python external_smoke.py

PYTHONDONTWRITEBYTECODE=1 \
  /opt/data/.venvs/agent-reach-1.5.0/bin/python semantic_holdout.py
```

O holdout usa inputs públicos sem oracle, um processo candidato/HOME/CWD isolado e um oracle HTTPS carregado somente depois da predição. Resultado válido atual: `INCONCLUSIVE`, `10` casos, `4/4` semanticamente pontuados, anchor recall `1.0`, V2EX não verificável, Bilibili/GitHub/Exa com limitações externas. Isso não demonstra qualidade semântica geral.

O catálogo federado `omega_federation_catalog.json` registra os quatro MCPs e três plugins ativos observados, além de dois registros bundled desabilitados para rollback, com allowlist de capacidades, bloqueios de efeitos e decisões pendentes. Ele é metadata-only e não substitui os servidores nativos.
