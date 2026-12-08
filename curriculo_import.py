#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Importador de currículo
=======================

Lê um currículo em PDF, DOCX ou TXT e monta um perfil.json pronto para o
agente usar.

O que o importador acerta bem: nome, contatos, links, cidade/UF, resumo,
habilidades e as experiências com seus bullets.
O que ele deixa para você revisar: nível de cada habilidade, pretensões e o
texto exato de cargos quando o PDF vem sem quebra de linha.

Uso:
    python agente_vagas.py importar-curriculo meu-curriculo.pdf
    # ou pelo app: botão "Importar currículo"
"""

import html as _html
import re
import unicodedata
import zipfile
from pathlib import Path

UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]{2,}")
TEL_RE = re.compile(r"\(?\d{2}\)?\s?9?\s?\d{4}[-\s.]?\d{4}")
LINKEDIN_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w\-%.]+", re.I)
GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[\w\-%.]+", re.I)
CIDADE_RE = re.compile(
    r"([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ' ]{2,30}?)\s*[–\-,/]\s*(" + "|".join(UFS) + r")\b"
)
PERIODO_RE = re.compile(
    r"((?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-zç]*\.?\s*/?\s*\d{4}|\b(?:19|20)\d{2}\b)"
    r"\s*(?:-|–|—|a|até)\s*"
    r"(atual|momento|o momento|\b(?:19|20)\d{2}\b|(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-zç]*\.?\s*/?\s*\d{4})",
    re.I,
)
CARGO_RE = re.compile(
    r"\b(analista|desenvolvedor|engenheiro|técnico|tecnico|suporte|coordenador|gerente|"
    r"consultor|especialista|assistente|estagiário|estagiario|operador|agente|diretor|"
    r"programador|administrador|supervisor|auditor|designer)\b",
    re.I,
)
SECOES = (
    "experiencia", "experiência", "formacao", "formação", "competencias", "competências",
    "habilidades", "cursos", "certificacoes", "certificações", "idiomas", "projetos",
    "informacoes complementares", "informações complementares", "realizacoes", "realizações",
    "qualificacoes", "qualificações", "conhecimentos",
)
PALAVRAS_CARGO = {
    "analista", "desenvolvedor", "engenheiro", "tecnico", "técnico", "suporte", "coordenador",
    "gerente", "consultor", "especialista", "assistente", "estagiario", "estagiário",
    "operador", "agente", "diretor", "programador", "administrador", "supervisor",
}
DOMINIOS_PESSOAIS = ("gmail", "hotmail", "outlook", "yahoo", "bol.com", "uol.com", "live.com")


CONECTORES = {"da", "de", "do", "das", "dos", "e"}
PREFIXOS_CIDADE = {
    "são", "santo", "santa", "belo", "boa", "feira", "nova", "novo", "campo", "rio",
    "porto", "monte", "alta", "presidente", "duque", "mato", "vila", "barra", "lagoa",
}
PALAVRAS_EMPRESA = {
    "prefeitura", "universidade", "faculdade", "hospital", "rede", "grupo", "associação",
    "associacao", "instituto", "banco", "companhia", "empresa", "secretaria", "ministerio",
    "ministério", "fundação", "fundacao", "clínica", "clinica", "loja", "sistema",
}
SIGLAS_IGNORADAS = {"ti", "it", "rh", "pcd", "pj", "clt", "pdf", "cnh", "sp", "ba", "mba"}
EDU_RE = re.compile(
    r"gradua|p[óo]s-gradua|mba|tecn[óo]logo|bacharel|t[ée]cnico em|ensino m[ée]dio", re.I
)


def _titulo(texto: str) -> str:
    """Title Case preservando conectores (da, de, do...)."""
    return " ".join(
        p.lower() if p.lower() in CONECTORES else p.title() for p in texto.split()
    )


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()


def _norm(texto: str) -> str:
    texto = _sem_acento((texto or "").lower())
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+#./@ -]", " ", texto)).strip()


# ---------------------------------------------------------------------------
# Leitura do arquivo
# ---------------------------------------------------------------------------
def texto_de_pdf(caminho: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "Para ler PDF é preciso o pacote pypdf (pip install pypdf). "
            "Alternativa: salve o currículo em .docx ou .txt."
        ) from exc
    paginas = []
    for pagina in PdfReader(str(caminho)).pages:
        try:
            paginas.append(pagina.extract_text() or "")
        except Exception:
            continue
    return "\n".join(paginas)


def texto_de_docx(caminho: Path) -> str:
    with zipfile.ZipFile(caminho) as pacote:
        xml = pacote.read("word/document.xml").decode("utf-8", "ignore")
    xml = re.sub(r"</w:p\s*>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "  ", xml)
    return _html.unescape(re.sub(r"<[^>]+>", "", xml))


def texto_de(caminho) -> str:
    caminho = Path(caminho)
    sufixo = caminho.suffix.lower()
    if sufixo == ".pdf":
        return texto_de_pdf(caminho)
    if sufixo == ".docx":
        return texto_de_docx(caminho)
    if sufixo in (".txt", ".md"):
        return caminho.read_text(encoding="utf-8", errors="replace")
    if sufixo == ".doc":
        raise RuntimeError("Formato .doc antigo não é suportado. Salve como .docx ou .pdf.")
    raise RuntimeError(f"Formato não suportado: {sufixo}. Use PDF, DOCX ou TXT.")


# ---------------------------------------------------------------------------
# Extração
# ---------------------------------------------------------------------------
def _flat(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def extrair_nome(flat: str) -> str:
    """Pega as palavras em maiúscula do início, parando no primeiro termo de cargo."""
    inicio = flat[:300]
    palavras = re.findall(r"[A-ZÀ-Ý][A-ZÀ-Ý']{1,}", inicio)
    nome = []
    for palavra in palavras[:6]:
        if palavra.lower() in PALAVRAS_CARGO:
            break
        nome.append(palavra)
        if len(nome) == 4:
            break
    if len(nome) >= 2:
        return _titulo(" ".join(nome))
    # fallback: primeiras palavras antes de um separador
    pedaco = re.split(r"[|•]", inicio)[0]
    pedaco = CIDADE_RE.sub("", pedaco).strip(" -–,|")
    pedaco = re.split(r"\s{2,}", pedaco)[0]
    return pedaco[:60] if pedaco else "SEU NOME COMPLETO"


def extrair_local(flat: str) -> dict:
    for achado in CIDADE_RE.finditer(flat[:700]):
        palavras = achado.group(1).strip(" -|,.").split()
        if not palavras:
            continue
        # cidade = ultima palavra; admite "Sao Paulo", "Feira de Santana"
        inicio = len(palavras) - 1
        if inicio >= 1 and palavras[inicio - 1].lower() in ("de", "da", "do", "das", "dos"):
            inicio -= 1
            if inicio >= 1 and palavras[inicio - 1].lower() in PREFIXOS_CIDADE:
                inicio -= 1
        elif inicio >= 1 and palavras[inicio - 1].lower() in PREFIXOS_CIDADE:
            inicio -= 1
        cidade = " ".join(palavras[inicio:]).strip()
        if len(cidade) > 2 and not CARGO_RE.search(cidade):
            return {"cidade": _titulo(cidade), "uf": achado.group(2)}
    return {"cidade": "", "uf": ""}


def extrair_titulo(flat: str) -> str:
    """Frase de cargo no topo do currículo, sem o nome nem os links."""
    cabecalho = re.sub(r"https?://\S+|www\.\S+", " ", flat[:400])
    cabecalho = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", " ", cabecalho)
    achado = CARGO_RE.search(cabecalho)
    if not achado:
        return "Profissional de TI"
    trecho = cabecalho[achado.start():achado.start() + 90]
    trecho = re.split(r"[|•\n]|\.\s|\s-\s", trecho)[0].strip(" -–,")
    trecho = re.sub(r"\s+", " ", trecho)
    if 2 <= len(trecho.split()) <= 8:
        return _titulo(trecho) if trecho.isupper() else trecho
    return "Profissional de TI"


def extrair_resumo(flat: str) -> str:
    alvo = re.search(
        r"(RESUMO(?: PROFISSIONAL)?|OBJETIVO|SOBRE MIM|PERFIL(?: PROFISSIONAL)?)\s*[:•\-–|]*\s*",
        flat, re.I,
    )
    if alvo:
        trecho = flat[alvo.end():alvo.end() + 1200]
        corte = re.search(r"\b(" + "|".join(s.upper() for s in SECOES) + r")\b", trecho)
        if corte:
            trecho = trecho[:corte.start()]
        trecho = trecho.strip(" .•-–")
        if len(trecho) > 60:
            return trecho[:900]
    sem_contato = EMAIL_RE.sub("", flat[:1200])
    sem_contato = TEL_RE.sub("", sem_contato)
    partes = [p.strip(" .•-–") for p in re.split(r"[|•]", sem_contato) if len(p.strip()) > 80]
    return partes[0][:900] if partes else ""


def detectar_habilidades(texto_norm: str, vocabulario: dict) -> list:
    achadas, vistas = [], set()
    for canonico, termos in vocabulario.items():
        for termo in [canonico] + list(termos):
            t = _norm(termo)
            if not t:
                continue
            if re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", texto_norm):
                if canonico not in vistas:
                    vistas.add(canonico)
                    achadas.append(canonico)
                break
    return achadas


def detectar_senioridade(texto_norm: str) -> str:
    if re.search(r"\bsenior\b|\bsr\b|\bsênior\b", texto_norm):
        return "senior"
    if re.search(r"\bjunior\b|\bjr\b", texto_norm):
        return "junior"
    return "pleno"


def _limpar_cabecalho(ctx: str) -> list:
    """Partes do trecho antes do período, sem rodapé, seção nem cidade/UF."""
    ctx = re.sub(r"Page \d+ of \d+", " ", ctx, flags=re.I)
    ctx = re.sub(r"\b[\w' ]{3,40}\s+[—–-]\s+Curr[íi]culo\b", " ", ctx, flags=re.I)
    ctx = re.sub(
        r"(?i)\b(experi[êe]ncia profissional|forma[çc][ãa]o acad[êe]mica|compet[êe]ncias|"
        r"cursos e certifica[çc][õo]es|informa[çc][õo]es complementares)\b", " | ", ctx
    )
    ctx = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý])", ctx)[-1]
    return [p.strip(" .,-–|") for p in re.split(r"[|•]", ctx) if p.strip(" .,-–|")]


def _filtrar_partes(partes: list, titulo: str) -> list:
    resultado = []
    for parte in partes:
        if CIDADE_RE.fullmatch(parte.strip(" ,|")):
            continue
        if titulo and _norm(parte) == _norm(titulo):
            continue  # cabeçalho de página repetindo o titulo do curriculo
        resultado.append(parte)
    return resultado[-2:]


def _dividir_cargo_empresa(parte: str) -> tuple:
    """"Analista de TI AHBB - Rede Santa Casa" -> ("Analista de TI", "AHBB - Rede Santa Casa")."""
    for achado in re.finditer(r"\b[A-ZÀ-Ý][\wÀ-ÿ&.]*", parte):
        palavra = achado.group(0)
        if palavra.lower() in PALAVRAS_EMPRESA and achado.start() > 12:
            return parte[:achado.start()].strip(" -–|,"), parte[achado.start():].strip(" -–|,")
    siglas = [a for a in re.finditer(r"\b[A-ZÀ-Ý]{2,6}\b", parte)
              if a.group(0).lower() not in SIGLAS_IGNORADAS and a.start() > 12]
    if siglas:
        ultima = siglas[-1]
        return parte[:ultima.start()].strip(" -–|,"), parte[ultima.start():].strip(" -–|,")
    return "", parte


def extrair_experiencias(flat: str, habilidades: list, titulo: str = "") -> list:
    marcas = list(PERIODO_RE.finditer(flat))
    experiencias = []
    for indice, marca in enumerate(marcas):
        fim_marca = marcas[indice + 1].start() if indice + 1 < len(marcas) else min(len(flat), marca.end() + 1800)
        corpo = flat[marca.end():fim_marca]
        ctx = flat[max(0, marca.start() - 240):marca.start()]
        partes = _filtrar_partes(_limpar_cabecalho(ctx), titulo)

        cargo, empresa = "", ""
        if len(partes) == 2:
            primeira, segunda = partes
            if CARGO_RE.search(segunda) and not CARGO_RE.search(primeira):
                empresa, cargo = primeira, segunda
            elif CARGO_RE.search(primeira):
                cargo, empresa = primeira, segunda
            else:
                empresa, cargo = primeira, segunda
        elif len(partes) == 1:
            if CARGO_RE.search(partes[0]):
                cargo, empresa = _dividir_cargo_empresa(partes[0])
                if not cargo:
                    cargo = partes[0]
            else:
                empresa = partes[0]
        if cargo and not empresa:
            cargo, empresa = _dividir_cargo_empresa(cargo)

        itens = re.split(r"•|;(?=\s)|(?<=[.!?])\s+(?=[A-ZÀ-Ý])|\s+-\s+(?=[A-ZÀ-Ý])", corpo)
        bullets = []
        for item in itens:
            texto = item.strip(" .,-–")
            if len(texto) < 40:
                continue
            if any(_norm(texto).startswith(s) for s in SECOES):
                continue
            tags = [h for h in habilidades if _norm(h) and _norm(h) in _norm(texto)]
            if texto[0].islower():
                texto = texto[0].upper() + texto[1:]
            bullets.append({"texto": texto[:400], "tags": tags})
        if not bullets:
            continue
        if EDU_RE.search(f"{cargo} {empresa}") and not CARGO_RE.search(cargo.replace("Técnico em", "")):
            continue  # linha de formação, não de experiência
        experiencias.append({
            "cargo": cargo[:80],
            "empresa": empresa[:80],
            "inicio": marca.group(1).title() if marca.group(1)[0].isalpha() else marca.group(1),
            "fim": marca.group(2).title() if marca.group(2)[0].isalpha() else marca.group(2),
            "bullets": bullets[:6],
        })
    # remove experiências repetidas (mesma empresa/cargo e mesmo período)
    vistos, unicas = set(), []
    for exp in experiencias:
        chave = (_norm(exp["cargo"]), _norm(exp["empresa"]), exp["inicio"], exp["fim"])
        if chave in vistos:
            continue
        vistos.add(chave)
        unicas.append(exp)
    return unicas[:4]


def montar_perfil(texto: str, vocabulario: dict) -> dict:
    flat = _flat(texto)
    texto_norm = _norm(flat)

    nome = extrair_nome(flat)
    email = (EMAIL_RE.search(flat) or [""])[0] if EMAIL_RE.search(flat) else ""
    tel = (TEL_RE.search(flat) or [""])[0] if TEL_RE.search(flat) else ""
    linkedin = (LINKEDIN_RE.search(flat) or [""])[0] if LINKEDIN_RE.search(flat) else ""
    github = (GITHUB_RE.search(flat) or [""])[0] if GITHUB_RE.search(flat) else ""
    local = extrair_local(flat)
    resumo = extrair_resumo(flat)
    titulo = extrair_titulo(flat)
    habilidades = detectar_habilidades(texto_norm, vocabulario)
    senioridade = detectar_senioridade(texto_norm)
    experiencias = extrair_experiencias(flat, habilidades, titulo)

    linkedin = linkedin.replace("https://", "").replace("http://", "").rstrip("/")
    github = github.replace("https://", "").replace("http://", "").rstrip("/")

    portfolio = ""
    for achado in re.finditer(r"(?:https?://)?[\w\-]+\.(?:github\.io|com\.br|dev|me|app)(?:/[\w\-./]*)?", flat):
        site = achado.group(0).replace("https://", "").replace("http://", "").rstrip(".,")
        if any(d in site for d in DOMINIOS_PESSOAIS) or "linkedin.com" in site or "github.com" in site:
            continue
        portfolio = site
        break

    formacao = []
    for termo in ("MBA", "Pós-graduação", "Pos-graduacao", "Tecnólogo", "Tecnologo",
                  "Bacharelado", "Técnico em", "Tecnico em", "Graduação", "Graduacao"):
        for achado in re.finditer(re.escape(termo) + r"[^.•|]{5,110}", flat):
            item = re.sub(r"\s+", " ", achado.group(0)).strip(" .,-–")
            if item not in formacao:
                formacao.append(item)
    idiomas = []
    for achado in re.finditer(r"(Portugu[êe]s|Ingl[êe]s|Espanhol)[^•|.]{0,60}", flat, re.I):
        item = re.sub(r"\s+", " ", achado.group(0)).strip(" .,-–")
        if item not in idiomas:
            idiomas.append(item)

    return {
        "nome": nome,
        "titulo_profissional": titulo,
        "email": email,
        "telefone": tel,
        "linkedin": linkedin,
        "github": github,
        "portfolio": portfolio,
        "localizacoes": [local] if local.get("cidade") else [{"cidade": "", "uf": ""}],
        "remoto_aceito": True,
        "hibrido_aceito": True,
        "presencial_aceito": True,
        "mudanca_aceita": False,
        "senioridade": senioridade,
        "senioridades_aceitas": ["junior", "pleno"] if senioridade != "senior" else ["pleno", "senior"],
        "cargos_alvo": [
            _norm(titulo),
            "analista de sistemas",
            "analista de suporte",
            "analista de infraestrutura",
            "desenvolvedor python",
            "application support analyst",
            "systems analyst",
            "python developer",
        ],
        "fontes": ["remotive", "jobicy", "himalayas"],
        "areas_en": ["devops", "sysadmin", "technical support", "customer support", "infrastructure"],
        "termos_busca_en": ["application support", "systems analyst", "technical support", "python developer"],
        "termos_busca": ["analista de sistemas", "analista de suporte", "analista de infraestrutura"],
        "pesos": {"habilidades": 0.45, "cargo": 0.20, "senioridade": 0.15, "local": 0.20},
        "resumo": resumo,
        "habilidades": [{"nome": h, "nivel": 3, "sinonimos": []} for h in habilidades[:24]],
        "experiencias": experiencias,
        "formacao": formacao[:6],
        "idiomas": idiomas[:4],
        "certificacoes": [],
        "_aviso": "Confira cargos, empresas, niveis das habilidades e formacao antes de confiar na nota.",
    }


def importar(caminho, vocabulario: dict) -> dict:
    texto = texto_de(caminho)
    if len(_flat(texto)) < 80:
        raise RuntimeError(
            "O texto extraído ficou muito curto — o PDF pode ser uma imagem escaneada. "
            "Salve uma versão com texto selecionável, ou use .docx/.txt."
        )
    perfil = montar_perfil(texto, vocabulario)
    perfil["_texto_original"] = texto
    return perfil
