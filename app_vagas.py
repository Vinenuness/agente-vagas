#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agente de Vagas — app desktop
=============================

Janela local para acompanhar as vagas encontradas pelo agente:

- lista as vagas aprovadas (corte de 65%) com nota, empresa e local
- mostra o que você tem e o que falta para cada vaga
- abre a vaga no navegador, o currículo adaptado e a carta
- marca a candidatura como enviada (grava em candidaturas.csv)
- dispara uma busca nova sem sair do app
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
from tkinter import messagebox, ttk

import agente_vagas as agente

PAINEL = agente.RESULTADOS / "painel.html"
CSV_PATH = agente.CANDIDATURAS
ULTIMO = agente.RESULTADOS / "ultimo.json"
REG_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_NOME = "AgenteVagasApp"


UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()


class ArgsBusca:
    """Os mesmos campos que o CLI usa, para chamar executar() no processo."""

    def __init__(self, minimo=65, limite=20, offline=False, cidade="", uf="", modelo=""):
        self.min = minimo
        self.limite = limite
        self.offline = offline
        self.cidade = cidade
        self.uf = uf
        self.modelo = modelo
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


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Agente de Vagas — Vinicius Nunes da Silva")
        self.geometry("1000x620")
        self.minsize(840, 520)
        self.vagas = []
        self.status = {}

        self._montar()
        self._garantir_perfil()
        self.recarregar()

    def recarregar_filtros(self):
        cidade, uf, modelo = self._preferencias()
        self.var_cidade.set(cidade)
        self.var_uf.set(uf)
        self.var_modelo.set(modelo)

    # ---------------------------------------------------------------- layout
    def _montar(self):
        topo = ttk.Frame(self, padding=(14, 12, 14, 6))
        topo.pack(fill="x")

        ttk.Label(topo, text="Vagas compatíveis", font=("Segoe UI", 15, "bold")).pack(side="left")
        self.lbl_info = ttk.Label(topo, text="", foreground="#666")
        self.lbl_info.pack(side="left", padx=12)

        self.btn_buscar = ttk.Button(topo, text="Buscar agora", command=self.buscar)
        self.btn_buscar.pack(side="right")
        ttk.Button(topo, text="Abrir painel", command=lambda: abrir(PAINEL)).pack(side="right", padx=6)
        ttk.Button(topo, text="Editar perfil", command=lambda: abrir(agente.PERFIL_PATH)).pack(side="right", padx=6)
        ttk.Button(topo, text="Importar currículo", command=self.importar_curriculo).pack(side="right", padx=6)
        ttk.Button(topo, text="Busca a cada 4h", command=self.agendar).pack(side="right", padx=6)

        filtros = ttk.Frame(self, padding=(14, 0, 14, 6))
        filtros.pack(fill="x")
        cidade, uf, modelo = self._preferencias()
        ttk.Label(filtros, text="Onde:").pack(side="left")
        self.var_cidade = tk.StringVar(value=cidade)
        ttk.Entry(filtros, textvariable=self.var_cidade, width=24).pack(side="left", padx=(4, 6))
        self.var_uf = tk.StringVar(value=uf)
        ttk.Combobox(filtros, textvariable=self.var_uf, values=[""] + UFS, width=4,
                     state="readonly").pack(side="left")
        ttk.Label(filtros, text="Modelo:").pack(side="left", padx=(14, 4))
        self.var_modelo = tk.StringVar(value=modelo)
        ttk.Combobox(filtros, textvariable=self.var_modelo, width=12, state="readonly",
                     values=["Todos", "Remoto", "Híbrido", "Presencial"]).pack(side="left")
        ttk.Label(filtros, text="(aplicado na busca e salvo no perfil)",
                  foreground="#7c8798").pack(side="left", padx=10)

        meio = ttk.Frame(self, padding=(14, 0, 14, 0))
        meio.pack(fill="both", expand=True)

        colunas = ("nota", "vaga", "empresa", "local", "status")
        self.tabela = ttk.Treeview(meio, columns=colunas, show="headings", height=14, selectmode="browse")
        for col, texto, largura in (
            ("nota", "%", 52), ("vaga", "Vaga", 380),
            ("empresa", "Empresa", 220), ("local", "Local", 180), ("status", "Status", 100),
        ):
            self.tabela.heading(col, text=texto)
            self.tabela.column(col, width=largura, anchor="center" if col == "nota" else "w")
        self.tabela.pack(side="left", fill="both", expand=True)
        self.tabela.bind("<<TreeviewSelect>>", lambda _e: self.mostrar_detalhe())

        barra = ttk.Scrollbar(meio, orient="vertical", command=self.tabela.yview)
        barra.pack(side="left", fill="y")
        self.tabela.configure(yscrollcommand=barra.set)

        detalhe = ttk.Frame(self, padding=(14, 10, 14, 10))
        detalhe.pack(fill="x")

        self.txt = tk.Text(detalhe, height=7, wrap="word", relief="flat", background="#f7f9fc",
                           font=("Segoe UI", 10), padx=10, pady=8)
        self.txt.pack(side="left", fill="both", expand=True)
        self.txt.configure(state="disabled")

        acoes = ttk.Frame(detalhe)
        acoes.pack(side="left", fill="y", padx=(10, 0))
        ttk.Button(acoes, text="Abrir vaga", command=self.abrir_vaga).pack(fill="x", pady=2)
        ttk.Button(acoes, text="Currículo", command=self.abrir_curriculo).pack(fill="x", pady=2)
        ttk.Button(acoes, text="Carta", command=self.abrir_carta).pack(fill="x", pady=2)
        ttk.Button(acoes, text="Marcar enviada", command=self.marcar_enviada).pack(fill="x", pady=2)

        rodape = ttk.Frame(self, padding=(14, 0, 14, 12))
        rodape.pack(fill="x")
        self.lbl_log = ttk.Label(rodape, text="", foreground="#555")
        self.lbl_log.pack(side="left")

        self.var_startup = tk.BooleanVar(value=self.esta_no_startup())
        ttk.Checkbutton(rodape, text="Abrir com o Windows", variable=self.var_startup,
                        command=self.alternar_startup).pack(side="right")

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

        for vaga in self.vagas:
            chave = (vaga.get("titulo", "").strip(), vaga.get("empresa", "").strip())
            local = " / ".join(x for x in (vaga.get("cidade"), vaga.get("uf")) if x) or "-"
            self.tabela.insert(
                "", "end", iid=str(id(vaga)),
                values=(f"{vaga['avaliacao']['compatibilidade']}%", vaga.get("titulo", ""),
                        vaga.get("empresa", ""), local, self.status.get(chave, "pendente")),
            )
        if ULTIMO.exists():
            quando = dt.datetime.fromtimestamp(ULTIMO.stat().st_mtime)
            self.lbl_info.config(
                text=f"{len(self.vagas)} vaga(s) · última busca {quando:%d/%m %H:%M}")
        else:
            self.lbl_info.config(text="nenhuma busca ainda")
        self.limpar_detalhe()

    def vaga_selecionada(self):
        sel = self.tabela.selection()
        if not sel:
            return None
        for vaga in self.vagas:
            if str(id(vaga)) == sel[0]:
                return vaga
        return None

    def limpar_detalhe(self):
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "Selecione uma vaga para ver o que falta e abrir o currículo adaptado.")
        self.txt.configure(state="disabled")

    def mostrar_detalhe(self):
        vaga = self.vaga_selecionada()
        if not vaga:
            self.limpar_detalhe()
            return
        av = vaga["avaliacao"]
        chave = (vaga.get("titulo", "").strip(), vaga.get("empresa", "").strip())
        local = " / ".join(x for x in (vaga.get("cidade"), vaga.get("uf")) if x) or "não informado"
        texto = (
            f"{av['compatibilidade']}% — {vaga.get('titulo', '')}\n"
            f"{vaga.get('empresa', '')} · {vaga.get('fonte', '')} · {local} · {vaga.get('modelo') or '-'}\n\n"
            f"Você tem: {', '.join(av['cobertas']) or 'nada detectado'}\n"
            f"Falta: {', '.join(av['faltando']) or 'nada relevante'}\n\n"
            f"Status: {self.status.get(chave, 'pendente')}\n"
            f"{vaga.get('url', '')}"
        )
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", texto)
        self.txt.configure(state="disabled")

    # ---------------------------------------------------------------- acoes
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

    def buscar(self):
        self._salvar_preferencias()
        self.btn_buscar.configure(state="disabled")
        self.lbl_log.config(text="Buscando vagas... isso leva uns 30 segundos.")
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
        self.btn_buscar.configure(state="normal")
        self.recarregar()
        if ok:
            self.lbl_log.config(text=f"Busca concluída — {saida.count('[NOVA]')} vaga(s) nova(s).")
        else:
            self.lbl_log.config(text="A busca não concluiu.")
            messagebox.showwarning("Busca", saida[-900:] or "sem detalhes")

    def importar_curriculo(self):
        from tkinter import filedialog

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
