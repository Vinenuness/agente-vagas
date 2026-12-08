#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agente de Vagas — app desktop
=============================

Janela local para acompanhar as vagas encontradas pelo agente:

- lista as vagas aprovadas (corte de 65%) com nota, empresa, local e fonte
- mostra o que você tem, o que falta e o salário (quando o site informa)
- abre a vaga no navegador, o currículo adaptado e a carta
- marca a candidatura como enviada (grava em candidaturas.csv)
- dispara uma busca nova sem sair do app
- abre a busca pronta nos sites que não deixam ler a página (LinkedIn, Gupy,
  Indeed, Catho) na cidade escolhida
- liga a busca automática (Agendador do Windows) e a inicialização com o Windows

Sem dependências externas (só a biblioteca padrão). Funciona rodando o .py ou
empacotado como .exe: nesse caso os dados ficam em %LOCALAPPDATA%\\AgenteVagas.
"""

import contextlib
import csv
import datetime as dt
import io
import json
import os
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import agente_vagas as agente

PAINEL = agente.RESULTADOS / "painel.html"
CSV_PATH = agente.CANDIDATURAS
ULTIMO = agente.RESULTADOS / "ultimo.json"
REG_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_NOME = "AgenteVagasApp"

UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()

# paleta
FUNDO = "#f4f6fa"
CARTAO = "#ffffff"
BORDA = "#e2e7ef"
TEXTO = "#1c2430"
SUAVE = "#6b7686"
AZUL = "#1f6feb"
AZUL_ESCURO = "#1758c0"
LINHA_PAR = "#ffffff"
LINHA_IMPAR = "#f8fafd"
VERDE = "#137a3a"
AMBAR = "#9a6a00"


class ArgsBusca:
    """Os mesmos campos que o CLI usa, para chamar executar() no processo."""

    def __init__(self, minimo=65, limite=20, offline=False, cidade="", uf="", modelo=""):
        self.min = minimo
        self.limite = limite
        self.offline = offline
        self.cidade = cidade
        self.uf = uf
        self.modelo = modelo
        self.sem_br = False
        self.comando = None
        self.loop = 0
        self.ciclos = 0


def carregar_vagas() -> list:
    if not ULTIMO.exists():
        return []
    try:
        dados = json.loads(ULTIMO.read_text(encoding="utf-8"))
    except Exception:
        return []
    return sorted(dados.get("vagas", []),
                  key=lambda v: v["avaliacao"]["compatibilidade"], reverse=True)


def carregar_status() -> dict:
    status = {}
    if not CSV_PATH.exists():
        return status
    try:
        with CSV_PATH.open("r", encoding="utf-8", newline="") as f:
            for linha in csv.DictReader(f):
                status[(linha.get("titulo", "").strip(), linha.get("empresa", "").strip())] = \
                    (linha.get("status") or "pendente").strip()
    except Exception:
        pass
    return status


def salvar_status(titulo: str, empresa: str, novo: str) -> bool:
    if not CSV_PATH.exists():
        return False
    linhas, achou = [], False
    with CSV_PATH.open("r", encoding="utf-8", newline="") as f:
        leitor = csv.DictReader(f)
        campos = leitor.fieldnames or agente.COLUNAS_CANDIDATURA
        for linha in leitor:
            if (linha.get("titulo", "").strip() == titulo.strip()
                    and linha.get("empresa", "").strip() == empresa.strip()):
                linha["status"] = novo
                achou = True
            linhas.append(linha)
    if not achou:
        return False
    with CSV_PATH.open("w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(linhas)
    return True


def abrir(caminho) -> None:
    alvo = Path(caminho)
    if not alvo.exists():
        messagebox.showwarning("Arquivo não encontrado", f"Não encontrei:\n{alvo}")
        return
    try:
        os.startfile(str(alvo))  # type: ignore[attr-defined]
    except Exception:
        webbrowser.open(alvo.as_uri())


def _cor_da_nota(nota: int) -> str:
    if nota >= 80:
        return VERDE
    if nota >= 70:
        return "#17607a"
    return AMBAR


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Agente de Vagas")
        self.geometry("1180x760")
        self.minsize(980, 620)
        self.configure(bg=FUNDO)
        self.vagas = []
        self.status = {}

        self._estilos()
        self._montar()
        self._garantir_perfil()
        self.recarregar()

    # ---------------------------------------------------------------- estilo
    def _estilos(self):
        estilo = ttk.Style(self)
        try:
            estilo.theme_use("clam")
        except tk.TclError:
            pass
        estilo.configure(".", background=FUNDO, foreground=TEXTO, font=("Segoe UI", 10))
        estilo.configure("TFrame", background=FUNDO)
        estilo.configure("Cartao.TFrame", background=CARTAO)
        estilo.configure("TLabel", background=FUNDO, foreground=TEXTO)
        estilo.configure("Cartao.TLabel", background=CARTAO, foreground=TEXTO)
        estilo.configure("Titulo.TLabel", font=("Segoe UI Semibold", 19), foreground=TEXTO)
        estilo.configure("Sub.TLabel", font=("Segoe UI", 9), foreground=SUAVE)
        estilo.configure("Campo.TLabel", font=("Segoe UI", 9), foreground=SUAVE)
        estilo.configure("Vaga.TLabel", font=("Segoe UI Semibold", 13), background=CARTAO,
                         foreground=TEXTO)
        estilo.configure("Meta.TLabel", font=("Segoe UI", 9), background=CARTAO, foreground=SUAVE)
        estilo.configure("Secao.TLabel", font=("Segoe UI Semibold", 9), background=CARTAO,
                         foreground=SUAVE)
        estilo.configure("TButton", padding=(12, 6), background=CARTAO, foreground=TEXTO,
                         borderwidth=1, focusthickness=0, relief="flat")
        estilo.map("TButton",
                   background=[("active", "#eef3fb"), ("pressed", "#e3ebf7")],
                   bordercolor=[("!disabled", BORDA)])
        estilo.configure("Primario.TButton", padding=(16, 8), background=AZUL,
                         foreground="white", borderwidth=0)
        estilo.map("Primario.TButton",
                   background=[("active", AZUL_ESCURO), ("pressed", AZUL_ESCURO),
                               ("disabled", "#9db8e6")])
        estilo.configure("Acao.TButton", padding=(12, 7))
        estilo.configure("TEntry", padding=(8, 6), fieldbackground=CARTAO, bordercolor=BORDA,
                         lightcolor=BORDA, darkcolor=BORDA)
        estilo.configure("TCombobox", padding=(6, 5), fieldbackground=CARTAO, bordercolor=BORDA,
                         arrowcolor=SUAVE)
        estilo.configure("Treeview", background=CARTAO, fieldbackground=CARTAO, borderwidth=0,
                         rowheight=34, font=("Segoe UI", 10))
        estilo.configure("Treeview.Heading", font=("Segoe UI Semibold", 9), background="#eef2f8",
                         foreground=SUAVE, relief="flat", padding=(8, 8))
        estilo.map("Treeview.Heading", background=[("active", "#e6ecf6")])
        estilo.map("Treeview", background=[("selected", "#dbe8ff")],
                   foreground=[("selected", TEXTO)])
        estilo.configure("TCheckbutton", background=FUNDO, foreground=SUAVE)
        estilo.configure("TSeparator", background=BORDA)

    # ---------------------------------------------------------------- layout
    def _montar(self):
        topo = ttk.Frame(self, padding=(22, 18, 22, 10))
        topo.pack(fill="x")

        titulos = ttk.Frame(topo)
        titulos.pack(side="left", fill="y")
        ttk.Label(titulos, text="Agente de Vagas", style="Titulo.TLabel").pack(anchor="w")
        self.lbl_sub = ttk.Label(titulos, text="", style="Sub.TLabel")
        self.lbl_sub.pack(anchor="w", pady=(2, 0))

        acoes = ttk.Frame(topo)
        acoes.pack(side="right", anchor="n")
        self.btn_buscar = ttk.Button(acoes, text="Buscar agora", style="Primario.TButton",
                                     command=self.buscar)
        self.btn_buscar.pack(side="right")
        ttk.Button(acoes, text="Importar currículo",
                   command=self.importar_curriculo).pack(side="right", padx=6)
        ttk.Button(acoes, text="Editar perfil",
                   command=lambda: abrir(agente.PERFIL_PATH)).pack(side="right", padx=(0, 6))
        ttk.Button(acoes, text="Abrir painel",
                   command=lambda: abrir(PAINEL)).pack(side="right", padx=(0, 6))

        # barra de filtros em um cartão
        barra = ttk.Frame(self, padding=(22, 0, 22, 12))
        barra.pack(fill="x")
        cartao_filtro = tk.Frame(barra, bg=CARTAO, highlightbackground=BORDA, highlightthickness=1)
        cartao_filtro.pack(fill="x")
        interno = ttk.Frame(cartao_filtro, style="Cartao.TFrame", padding=(14, 10))
        interno.pack(fill="x")

        cidade, uf, modelo = self._preferencias()
        ttk.Label(interno, text="ONDE", style="Campo.TLabel").pack(side="left", padx=(0, 6))
        self.var_cidade = tk.StringVar(value=cidade)
        ttk.Entry(interno, textvariable=self.var_cidade, width=24,
                  font=("Segoe UI", 10)).pack(side="left")
        self.var_uf = tk.StringVar(value=uf)
        ttk.Combobox(interno, textvariable=self.var_uf, values=[""] + UFS, width=4,
                     state="readonly").pack(side="left", padx=(6, 0))
        ttk.Label(interno, text="MODELO", style="Campo.TLabel").pack(side="left", padx=(18, 6))
        self.var_modelo = tk.StringVar(value=modelo)
        ttk.Combobox(interno, textvariable=self.var_modelo, width=12, state="readonly",
                     values=["Todos", "Remoto", "Híbrido", "Presencial"]).pack(side="left")

        self.btn_sites = ttk.Button(interno, text="Abrir buscas nos sites ▾",
                                    command=self._menu_sites)
        self.btn_sites.pack(side="right")
        ttk.Button(interno, text="Busca a cada 4h",
                   command=self.agendar).pack(side="right", padx=(0, 6))

        # tabela
        corpo = ttk.Frame(self, padding=(22, 0, 22, 0))
        corpo.pack(fill="both", expand=True)
        moldura = tk.Frame(corpo, bg=CARTAO, highlightbackground=BORDA, highlightthickness=1)
        moldura.pack(fill="both", expand=True)

        colunas = ("nota", "vaga", "empresa", "local", "fonte", "status")
        self.tabela = ttk.Treeview(moldura, columns=colunas, show="headings",
                                   selectmode="browse")
        for col, texto, largura, ancora in (
            ("nota", "MATCH", 80, "center"),
            ("vaga", "VAGA", 400, "w"),
            ("empresa", "EMPRESA", 230, "w"),
            ("local", "LOCAL", 170, "w"),
            ("fonte", "FONTE", 110, "w"),
            ("status", "STATUS", 110, "w"),
        ):
            self.tabela.heading(col, text=texto)
            self.tabela.column(col, width=largura, anchor=ancora)
        self.tabela.tag_configure("par", background=LINHA_PAR)
        self.tabela.tag_configure("impar", background=LINHA_IMPAR)
        self.tabela.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        self.tabela.bind("<<TreeviewSelect>>", lambda _e: self.mostrar_detalhe())
        barra_rolagem = ttk.Scrollbar(moldura, orient="vertical", command=self.tabela.yview)
        barra_rolagem.pack(side="left", fill="y")
        self.tabela.configure(yscrollcommand=barra_rolagem.set)

        # detalhe
        area = ttk.Frame(self, padding=(22, 12, 22, 0))
        area.pack(fill="x")
        self.detalhe = tk.Frame(area, bg=CARTAO, highlightbackground=BORDA, highlightthickness=1)
        self.detalhe.pack(fill="x")
        dentro = ttk.Frame(self.detalhe, style="Cartao.TFrame", padding=(18, 14, 14, 14))
        dentro.pack(fill="x")

        texto = ttk.Frame(dentro, style="Cartao.TFrame")
        texto.pack(side="left", fill="both", expand=True)
        self.lbl_vaga = ttk.Label(texto, text="Selecione uma vaga", style="Vaga.TLabel")
        self.lbl_vaga.pack(anchor="w")
        self.lbl_meta = ttk.Label(texto, text="A lista mostra só o que passa do corte de 65%.",
                                  style="Meta.TLabel")
        self.lbl_meta.pack(anchor="w", pady=(2, 8))
        self.lbl_tem = ttk.Label(texto, text="", style="Cartao.TLabel", wraplength=760,
                                 justify="left")
        self.lbl_tem.pack(anchor="w")
        self.lbl_falta = ttk.Label(texto, text="", style="Cartao.TLabel", wraplength=760,
                                   justify="left")
        self.lbl_falta.pack(anchor="w", pady=(2, 0))

        botoes = ttk.Frame(dentro, style="Cartao.TFrame")
        botoes.pack(side="right", anchor="n")
        ttk.Button(botoes, text="Abrir vaga", style="Primario.TButton",
                   command=self.abrir_vaga).pack(fill="x")
        ttk.Button(botoes, text="Currículo", style="Acao.TButton",
                   command=self.abrir_curriculo).pack(fill="x", pady=(6, 0))
        ttk.Button(botoes, text="Carta", style="Acao.TButton",
                   command=self.abrir_carta).pack(fill="x", pady=(6, 0))
        ttk.Button(botoes, text="Marcar enviada", style="Acao.TButton",
                   command=self.marcar_enviada).pack(fill="x", pady=(6, 0))

        rodape = ttk.Frame(self, padding=(22, 10, 22, 14))
        rodape.pack(fill="x")
        self.lbl_log = ttk.Label(rodape, text="", style="Sub.TLabel")
        self.lbl_log.pack(side="left")
        self.var_startup = tk.BooleanVar(value=self.esta_no_startup())
        ttk.Checkbutton(rodape, text="Abrir com o Windows", variable=self.var_startup,
                        command=self.alternar_startup).pack(side="right")

    def _menu_sites(self):
        """Sites que bloqueiam leitura automática: abre a busca pronta no navegador."""
        try:
            perfil = json.loads(agente.PERFIL_PATH.read_text(encoding="utf-8"))
        except Exception:
            perfil = {}
        cidade, uf = self.var_cidade.get().strip(), self.var_uf.get().strip()
        menu = tk.Menu(self, tearoff=0, font=("Segoe UI", 10))
        for nome, url in agente.links_busca_manual(perfil, cidade, uf):
            menu.add_command(label=f"{nome} — {cidade or uf}".strip(" —"),
                             command=lambda u=url: webbrowser.open(u))
        x = self.btn_sites.winfo_rootx()
        y = self.btn_sites.winfo_rooty() + self.btn_sites.winfo_height()
        menu.tk_popup(x, y)

    def _garantir_perfil(self):
        if agente.PERFIL_PATH.exists():
            return
        try:
            if agente.MODELO_PERFIL.exists():
                agente.PERFIL_PATH.write_text(
                    agente.MODELO_PERFIL.read_text(encoding="utf-8"), encoding="utf-8")
        except Exception:
            return
        self.after(150, self._avisar_perfil)

    def _avisar_perfil(self):
        messagebox.showinfo(
            "Primeiro uso",
            "Criei seu perfil em:\n\n"
            f"{agente.PERFIL_PATH}\n\n"
            "Preencha nome, habilidades e experiências — é isso que define a nota de "
            "compatibilidade. O arquivo vai abrir agora no Bloco de Notas.",
        )
        abrir(agente.PERFIL_PATH)

    # ---------------------------------------------------------------- dados
    def recarregar(self):
        self.vagas = carregar_vagas()
        self.status = carregar_status()
        self.tabela.delete(*self.tabela.get_children())

        for indice, vaga in enumerate(self.vagas):
            chave = (vaga.get("titulo", "").strip(), vaga.get("empresa", "").strip())
            local = " / ".join(x for x in (vaga.get("cidade"), vaga.get("uf")) if x) or "remoto"
            nota = vaga["avaliacao"]["compatibilidade"]
            self.tabela.insert(
                "", "end", iid=str(id(vaga)),
                values=(f"{nota}%", vaga.get("titulo", ""), vaga.get("empresa", ""),
                        local, vaga.get("fonte", ""), self.status.get(chave, "pendente")),
                tags=("par" if indice % 2 == 0 else "impar",),
            )

        try:
            perfil = json.loads(agente.PERFIL_PATH.read_text(encoding="utf-8"))
        except Exception:
            perfil = {}
        nome = perfil.get("nome") or "seu perfil"
        quando = ""
        if ULTIMO.exists():
            quando = dt.datetime.fromtimestamp(ULTIMO.stat().st_mtime).strftime("%d/%m às %H:%M")
        quantidade = len(self.vagas)
        self.lbl_sub.config(
            text=f"{nome} · {quantidade} vaga(s) acima de 65%"
                 + (f" · última busca {quando}" if quando else " · nenhuma busca ainda"))
        self.limpar_detalhe()

    def recarregar_filtros(self):
        cidade, uf, modelo = self._preferencias()
        self.var_cidade.set(cidade)
        self.var_uf.set(uf)
        self.var_modelo.set(modelo)

    def vaga_selecionada(self):
        sel = self.tabela.selection()
        if not sel:
            return None
        for vaga in self.vagas:
            if str(id(vaga)) == sel[0]:
                return vaga
        return None

    def limpar_detalhe(self):
        self.lbl_vaga.config(text="Selecione uma vaga")
        self.lbl_meta.config(text="A lista mostra só o que passa do corte de 65%.")
        self.lbl_tem.config(text="")
        self.lbl_falta.config(text="")

    def mostrar_detalhe(self):
        vaga = self.vaga_selecionada()
        if not vaga:
            self.limpar_detalhe()
            return
        av = vaga["avaliacao"]
        chave = (vaga.get("titulo", "").strip(), vaga.get("empresa", "").strip())
        local = " / ".join(x for x in (vaga.get("cidade"), vaga.get("uf")) if x) or "não informado"
        partes = [vaga.get("empresa") or "Empresa não informada", local,
                  vaga.get("modelo") or "-", vaga.get("fonte") or ""]
        if vaga.get("salario"):
            partes.append(vaga["salario"])
        partes.append(f"status: {self.status.get(chave, 'pendente')}")
        self.lbl_vaga.config(text=f"{vaga.get('titulo', '')}  ·  {av['compatibilidade']}%")
        self.lbl_meta.config(text="  ·  ".join(p for p in partes if p))
        tem = ", ".join(av["cobertas"][:12]) or "nada detectado no texto da vaga"
        falta = ", ".join(av["faltando"][:10]) or "nada relevante"
        self.lbl_tem.config(text=f"Você tem:  {tem}")
        self.lbl_falta.config(text=f"Falta:  {falta}")

    # ---------------------------------------------------------------- filtros
    def _preferencias(self) -> tuple:
        try:
            perfil = json.loads(agente.PERFIL_PATH.read_text(encoding="utf-8"))
        except Exception:
            return "", "", "Todos"
        loc = (perfil.get("localizacoes") or [{}])[0]
        remoto = bool(perfil.get("remoto_aceito"))
        hibrido = bool(perfil.get("hibrido_aceito"))
        presencial = bool(perfil.get("presencial_aceito"))
        modelo = "Todos"
        if remoto and not hibrido and not presencial:
            modelo = "Remoto"
        elif hibrido and not remoto and not presencial:
            modelo = "Híbrido"
        elif presencial and not remoto and not hibrido:
            modelo = "Presencial"
        return loc.get("cidade", ""), loc.get("uf", ""), modelo

    def _salvar_preferencias(self) -> None:
        try:
            perfil = json.loads(agente.PERFIL_PATH.read_text(encoding="utf-8"))
        except Exception:
            return
        perfil["localizacoes"] = [{"cidade": self.var_cidade.get().strip(),
                                   "uf": self.var_uf.get().strip().upper()}]
        modelo = self.var_modelo.get()
        perfil["remoto_aceito"] = modelo in ("Todos", "Remoto")
        perfil["hibrido_aceito"] = modelo in ("Todos", "Híbrido")
        perfil["presencial_aceito"] = modelo in ("Todos", "Presencial")
        try:
            agente.PERFIL_PATH.write_text(json.dumps(perfil, ensure_ascii=False, indent=2),
                                          encoding="utf-8")
        except Exception as exc:
            messagebox.showwarning("Perfil", f"Não consegui salvar o filtro no perfil: {exc}")

    # ---------------------------------------------------------------- busca
    def buscar(self):
        self._salvar_preferencias()
        self.btn_buscar.configure(state="disabled", text="Buscando...")
        self.lbl_log.config(text="Buscando vagas nos sites; isso leva de 30 a 90 segundos.")
        threading.Thread(target=self._buscar_thread, daemon=True).start()

    def _buscar_thread(self):
        buffer = io.StringIO()
        try:
            args = ArgsBusca(cidade=self.var_cidade.get().strip(),
                             uf=self.var_uf.get().strip(),
                             modelo=self.var_modelo.get().lower())
            with contextlib.redirect_stdout(buffer):
                agente.executar(args)
            saida, ok = buffer.getvalue(), True
        except SystemExit as exc:
            saida, ok = str(exc.code or "Busca interrompida."), False
        except Exception as exc:
            saida, ok = f"Erro: {exc}", False
        self.after(0, lambda: self._fim_busca(ok, saida))

    def _fim_busca(self, ok: bool, saida: str):
        self.btn_buscar.configure(state="normal", text="Buscar agora")
        self.recarregar()
        if ok:
            novas = saida.count("[NOVA]")
            total = len(self.vagas)
            self.lbl_log.config(
                text=f"Busca concluída · {total} vaga(s) aprovada(s) · {novas} nova(s)."
                     " Clique numa linha para ver os detalhes.")
        else:
            self.lbl_log.config(text="A busca não concluiu.")
            messagebox.showwarning("Busca", saida[-900:] or "sem detalhes")

    def importar_curriculo(self):
        arquivo = filedialog.askopenfilename(
            title="Escolha seu currículo",
            filetypes=[("Currículos", "*.pdf *.docx *.txt *.md"), ("Todos", "*.*")],
        )
        if not arquivo:
            return
        try:
            perfil = agente.importar_curriculo_de(arquivo)
        except Exception as exc:
            messagebox.showerror("Importar currículo", str(exc))
            return
        self.recarregar()
        self.recarregar_filtros()
        messagebox.showinfo(
            "Currículo importado",
            f"{perfil['nome']}\n\n"
            f"{len(perfil['habilidades'])} habilidades · {len(perfil['experiencias'])} experiência(s)\n\n"
            "Confira o perfil (níveis e cargos) antes de buscar vagas.",
        )
        abrir(agente.PERFIL_PATH)

    def abrir_vaga(self):
        vaga = self.vaga_selecionada()
        if vaga and vaga.get("url"):
            webbrowser.open(vaga["url"])

    def _arquivo(self, campo):
        vaga = self.vaga_selecionada()
        if vaga:
            rel = vaga.get("arquivos", {}).get(campo)
            if rel:
                abrir(agente.BASE / rel)

    def abrir_curriculo(self):
        self._arquivo("curriculo_html")

    def abrir_carta(self):
        self._arquivo("carta")

    def marcar_enviada(self):
        vaga = self.vaga_selecionada()
        if not vaga:
            return
        if salvar_status(vaga.get("titulo", ""), vaga.get("empresa", ""), "enviada"):
            self.recarregar()
            self.lbl_log.config(text="Candidatura marcada como enviada.")
        else:
            messagebox.showinfo("Sem registro", "Essa vaga ainda não está em candidaturas.csv.")

    def _pasta_instalacao(self) -> Path:
        if getattr(sys, "frozen", False):
            return Path(sys.executable).resolve().parent
        return Path(__file__).resolve().parent

    def agendar(self):
        script = self._pasta_instalacao() / "agendar.ps1"
        if not script.exists():
            messagebox.showwarning("Agendador", "agendar.ps1 não encontrado nesta pasta.")
            return
        try:
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(script), "-IntervaloHoras", "4"],
                capture_output=True, text=True, timeout=120,
            )
            messagebox.showinfo("Busca automática",
                                "Agendado: a cada 4 horas.\nA tarefa aparece no Agendador como 'AgenteVagas'.\n\n"
                                "Obs.: o agendamento aponta para o agente_vagas.py; use-o com o .py "
                                "instalado, não com o .exe.")
        except Exception as exc:
            messagebox.showerror("Agendador", f"Não consegui agendar: {exc}")

    # ---------------------------------------------------------------- startup
    def esta_no_startup(self) -> bool:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN) as chave:
                winreg.QueryValueEx(chave, REG_NOME)
                return True
        except Exception:
            return False

    def _comando_startup(self) -> str:
        if getattr(sys, "frozen", False):
            return f'"{sys.executable}"'
        exe = Path(sys.executable)
        alvo = exe.with_name("pythonw.exe")
        return f'"{alvo if alvo.exists() else exe}" "{Path(__file__).resolve()}"'

    def alternar_startup(self):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN, 0, winreg.KEY_SET_VALUE) as chave:
                if self.var_startup.get():
                    winreg.SetValueEx(chave, REG_NOME, 0, winreg.REG_SZ, self._comando_startup())
                    self.lbl_log.config(text="O app vai abrir junto com o Windows.")
                else:
                    try:
                        winreg.DeleteValue(chave, REG_NOME)
                    except FileNotFoundError:
                        pass
                    self.lbl_log.config(text="O app não abre mais com o Windows.")
        except Exception as exc:
            messagebox.showerror("Inicialização", f"Não consegui alterar: {exc}")
            self.var_startup.set(self.esta_no_startup())


def _autoteste() -> int:
    """Valida o pacote (.exe) sem abrir janela: Tk, perfil modelo e exemplos."""
    linhas = []
    try:
        raiz = tk.Tk()
        raiz.withdraw()
        raiz.update()
        raiz.destroy()
        linhas.append("tk=ok")
    except Exception as exc:
        linhas.append(f"tk=ERRO {exc}")
    linhas.append(f"perfil_modelo={agente.MODELO_PERFIL.exists()}")
    linhas.append(f"exemplos={agente.EXEMPLOS.exists()}")
    try:
        import fontes_br  # noqa: F401
        linhas.append("fontes_br=ok")
    except Exception as exc:
        linhas.append(f"fontes_br=ERRO {exc}")
    linhas.append(f"base={agente.BASE}")
    Path("selftest.txt").write_text("\n".join(linhas), encoding="utf-8")
    return 0 if all("ERRO" not in l for l in linhas) else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(_autoteste())

    if "--cli" in sys.argv:
        # modo console (usado pelo Agendador): grava a saida no log do proprio app
        sys.argv = [a for a in sys.argv if a != "--cli"]
        agente.RESULTADOS.mkdir(parents=True, exist_ok=True)
        with open(agente.RESULTADOS / "agente.log", "a", encoding="utf-8") as registro, \
                contextlib.redirect_stdout(registro), contextlib.redirect_stderr(registro):
            print(f"\n=== {dt.datetime.now():%d/%m/%Y %H:%M} ===")
            agente.principal()
        raise SystemExit(0)

    App().mainloop()
