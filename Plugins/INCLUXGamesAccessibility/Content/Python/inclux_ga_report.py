"""Relatório HTML do INCLUX - Games Accessibility (o mesmo formato no Unity e no Unreal)."""
from __future__ import annotations

import html
from datetime import datetime
from typing import List

from inclux_ga_logo import DATA_URI as LOGO, FAVICON_URI as FAVICON
from inclux_ga_rules import ALL_RULES, CSS, PASS, ERROR, WARNING, TO_CONFIRM, CHECKLIST, Finding, Scan

PRODUCT = "INCLUX - Games Accessibility"
VERSION = "0.3.1 (beta)"
CONTACT = "geral@inclux.pt"
SITE = "inclux.pt"

# Nomes usados no relatório (formato do relatório do Unreal).
RESULT = {ERROR: "Erro", WARNING: "Aviso", TO_CONFIRM: "A confirmar", CHECKLIST: "Checklist", PASS: "Passa"}
SECTIONS = ((ERROR, "Erros"), (WARNING, "Avisos"), (TO_CONFIRM, "A confirmar à mão"),
            (CHECKLIST, "Checklist: perguntas para a equipa"), (PASS, "Passa ou não se aplica"))

STYLE = (
    "body{font-family:Arial,Helvetica,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#1E1B4B;line-height:1.5}"
    "header{display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap;border-bottom:2px solid #D9DCEF;padding-bottom:.8rem}"
    "header img{height:47px;width:auto}header .contact{text-align:right}"
    "h1{font-size:1.6rem}h2{margin-top:2rem;border-bottom:2px solid #D9DCEF;padding-bottom:.3rem}"
    ".f{border:1px solid #D9DCEF;border-left-width:6px;border-radius:6px;padding:.8rem 1rem;margin:.8rem 0;break-inside:avoid}.f p{margin:.5rem 0 0}"
    ".Error{border-left-color:#B42318}.Warning{border-left-color:#B54708}.ToConfirm{border-left-color:#175CD3}.Checklist{border-left-color:#6941C6}.Pass{border-left-color:#067647}"
    ".tag{font-weight:bold}.muted{color:#55537A;font-size:.9rem}table{border-collapse:collapse;width:100%}td,th{border:1px solid #D9DCEF;padding:.4rem;text-align:left}"
    "footer{margin-top:2.5rem;border-top:2px solid #D9DCEF;padding-top:.8rem;display:flex;align-items:center;gap:1rem;flex-wrap:wrap}footer img{height:28px;width:auto}"
)


def e(text: str) -> str:
    return html.escape(text or "")


def where(f: Finding) -> str:
    if f.item == "Todo o jogo" or not f.path or f.path in f.item:
        return f.item
    return f"{f.item} ({f.path})"


def build(scan: Scan, findings: List[Finding], project: str = "", engine: str = "Unreal") -> str:
    count = {s: sum(1 for f in findings if f.severity == s) for s in RESULT}
    out = [
        '<!DOCTYPE html><html lang="pt-PT"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        f'<title>Relatório de acessibilidade — {PRODUCT}</title><link rel="icon" type="image/png" href="{FAVICON}"><style>{STYLE}</style></head><body>',
        f'<header><img src="{LOGO}" alt="INCLUX"><div class="muted contact">{e(PRODUCT)}<br>'
        f'<a href="https://{SITE}">{SITE}</a> · <a href="mailto:{CONTACT}">{CONTACT}</a></div></header>',
        "<h1>Relatório de acessibilidade</h1>",
        f'<p class="muted">{e(PRODUCT)} {e(VERSION)} · {e(engine)} · Projeto: {e(project)} · Análise: {e(scan.scope)} · {datetime.now():%d/%m/%Y %H:%M}</p>',
        '<p>Este relatório verifica as 28 regras básicas das <a href="https://gameaccessibilityguidelines.com/basic/">Game Accessibility Guidelines</a>. '
        "Mostra o que se consegue verificar automaticamente e não certifica que o jogo é acessível. Para uma avaliação completa, "
        "teste o jogo com pessoas com incapacidade e responda à checklist.</p>",
        f"<p><strong>Erros:</strong> {count[ERROR]} · <strong>Avisos:</strong> {count[WARNING]} · <strong>A confirmar:</strong> {count[TO_CONFIRM]} · "
        f"<strong>Checklist:</strong> {count[CHECKLIST]} · <strong>Passa:</strong> {count[PASS]}</p>",
    ]
    out += [f'<p class="muted">ℹ {e(n)}</p>' for n in scan.notices]

    out.append("<h2>Resumo por regra</h2><table><tr><th>Regra</th><th>Resultado</th></tr>")
    for rule in ALL_RULES:
        mine = [f.severity for f in findings if f.rule_id == rule.id]
        out.append(f"<tr><td>{e(rule.id)} · {e(rule.name)}</td><td>{e(RESULT[min(mine)]) if mine else 'Sem resultados'}</td></tr>")
    out.append("</table>")

    for sev, title in SECTIONS:
        items = [f for f in findings if f.severity == sev]
        if not items:
            continue
        out.append(f"<h2>{e(title)} ({len(items)})</h2>")
        for f in items:
            out.append(f'<div class="f {CSS[sev]}"><div class="tag">{e(f.title)} — {e(f.rule_name)} ({e(f.rule_id)})</div>')
            out.append(f'<div class="muted">Onde: {e(where(f))}</div>')
            if f.detail:
                out.append(f"<p>{e(f.detail)}</p>")
            if f.why:
                out.append(f"<p><strong>Porque importa:</strong> {e(f.why)}</p>")
            if f.how_to_fix:
                out.append(f"<p><strong>O que fazer:</strong> {e(f.how_to_fix)}</p>")
            if sev != PASS and f.source:
                out.append(f'<p class="muted">Fonte: {e(f.source)}</p>')
            out.append("</div>")

    out.append(f'<footer><img src="{LOGO}" alt="INCLUX"><span class="muted">Gerado por {e(PRODUCT)} {e(VERSION)} · '
               f'<a href="https://{SITE}">{SITE}</a> · <a href="mailto:{CONTACT}">{CONTACT}</a></span></footer></body></html>')
    return "".join(out)


def summary(findings: List[Finding]) -> str:
    count = {s: sum(1 for f in findings if f.severity == s) for s in RESULT}
    return (f"Erros: {count[ERROR]}\nAvisos: {count[WARNING]}\nA confirmar: {count[TO_CONFIRM]}\n"
            f"Checklist: {count[CHECKLIST]}\nPassa: {count[PASS]}")
