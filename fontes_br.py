#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fontes brasileiras de vagas: InfoJobs e BNE
===========================================

As duas leem a **página pública de resultados** — a mesma que o navegador
abriria — e extraem título, empresa, cidade, link e descrição.

Não há login, API privada, cookie de sessão nem tentativa de contornar
bloqueio: se o site não responder ou mudar o HTML, a fonte devolve lista vazia
e o agente segue com as outras. LinkedIn, Gupy, Catho e Indeed bloqueiam
leitura automática (HTTP 429/403), então para elas o app abre a busca pronta
no navegador — ver `agente_vagas.links_busca_manual()`.

Campos devolvidos seguem o mesmo formato das fontes internacionais:
titulo, empresa, url, descricao, cidade, uf, modelo, senioridade, publicada,
tags, fonte.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CABECALHOS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}

PAUSA = 0.3          # entre requisições, para não martelar o site
TIMEOUT = 20
MAX_DETALHES = 8     # páginas de detalhe por termo (cada uma é 1 requisição)


def sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()


def slug_cidade(cidade: str) -> str:
    partes = re.findall(r"[a-z0-9]+", sem_acento(cidade))
    return "-".join(partes)


def limpar(html: str) -> str:
    sem_script = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", html or "")
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", sem_script))).strip()


def _get(url: str, timeout: int = TIMEOUT) -> str:
    req = Request(url, headers=CABECALHOS)
    with urlopen(req, timeout=timeout) as resp:
        bruto = resp.read()
    for codificacao in ("utf-8", "cp1252", "latin-1"):
        try:
            return bruto.decode(codificacao)
        except UnicodeDecodeError:
            continue
    return bruto.decode("utf-8", "replace")


def modelo_do_texto(texto: str) -> str:
    t = sem_acento(texto)
    if "home office" in t or "remoto" in t or "remote" in t or "100% remota" in t:
        return "remote"
    if "hibrid" in t:
        return "hybrid"
    return "on-site"


# ---------------------------------------------------------------- InfoJobs
def url_infojobs(termo: str, cidade: str, uf: str) -> str:
    """A lista por cidade do InfoJobs usa virgula antes da UF."""
    if cidade:
        base = f"https://www.infojobs.com.br/vagas-de-emprego-em-{slug_cidade(cidade)}"
        if uf:
            base += f",-{uf.lower()}"
    elif uf:
        base = f"https://www.infojobs.com.br/vagas-de-emprego-em-{uf.lower()}"
    else:
        base = "https://www.infojobs.com.br/vagas-de-emprego"
    return f"{base}.aspx?palabra={quote(termo)}"


def _cards_infojobs(html: str) -> list:
    """Cada card traz: titulo, data, empresa, cidade - UF, salario e resumo."""
    cards = []
    for bloco in re.split(r'<div id="vacancy', html)[1:]:
        titulo = re.search(r'js_vacancyTitle[^>]*>(.*?)</h2>', bloco, re.S)
        link = re.search(r'data-href="([^"]+)"', bloco)
        if not titulo or not link:
            continue
        texto = limpar(bloco)
        empresa = re.search(
            r'text-decoration-none"\s+href="https://www\.infojobs\.com\.br/[^"/]+"[^>]*>\s*<span[^>]*>\s*([^<]{2,80})',
            bloco)
        if not empresa:  # empresa sem pagina no site: vem como texto depois da nota
            empresa = re.search(
                r"\d{1,2}\s+[a-z]{3}\s+\d,\d\s+([A-ZÀ-Ý][^.]{2,60}?)\s+(?:Este selo|Saiba|\d)", texto)
        local = re.search(r"([A-ZÀ-Ý][\wÀ-ÿ .'-]{1,40}?)\s*-\s*([A-Z]{2})\s*,\s*(?:\d+\s*Km|[\d.]+\s*km)", texto)
        if not local:
            local = re.search(r"\b([A-ZÀ-Ý][\wÀ-ÿ .'-]{1,40}?)\s*-\s*([A-Z]{2})\b", texto)
        salario = re.search(r"R\$\s*[\d.]+,\d{2}", texto)
        data = re.search(r"data-value=\"([\d/]{10})", bloco)
        cards.append({
            "titulo": limpar(titulo.group(1)),
            "empresa": limpar(empresa.group(1)) if empresa else "",
            "url": "https://www.infojobs.com.br" + link.group(1)
                   if link.group(1).startswith("/") else link.group(1),
            "cidade": limpar(local.group(1)) if local else "",
            "uf": (local.group(2) if local else "").upper(),
            "salario": salario.group(0) if salario else "",
            "publicada": data.group(1) if data else "",
            "resumo": texto[:400],
        })
    return cards


def _detalhe_infojobs(url: str) -> str:
    html = _get(url)
    meta = re.search(r'<meta name="description" content="([^"]+)"', html)
    texto = limpar(html)
    # o texto util fica entre o titulo e a lista de vagas parecidas
    corte = re.split(r"Vagas similares|Vagas relacionadas|Outras vagas", texto)[0]
    descricao = corte if len(corte) > 400 else texto
    if meta:
        descricao = unescape(meta.group(1)) + " " + descricao
    return descricao[:9000]


