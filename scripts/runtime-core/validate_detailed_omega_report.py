#!/usr/bin/env python3
from __future__ import annotations
import hashlib, json, re
from pathlib import Path
from pypdf import PdfReader

ROOT=Path('${OMEGA_SOURCE_ROOT}')
PDF=ROOT/'reports/HERMES_OMEGA_DETAILED_REPORT.pdf'
MD=ROOT/'reports/HERMES_OMEGA_DETAILED_REPORT.md'
OUT=ROOT/'reports/HERMES_OMEGA_DETAILED_REPORT.validation.json'
if not PDF.exists() or not PDF.stat().st_size: raise SystemExit('PDF_MISSING_OR_EMPTY')
raw=PDF.read_bytes()
if not raw.startswith(b'%PDF-'): raise SystemExit('PDF_SIGNATURE_INVALID')
reader=PdfReader(str(PDF),strict=True)
if reader.is_encrypted or not reader.pages: raise SystemExit('PDF_PARSE_OR_ENCRYPTION_FAILURE')
text='\n'.join(page.extract_text() or '' for page in reader.pages)
markers=[
 'HERMES OMEGA','Executive summary','Arquitetura completa','Segurança: casos e falhas','Memória','Recovery e chaos','CRON e aprendizagem','Gaps iniciais','Gaps Part 3','Gates de produção','Erros e discrepâncias','Decisão e recomendações','Não-claims','SEC-SECRETS-001','BLOCKED_FOR_REMEDIATION','memory_semantic','cron_25_real_runs','HOREP-VALIDATION-001','20260825T143534Z'
]
missing=[m for m in markers if m.lower() not in text.lower()]
if missing: raise SystemExit('MISSING_MARKERS:'+','.join(missing))
md_text=MD.read_text(encoding='utf-8')
if len(md_text)<30000: raise SystemExit('MARKDOWN_TOO_SHORT')
result={
 'pdf_path':str(PDF), 'markdown_path':str(MD), 'pdf_exists':True,
 'pdf_openable':True, 'pdf_unencrypted':not reader.is_encrypted,
 'bytes':len(raw), 'page_count':len(reader.pages),
 'extracted_text_chars':len(text), 'markdown_chars':len(md_text),
 'required_markers':len(markers), 'missing_markers':missing,
 'sha256':hashlib.sha256(raw).hexdigest(),
 'markdown_sha256':hashlib.sha256(md_text.encode()).hexdigest(),
 'validation_status':'PASS'
}
OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,sort_keys=True))
