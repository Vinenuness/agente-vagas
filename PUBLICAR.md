# Publicar no seu GitHub

O que **não** vai para o repositório: `perfil.json`, `candidaturas.csv`,
`resultados/`, `curriculos/`, `dist/`. O `.gitignore` desta pasta já cobre tudo
isso — seu telefone, e-mail e currículo ficam fora do repositório público.

## 1. Criar o repositório

No GitHub: **New repository** → nome `agente-vagas` → **Public** (ou Private) →
sem README, sem .gitignore (já existe aqui).

## 2. Subir o código

Dentro desta pasta (`vagas/`):

```bash
git init
git add .
git commit -m "Agente de vagas com nota de compatibilidade e curriculo adaptado"
git branch -M main
git remote add origin https://github.com/Vinenuness/agente-vagas.git
git push -u origin main
```

O `git push` pede autenticação: use o **Git Credential Manager** (abre o
navegador) ou um *personal access token* como senha. Nenhuma credencial fica
gravada no projeto.

Se o Git reclamar de repositório dentro de repositório, é porque esta pasta
está dentro do projeto AtivoFix — rode os comandos acima em uma cópia fora
dele, ou aceite o aviso: o `vagas/` passa a ter histórico próprio.

## 3. Publicar o instalador (Releases)

`dist/AgenteVagas-1.0.zip` contém `AgenteVagas.exe`, `instalar.ps1`,
`instalar.bat`, `perfil.exemplo.json` e os exemplos.

No GitHub: **Releases** → **Draft a new release** → tag `v1.0` → anexe o
`AgenteVagas-1.0.zip` → **Publish release**.

Quem baixar: extrai o zip, roda `instalar.bat`, abre o atalho **Agente de
Vagas**. Não precisa de Python nem de administrador.

## 4. Ao atualizar

```bash
git add .
git commit -m "ajuste tal"
git push
```

E gere um zip novo:

```bash
cd vagas
python -m PyInstaller --noconfirm --onefile --windowed --name AgenteVagas ^
  --add-data "perfil.exemplo.json;." --add-data "exemplos;exemplos" ^
  --distpath dist --workpath build/pyi app_vagas.py
powershell -Command "Compress-Archive -Path 'dist/AgenteVagas.exe','instalar.ps1','instalar.bat','README.md','perfil.exemplo.json','exemplos' -DestinationPath 'dist/AgenteVagas-1.1.zip' -Force"
```
