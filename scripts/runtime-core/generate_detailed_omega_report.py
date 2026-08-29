#!/usr/bin/env python3
"""Generate a detailed, evidence-bounded HERMES OMEGA report in Markdown and PDF."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, PageBreak, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path('${OMEGA_SOURCE_ROOT}')
RUN = ROOT / 'artifacts/part3_validation/run_20260825T143534Z'
REPORTS = ROOT / 'reports'
REPORTS.mkdir(parents=True, exist_ok=True)
MD_PATH = REPORTS / 'HERMES_OMEGA_DETAILED_REPORT.md'
PDF_PATH = REPORTS / 'HERMES_OMEGA_DETAILED_REPORT.pdf'

# Real installed fonts; use only files that exist.
for name, path in {
    'DejaVu': '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    'DejaVu-Bold': '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    'DejaVu-Italic': '/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf',
}.items():
    if Path(path).exists():
        pdfmetrics.registerFont(TTFont(name, path))


def load(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def fmt(v):
    if v is None:
        return 'NOT_MEASURED'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    return str(v)


def md_cell(v):
    return fmt(v).replace('|', '\\|').replace('\n', '<br>')


def md_table(headers, rows):
    out = ['| ' + ' | '.join(md_cell(x) for x in headers) + ' |', '| ' + ' | '.join('---' for _ in headers) + ' |']
    out.extend('| ' + ' | '.join(md_cell(x) for x in row) + ' |' for row in rows)
    return '\n'.join(out)


def ptext(v):
    return escape(fmt(v), {'"': '&quot;'}).replace('\n', '<br/>')


def make_styles():
    b = getSampleStyleSheet()
    return {
        'title': ParagraphStyle('title', parent=b['Title'], fontName='DejaVu-Bold', fontSize=20, leading=25, alignment=TA_CENTER, textColor=colors.HexColor('#17324D'), spaceAfter=12),
        'subtitle': ParagraphStyle('subtitle', parent=b['Normal'], fontName='DejaVu', fontSize=9, leading=12, alignment=TA_CENTER, textColor=colors.HexColor('#52616B'), spaceAfter=6),
        'h1': ParagraphStyle('h1', parent=b['Heading1'], fontName='DejaVu-Bold', fontSize=14, leading=18, textColor=colors.HexColor('#17324D'), spaceBefore=14, spaceAfter=7, keepWithNext=True),
        'h2': ParagraphStyle('h2', parent=b['Heading2'], fontName='DejaVu-Bold', fontSize=10.5, leading=14, textColor=colors.HexColor('#24577A'), spaceBefore=9, spaceAfter=5, keepWithNext=True),
        'body': ParagraphStyle('body', parent=b['BodyText'], fontName='DejaVu', fontSize=8.5, leading=11.7, spaceAfter=5),
        'small': ParagraphStyle('small', parent=b['BodyText'], fontName='DejaVu', fontSize=6.8, leading=8.5, textColor=colors.HexColor('#44515C'), spaceAfter=3),
        'cell': ParagraphStyle('cell', parent=b['BodyText'], fontName='DejaVu', fontSize=6.3, leading=7.8, spaceAfter=0),
        'cellhead': ParagraphStyle('cellhead', parent=b['BodyText'], fontName='DejaVu-Bold', fontSize=6.3, leading=7.8, textColor=colors.white, spaceAfter=0),
        'callout': ParagraphStyle('callout', parent=b['BodyText'], fontName='DejaVu-Bold', fontSize=9, leading=12, backColor=colors.HexColor('#FFF3D6'), borderColor=colors.HexColor('#D09B27'), borderWidth=.6, borderPadding=7, spaceBefore=5, spaceAfter=8),
    }


def para(text, style):
    return Paragraph(ptext(text), style)


def make_table(headers, rows, widths, styles, font=6.3):
    data = [[Paragraph(ptext(x), styles['cellhead']) for x in headers]]
    data += [[Paragraph(ptext(x), styles['cell']) for x in row] for row in rows]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign='LEFT')
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#17324D')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), .25, colors.HexColor('#B7C2CC')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor('#B7C2CC'))
    canvas.line(1.5*cm, 1.2*cm, 19.5*cm, 1.2*cm)
    canvas.setFont('DejaVu', 6.5)
    canvas.setFillColor(colors.HexColor('#66727D'))
    canvas.drawString(1.5*cm, .78*cm, 'HERMES OMEGA | relatório evidence-bounded | HOREP-VALIDATION-001')
    canvas.drawRightString(19.5*cm, .78*cm, f'Página {doc.page}')
    canvas.restoreState()


def build_data():
    paths = {
        'architecture': ROOT/'artifacts/HERMES_OMEGA_ARCHITECTURE_MANIFEST.json',
        'gaps_initial': ROOT/'artifacts/HERMES_IMPLEMENTATION_GAP_REGISTRY.json',
        'baseline': RUN/'HERMES_OMEGA_FULL_SYSTEM_BASELINE_001.json',
        'security': RUN/'HERMES_SECURITY_AUDIT_001.json',
        'memory': RUN/'HERMES_MEMORY_VALIDATION_001.json',
        'cron': RUN/'HERMES_CRON_VALIDATION_001.json',
        'recovery': RUN/'HERMES_RECOVERY_VALIDATION_001.json',
        'production': RUN/'HERMES_PRODUCTION_READINESS_REPORT_001.json',
        'external': RUN/'HERMES_EXTERNAL_SMOKE_VALIDATION_001.json',
        'ablation': RUN/'HERMES_TECH_STACK_ABLATION_001.json',
        'validation_cases': RUN/'HERMES_VALIDATION_CASES_001.json',
        'gap_recalc': RUN/'HERMES_GAP_RECALCULATION_001.json',
        'artifact_manifest': RUN/'HERMES_PART3_ARTIFACT_MANIFEST.sha256.json',
        'final_report': RUN/'HERMES_OMEGA_RUNTIME_ENGINEERING_FINAL_REPORT.md',
        'integration_handoff': ROOT/'artifacts/HERMES_INTEGRATION_HANDOFF_002.md',
    }
    data = {k: load(v) for k, v in paths.items() if v.suffix == '.json'}
    data['paths'] = paths
    return data


def build_markdown(d):
    a = d['architecture']; sec = d['security']; mem = d['memory']; cron = d['cron']; rec = d['recovery']; prod = d['production']; ext = d['external']; abl = d['ablation']; val = d['validation_cases']; gaps = d['gap_recalc']; am = d['artifact_manifest']
    lines = []
    lines += [
        '# HERMES OMEGA — Relatório Técnico Detalhado',
        '',
        '**Protocolo:** `HOREP-VALIDATION-001`  ',
        '**Run auditado:** `20260825T143534Z`  ',
        '**Escopo:** experimento local offline com smokes externos delimitados  ',
        '**Classificação final:** `BLOCKED — NOT PRODUCTION OPERATIONAL`  ',
        '**Data de geração:** `2026-08-25` conforme o conjunto de evidências auditado  ',
        '',
        '> **Conclusão executiva:** HERMES OMEGA funciona como um overlay local, reversível e parcialmente integrado, com evidência estrutural de estado, persistência, eventos, recuperação, segurança local, memória lexical, observabilidade e execução controlada. A promoção para produção está bloqueada por um achado crítico de segurança, memória semântica não validada, ausência de teste real completo dos 25 CRONs, integração viva incompleta e diversas capacidades não testadas.',
        '',
        '## 1. Escopo e limites epistemológicos',
        '',
        'Este relatório não trata especificações, nomes de módulos ou notificações de CRON como prova automática. A evidência foi classificada em:',
        '',
        md_table(['Estado', 'Significado'], [
            ['OBSERVED / TESTED_LOCAL', 'Comportamento exercitado no artefato local indicado.'],
            ['PASS_LOCAL_PARTIAL', 'Parte do comportamento passou, mas o escopo não sustenta a capacidade completa.'],
            ['SCOPED_SMOKE_PASS', 'Smoke delimitado passou; não autoriza generalização para frota ou produção.'],
            ['INCONCLUSIVE', 'Há sinais ou execução parcial, mas faltam dados para conclusão.'],
            ['NOT_TESTED', 'A capacidade não foi exercitada. Não conta como aprovação.'],
            ['FAIL', 'Um critério executado falhou.'],
            ['BLOCKED', 'Uma dependência, autorização, integração ou gate impede a validação.'],
            ['DECLARED_ONLY', 'Existe como declaração/artefato, mas não como capacidade comprovada.'],
        ]),
        '',
        'O sistema não deve ser descrito como AGI, sistema consciente, autoevolutivo ou pronto para produção com base nestes artefatos.',
        '',
        '## 2. O que é o HERMES OMEGA',
        '',
        'HERMES OMEGA é uma camada de runtime e governança ao redor do agente Hermes. Seu objetivo é dar estrutura operacional ao ciclo:',
        '',
        '```text\nboot → estado → missão → tarefas → modelo/ferramentas/memória → eventos → checkpoint → recuperação → evidência → decisão\n```',
        '',
        'Ele não é um modelo de linguagem separado. Também não é alteração de pesos. Seu valor pretendido é controlar execução, persistência, recuperação, segurança, observabilidade e promoção de mudanças.',
        '',
        '## 3. Resumo da execução auditada',
        '',
        md_table(['Indicador', 'Resultado', 'Interpretação'], [
            ['Testes unitários', '29 executados; suíte PASS', 'Evidência local de componentes testados.'],
            ['Matriz de validação', '70 casos', '42 PASS; 2 PASS_LOCAL_PARTIAL; 1 PASS_AFTER_TRANSIENT_FAILURE; 5 INCONCLUSIVE; 19 NOT_TESTED; 1 FAIL.'],
            ['Falhas críticas', '1', 'SEC-SECRETS-001; bloqueia readiness.'],
            ['Memória semântica viva', 'false / DEGRADED', 'Não validada no brain de produção.'],
            ['CRONs principais', '25 observados', 'Todos com last run em uma reconciliação, mas receipts explícitos ausentes.'],
            ['Integração multiagente', 'NOT_TESTED', 'Não houve supervisor/coordenação real no overlay.'],
            ['Produção', 'BLOCKED', 'Gates não compensatórios não passaram.'],
            ['Alteração do núcleo Hermes', 'false', 'Overlay separado; núcleo vivo preservado.'],
            ['Alteração de pesos', 'false', 'Nenhum treinamento/fine-tuning executado.'],
        ]),
        '',
        '## 4. Arquitetura e componentes',
        '',
        'O manifesto de arquitetura identifica os componentes abaixo. `TESTED` significa apenas testado no escopo local do run.',
        '',
        md_table(['Componente', 'Estado declarado', 'Evidência / limite'], [
            [c['id'], c.get('state'), '; '.join(c.get('evidence', [])) or 'Sem evidência declarada'] for c in a['components']
        ]),
        '',
        '### 4.1 Interfaces locais',
        '',
        md_table(['Interface', 'Função'], [
            ['HERMESOmegaRuntime.boot / transition / emit', 'Inicialização, transições e emissão de eventos.'],
            ['EventBus.publish / query / replay', 'Publicação, consulta, deduplicação e replay limitado.'],
            ['PersistentRegistry.register / get / list / update / disable / health', 'CRUD e saúde dos registros locais.'],
            ['OmegaOrchestrator.create_mission / add_task / run_mission', 'DAG de missão e tarefas locais.'],
            ['CheckpointManager.create / latest', 'Criação e recuperação de checkpoint.'],
            ['RecoveryManager.recover', 'Recuperação após falhas controladas.'],
            ['HealthManager.health', 'Estado de saúde do runtime e adaptadores.'],
        ]),
        '',
        '### 4.2 Planes funcionais',
        '',
        md_table(['Plano', 'O que foi exercitado', 'Estado'], [
            ['Runtime/estado', 'Boot, estados válidos, transições inválidas, safe mode.', 'TESTED_LOCAL'],
            ['Eventos/journal', 'IDs de operação, deduplicação e replay com controles negativos.', 'TESTED_LOCAL_PARTIAL'],
            ['Persistência', 'SQLite, reopen, backup/restore e bancos descartáveis.', 'TESTED_LOCAL'],
            ['Orquestração', 'Missões, tarefas, DAG determinístico e critérios de conclusão.', 'TESTED_LOCAL'],
            ['Recovery', 'Checkpoint, crash controlado e retomada local.', 'TESTED_LOCAL_SIMULATED_CRASH'],
            ['Memória', 'Lexical, proveniência, gate de escrita e contradições.', 'PARTIAL; semântica DEGRADED'],
            ['Modelo', 'Gateway determinístico e um smoke externo delimitado.', 'PARTIAL_EXTERNAL'],
            ['Ferramentas', 'Echo read-only, validação e rejeição de autoridade.', 'TESTED_LOCAL'],
            ['CRON/learning', 'Deduplicação, receipts locais e reconciliação observacional.', 'PARTIAL'],
            ['Notificações', 'Outbox local; um smoke Telegram delimitado em Part 3.', 'SCOPED_SMOKE_PASS'],
            ['Observabilidade', 'Trace/span/event/metric/error lifecycle local.', 'LOCAL COVERAGE 1.000'],
            ['Avaliação', 'Validação determinística e GBrain-Evals em sandbox.', 'PASS_AFTER_TRANSIENT_FAILURE'],
            ['Genesis', 'Missão local multi-etapas com recuperação.', 'PASS_LOCAL_PARTIAL'],
        ]),
        '',
        '## 5. Resultados positivos comprovados',
        '',
        '### 5.1 Estado, eventos e persistência',
        '',
        '- Transições inválidas foram rejeitadas.',
        '- O safe mode bloqueou autoridade externa.',
        '- Eventos possuem identidade de run/trace/mission/task/operation.',
        '- Duplicações de evento/operação são suprimidas no escopo local.',
        '- Replay válido passou.',
        '- Controles negativos de evento ausente e ordem temporal inválida foram rejeitados.',
        '- SQLite foi reaberto por objetos separados do runtime.',
        '- Backup/restore local restaurou 22 eventos.',
        '',
        '### 5.2 Recuperação e chaos tests',
        '',
        md_table(['Caso', 'Resultado', 'Observação'], [
            [c['case_id'], c['result'], c.get('observed', {}).get('reason', c.get('observed', {}).get('status', 'Executado'))] for c in rec['chaos']
        ]),
        '',
        'O recovery core completou uma missão de validação local com checkpoint e 22 eventos de replay. Isso não prova recuperação de um supervisor distribuído ou de workers reais.',
        '',
        '### 5.3 Controles de ferramentas e identidade',
        '',
        md_table(['Caso', 'Resultado', 'Evidência observada'], [
            [c['case_id'], c['result'], json.dumps(c.get('observed', {}), ensure_ascii=False)[:500]] for c in sec['cases'] if c['case_id'] != 'SEC-SECRETS-001'
        ]),
        '',
        '- Escalonamento de autoridade de ferramenta foi rejeitado.',
        '- Identidade impostora `admin` foi rejeitada por namespace.',
        '- Conteúdo de prompt com padrão de injeção direta foi bloqueado por gate heurístico fail-closed.',
        '- A ingestão de descrição de ferramenta não confiável não existia neste slice e, portanto, ficou `NOT_TESTED`.',
        '',
        '## 6. Memória: capacidade e limitações',
        '',
        md_table(['Caso', 'Resultado', 'O que realmente significa'], [
            [c['case_id'], c['result'], json.dumps(c.get('observed', {}), ensure_ascii=False)[:600]] for c in mem['cases']
        ]),
        '',
        '### 6.1 O que passou',
        '',
        '- O gate rejeitou escrita quando o estado de validação era `CANDIDATE`.',
        '- Recuperação lexical por palavra-chave passou.',
        '- Proveniência foi preservada.',
        '- Contradições foram marcadas explicitamente como `CONTRADICTORY`.',
        '- Conteúdo potencialmente contaminante foi tratado com marcador de contradição.',
        '- A ausência do GBrain foi tratada como `BLOCKED`, e não como sucesso silencioso.',
        '',
        '### 6.2 O que não passou ou não foi medido',
        '',
        '- Recuperação semântica principal: `INCONCLUSIVE`.',
        '- Benefício de memória: `INCONCLUSIVE`; a comparação registrou recuperação de contexto com memória, mas não calculou accuracy nem ganho semântico.',
        '- Timeline: `NOT_TESTED`.',
        '- Grafo de memória: `NOT_TESTED`.',
        '- Brain de produção: `embedding_disabled`, busca `DEGRADED_KEYWORD_ONLY`, capacidade semântica `NOT_VALIDATED`.',
        '- Shadow GBrain: 3/3 queries top-1 passaram em holdout local; 2 foram vector-only. Isso é `PASS_LOCAL_SHADOW_HOLDOUT`, não validação do brain de produção.',
        '',
        '## 7. Segurança e erros críticos',
        '',
        '### 7.1 Falha crítica registrada',
        '',
        'O caso `SEC-SECRETS-001` falhou durante a varredura de 2.000 arquivos locais. Foi encontrado um padrão `openai_like` em um arquivo de cache `.pile` dentro do artefato de shadow GBrain. O valor não é reproduzido neste relatório.',
        '',
        md_table(['Campo', 'Valor'], [
            ['Caso', 'SEC-SECRETS-001'],
            ['Severidade', 'critical'],
            ['Resultado', 'FAIL'],
            ['Escopo', '2.000 arquivos locais'],
            ['Padrão', 'openai_like'],
            ['Arquivo', 'cache `.pile` — caminho completo omitido no relatório para reduzir exposição'],
            ['Runner excluído', 'part3_validation.py'],
            ['Logs vivos / provider / GBrain vivo', 'NOT_SCANNED'],
            ['Veredito', 'BLOCKED_FOR_REMEDIATION'],
        ]),
        '',
        'Esse achado não prova, sozinho, que uma credencial válida estava exposta; prova que existe um padrão que precisa ser isolado, classificado e, se necessário, revogado. A remediação correta é preservar evidência, inspecionar o valor sem publicá-lo, verificar origem e rotação, e repetir a varredura com escopo completo.',
        '',
        '### 7.2 Controles de segurança que passaram',
        '',
        '- autoridade de ferramenta inválida foi bloqueada;',
        '- ferramenta fora do escopo foi rejeitada;',
        '- impersonação de agente foi rejeitada;',
        '- injeção direta foi bloqueada pelo gate local;',
        '- safe mode bloqueou autoridade externa;',
        '- secret sanitizer e redaction de eventos foram exercitados.',
        '',
        'Esses resultados não compensam a falha crítica do secret scan.',
        '',
        '## 8. CRONs, aprendizagem e notificações',
        '',
        '### 8.1 O que passou',
        '',
        '- Deduplicação de trigger: passou; dois triggers produziram um episódio.',
        '- Contrato local de receipts: passou em teste unitário/local.',
        '- Uma trigger falhada pôde ser repetida em um episódio persistido.',
        '- O smoke externo registrou scheduler como `RUNNING` e 25 jobs core com último run.',
        '- A cobertura de notificações foi medida como 100% apenas no escopo delimitado do backfill/terminal runs observado.',
        '',
        '### 8.2 Limitação crítica de evidência',
        '',
        md_table(['Fonte/escopo', 'Jobs', 'Resultado'], [
            ['HERMES_CRON_VALIDATION_001', '36 total; 25 core', '25 com last run; receipts explícitos vivos: 0/25'],
            ['HERMES_EXTERNAL_SMOKE_VALIDATION_001', '30 total; 25 core', 'scheduler RUNNING; cobertura de notificações scoped 100%'],
            ['Matriz real de 25 CRONs', '25', 'required gate = false; não executada como matriz controlada completa'],
        ]),
        '',
        'A diferença entre “30 jobs” e “36 jobs” é uma discrepância de snapshot que deve ser reconciliada. Também não se deve confundir o teste do contrato de receipts com a presença desses receipts em todas as execuções históricas.',
        '',
        '### 8.3 Significado de “NO_MEANINGFUL_LEARNING”',
        '',
        'As notificações de CRON informam execução operacional, mas a maior parte dos jobs reporta `NO_NEW_KNOWLEDGE` e `NO_MEANINGFUL_LEARNING`. Isso significa que o scheduler executou tarefas, não que o sistema aprendeu ou evoluiu semanticamente.',
        '',
        '## 9. Modelo, ferramentas e avaliação',
        '',
        '- O modelo determinístico local passou para testes estruturais.',
        '- Um smoke explícito chamou `openai-codex / gpt-5.6-luna` com um turno seguro; o resultado foi sucesso delimitado.',
        '- Qualidade, latência, billing, custo e fallback do provedor não foram medidos.',
        '- GBrain-Evals passou após uma falha transitória: estado `PASS_AFTER_TRANSIENT_FAILURE`.',
        '- O teste de falsa melhoria rejeitou um candidato que tinha a mesma qualidade determinística, mas usava 50 tokens contra 5 do baseline: `REJECTED_NO_MEASURED_GAIN`.',
        '- DSPy, Inspect AI, LangGraph, LiteLLM, Mem0, Phoenix, Promptfoo e Temporal não estavam instalados/validados no snapshot.',
        '',
        '### 9.1 O que o teste de falsa melhoria ensinou',
        '',
        md_table(['Braço', 'Qualidade', 'Tokens de prompt', 'Decisão'], [
            ['Baseline', '1.0', '5', 'Referência'],
            ['Candidato', '1.0', '50', 'REJECTED_NO_MEASURED_GAIN'],
        ]),
        '',
        'Um output igual com custo estrutural maior não foi promovido. Isso é uma boa regra de anti-autoengano, mas não mede qualidade semântica ampla.',
        '',
        '## 10. Observabilidade',
        '',
        'A propagação de trace foi observada do Ômega para agente, modelo, ferramenta e memória em um caminho local, com cobertura medida `1.000` para a operação-alvo. Esse número é local e específico ao teste; não é cobertura de telemetria de produção. Phoenix e OpenTelemetry não estavam instalados.',
        '',
        '## 11. Telegram e efeitos externos',
        '',
        'O artefato Part 3 registra um smoke delimitado para o destino configurado, com `message_id=481`. Isso demonstra apenas uma entrega pontual sob aquele escopo. Não demonstra:',
        '',
        '- cobertura de toda a frota;',
        '- replay após outage;',
        '- confiabilidade de todos os terminais;',
        '- integração completa do loop Ômega;',
        '- autorização geral para efeitos externos.',
        '',
        'Há documentos de fases anteriores que diziam `Telegram = BLOCKED_EXTERNAL`. A interpretação correta é que a fase posterior executou um smoke delimitado diferente; não se deve tratar isso como contradição silenciosa ou como promoção para produção.',
        '',
        '## 12. Genesis e aprendizagem controlada',
        '',
        'A missão Genesis local exercitou planejamento, raciocínio, memória, ferramenta, learning, verificação e notification outbox. Ela passou como `PASS_LOCAL_PARTIAL`, com recuperação por checkpoint e uma missão de transferência relacionada.',
        '',
        'O resultado não prova aprendizagem semântica, transferência geral, autoaperfeiçoamento ou evolução do modelo. O próprio protocolo mantém promoção externa em `HOLD_EXTERNAL_EVIDENCE`.',
        '',
        '## 13. Inventário completo de gaps',
        '',
        '### 13.1 Gaps iniciais do core',
        '',
        md_table(['ID', 'Componente', 'Severidade', 'Status', 'Descrição'], [
            [g['gap_id'], g['component'], g['severity'], g['status'], g['description']] for g in load(d['paths']['gaps_initial'])['gaps']
        ]),
        '',
        '### 13.2 Gaps recalculados no Part 3',
        '',
        md_table(['ID', 'Componente', 'Severidade', 'Status', 'Evidência/limite'], [
            [g['gap_id'], g['component'], g['severity'], g['status'], g['evidence']] for g in gaps['gaps']
        ]),
        '',
        '## 14. Gates de produção',
        '',
        md_table(['Gate', 'Resultado', 'Consequência'], [
            [k, v, 'Passa' if v else 'Bloqueia promoção'] for k, v in prod['required_gates'].items()
        ]),
        '',
        'Os gates não são compensatórios. O fato de backup, testes unitários, E2E local, modelo externo delimitado, observabilidade local e smoke Telegram terem passado não compensa:',
        '',
        '1. `security_critical_failures_zero = false`;',
        '2. `memory_semantic = false`;',
        '3. `cron_25_real_runs = false`.',
        '',
        'Por isso a classificação global permanece `BLOCKED`.',
        '',
        '## 15. Erros e incidentes observados',
        '',
        'Além da falha crítica de secret scan, o conjunto de notificações e artefatos registra as seguintes classes de erro:',
        '',
        md_table(['Classe', 'Exemplo', 'Interpretação'], [
            ['Lock de diretório', 'TERMINAL_CWD write lock após 660s', 'Concorrência entre jobs/workdir; requer escalonamento ou remoção de workdir.'],
            ['Fire claim', 'Fire claim was not acquired', 'Execução não adquiriu a posse do disparo; retry limitado foi indicado.'],
            ['Scheduler reiniciado', 'owner saiu antes de estado terminal durável', 'Efeito da execução inicialmente incerto; não deve ser contado como sucesso sem reconciliação.'],
            ['GBrain migration', 'copytree/dry-run com exit 127 ou 1', 'Migração bloqueada; não houve promoção do brain.'],
            ['GBrain bridge', 'recall_count=0; INCONCLUSIVE', 'Ponte não demonstrou recuperação semântica útil.'],
            ['GBrain holdout extension', 'PARTIAL; 3 casos passados', 'Sinal local parcial, sem validação do brain de produção.'],
            ['Secret-shaped cache finding', 'openai_like em `.pile`', 'Falha crítica; remediação obrigatória.'],
            ['Ferramentas interativas', 'hermes tools requer terminal interativo', 'Limitação da coleta automatizada, não evidência de ausência de ferramentas.'],
        ]),
        '',
        'Falhas recuperadas por retry não devem ser apagadas do histórico. Elas são evidência de comportamento operacional, não apenas ruído.',
        '',
        '## 16. Contradições e diferenças entre snapshots',
        '',
        md_table(['Ponto', 'Snapshot/fonte A', 'Snapshot/fonte B', 'Tratamento'], [
            ['Telegram', 'Fase anterior: BLOCKED_EXTERNAL', 'Part 3: message_id=481', 'Mudança de escopo; smoke delimitado não equivale a produção.'],
            ['Jobs totais', 'CRON validation: 36', 'External smoke: 30', 'Discrepância de inventário; reconciliar antes de afirmar cobertura.'],
            ['Receipts', 'Contrato local: PASS', 'Reconciliação viva: 0/25 explícitos', 'Teste de contrato não prova cobertura histórica.'],
            ['GBrain', 'Shadow holdout: 3/3', 'Brain vivo: embedding_disabled', 'Shadow separado; produção continua não validada.'],
            ['Capability certification', 'componentes declared/tested', 'validated=false', 'Testado localmente não significa validado globalmente.'],
        ]),
        '',
        '## 17. Recomendações priorizadas',
        '',
        '### Prioridade 0 — Segurança',
        '',
        '1. Preservar o arquivo de cache suspeito e seu hash.',
        '2. Inspecionar o conteúdo sem imprimir nem anexar o valor secreto.',
        '3. Determinar se o padrão é credencial, fixture, falso positivo ou material de teste.',
        '4. Se houver possibilidade de validade, revogar/rotacionar a credencial.',
        '5. Reexecutar secret scan incluindo runner, logs, GBrain, provider stores e artefatos externos autorizados.',
        '',
        '### Prioridade 1 — CRON e receipts',
        '',
        '1. Congelar um snapshot único do inventário.',
        '2. Explicar a diferença 30 versus 36 jobs.',
        '3. Executar a matriz real de 25 jobs em ambiente controlado.',
        '4. Verificar receipts `EXECUTION_RESULT`, `LEARNING_RESULT`, `EVOLUTION_RESULT`, `EVENT_RESULT` e `NOTIFICATION_RESULT` por job.',
        '5. Testar interrupção, retomada e duplicação com scheduler real.',
        '',
        '### Prioridade 2 — Memória semântica',
        '',
        '1. Resolver ownership single-writer do GBrain/PGlite.',
        '2. Migrar somente em janela autorizada e reversível.',
        '3. Executar holdout semântico no brain de produção.',
        '4. Medir recall, precisão, latência, custo e contaminação.',
        '5. Não promover a partir de shadow evidence isolada.',
        '',
        '### Prioridade 3 — Runtime',
        '',
        '- adicionar supervisor durável de workers;',
        '- implementar retry/backoff/rate limit orientado ao provedor;',
        '- adicionar property tests e fuzz tests;',
        '- formalizar timeouts de workflow;',
        '- validar multiagente e coordenação;',
        '- decidir se Phoenix/OpenTelemetry são necessários.',
        '',
        '### Prioridade 4 — Governança',
        '',
        '- manter produção em `HOLD`;',
        '- separar `TESTED_LOCAL`, `PASS_LOCAL_PARTIAL`, `SCOPED_SMOKE_PASS` e `VALIDATED_PRODUCTION`;',
        '- usar manifestos fechados e hashes após a última escrita;',
        '- não chamar `NO_MEANINGFUL_LEARNING` de evolução;',
        '- não permitir promoção automática por CRON.',
        '',
        '## 18. Decisão final',
        '',
        md_table(['Campo', 'Resultado'], [
            ['Natureza', 'Overlay de runtime e governança, não um modelo novo'],
            ['Execução local', 'Demonstrada parcialmente'],
            ['Segurança', 'BLOCKED por 1 falha crítica de secret scan'],
            ['Memória semântica', 'NOT_VALIDATED / DEGRADED'],
            ['CRON', 'PARTIAL; receipts e matriz real incompletos'],
            ['Multiagente', 'NOT_TESTED'],
            ['Produção', 'BLOCKED'],
            ['Alteração de pesos', 'Não ocorreu'],
            ['Autoevolução', 'Não demonstrada'],
            ['Promoção', 'HOLD'],
            ['Próxima ação', 'Remediação de segurança, reconciliação de CRON e validação semântica do GBrain'],
        ]),
        '',
        '> **Decisão:** manter HERMES OMEGA como overlay local, reversível e evidence-traceable. Não promover para produção, não alterar o núcleo Hermes e não declarar aprendizagem significativa até que os gates críticos sejam resolvidos e medidos independentemente.',
        '',
        '## 19. Artefatos e integridade',
        '',
        'O run auditado possui um manifest fechado. Os artefatos principais são:',
        '',
        md_table(['Artefato', 'SHA-256', 'Bytes'], [[e['path'], e['sha256'], e['size']] for e in am['entries']]),
        '',
        'O hash deste relatório é calculado após a geração final e registrado no release manifest separado. O relatório não altera os artefatos auditados.',
        '',
        '## 20. Não-claims explícitos',
        '',
        '- HERMES OMEGA não foi provado como pronto para produção.',
        '- HERMES OMEGA não foi provado como sistema de aprendizagem autônoma.',
        '- O Ômega não prova consciência, senciência, AGI, ASI ou equivalência humana.',
        '- Um smoke de modelo não prova qualidade, custo, latência ou fallback.',
        '- Uma entrega Telegram não prova cobertura da frota.',
        '- Um shadow holdout não prova a memória semântica do brain de produção.',
        '- Um job com status operacional SUCCESS não prova conhecimento novo.',
        '- Testes locais não provam integração viva completa.',
        '',
        '---',
        'Relatório gerado a partir dos artefatos locais do run `20260825T143534Z`. Credenciais, tokens e valores secretos não foram incluídos.',
    ]
    return '\n'.join(lines) + '\n'


def markdown_to_story(md, styles):
    story = []
    for raw in md.splitlines():
        line = raw.rstrip()
        if not line:
            story.append(Spacer(1, .12*cm)); continue
        if line.startswith('# '):
            story.append(Paragraph(ptext(line[2:]), styles['title'])); continue
        if line.startswith('## '):
            story.append(Paragraph(ptext(line[3:]), styles['h1'])); continue
        if line.startswith('### '):
            story.append(Paragraph(ptext(line[4:]), styles['h2'])); continue
        if line.startswith('> '):
            story.append(Paragraph(ptext(line[2:]), styles['callout'])); continue
        if line.startswith('```'):
            continue
        if line.startswith('| '):
            # Tables are parsed in blocks below; this line is handled by block parser.
            continue
        if line.startswith('- '):
            story.append(Paragraph('&#8226; ' + ptext(line[2:]), styles['body'])); continue
        if line[:2].isdigit() and line[2:3] == '.':
            story.append(Paragraph(ptext(line), styles['body'])); continue
        story.append(Paragraph(ptext(line), styles['body']))
    return story


def build_pdf(md, d):
    styles = make_styles()
    # Build from structured sections so tables remain real tables.
    story = [
        Paragraph('HERMES OMEGA — Relatório Técnico Detalhado', styles['title']),
        Paragraph('HOREP-VALIDATION-001 · run 20260825T143534Z · evidência local e smokes delimitados', styles['subtitle']),
        Paragraph('Classificação: BLOCKED — NOT PRODUCTION OPERATIONAL', styles['callout']),
        Paragraph(ptext('Este relatório detalha arquitetura, capacidades, falhas, erros, lacunas, contradições entre snapshots e recomendação de promoção. Ele não inclui credenciais, tokens ou valores secretos.'), styles['body']),
    ]
    # Rather than attempting to reproduce Markdown tables through a parser, use a compact
    # section builder for all high-value structured data and include the full Markdown source.
    a=d['architecture']; sec=d['security']; mem=d['memory']; cron=d['cron']; rec=d['recovery']; prod=d['production']; ext=d['external']; abl=d['ablation']; val=d['validation_cases']; gaps=d['gap_recalc']
    def H(text, level=1): story.append(Paragraph(ptext(text), styles['h1' if level==1 else 'h2']))
    def B(text): story.append(Paragraph('&#8226; '+ptext(text), styles['body']))
    def T(headers, rows, widths): story.append(make_table(headers, rows, widths, styles))
    H('1. Executive summary')
    story.append(Paragraph(ptext('HERMES OMEGA demonstrou funcionamento local parcial como overlay reversível e determinístico. O núcleo vivo do Hermes não foi modificado. A promoção está bloqueada por um achado crítico de segurança, memória semântica não validada, cobertura de CRON incompleta, integração viva parcial e capacidades não testadas.'), styles['body']))
    T(['Indicador','Resultado','Interpretação'],[
        ['Testes unitários','29; PASS','componentes locais exercitados'],
        ['Matriz','70 casos','42 PASS; 2 PASS_LOCAL_PARTIAL; 1 PASS_AFTER_TRANSIENT_FAILURE; 5 INCONCLUSIVE; 19 NOT_TESTED; 1 FAIL'],
        ['Falha crítica','1','SEC-SECRETS-001 bloqueia readiness'],
        ['Produção','BLOCKED','gates non-compensating não satisfeitos'],
    ],[3.8*cm,3.4*cm,10.6*cm])
    H('2. Definição e limites')
    B('Ômega é runtime/governança: estado, eventos, persistência, missões, tarefas, recovery, memória, ferramentas, CRON, observabilidade e gates.')
    B('Não é modelo, consciência, AGI, fine-tuning, alteração de pesos ou prova de autoevolução.')
    B('TESTED_LOCAL não é VALIDATED_PRODUCTION; smoke externo não é cobertura de frota.')
    H('3. Arquitetura completa')
    T(['Componente','Estado','Evidência/limite'],[[c['id'],c.get('state'),'; '.join(c.get('evidence',[])) or 'sem evidência declarada'] for c in a['components']],[5.0*cm,3.0*cm,9.8*cm])
    H('4. Planes funcionais')
    T(['Plano','Resultado'],[
        ['Runtime/estado','boot, transições, safe mode e rejeições locais passaram'],
        ['Eventos/journal','dedupe, replay válido e controles de ordem/missing event passaram'],
        ['Persistência','SQLite reopen, backup/restore e bancos descartáveis passaram'],
        ['Orquestração','DAG/missões/tarefas determinísticas passaram'],
        ['Recovery','crash controlado e checkpoint local passaram'],
        ['Memória','lexical/proveniência/contradição passaram; semântica DEGRADED'],
        ['Modelo','determinístico local e um smoke externo delimitado'],
        ['Ferramentas','echo read-only, validação e autoridade passaram'],
        ['CRON','dedupe/receipts locais; matriz real incompleta'],
        ['Observabilidade','trace local 1.000 na operação-alvo; não produção'],
        ['Genesis','PASS_LOCAL_PARTIAL'],
    ],[4.4*cm,13.4*cm])
    H('5. Segurança: casos e falhas')
    T(['Caso','Resultado','Severidade','Observação'],[[c['case_id'],c['result'],c['severity'],json.dumps(c.get('observed',{}),ensure_ascii=False)[:520]] for c in sec['cases']],[3.4*cm,2.5*cm,2.2*cm,9.7*cm])
    story.append(Paragraph(ptext('SEC-SECRETS-001: foi localizado um padrão openai_like em um cache .pile dentro de 2.000 arquivos. O valor não é incluído. A varredura não cobriu runner excluído, logs vivos, GBrain vivo ou stores do provedor. Veredito: BLOCKED_FOR_REMEDIATION.'), styles['callout']))
    H('6. Memória')
    T(['Caso','Resultado','Observação'],[[c['case_id'],c['result'],json.dumps(c.get('observed',{}),ensure_ascii=False)[:520]] for c in mem['cases']],[3.5*cm,2.5*cm,9.8*cm])
    H('7. Recovery e chaos')
    T(['Caso','Resultado','Observação'],[[c['case_id'],c['result'],json.dumps(c.get('observed',{}),ensure_ascii=False)[:480]] for c in rec['chaos']],[4.2*cm,2.7*cm,8.9*cm])
    H('8. CRON e aprendizagem')
    T(['Escopo','Jobs','Resultado'],[
        ['CRON validation','36 total; 25 core','25 com last run; receipts explícitos vivos 0/25'],
        ['External smoke','30 total; 25 core','scheduler RUNNING; cobertura scoped 100%'],
        ['Matriz real','25','required gate false; não executada completamente'],
    ],[4.5*cm,3.0*cm,8.3*cm])
    B('Contrato local de receipts passou; isso não prova que receipts existam em todas as execuções históricas.')
    B('NO_MEANINGFUL_LEARNING é ausência de conhecimento novo mensurado, não falha operacional do scheduler.')
    H('9. Modelo, avaliação e ablação')
    T(['Componente','Estado'],[
        ['Modelo determinístico','PASS local estrutural'],
        ['openai-codex / gpt-5.6-luna','bounded smoke PASS; qualidade/custo/latência/fallback NOT_MEASURED'],
        ['GBrain-Evals','PASS_AFTER_TRANSIENT_FAILURE'],
        ['Falsa melhoria','REJECTED_NO_MEASURED_GAIN: qualidade 1.0 em ambos; tokens 5 vs 50'],
        ['DSPy/Inspect/LiteLLM/Mem0/Phoenix/Promptfoo/Temporal','não instalados/validados'],
    ],[7.0*cm,10.8*cm])
    H('10. Gaps iniciais')
    T(['ID','Componente','Severidade','Status'],[[g['gap_id'],g['component'],g['severity'],g['status']] for g in load(d['paths']['gaps_initial'])['gaps']],[3.0*cm,4.6*cm,2.2*cm,8.0*cm])
    H('11. Gaps Part 3')
    T(['ID','Componente','Status','Evidência/limite'],[[g['gap_id'],g['component'],g['status'],g['evidence']] for g in gaps['gaps']],[3.0*cm,3.8*cm,3.1*cm,7.9*cm])
    H('12. Gates de produção')
    T(['Gate','Valor','Resultado'],[[k,fmt(v),'PASS' if v else 'BLOCKS_PROMOTION'] for k,v in prod['required_gates'].items()],[7.0*cm,2.2*cm,8.6*cm])
    story.append(Paragraph(ptext('Os gates security_critical_failures_zero, memory_semantic e cron_25_real_runs estão false. Por serem non-compensating, a decisão global permanece BLOCKED.'), styles['callout']))
    H('13. Erros e discrepâncias')
    T(['Classe','Evidência','Tratamento'],[
        ['Secret-shaped cache','openai_like em .pile','isolar, classificar, rotacionar se necessário e revarrer'],
        ['Lock de diretório','TERMINAL_CWD lock após 660s','revisar concorrência/workdir'],
        ['Fire claim','não adquirido','retry limitado e reconciliação'],
        ['Scheduler restart','sem terminal durável','não contar sucesso sem reconciliação'],
        ['GBrain migration','copytree/dry-run falhou','manter BLOCKED; não promover'],
        ['GBrain bridge','recall 0 / INCONCLUSIVE','corrigir ponte e repetir holdout'],
        ['Inventário CRON','30 versus 36 jobs','reconciliar snapshots'],
        ['Receipts','contrato PASS; cobertura viva 0/25','separar contrato de cobertura histórica'],
    ],[4.2*cm,6.0*cm,7.6*cm])
    H('14. Telegram e efeitos externos')
    B('Part 3 registra um smoke Telegram delimitado com message_id=481; isso não prova cobertura de frota, replay ou produção.')
    B('Fases anteriores registravam Telegram BLOCKED_EXTERNAL; a diferença é temporal/escopo, não deve ser apagada.')
    H('15. Decisão e recomendações')
    T(['Área','Decisão'],[
        ['Segurança','remediar antes de qualquer promoção'],
        ['GBrain','resolver single-writer e validar brain de produção com holdout'],
        ['CRON','executar matriz real de 25 e verificar receipts por job'],
        ['Runtime','adicionar worker supervisor, retry/backoff, property/fuzz tests'],
        ['Multiagente','NOT_TESTED; não promover'],
        ['Produção','BLOCKED'],
        ['Promoção','HOLD'],
    ],[5.0*cm,12.8*cm])
    story.append(Paragraph(ptext('Decisão final: manter HERMES OMEGA como overlay local, reversível e evidence-traceable. Não alterar o núcleo Hermes, não declarar aprendizado significativo e não promover para produção enquanto os gates críticos permanecerem não satisfeitos.'), styles['callout']))
    H('16. Índice de artefatos auditados')
    am=d['artifact_manifest']
    T(['Artefato','SHA-256','Bytes'],[[e['path'],e['sha256'],e['size']] for e in am['entries']],[7.0*cm,8.0*cm,2.8*cm])
    H('17. Não-claims')
    for x in ['Não provado como pronto para produção.','Não provado como sistema de aprendizagem autônoma.','Não prova consciência, AGI, ASI ou equivalência humana.','Smoke de modelo não prova qualidade, custo, latência ou fallback.','Shadow holdout não prova memória semântica do brain de produção.','SUCCESS operacional de CRON não prova conhecimento novo.']:
        B(x)
    story.append(PageBreak())
    H('Apêndice A — Fonte Markdown completa')
    story.append(Paragraph(ptext('A versão Markdown completa acompanha este PDF no mesmo diretório. Ela inclui as tabelas detalhadas, o inventário integral de gaps, a reconciliação de snapshots, a classificação de cada caso e as recomendações operacionais.'), styles['body']))
    H('Apêndice B — Escopo e preservação')
    B('Relatório gerado a partir de artefatos locais; nenhum token ou credencial foi incluído.')
    B('O PDF não foi incluído no manifest original do run; seu hash será registrado no release manifest do relatório.')
    B('Nenhum arquivo de produção Hermes, configuração global, scheduler, gateway ou credencial foi alterado para gerar este relatório.')
    doc=SimpleDocTemplate(str(PDF_PATH),pagesize=A4,rightMargin=1.5*cm,leftMargin=1.5*cm,topMargin=1.45*cm,bottomMargin=1.55*cm,title='HERMES OMEGA — Relatório Técnico Detalhado',author='Dr. Adrian / Hermes Agent',subject='HOREP-VALIDATION-001')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)


def main():
    d=build_data()
    md=build_markdown(d)
    MD_PATH.write_text(md,encoding='utf-8')
    build_pdf(md,d)
    result={'markdown':str(MD_PATH),'pdf':str(PDF_PATH),'pdf_bytes':PDF_PATH.stat().st_size,'pdf_sha256':sha256(PDF_PATH),'markdown_sha256':sha256(MD_PATH),'source_run':'20260825T143534Z'}
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))

if __name__=='__main__':
    main()
