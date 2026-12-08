#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agente de Vagas
===============

Busca vagas, calcula compatibilidade com o seu perfil (corte padrao: 65%),
gera curriculo adaptado por vaga e um painel HTML com a fila de candidaturas.

O agente NAO faz login nem envia candidatura automaticamente em LinkedIn,
Indeed, Catho ou Gupy. Essas plataformas proibem automacao, usam CAPTCHA e
bloqueiam a conta. Ele entrega a vaga ja pontuada, o curriculo adaptado e o
link direto: voce revisa e envia.

Uso:
    python agente_vagas.py                     # busca + pontua + gera (corte 65%)
    python agente_vagas.py --min 70 --limite 40
    python agente_vagas.py --offline            # usa vagas/exemplos/vagas_exemplo.json
    python agente_vagas.py importar minhas.txt   # importa vaga colada (link + texto)
    python agente_vagas.py painel               # so regenera o painel do ultimo resultado
"""

import argparse
import csv
import html
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


def _pasta_dados() -> Path:
    """Onde ficam perfil, resultados e curriculos.

    Como .exe: a pasta onde ele foi instalado (portatil — da para copiar a
    pasta inteira para outro PC). Se nao der para escrever (ex.: Program
    Files), cai para %LOCALAPPDATA%\\AgenteVagas.
    """
    if getattr(sys, "frozen", False):
        candidata = Path(sys.executable).resolve().parent
        try:
            teste = candidata / ".escrita.tmp"
            teste.write_text("ok", encoding="utf-8")
            teste.unlink()
            return candidata
        except Exception:
            pasta = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AgenteVagas"
    else:
        pasta = Path(__file__).resolve().parent
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _recurso(nome: str) -> Path:
    """Arquivo embutido no exe (PyInstaller) ou ao lado do script."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", ".")) / nome
    return Path(__file__).resolve().parent / nome


BASE = _pasta_dados()
PERFIL_PATH = BASE / "perfil.json"
MODELO_PERFIL = _recurso("perfil.exemplo.json")
RESULTADOS = BASE / "resultados"
CURRICULOS = BASE / "curriculos"
EXEMPLOS = _recurso("exemplos") / "vagas_exemplo.json"
IMPORTADAS = BASE / "importadas.json"
CANDIDATURAS = BASE / "candidaturas.csv"
VISTAS = RESULTADOS / "vistas.json"

COLUNAS_CANDIDATURA = [
    "gerado_em", "compatibilidade", "titulo", "empresa", "fonte",
    "local", "url", "status", "curriculo",
]

USER_AGENT = "Mozilla/5.0 (compatible; AgenteVagasPessoal/1.0)"

# Sem dependencia externa: a busca usa apenas a biblioteca padrao (urllib).

# Fontes com API publica (funcionam sem login). LinkedIn, Gupy, InfoJobs,
# Catho e Indeed nao entram aqui: proibem automacao e derrubam a conta.
FONTES = {
    "remotive": "https://remotive.com/api/remote-jobs",
    "jobicy": "https://jobicy.com/api/v2/remote-jobs",
    "himalayas": "https://himalayas.app/jobs/api",
}


# ---------------------------------------------------------------------------
# Vocabulario de habilidades: canonico -> termos que aparecem nas vagas
# ---------------------------------------------------------------------------
VOCAB = {
    "Python": ["python", "python3"],
    "Flask": ["flask"],
    "Django": ["django"],
    "FastAPI": ["fastapi"],
    "JavaScript": ["javascript"],
    "TypeScript": ["typescript"],
    "React": ["react", "reactjs", "react.js"],
    "Node.js": ["node", "nodejs", "node.js"],
    "PHP": ["php"],
    "Laravel": ["laravel"],
    "Java": ["java"],
    "Spring": ["spring boot", "spring"],
    "C#": ["c#", "csharp"],
    ".NET": ["dotnet", ".net", "asp.net"],
    "SQL": ["sql", "mysql", "postgresql", "postgres", "sqlite", "oracle", "sql server"],
    "NoSQL": ["nosql", "mongodb", "redis", "dynamodb"],
    "Linux": ["linux", "ubuntu", "debian", "centos", "shell script", "bash"],
    "Windows Server": ["windows server", "active directory"],
    "Redes": ["redes", "tcp/ip", "dns", "dhcp", "vlan", "firewall", "roteador", "switch"],
    "Docker": ["docker", "container", "containers"],
    "Kubernetes": ["kubernetes", "k8s"],
    "AWS": ["aws", "amazon web services", "ec2", "s3"],
    "Azure": ["azure", "microsoft azure"],
    "Google Cloud": ["gcp", "google cloud"],
    "CI/CD": ["ci/cd", "cicd", "github actions", "gitlab ci", "jenkins", "pipeline"],
    "Git": ["git", "github", "gitlab", "versionamento"],
    "Terraform": ["terraform", "infraestrutura como codigo"],
    "Nginx": ["nginx", "apache", "reverse proxy"],
    "APIs REST": ["api rest", "rest api", "restful", "web service", "integracao de sistemas"],
    "Power BI": ["power bi", "powerbi"],
    "Excel": ["excel", "planilha", "planilhas", "vba"],
    "Suporte técnico": ["suporte tecnico", "help desk", "service desk", "atendimento ao usuario", "manutencao de computadores", "field service"],
    "Gestão de TI": ["gestao de ti", "governanca de ti", "itil", "sla", "gestao de ativos"],
    "Segurança": ["seguranca da informacao", "ciberseguranca", "pentest", "hardening", "lgpd"],
    "Scrum": ["scrum", "kanban", "agile", "agil", "metodologias ageis"],
    "Dados": ["analise de dados", "etl", "pandas", "data science", "machine learning", "business intelligence"],
    "SAP": ["sap"],
    "Salesforce": ["salesforce"],
    "QA": ["quality assurance", "automacao de testes", "testes automatizados"],
}

# Conceitos de cargo: termos diferentes que significam a mesma familia de trabalho.
# Sem isso, "Service Desk Engineer" nao casaria com "analista de suporte".
CONCEITOS_CARGO = {
    "suporte": {"support", "suporte", "helpdesk", "desk", "atendimento", "incident",
                "incidente", "incidents", "escalation", "escalonamento", "service"},
    "infra": {"sysadmin", "infrastructure", "infraestrutura", "devops", "sre", "cloud",
              "redes", "network", "nginx", "server", "servidores", "linux"},
    "sistemas": {"sistemas", "systems", "aplicacoes", "applications", "application", "aplicacao",
                 "erp", "corporativo", "corporate"},
    "dev": {"developer", "desenvolvedor", "programador", "programmer", "backend", "fullstack",
            "full", "stack", "api"},
    "dados": {"data", "dados", "analytics", "bi", "intelligence", "etl"},
}


def conceitos_cargo(tokens_cargo: set) -> set:
    return {c for c, termos in CONCEITOS_CARGO.items() if tokens_cargo & termos}


# Palavras de cargo que nao distinguem area (nao contam para compatibilidade de cargo)
GENERICAS_CARGO = {
    "developer", "developers", "engineer", "engineers", "analyst", "analysts",
    "analista", "analistas", "especialista", "specialist", "senior", "junior",
    "pleno", "lead", "it", "ti", "sistemas", "systems", "staff", "principal",
    "assistant", "assistente", "manager", "gerente", "intern", "estagio", "jr",
    "sr", "profissional", "professional", "officer", "area", "time",
}