def buscar_infojobs(termo: str, cidade: str, uf: str, limite: int = 20,
                    log=print) -> list:
    try:
        html = _get(url_infojobs(termo, cidade, uf))
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        log(f"  [aviso] InfoJobs falhou: {exc}")
        return []
    cards = _cards_infojobs(html)
    # a busca do site é frouxa ("analista de suporte" traz analista de compras):
    # fica quem tem a palavra principal do termo no título
    palavras = [p for p in sem_acento(termo).split() if len(p) > 3]
    if palavras:
        cards = [c for c in cards if any(p in sem_acento(c["titulo"]) for p in palavras)]
    alvo = slug_cidade(cidade)
    estado = (uf or "").upper()
    # a lista por cidade às vezes vem com vaga de outro lugar: só passa quem é
    # da cidade pedida, do mesmo estado ou remota
    escolhidos = []
    for card in cards:
        da_cidade = alvo and slug_cidade(card["cidade"]) == alvo
        do_estado = estado and card["uf"] == estado
        remota = "remote" == modelo_do_texto(card["titulo"] + " " + card["resumo"][:200])
        if da_cidade or do_estado or remota:
            escolhidos.append(card)

    vagas = []
    for card in escolhidos[:limite]:
        try:
            descricao = _detalhe_infojobs(card["url"])
        except (HTTPError, URLError, TimeoutError, OSError):
            descricao = card["resumo"]
        time.sleep(PAUSA)
        vagas.append({
            "titulo": card["titulo"],
            "empresa": card["empresa"] or "Empresa não informada",
            "url": card["url"],
            "descricao": descricao,
            "cidade": card["cidade"] or cidade,
            "uf": card["uf"] or (uf or "").upper(),
            "modelo": modelo_do_texto(card["titulo"] + " " + descricao[:400]),
            "senioridade": "",
            "publicada": card["publicada"],
            "salario": card.get("salario", ""),
            "tags": [],
            "fonte": "InfoJobs",
        })
    return vagas


# ---------------------------------------------------------------- BNE
def url_bne(cidade: str, uf: str) -> str:
    if cidade:
        return f"https://www.bne.com.br/vagas-de-emprego-em-{slug_cidade(cidade)}-{uf.lower()}"
    return f"https://www.bne.com.br/vagas-de-emprego-{uf.lower()}"


def _cards_bne(html: str) -> list:
    cards = []
    for bloco in re.split(r'class="job__card__container', html)[1:]:
        link = re.search(r'<a class="card__link" href="([^"]+)" title="([^"]*)"', bloco)
        if not link:
            continue
        empresa = re.search(r'class="[^"]*(?:company|empresa)[^"]*"[^>]*>\s*([^<]{2,80})',
                            bloco, re.I)
        cards.append({
            "url": link.group(1),
            "titulo": limpar(link.group(2)),
            "empresa": limpar(empresa.group(1)) if empresa else "",
            "resumo": limpar(bloco)[:400],
        })
    return cards


def _detalhe_bne(url: str) -> str:
    html = _get(url)
    for bruto in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            dados = json.loads(bruto)
        except json.JSONDecodeError:
            continue
        for item in dados if isinstance(dados, list) else [dados]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return limpar(item.get("description", ""))[:9000]
    return limpar(html)[:6000]


def buscar_bne(cidade: str, uf: str, palavras: list, limite: int = 20,
               log=print) -> list:
    try:
        cards = _cards_bne(_get(url_bne(cidade, uf)))
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        log(f"  [aviso] BNE falhou: {exc}")
        return []
    alvos = [p for p in palavras if len(p) > 3]
    vagas = []
    for card in cards:
        alvo = sem_acento(card["titulo"])
        if alvos and not any(p in alvo for p in alvos):
            continue
        try:
            descricao = _detalhe_bne(card["url"])
        except (HTTPError, URLError, TimeoutError, OSError):
            descricao = card["resumo"]
        time.sleep(PAUSA)
        vagas.append({
            "titulo": card["titulo"],
            "empresa": card["empresa"] or "Empresa não informada",
            "url": card["url"],
            "descricao": descricao,
            "cidade": cidade,
            "uf": (uf or "").upper(),
            "modelo": modelo_do_texto(card["titulo"] + " " + descricao[:400]),
            "senioridade": "",
            "publicada": "",
            "tags": [],
            "fonte": "BNE",
        })
        if len(vagas) >= limite:
            break
    return vagas


# ---------------------------------------------------------------- conjunto
def buscar_brasil(termos: list, cidade: str, uf: str, limite: int = 20,
                  log=print) -> list:
    """Roda InfoJobs (por termo) e BNE (lista da cidade filtrada por palavra)."""
    if not cidade and not uf:
        return []
    vagas, vistos = [], set()

    def adicionar(lista):
        for vaga in lista:
            chave = vaga["url"].split("?")[0].rstrip("/").lower()
            if chave and chave not in vistos:
                vistos.add(chave)
                vagas.append(vaga)

    for termo in list(termos)[:3]:
        encontradas = buscar_infojobs(termo, cidade, uf, limite=MAX_DETALHES, log=log)
        log(f"  InfoJobs / '{termo}': {len(encontradas)} vaga(s)")
        adicionar(encontradas)

    palavras = sorted({p for termo in termos for p in sem_acento(termo).split()
                       if len(p) > 3})
    do_bne = buscar_bne(cidade, uf, palavras, limite=limite, log=log)
    log(f"  BNE / '{cidade or uf}': {len(do_bne)} vaga(s) do perfil")
    adicionar(do_bne)
    if not vagas:
        log(f"  Nenhuma vaga em {cidade or uf} nestes sites agora.")
    return vagas