STOPWORDS = {
    "de", "da", "do", "das", "dos", "e", "em", "para", "com", "a", "o", "as",
    "os", "na", "no", "nas", "nos", "por", "pleno", "junior", "senior", "sr",
    "jr", "ii", "iii", "i", "vaga", "vagas",
}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()


def norm(texto) -> str:
    if isinstance(texto, (list, tuple, set)):
        texto = " ".join(str(t) for t in texto)
    texto = sem_acento(str(texto or "").lower())
    texto = re.sub(r"[^a-z0-9+#./ -]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def termo_presente(texto_norm: str, termo: str) -> bool:
    termo = norm(termo)
    if not termo:
        return False
    padrao = r"(?<![a-z0-9])" + re.escape(termo) + r"(?![a-z0-9])"
    return re.search(padrao, texto_norm) is not None


def tokens(texto: str) -> set:
    return {t for t in norm(texto).split() if t and t not in STOPWORDS and len(t) > 1}


def carregar_perfil() -> dict:
    if not PERFIL_PATH.exists():
        # primeira execucao: cria o perfil a partir do modelo empacotado
        if MODELO_PERFIL.exists():
            PERFIL_PATH.write_text(MODELO_PERFIL.read_text(encoding="utf-8"), encoding="utf-8")
            sys.exit(
                f"Criei o perfil em:\n{PERFIL_PATH}\n\n"
                "Abra o arquivo, preencha seus dados e rode de novo."
            )
        sys.exit(
            f"Arquivo de perfil nao encontrado: {PERFIL_PATH}\n"
            "Preencha o perfil.json (nome, habilidades, experiencias) antes de rodar."
        )
    try:
        perfil = json.loads(PERFIL_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        sys.exit(f"perfil.json invalido: {exc}")

    obrigatorios = ["nome", "habilidades", "experiencias"]
    faltando = [k for k in obrigatorios if k not in perfil]
    if faltando:
        sys.exit(f"perfil.json sem os campos obrigatorios: {', '.join(faltando)}")
    return perfil


def habilidades_usuario(perfil: dict) -> dict:
    """canonico -> {nivel, termos}"""
    mapa = {}
    for item in perfil.get("habilidades", []):
        nome = item["nome"]
        termos = [nome] + list(item.get("sinonimos", []))
        termos += VOCAB.get(nome, [])
        mapa[nome] = {"nivel": int(item.get("nivel", 3)), "termos": termos}
    return mapa


# ---------------------------------------------------------------------------
# Busca
# ---------------------------------------------------------------------------
def limpar_html(texto: str) -> str:
    texto = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", texto or "", flags=re.S | re.I)
    texto = re.sub(r"<[^>]+>", " ", texto)
    return re.sub(r"\s+", " ", html.unescape(texto)).strip()


def _get_json(url: str, params: dict):
    try:
        alvo = f"{url}?{urlencode(params)}" if params else url
        requisicao = Request(
            alvo, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
        )
        with urlopen(requisicao, timeout=25) as resposta:
            return json.loads(resposta.read().decode("utf-8", "replace"))
    except Exception as exc:  # rede, bloqueio, formato
        print(f"  [aviso] {url} falhou: {exc}")
        return None


def _vaga(titulo, empresa, url, descricao, local, modelo, senioridade, publicada, fonte, tags=None):
    return {
        "titulo": (titulo or "").strip(),
        "empresa": (empresa or "Empresa nao informada").strip(),
        "url": url or "",
        "descricao": limpar_html(descricao),
        "cidade": local or "",
        "uf": "",
        "modelo": modelo or "remote",
        "senioridade": senioridade or "",
        "publicada": publicada or "",
        "tags": tags or [],
        "fonte": fonte,
    }


def buscar_remotive(termo: str, limite: int) -> list:
    payload = _get_json(FONTES["remotive"], {"search": termo, "limit": limite})
    if not payload:
        return []
    return [
        _vaga(
            item.get("title"),
            item.get("company_name"),
            item.get("url"),
            item.get("description"),
            item.get("candidate_required_location"),
            "remote",
            "",
            item.get("publication_date"),
            "Remotive",
            tags=[item.get("category", "")] + list(item.get("tags") or []),
        )
        for item in payload.get("jobs", [])
    ]


def buscar_jobicy(termo: str, limite: int) -> list:
    tag = termo.split()[-1] if termo.split() else termo
    payload = _get_json(FONTES["jobicy"], {"count": limite, "tag": tag})
    if not payload:
        return []
    return [
        _vaga(
            item.get("jobTitle"),
            item.get("companyName"),
            item.get("url"),
            item.get("jobDescription") or item.get("jobExcerpt"),
            item.get("jobGeo"),
            "remote",
            item.get("jobLevel"),
            item.get("pubDate"),
            "Jobicy",
            tags=[item.get("jobIndustry", "")] + list(item.get("jobTypeSlugs") or []),
        )
        for item in payload.get("jobs", [])
    ]


def buscar_himalayas(termo: str, limite: int) -> list:
    payload = _get_json(FONTES["himalayas"], {"limit": max(limite, 20)})
    if not payload:
        return []
    palavras = [t for t in norm(termo).split() if t not in STOPWORDS and len(t) > 2]
    vagas = []
    for item in payload.get("jobs", []):
        alvo = norm(f"{item.get('title', '')} {item.get('description', '')[:400]}")
        if palavras and not any(p in alvo for p in palavras):
            continue
        local = ", ".join(item.get("locationRestrictions") or [])
        vagas.append(
            _vaga(
                item.get("title"),
                item.get("companyName"),
                item.get("applicationLink") or item.get("guid"),
                item.get("description"),
                local,
                "remote",
                item.get("seniority"),
                item.get("pubDate"),
                "Himalayas",
                tags=list(item.get("parentCategories") or []) + list(item.get("categories") or []),
            )
        )
    return vagas[:limite]


BUSCADORES = {
    "remotive": buscar_remotive,
    "jobicy": buscar_jobicy,
    "himalayas": buscar_himalayas,
}


def carregar_importadas() -> list:
    if not IMPORTADAS.exists():
        return []
    try:
        dados = json.loads(IMPORTADAS.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print("  [aviso] importadas.json invalido; ignorado.")
        return []
    for vaga in dados:
        vaga.setdefault("fonte", "Importada")
    return dados


def deduplicar(vagas: list) -> list:
    vistos, unicas = set(), []
    for vaga in vagas:
        titulo = vaga.get("titulo", "").strip().lower()
        if not titulo:
            continue
        chave = (norm(vaga.get("titulo", "")), norm(vaga.get("empresa", "")), norm(vaga.get("cidade", "")))
        if chave in vistos:
            continue
        vistos.add(chave)
        unicas.append(vaga)
    return unicas


# ---------------------------------------------------------------------------
# Compatibilidade
# ---------------------------------------------------------------------------
def detectar_demandadas(texto_norm: str, mapa_usuario: dict) -> set:
    demandadas = set()
    for canonico, termos in VOCAB.items():
        if any(termo_presente(texto_norm, t) for t in termos):
            demandadas.add(canonico)
    # habilidades do usuario que nao estao no vocabulario tambem contam
    for canonico, info in mapa_usuario.items():
        if canonico not in VOCAB and any(termo_presente(texto_norm, t) for t in info["termos"]):
            demandadas.add(canonico)
    return demandadas


def pontuar_cargo(vaga: dict, perfil: dict) -> float:
    """Compara o titulo da vaga com os cargos-alvo, ignorando palavras genericas."""
    alvos = [perfil.get("titulo_profissional", "")] + list(perfil.get("cargos_alvo", []))
    titulo_vaga = tokens(vaga.get("titulo", ""))
    if not titulo_vaga:
        return 0.0

    distintivas_vaga = titulo_vaga - GENERICAS_CARGO
    conceitos_vaga = conceitos_cargo(titulo_vaga)
    melhor = 0.0
    for alvo in alvos:
        alvo_tokens = tokens(alvo)
        if not alvo_tokens:
            continue
        distintivas_alvo = alvo_tokens - GENERICAS_CARGO
        # se o cargo-alvo nao tem termo distintivo, usa todos os tokens
        base = distintivas_alvo or alvo_tokens
        comparaveis = distintivas_vaga or titulo_vaga
        comuns = base & comparaveis
        nota = len(comuns) / len(base)
        if not distintivas_vaga:
            # titulo so com palavra generica ("Analista P&O", "Analista"):
            # nao pode valer como se fosse da sua area
            nota = min(nota, 0.35)
        elif base <= comparaveis:
            nota = max(nota, 0.95)
        # mesma familia de trabalho (ex.: service desk ~ suporte) vale como cargo
        if conceitos_vaga & conceitos_cargo(alvo_tokens):
            nota = max(nota, 0.95)
        melhor = max(melhor, nota)
    return min(melhor, 1.0)


def pontuar_area(vaga: dict, perfil: dict) -> float:
    """Casa as categorias/tags da vaga com as areas declaradas no perfil."""
    tags = vaga.get("tags") or []
    if isinstance(tags, str):
        tags = [tags]
    areas = perfil.get("areas_en") or []
    if not tags or not areas:
        return 0.0
    texto = norm(" ".join(str(t) for t in tags if t))
    if not texto:
        return 0.0
    for area in areas:
        if termo_presente(texto, area):
            return 1.0
    return 0.0


# Regioes onde a vaga remota pode ser exercida a partir do Brasil
GEO_BRASIL = (
    "brasil", "brazil", "latam", "latin america", "america latina",
    "south america", "america do sul", "worldwide", "anywhere", "global",
    "americas", "any location", "remote",
)
# Regioes que excluem quem mora no Brasil
GEO_FORA = (
    "usa", "united states", "eua", "canada", "europe", "europa", "uk",
    "united kingdom", "germany", "alemanha", "india", "australia", "singapore",
    "philippines", "portugal", "spain", "poland", "japan", "africa", "asia",
)


def pontuar_local(vaga: dict, perfil: dict) -> float:
    modelo = norm(vaga.get("modelo", ""))
    remoto = "remote" in modelo or "remoto" in modelo
    hibrido = "hybrid" in modelo or "hibrido" in modelo

    locais = perfil.get("localizacoes") or [perfil.get("localizacao", {})]
    cidades = {norm(l.get("cidade", "")) for l in locais if l.get("cidade")}
    ufs = {norm(l.get("uf", "")) for l in locais if l.get("uf")}
    cidade_v = norm(vaga.get("cidade", ""))
    uf_v = norm(vaga.get("uf", ""))

    if remoto:
        if not perfil.get("remoto_aceito", True):
            return 0.15
        # nas APIs de vaga remota, a "cidade" traz a restricao geografica
        geo = norm(f"{vaga.get('cidade', '')} {vaga.get('uf', '')}")
        if not geo.strip():
            return 0.9
        if any(termo_presente(geo, t) for t in GEO_BRASIL):
            return 1.0
        if any(termo_presente(geo, t) for t in GEO_FORA):
            return 0.1  # vaga remota restrita a outro pais: nao da para aplicar
        return 0.8

    if hibrido:
        if not perfil.get("hibrido_aceito", True):
            return 0.15
        if cidade_v and cidade_v in cidades:
            return 1.0
        if uf_v and uf_v in ufs:
            return 0.8
        if perfil.get("mudanca_aceita", False):
            return 0.5
        return 0.3

    # presencial
    if not perfil.get("presencial_aceito", True):
        return 0.1
    if cidade_v and cidade_v in cidades:
        return 1.0
    if uf_v and uf_v in ufs:
        return 0.85 if perfil.get("mudanca_aceita", False) else 0.7
    if perfil.get("mudanca_aceita", False):
        return 0.5
    return 0.1


def inferir_senioridade(vaga: dict) -> str:
    """Usa o campo da vaga ou, se vazio, deduz pelo titulo."""
    if norm(vaga.get("senioridade", "")):
        return norm(vaga.get("senioridade", ""))
    titulo = norm(vaga.get("titulo", ""))
    mapa = [
        ("estagio", "estagio"), ("intern", "estagio"), ("aprendiz", "aprendiz"),
        ("junior", "junior"), ("jr", "junior"),
        ("pleno", "pleno"), ("mid level", "pleno"),
        ("senior", "senior"), ("sr", "senior"),
        ("especialista", "especialista"), ("specialist", "especialista"),
        ("lead", "lead"), ("staff", "lead"), ("principal", "lead"),
        ("head", "lead"), ("manager", "lead"), ("gerente", "lead"),
        ("coordenador", "lead"), ("diretor", "lead"), ("director", "lead"),
    ]
    for termo, chave in mapa:
        if termo_presente(titulo, termo):
            return chave
    return ""


def pontuar_senioridade(vaga: dict, perfil: dict) -> float:
    alvo = inferir_senioridade(vaga)
    aceitas = [norm(s) for s in perfil.get("senioridades_aceitas", [])]
    propria = norm(perfil.get("senioridade", ""))
    if not alvo:
        return 0.5  # nao informado: neutro
    if alvo in aceitas:
        return 1.0
    if propria and alvo == propria:
        return 1.0
    # lista explicita de niveis aceitos manda: fora dela, nao e vaga para voce
    if aceitas:
        return 0.15
    ordem = ["estagio", "aprendiz", "junior", "pleno", "senior", "especialista", "lead"]
    try:
        pos_v = next(i for i, s in enumerate(ordem) if s in alvo)
        pos_u = next(i for i, s in enumerate(ordem) if s == propria)
    except StopIteration:
        return 0.6
    if abs(pos_v - pos_u) == 1:
        return 0.5
    return 0.1


def pontuar(vaga: dict, perfil: dict) -> dict:
    mapa = habilidades_usuario(perfil)
    texto = norm(" ".join([vaga.get("titulo", ""), vaga.get("descricao", ""), vaga.get("requisitos", "")]))

    demandadas = detectar_demandadas(texto, mapa)
    presentes = {
        canonico
        for canonico, info in mapa.items()
        if any(termo_presente(texto, t) for t in info["termos"])
    }
    # habilidades que a vaga pede E o usuario tem
    cobertas = demandadas & presentes
    faltando = sorted(demandadas - presentes)

    pesos = perfil.get("pesos", {})
    w_hab = float(pesos.get("habilidades", 0.45))
    w_cargo = float(pesos.get("cargo", 0.20))
    w_sen = float(pesos.get("senioridade", 0.15))
    w_loc = float(pesos.get("local", 0.20))

    # cobertura de habilidades, amortecida quando ha pouca evidencia na vaga
    if demandadas:
        simples = len(cobertas) / len(demandadas)
        peso_total = sum(max(1, mapa.get(c, {}).get("nivel", 1)) for c in demandadas)
        peso_coberto = sum(mapa.get(c, {}).get("nivel", 1) for c in cobertas)
        ponderada = peso_coberto / peso_total if peso_total else 0.0
        cobertura = 0.5 * simples + 0.5 * ponderada
        cobertura *= min(1.0, len(demandadas) / 3)  # 1 skill detectada nao vale 100%
    else:
        cobertura = 0.3  # vaga sem nenhuma palavra-chave conhecida: evidencia fraca

    nota_cargo = max(pontuar_cargo(vaga, perfil), 0.6 * pontuar_area(vaga, perfil))
    nota_sen = pontuar_senioridade(vaga, perfil)
    nota_loc = pontuar_local(vaga, perfil)

    soma_pesos = w_hab + w_cargo + w_sen + w_loc
    nota = (w_hab * cobertura + w_cargo * nota_cargo + w_sen * nota_sen + w_loc * nota_loc) / soma_pesos

    # O cargo e o filtro de area: vaga de outra area nao vira "65% compativel"
    # so porque cita uma tecnologia que voce conhece.
    nota *= 0.45 + 0.55 * nota_cargo

    # Vaga acima do seu nivel nao e candidatura viavel
    if nota_sen <= 0.2:
        nota = min(nota, 0.55)
    elif nota_sen <= 0.5:
        nota = min(nota, 0.72)

    percentual = round(min(nota, 1.0) * 100)

    return {
        "compatibilidade": percentual,
        "cobertas": sorted(cobertas),
        "faltando": faltando[:10],
        "total_demandadas": len(demandadas),
        "detalhe": {
            "habilidades": round(cobertura * 100),
            "cargo": round(nota_cargo * 100),
            "senioridade": round(nota_sen * 100),
            "local": round(nota_loc * 100),
        },
    }


# ---------------------------------------------------------------------------
# Curriculo adaptado
# ---------------------------------------------------------------------------
def slug(texto: str, limite: int = 48) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", norm(texto)).strip("-")
    return (base[:limite] or "vaga").strip("-")


def ordenar_bullets(experiencia: dict, cobertas: set) -> list:
    bullets = experiencia.get("bullets", [])
    marcados = [b for b in bullets if set(map(norm, b.get("tags", []))) & cobertas]
    restantes = [b for b in bullets if b not in marcados]
    return marcados + restantes


def curriculo_markdown(perfil: dict, vaga: dict, avaliacao: dict) -> str:
    cobertas = set(avaliacao["cobertas"])
    linhas = [f"# {perfil['nome']}", ""]
    if perfil.get("titulo_profissional"):
        linhas += [f"**{perfil['titulo_profissional']}**", ""]

    contatos = [perfil.get(k) for k in ("email", "telefone", "linkedin", "github", "portfolio")]
    contatos = [c for c in contatos if c]
    if contatos:
        linhas += [" · ".join(contatos), ""]

    if perfil.get("resumo"):
        linhas += ["## Resumo", perfil["resumo"], ""]

    # lista unica: primeiro o que a vaga pede, depois o resto (melhor para ATS)
    principais = sorted(cobertas)
    outras = [h["nome"] for h in perfil["habilidades"] if h["nome"] not in cobertas]
    linhas += ["## Competências técnicas", ", ".join(principais + outras), ""]

    linhas += ["## Experiência profissional", ""]
    for exp in perfil["experiencias"]:
        periodo = " - ".join(p for p in (exp.get("inicio", ""), exp.get("fim", "")) if p)
        partes = [p for p in (exp.get("cargo"), exp.get("empresa")) if p]
        if not partes:
            continue
        cabecalho = "**" + partes[0] + "**" + (" | " + partes[1] if len(partes) > 1 else "")
        if periodo:
            cabecalho += f" ({periodo})"
        linhas += [cabecalho]
        for bullet in ordenar_bullets(exp, cobertas):
            linhas.append(f"- {bullet['texto']}")
        linhas.append("")

    if perfil.get("formacao"):
        linhas += ["## Formação", ""]
        for item in perfil["formacao"]:
            linhas.append(f"- {item}")
        linhas.append("")

    if perfil.get("idiomas"):
        linhas += ["## Idiomas", ""]
        for item in perfil["idiomas"]:
            linhas.append(f"- {item}")
        linhas.append("")

    if perfil.get("certificacoes"):
        linhas += ["## Certificações e cursos", ""]
        for item in perfil["certificacoes"]:
            linhas.append(f"- {item}")
        linhas.append("")

    linhas += ["---", f"Currículo adaptado para: {vaga.get('titulo')} — {vaga.get('empresa')}", ""]
    return "\n".join(linhas)


def curriculo_html(perfil: dict, vaga: dict, avaliacao: dict) -> str:
    esc = html.escape
    cobertas = set(avaliacao["cobertas"])

    contatos = " · ".join(
        esc(c) for c in [perfil.get(k) for k in ("email", "telefone", "linkedin", "github", "portfolio")] if c
    )

    principais = sorted(cobertas)
    complementares = [h["nome"] for h in perfil["habilidades"] if h["nome"] not in cobertas]
    competencias = principais + complementares

    blocos_exp = []
    for exp in perfil["experiencias"]:
        periodo = " – ".join(p for p in (exp.get("inicio", ""), exp.get("fim", "")) if p)
        itens = "".join(f"<li>{esc(b['texto'])}</li>" for b in ordenar_bullets(exp, cobertas))
        cargo = esc(exp.get("cargo") or "")
        empresa = esc(exp.get("empresa") or "")
        titulo_exp = cargo + (f" <span>{empresa}</span>" if empresa else "")
        blocos_exp.append(
            f"<div class='exp'><h3>{titulo_exp}<em>{esc(periodo)}</em></h3><ul>{itens}</ul></div>"
        )

    formacao = "".join(f"<li>{esc(i)}</li>" for i in perfil.get("formacao", []))
    idiomas = "".join(f"<li>{esc(i)}</li>" for i in perfil.get("idiomas", []))
    certificacoes = "".join(f"<li>{esc(i)}</li>" for i in perfil.get("certificacoes", []))
    resumo = esc(perfil.get("resumo", ""))

    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>{esc(perfil['nome'])} — {esc(vaga.get('titulo', ''))}</title>
<style>
  @page {{ size: A4; margin: 16mm 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: "Segoe UI", Arial, sans-serif; color: #1a1a1a; font-size: 10.8pt;
         line-height: 1.45; max-width: 820px; margin: 24px auto; padding: 0 18px; }}
  h1 {{ font-size: 21pt; margin: 0 0 2px; letter-spacing: -.3px; }}
  .cargo {{ color: #0b5fa5; font-weight: 600; margin: 0 0 6px; }}
  .contato {{ font-size: 9.2pt; color: #444; margin-bottom: 16px; }}
  h2 {{ font-size: 11pt; text-transform: uppercase; letter-spacing: .8px; color: #0b5fa5;
        border-bottom: 1.5px solid #0b5fa5; padding-bottom: 3px; margin: 18px 0 8px; }}
  .exp {{ margin-bottom: 12px; }}
  .exp h3 {{ font-size: 10.6pt; margin: 0 0 4px; }}
  .exp h3 span {{ font-weight: 500; color: #333; }}
  .exp h3 em {{ float: right; font-style: normal; font-size: 9pt; color: #666; }}
  ul {{ margin: 4px 0 0 18px; padding: 0; }}
  li {{ margin-bottom: 3px; }}
  .tags {{ margin: 6px 0 0; }}
  .tag {{ display: inline-block; background: #eaf2fa; color: #0b4d86; border-radius: 4px;
          padding: 2px 7px; margin: 0 4px 4px 0; font-size: 9pt; }}
  .nota {{ margin-top: 22px; font-size: 8.6pt; color: #777; border-top: 1px dashed #ccc; padding-top: 8px; }}
  @media print {{ body {{ margin: 0; padding: 0; }} }}
</style></head><body>
  <h1>{esc(perfil['nome'])}</h1>
  <p class="cargo">{esc(perfil.get('titulo_profissional', ''))}</p>
  <div class="contato">{contatos}</div>
  <h2>Resumo</h2>
  <p>{resumo}</p>
  <h2>Competências</h2>
  <div class="tags">{''.join(f"<span class='tag'>{esc(c)}</span>" for c in competencias)}</div>
  <h2>Experiência profissional</h2>
  {''.join(blocos_exp)}
  {'<h2>Formação</h2><ul>' + formacao + '</ul>' if formacao else ''}
  {'<h2>Idiomas</h2><ul>' + idiomas + '</ul>' if idiomas else ''}
  {'<h2>Certificações e cursos</h2><ul>' + certificacoes + '</ul>' if certificacoes else ''}
  <div class="nota">Currículo adaptado para a vaga {esc(vaga.get('titulo', ''))} em {esc(vaga.get('empresa', ''))}
  — compatibilidade calculada: {avaliacao['compatibilidade']}%.</div>
</body></html>"""


def carta_apresentacao(perfil: dict, vaga: dict, avaliacao: dict) -> str:
    cobertas = avaliacao["cobertas"][:3]
    mapa = habilidades_usuario(perfil)
    # procura um bullet concreto que sustente a habilidade em destaque
    evidencia = ""
    if cobertas:
        alvo = cobertas[0]
        for exp in perfil["experiencias"]:
            for bullet in exp.get("bullets", []):
                if alvo.lower() in [t.lower() for t in bullet.get("tags", [])]:
                    evidencia = bullet["texto"]
                    break
            if evidencia:
                break

    lista = ", ".join(cobertas[:-1]) + (" e " + cobertas[-1] if len(cobertas) > 1 else "") if cobertas else "tecnologia"
    empresa = vaga.get("empresa", "sua empresa")
    cargo = vaga.get("titulo", "a vaga")

    frase_evidencia = ""
    if evidencia:
        trecho = evidencia.strip().rstrip(" .")
        if not trecho[:2].isupper():  # preserva siglas como "API", "AWS"
            trecho = trecho[:1].lower() + trecho[1:]
        frase_evidencia = f", e um resultado concreto dessa experiencia foi: {trecho}"

    return f"""Assunto: Candidatura — {cargo}

Ola, equipe {empresa}.

Meu nome e {perfil['nome']} e estou me candidatando a vaga de {cargo}. Trabalho com {lista}{frase_evidencia}.

Fico a disposicao para conversar sobre como posso contribuir com o time. Meu curriculo adaptado para esta vaga segue em anexo.

Obrigado pela atencao,
{perfil['nome']}
{perfil.get('telefone', '')} {('· ' + perfil['email']) if perfil.get('email') else ''}
"""


# ---------------------------------------------------------------------------
# Saida
# ---------------------------------------------------------------------------
def salvar_vaga(perfil: dict, vaga: dict, avaliacao: dict) -> dict:
    pasta = CURRICULOS / slug(f"{vaga.get('empresa')}-{vaga.get('titulo')}")
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "curriculo.md").write_text(curriculo_markdown(perfil, vaga, avaliacao), encoding="utf-8")
    (pasta / "curriculo.html").write_text(curriculo_html(perfil, vaga, avaliacao), encoding="utf-8")
    (pasta / "carta.txt").write_text(carta_apresentacao(perfil, vaga, avaliacao), encoding="utf-8")
    return {
        "pasta": str(pasta.relative_to(BASE)),
        "curriculo_html": str((pasta / "curriculo.html").relative_to(BASE)),
        "curriculo_md": str((pasta / "curriculo.md").relative_to(BASE)),
        "carta": str((pasta / "carta.txt").relative_to(BASE)),
    }


def chave_vaga(vaga: dict) -> str:
    return f"{norm(vaga.get('titulo', ''))}|{norm(vaga.get('empresa', ''))}"


def carregar_vistas() -> set:
    try:
        return set(json.loads(VISTAS.read_text(encoding="utf-8")))
    except Exception:
        return set()


def salvar_vistas(vistas: set) -> None:
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    VISTAS.write_text(json.dumps(sorted(vistas), ensure_ascii=False, indent=2), encoding="utf-8")


def carregar_candidaturas() -> dict:
    """(titulo, empresa) normalizados -> status que voce editou no CSV."""
    status = {}
    if not CANDIDATURAS.exists():
        return status
    try:
        with CANDIDATURAS.open("r", encoding="utf-8", newline="") as f:
            for linha in csv.DictReader(f):
                chave = (norm(linha.get("titulo", "")), norm(linha.get("empresa", "")))
                status[chave] = (linha.get("status") or "pendente").strip()
    except Exception as exc:
        print(f"  [aviso] candidaturas.csv ilegivel: {exc}")
    return status


def registrar_candidaturas(aprovadas: list, corte: int) -> dict:
    """Acrescenta ao CSV as vagas aprovadas que ainda nao estao la."""
    status = carregar_candidaturas()
    novo = not CANDIDATURAS.exists()
    try:
        with CANDIDATURAS.open("a", encoding="utf-8", newline="") as f:
            escritor = csv.DictWriter(f, fieldnames=COLUNAS_CANDIDATURA)
            if novo:
                escritor.writeheader()
            for vaga in aprovadas:
                chave = (norm(vaga.get("titulo", "")), norm(vaga.get("empresa", "")))
                if chave in status:
                    continue
                local = " / ".join(x for x in (vaga.get("cidade"), vaga.get("uf")) if x)
                escritor.writerow(
                    {
                        "gerado_em": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "compatibilidade": vaga["avaliacao"]["compatibilidade"],
                        "titulo": vaga.get("titulo", ""),
                        "empresa": vaga.get("empresa", ""),
                        "fonte": vaga.get("fonte", ""),
                        "local": local,
                        "url": vaga.get("url", ""),
                        "status": "pendente",
                        "curriculo": vaga["arquivos"]["curriculo_html"],
                    }
                )
                status[chave] = "pendente"
    except Exception as exc:
        print(f"  [aviso] nao consegui gravar candidaturas.csv: {exc}")
    return status


def cor_nota(nota: int) -> str:
    if nota >= 85:
        return "#15803d"
    if nota >= 75:
        return "#0b5fa5"
    return "#a16207"


def gerar_painel(perfil: dict, vagas: list, corte: int) -> Path:
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    esc = html.escape
    cards = []
    for vaga in vagas:
        av = vaga["avaliacao"]
        nota = av["compatibilidade"]
        faltando = ", ".join(av["faltando"][:6]) or "nada relevante"
        modelo = vaga.get("modelo") or "não informado"
        local = " / ".join(x for x in (vaga.get("cidade"), vaga.get("uf")) if x) or "não informado"
        link = vaga.get("url") or ""
        botao = f"<a class='btn' href='{esc(link)}' target='_blank' rel='noopener'>Abrir vaga</a>" if link else ""
        cards.append(f"""
      <article class="card">
        <div class="nota" style="background:{cor_nota(nota)}">{nota}%</div>
        <div class="corpo">
          <h2>{esc(vaga.get('titulo', ''))}</h2>
          <p class="empresa">{esc(vaga.get('empresa', ''))} · {esc(vaga.get('fonte', ''))}</p>
          <p class="meta">{esc(local)} · {esc(modelo)} · {esc(vaga.get('senioridade') or 'senioridade não informada')}</p>
          <p class="tags">{''.join(f"<span>{esc(c)}</span>" for c in av['cobertas'][:8])}</p>
          <p class="falta"><strong>Falta:</strong> {esc(faltando)}</p>
          <div class="acoes">
            {botao}
            <a class="btn leve" href="../{esc(vaga['arquivos']['curriculo_html'])}" target="_blank" rel="noopener">Currículo adaptado</a>
            <a class="btn leve" href="../{esc(vaga['arquivos']['carta'])}" target="_blank" rel="noopener">Carta</a>
          </div>
        </div>
      </article>""")

    conteudo = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>Vagas compatíveis — {esc(perfil['nome'])}</title>
<style>
  :root {{ color-scheme: light; }}
  body {{ font-family: "Segoe UI", system-ui, sans-serif; background:#f5f7fa; color:#111;
         margin:0; padding:32px 20px 64px; }}
  header {{ max-width: 940px; margin: 0 auto 24px; }}
  h1 {{ margin:0 0 4px; font-size:26px; }}
  .sub {{ color:#555; font-size:14px; }}
  .filtro {{ background:#fff; border:1px solid #e2e8f0; border-radius:10px; padding:10px 14px;
             display:inline-block; margin-top:12px; font-size:13px; color:#374151; }}
  main {{ max-width: 940px; margin: 0 auto; display:grid; gap:14px; }}
  .card {{ background:#fff; border:1px solid #e2e8f0; border-radius:12px; display:flex;
           overflow:hidden; box-shadow:0 1px 2px rgba(16,24,40,.04); }}
  .nota {{ min-width:78px; display:flex; align-items:center; justify-content:center;
           color:#fff; font-weight:700; font-size:19px; }}
  .corpo {{ padding:14px 18px 16px; flex:1; }}
  .corpo h2 {{ margin:0 0 2px; font-size:16.5px; }}
  .empresa {{ margin:0; color:#333; font-size:13px; font-weight:600; }}
  .meta {{ margin:2px 0 8px; color:#667085; font-size:12.5px; }}
  .tags span {{ display:inline-block; background:#eef4fb; color:#0b4d86; border-radius:4px;
                padding:2px 7px; font-size:11.5px; margin:0 4px 4px 0; }}
  .falta {{ font-size:12.5px; color:#8a5a00; margin:4px 0 10px; }}
  .acoes {{ display:flex; gap:8px; flex-wrap:wrap; }}
  .btn {{ background:#0b5fa5; color:#fff; text-decoration:none; padding:7px 13px;
          border-radius:7px; font-size:12.5px; font-weight:600; }}
  .btn.leve {{ background:#fff; color:#0b5fa5; border:1px solid #c7dbf0; }}
  .vazio {{ background:#fff; border:1px dashed #cbd5e1; border-radius:12px; padding:28px;
            text-align:center; color:#64748b; }}
  footer {{ max-width:940px; margin:26px auto 0; color:#7c8798; font-size:11.5px; }}
  .sites {{ max-width:940px; margin:26px auto 0; background:#fff; border:1px solid #e5eaf3;
            border-radius:12px; padding:18px 20px; box-shadow:0 1px 3px rgba(16,24,40,.06); }}
  .sites h2 {{ font-size:15px; margin:0 0 4px; }}
  .sites p {{ color:#667085; font-size:12.5px; margin:0 0 12px; }}
</style></head><body>
  <header>
    <h1>Vagas compatíveis</h1>
    <p class="sub">{esc(perfil['nome'])} · gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}</p>
    <div class="filtro">Corte de compatibilidade: <strong>{corte}%</strong> · {len(vagas)} vaga(s) aprovada(s)</div>
  </header>
  <main>
    {''.join(cards) if cards else "<div class='vazio'>Nenhuma vaga atingiu o corte. Rode de novo com --min mais baixo ou amplie os termos de busca.</div>"}
  </main>
  <section class="sites">
    <h2>Procurar mais em</h2>
    <p>Esses sites não liberam leitura automática, então o agente não coleta deles. A busca já está filtrada para {esc((perfil.get('localizacoes') or [{}])[0].get('cidade', '') or 'sua região')}:</p>
    <div class="acoes">{''.join(f"<a class='btn leve' href='{esc(url)}' target='_blank' rel='noopener'>{esc(nome)}</a>" for nome, url in links_busca_manual(perfil))}</div>
  </section>
  <footer>O envio da candidatura é feito por você, no site da vaga. O agente não faz login nem envia formulários.</footer>
</body></html>"""
    destino = RESULTADOS / "painel.html"
    destino.write_text(conteudo, encoding="utf-8")
    return destino


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------
def modelo_vaga(vaga: dict) -> str:
    texto = norm(vaga.get("modelo", ""))
    if "remote" in texto or "remoto" in texto:
        return "remoto"
    if "hybrid" in texto or "hibrido" in texto:
        return "hibrido"
    if "on-site" in texto or "onsite" in texto or "presencial" in texto:
        return "presencial"
    return ""


def passa_no_local(vaga: dict, perfil: dict) -> bool:
    """Vaga remota serve em qualquer cidade; presencial/híbrido precisa bater com a escolha."""
    if modelo_vaga(vaga) == "remoto":
        return True
    locais = perfil.get("localizacoes") or []
    cidades = {norm(l.get("cidade", "")) for l in locais if l.get("cidade")}
    ufs = {norm(l.get("uf", "")) for l in locais if l.get("uf")}
    if not cidades and not ufs:
        return True
    return norm(vaga.get("cidade", "")) in cidades or norm(vaga.get("uf", "")) in ufs


def local_de_busca(perfil: dict) -> tuple:
    locais = perfil.get("localizacoes") or []
    if not locais:
        return "", ""
    return (locais[0].get("cidade") or "").strip(), (locais[0].get("uf") or "").strip().upper()


def links_busca_manual(perfil: dict, cidade: str = "", uf: str = "") -> list:
    """Buscas prontas nos sites que não deixam ler a página sozinho."""
    termos = perfil.get("termos_busca") or perfil.get("termos_busca_en") or [""]
    termo = termos[0]
    cidade = cidade or local_de_busca(perfil)[0]
    uf = uf or local_de_busca(perfil)[1]
    local = ", ".join(x for x in (cidade, uf, "Brasil") if x)
    q = lambda texto: quote(str(texto), safe="")
    info_cidade = slug_cidade_br(cidade, uf)
    return [
        ("LinkedIn", f"https://www.linkedin.com/jobs/search/?keywords={q(termo)}"
                     f"&location={q(local)}&f_TPR=r604800"),
        ("Gupy", f"https://portal.gupy.io/jobs?search={q(termo)}"),
        ("Indeed", f"https://br.indeed.com/jobs?q={q(termo)}&l={q(local)}&fromage=7"),
        ("Catho", f"https://www.catho.com.br/vagas/{slug(termo)}/{slug(cidade)}-{uf.lower()}/"),
        ("Vagas.com", f"https://www.vagas.com.br/vagas-de-{slug(termo)}-em-{slug(cidade)}"),
        ("InfoJobs", f"https://www.infojobs.com.br/{info_cidade}.aspx?palabra={q(termo)}"),
        ("BNE", f"https://www.bne.com.br/vagas-de-emprego-em-{slug(cidade)}-{uf.lower()}"),
    ]


def slug_cidade_br(cidade: str, uf: str) -> str:
    base = slug(cidade)
    return f"vagas-de-emprego-em-{base},-{uf.lower()}" if base and uf else (base or "vagas-de-emprego")


def aplicar_filtros(perfil: dict, args) -> dict:
    """Aplica cidade/UF e modelo escolhidos na busca por cima do perfil."""
    cidade = (getattr(args, "cidade", "") or "").strip()
    uf = (getattr(args, "uf", "") or "").strip().upper()
    if cidade or uf:
        perfil["localizacoes"] = [{"cidade": cidade, "uf": uf}]

    modelo = (getattr(args, "modelo", "") or "").strip().lower()
    mapa = {"remoto": "remoto_aceito", "hibrido": "hibrido_aceito", "presencial": "presencial_aceito"}
    if modelo in mapa:
        for chave in mapa.values():
            perfil[chave] = False
        perfil[mapa[modelo]] = True
    elif modelo == "todos":
        perfil["remoto_aceito"] = perfil["hibrido_aceito"] = perfil["presencial_aceito"] = True
    return perfil


def executar(args) -> None:
    perfil = aplicar_filtros(carregar_perfil(), args)
    corte = args.min
    if perfil.get("localizacoes"):
        loc = perfil["localizacoes"][0]
        onde = "/".join(x for x in (loc.get("cidade"), loc.get("uf")) if x) or "qualquer lugar"
        modelos = [m for m, chave in (("remoto", "remoto_aceito"), ("híbrido", "hibrido_aceito"),
                                      ("presencial", "presencial_aceito")) if perfil.get(chave)]
        print(f"Filtro: {onde} · {', '.join(modelos) or 'nenhum modelo'}")
    vagas_brutas = []

    if args.offline:
        if not EXEMPLOS.exists():
            sys.exit(f"Sem arquivo de exemplo em {EXEMPLOS}")
        vagas_brutas = json.loads(EXEMPLOS.read_text(encoding="utf-8"))
        print(f"[offline] {len(vagas_brutas)} vaga(s) de exemplo carregada(s).")
    else:
        termos = perfil.get("termos_busca_en") or perfil.get("termos_busca", [])
        if not termos:
            sys.exit("perfil.json sem 'termos_busca_en'. Ex.: [\"python developer\", \"devops\"]")
        fontes = [f for f in perfil.get("fontes", list(FONTES)) if f in BUSCADORES]
        if not fontes:
            sys.exit("Nenhuma fonte valida em 'fontes'. Use: " + ", ".join(FONTES))
        print(f"Buscando em {', '.join(fontes)}: {', '.join(termos)}")
        for termo in termos:
            for fonte in fontes:
                encontradas = BUSCADORES[fonte](termo, args.limite)
                print(f"  {fonte} / '{termo}': {len(encontradas)} vaga(s)")
                vagas_brutas.extend(encontradas)

        cidade, uf = local_de_busca(perfil)
        if getattr(args, "sem_br", False):
            print("Fontes do Brasil desligadas (--sem-br).")
        elif cidade or uf:
            try:
                from fontes_br import buscar_brasil
                print(f"Buscando no Brasil em {cidade or uf} (InfoJobs, BNE)...")
                do_brasil = buscar_brasil(perfil.get("termos_busca") or termos,
                                          cidade, uf, limite=args.limite, log=print)
                print(f"  Brasil: {len(do_brasil)} vaga(s)")
                vagas_brutas.extend(do_brasil)
            except Exception as exc:  # site fora do ar nao pode derrubar a busca
                print(f"  [aviso] fontes brasileiras falharam: {exc}")
        else:
            print("Sem cidade/UF no perfil: buscando so nas fontes internacionais.")

    importadas = carregar_importadas()
    if importadas:
        print(f"Importadas: {len(importadas)} vaga(s)")
        vagas_brutas.extend(importadas)

    vagas = deduplicar(vagas_brutas)
    print(f"Total unico: {len(vagas)} vaga(s). Pontuando...\n")

    filtro_modelo = (getattr(args, "modelo", "") or "").strip().lower()
    aprovadas, descartadas = [], 0
    for vaga in vagas:
        modelo = modelo_vaga(vaga)
        if filtro_modelo in ("remoto", "hibrido", "presencial") and modelo and modelo != filtro_modelo:
            descartadas += 1
            continue
        if not passa_no_local(vaga, perfil):
            descartadas += 1
            continue
        avaliacao = pontuar(vaga, perfil)
        vaga["avaliacao"] = avaliacao
        if avaliacao["compatibilidade"] >= corte:
            aprovadas.append(vaga)
    if descartadas:
        print(f"{descartadas} vaga(s) descartada(s) pelo filtro de local/modelo.")

    aprovadas.sort(key=lambda v: v["avaliacao"]["compatibilidade"], reverse=True)
    for vaga in aprovadas:
        vaga["arquivos"] = salvar_vaga(perfil, vaga, vaga["avaliacao"])

    vistas_antes = carregar_vistas()
    novas = {chave_vaga(v) for v in aprovadas} - vistas_antes
    status = registrar_candidaturas(aprovadas, corte)
    salvar_vistas(vistas_antes | {chave_vaga(v) for v in aprovadas})

    RESULTADOS.mkdir(parents=True, exist_ok=True)
    data = datetime.now().strftime("%Y-%m-%d_%H%M")
    (RESULTADOS / f"vagas_{data}.json").write_text(
        json.dumps({"corte": corte, "gerado_em": data, "vagas": aprovadas}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    painel = gerar_painel(perfil, aprovadas, corte)
    (RESULTADOS / "ultimo.json").write_text(
        json.dumps({"corte": corte, "vagas": aprovadas}, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    total_novas = len(novas)
    resumo = f"{total_novas} nova(s)" if total_novas else "nenhuma nova desde a ultima execucao"
    print(f"{len(aprovadas)} de {len(vagas)} vaga(s) com {corte}% ou mais — {resumo}:\n")
    for vaga in aprovadas:
        av = vaga["avaliacao"]
        etiqueta = " [NOVA]" if chave_vaga(vaga) in novas else ""
        print(f"  [{av['compatibilidade']:>3}%]{etiqueta} {vaga['titulo']} — {vaga['empresa']}")
        print(f"         {vaga.get('cidade') or '-'}/{vaga.get('uf') or '-'} · {vaga.get('modelo') or '-'}")
        if av["faltando"]:
            print(f"         falta: {', '.join(av['faltando'][:6])}")
        atual = status.get((norm(vaga.get("titulo", "")), norm(vaga.get("empresa", ""))))
        if atual and atual != "pendente":
            print(f"         candidatura: {atual}")
        print(f"         curriculo: {vaga['arquivos']['curriculo_html']}")
        print()

    print(f"Painel: {painel}")
    if aprovadas:
        print(f"Controle: {CANDIDATURAS.name} (marque ali o que ja enviou: enviada / recusada)")
        print("Proximo passo: abra o painel, revise o curriculo adaptado e envie a candidatura no site.")


def importar(args) -> None:
    """Le um arquivo .txt com blocos colados (link, titulo, descricao) e salva em importadas.json."""
    origem = Path(args.arquivo)
    if not origem.exists():
        sys.exit(f"Arquivo nao encontrado: {origem}")
    texto = origem.read_text(encoding="utf-8")
    blocos = [b.strip() for b in re.split(r"\n\s*---+\s*\n", texto) if b.strip()]

    vagas = []
    for bloco in blocos:
        link = ""
        m = re.search(r"https?://\S+", bloco)
        if m:
            link = m.group(0)
        linhas = [l.strip() for l in bloco.splitlines() if l.strip() and not l.strip().startswith("http")]
        titulo = linhas[0] if linhas else "Vaga importada"
        empresa = linhas[1] if len(linhas) > 1 else "Empresa nao informada"
        descricao = " ".join(linhas[2:]) if len(linhas) > 2 else " ".join(linhas)
        vagas.append(
            {
                "titulo": titulo,
                "empresa": empresa,
                "url": link,
                "descricao": descricao,
                "cidade": "",
                "uf": "",
                "modelo": "remoto" if re.search(r"remoto|remote|home office", texto, re.I) else "",
                "senioridade": "",
                "fonte": args.fonte,
            }
        )

    existentes = carregar_importadas()
    todas = existentes + vagas
    IMPORTADAS.write_text(json.dumps(todas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(vagas)} vaga(s) importada(s) de {origem.name}. Total acumulado: {len(todas)}.")


def importar_curriculo_de(arquivo: str) -> dict:
    """Le PDF/DOCX/TXT e (re)escreve o perfil.json a partir do curriculo."""
    import curriculo_import as ci

    perfil = ci.importar(arquivo, VOCAB)
    texto = perfil.pop("_texto_original", "")

    if PERFIL_PATH.exists():
        backup = PERFIL_PATH.with_name("perfil.backup.json")
        backup.write_text(PERFIL_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"Perfil anterior salvo em {backup.name}")

    PERFIL_PATH.write_text(json.dumps(perfil, ensure_ascii=False, indent=2), encoding="utf-8")
    if texto:
        (BASE / "curriculo_original.txt").write_text(texto, encoding="utf-8")
    return perfil


def comando_importar_curriculo(args) -> None:
    try:
        perfil = importar_curriculo_de(args.arquivo)
    except Exception as exc:
        sys.exit(f"Nao consegui ler o curriculo: {exc}")

    print(f"\nPerfil criado a partir de {Path(args.arquivo).name}")
    print(f"  nome: {perfil['nome']}")
    print(f"  contato: {perfil['email']} {perfil['telefone']}")
    print(f"  local: {perfil['localizacoes'][0]}")
    print(f"  senioridade: {perfil['senioridade']}")
    print(f"  habilidades ({len(perfil['habilidades'])}): " +
          ", ".join(h["nome"] for h in perfil["habilidades"][:12]))
    print(f"  experiencias: {len(perfil['experiencias'])}")
    for exp in perfil["experiencias"]:
        print(f"    - {exp['cargo']} | {exp['empresa']} ({exp['inicio']} - {exp['fim']}): {len(exp['bullets'])} bullet(s)")
    print("\nConfira perfil.json (niveis das habilidades, formacao) e depois rode a busca.")


def regerar_painel(args) -> None:
    perfil = carregar_perfil()
    ultimo = RESULTADOS / "ultimo.json"
    if not ultimo.exists():
        sys.exit("Nenhum resultado anterior. Rode o agente primeiro.")
    dados = json.loads(ultimo.read_text(encoding="utf-8"))
    painel = gerar_painel(perfil, dados.get("vagas", []), dados.get("corte", 65))
    print(f"Painel regenerado: {painel}")


def principal() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Agente de vagas com corte de compatibilidade.")
    parser.add_argument("--min", type=int, default=65, help="compatibilidade minima em %% (padrao: 65)")
    parser.add_argument("--limite", type=int, default=20, help="vagas por termo de busca (padrao: 20)")
    parser.add_argument("--offline", action="store_true", help="usa as vagas de exemplo, sem internet")
    parser.add_argument("--cidade", default="", help="cidade onde voce quer a vaga (ex.: Garca)")
    parser.add_argument("--uf", default="", help="UF da vaga (ex.: SP)")
    parser.add_argument("--sem-br", action="store_true",
                        help="nao busca no InfoJobs e no BNE")
    parser.add_argument("--modelo", default="",
                        choices=["", "todos", "remoto", "hibrido", "presencial"],
                        help="modelo de trabalho aceito")
    parser.add_argument("--loop", type=float, default=0,
                        help="roda de X em X horas sem parar (ex.: --loop 6)")
    parser.add_argument("--ciclos", type=int, default=0, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="comando")

    p_imp = sub.add_parser("importar", help="importa vaga colada (LinkedIn, Indeed, Catho, InfoJobs)")
    p_imp.add_argument("arquivo", help="arquivo .txt com blocos separados por ---")
    p_imp.add_argument("--fonte", default="Importada")

    p_cur = sub.add_parser("importar-curriculo", help="le PDF/DOCX/TXT e monta o perfil.json")
    p_cur.add_argument("arquivo", help="caminho do curriculo")

    sub.add_parser("painel", help="regenera o painel do ultimo resultado")

    args = parser.parse_args()
    if args.comando == "importar":
        importar(args)
    elif args.comando == "importar-curriculo":
        comando_importar_curriculo(args)
    elif args.comando == "painel":
        regerar_painel(args)
    elif args.loop and args.loop > 0:
        ciclo = 0
        while True:
            ciclo += 1
            print(f"\n=== execucao {ciclo} - {datetime.now().strftime('%d/%m/%Y %H:%M')} ===")
            try:
                executar(args)
            except SystemExit:
                raise
            except Exception as exc:
                print(f"[erro] execucao {ciclo} falhou: {exc}")
            if args.ciclos and ciclo >= args.ciclos:
                break
            print(f"\nAguardando {args.loop}h para a proxima busca... (Ctrl+C encerra)")
            sys.stdout.flush()
            time.sleep(args.loop * 3600)
    else:
        executar(args)


if __name__ == "__main__":
    principal()
