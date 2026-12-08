<div align="center">

# 🎯 Agente de Vagas

**Encontra as vagas que combinam com você, dá uma nota de 0 a 100 e já escreve o currículo e a carta adaptados.**

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-instalador%20pronto-0078D6?logo=windows&logoColor=white)
![Sem login](https://img.shields.io/badge/login-nenhum-2ea44f)
![Sem nuvem](https://img.shields.io/badge/dados-só%20no%20seu%20PC-6f42c1)

[**⬇️ Baixar o instalador**](https://github.com/Vinenuness/agente-vagas/releases/latest) · [Como a nota funciona](#-como-a-nota-%C3%A9-calculada) · [Rodar do código](#-rodar-do-código)

</div>

![Painel do Agente de Vagas](docs/painel.png)

Você importa seu currículo uma vez. O agente lê, monta seu perfil, varre as vagas
disponíveis, descarta o que não serve e te entrega uma fila curta: **nota de
compatibilidade, o que você tem, o que falta e o link para se candidatar** — com
currículo e carta já adaptados para aquela vaga.

Sem conta, sem login, sem mandar seu currículo para servidor nenhum. Roda no seu PC.

---

## ✨ O que ele faz

| | |
|---|---|
| 🔍 **Busca** | Varre as APIs públicas de **Remotive**, **Jobicy** e **Himalayas** e, no Brasil, **InfoJobs** e **BNE** na sua cidade |
| 🎯 **Pontua** | Nota de 0 a 100 por vaga; você só vê o que passa do corte (65% padrão) |
| 🧩 **Mostra a lacuna** | “Falta: Docker, TypeScript” — vira sua lista de estudo antes da entrevista |
| 📄 **Adapta o currículo** | As competências que a vaga pede sobem para o topo; os bullets mais relevantes também |
| ✉️ **Escreve a carta** | Carta curta usando uma experiência real do seu perfil |
| 🗂️ **Painel + CSV** | Um HTML com a fila e um `candidaturas.csv` para controlar o que já enviou |
| ⏰ **Roda sozinho** | Busca a cada 4h no Windows e marca `[NOVA]` só no que apareceu desde a última vez |

## 🖥️ O app

![App do Agente de Vagas](docs/app.png)

A lista mostra nota, empresa, local, fonte e status. Ao selecionar uma vaga:

- **Você tem / Falta** — o que da vaga você cobre e o que é lacuna de estudo
- **Abrir vaga**, **Currículo** (HTML adaptado, pronto para imprimir em PDF), **Carta**
- **Marcar enviada** — grava em `candidaturas.csv`

No topo ficam o filtro de local e o botão **Abrir buscas nos sites**, com a busca
já filtrada para sua cidade em LinkedIn, Gupy, Indeed, Catho, Vagas.com, InfoJobs e BNE.

## 🌎 Onde ele busca

| Fonte | Como | Cobre |
|---|---|---|
| Remotive, Jobicy, Himalayas | API pública | vagas remotas internacionais |
| **InfoJobs** | leitura da página pública | vagas por cidade e palavra-chave, com salário |
| **BNE** | leitura da página pública (JSON-LD) | vagas presenciais na sua cidade |
| LinkedIn, Gupy, Indeed, Catho, Vagas.com | — | **não** liberam leitura automática: o app abre a busca pronta no navegador |

LinkedIn responde `429`, Indeed `403` e a API pública da Gupy foi desligada. Para
elas o caminho é o botão **Abrir buscas nos sites** — e, se quiser pontuar uma vaga
dali, cole o texto com o comando `importar`.

## 🧠 Como a nota é calculada

| Componente | Peso | O que mede |
|---|---|---|
| **Habilidades** | 45% | Quanto das tecnologias pedidas na vaga você tem (seu nível conta) |
| **Cargo/área** | 20% | Se a vaga é da sua área (título + categoria) |
| **Senioridade** | 15% | Se está na faixa que você aceita (júnior / pleno / sênior) |
| **Localização** | 20% | Remoto, híbrido ou presencial na sua cidade/UF |

Duas travas evitam falso positivo:

- **Cargo é multiplicador** — vaga de outra área não chega a 65% só porque cita uma
  tecnologia que você conhece (vaga de redator que menciona “Git” não passa).
- **Pouca evidência não vale nota cheia** — se a descrição cita só 1 habilidade sua,
  a cobertura é amortecida em vez de virar 100%.

Os pesos são configuráveis em `perfil.json → pesos`, e o corte muda com `--min`.

## ⬇️ Instalar (Windows, sem Python)

1. Baixe **[AgenteVagas.zip](https://github.com/Vinenuness/agente-vagas/releases/latest)** e extraia em qualquer pasta.
2. Rode **`instalar.bat`** — não precisa de administrador.
3. Abra o atalho **Agente de Vagas** na Área de Trabalho.

O instalador copia tudo para `%LOCALAPPDATA%\AgenteVagas` e cria atalhos no Desktop
e no Menu Iniciar. Se houver um `perfil.json` ao lado do instalador, ele vai junto —
é assim que você leva seu perfil de um PC para outro sem publicá-lo.

```bat
instalar.bat -Destino "D:\Apps\AgenteVagas"   :: instalar em outra pasta
instalar.bat -IniciarComWindows               :: já subir com o Windows
```

> O Windows SmartScreen pode avisar que o app é de “editor desconhecido”: é normal
> para executável sem assinatura paga. Clique em **Mais informações → Executar assim mesmo**.

## 🚀 Primeiro uso

1. Abra o app e clique em **Importar currículo** → escolha seu **PDF, DOCX ou TXT**.
2. Confira o `perfil.json` que ele abriu: nome, e-mail, cidade/UF, habilidades (nível
   1–5) e experiências. Ajuste o nível do que você é forte ou fraco — isso muda a nota.
3. Clique em **Buscar agora**. Em ~30 segundos a tabela se enche.

O que a importação lê do currículo:

- nome, e-mail, telefone, LinkedIn, GitHub e portfólio
- cidade/UF, título profissional, resumo e senioridade
- habilidades (nível 3 por padrão)
- experiências com período e bullets, já etiquetados com a habilidade certa

O perfil anterior vira `perfil.backup.json` e o texto extraído fica em
`curriculo_original.txt`. PDF escaneado como imagem não tem texto — nesse caso use
DOCX ou uma versão com texto selecionável.

## 📍 Filtrar onde você quer a vaga

No app existe a linha **Onde: [cidade] [UF] Modelo: [Todos/Remoto/Híbrido/Presencial]**.
O que você escolhe fica salvo no perfil e vale para as próximas buscas.

O filtro é **eliminatório**:

- **Remoto** — só vagas remotas, de qualquer lugar do mundo (ou do Brasil).
- **Presencial / Híbrido** — só na cidade ou UF escolhida.
- **Todos** — as três modalidades, mas presencial/híbrido fora da sua região cai.
- Vaga sem modelo informado não é descartada pelo filtro de modelo.

```bash
python agente_vagas.py --cidade Garca --uf SP --modelo presencial
python agente_vagas.py --cidade Camacari --uf BA --modelo remoto
python agente_vagas.py --uf SP --modelo todos          # só o estado
```

## 💻 Rodar do código

Precisa de **Python 3.9+**. A busca usa só a biblioteca padrão; `pypdf` é opcional
(apenas para importar currículo em PDF).

```bash
git clone https://github.com/Vinenuness/agente-vagas.git
cd agente-vagas
pip install pypdf

python agente_vagas.py                 # busca + pontua + gera currículos + painel
python agente_vagas.py --min 75 --limite 30
python agente_vagas.py --offline       # 3 vagas de exemplo, sem internet
python app_vagas.py                    # app desktop (ou "Abrir Agente de Vagas.bat")
```

Saída: terminal + `resultados/painel.html` + `curriculos/` (HTML, Markdown e carta).

### Trazer vaga do LinkedIn / Gupy / Catho / InfoJobs / Indeed

Essas plataformas não têm API aberta e proíbem automação — então o caminho é colar:

```text
Desenvolvedor Python Junior
Empresa X
https://link-da-vaga
Requisitos: Python, Flask, SQL, Git, Linux. Desejável Docker.
---
Analista de Suporte N2
Empresa Y
https://outro-link
Atendimento a usuários, redes, Windows Server.
```

```bash
python agente_vagas.py importar minhas-vagas.txt --fonte LinkedIn
python agente_vagas.py            # pontua as importadas junto com as da API
```

As importadas acumulam em `importadas.json`.

## ⏰ Rodando sozinho

```bash
python agente_vagas.py --loop 6            # busca a cada 6 horas (Ctrl+C encerra)
```

```powershell
powershell -ExecutionPolicy Bypass -File agendar.ps1     # Agendador do Windows
powershell -ExecutionPolicy Bypass -File agendar.ps1 -IntervaloHoras 4
powershell -ExecutionPolicy Bypass -File agendar.ps1 -Remover
```

No app, o botão **Busca a cada 4h** registra a tarefa sem abrir terminal.

## 🗂️ Estrutura

```text
agente-vagas/
├── agente_vagas.py        # motor: busca, pontuação, currículo, carta, painel
├── app_vagas.py           # app desktop (Tkinter)
├── curriculo_import.py    # importador de PDF/DOCX/TXT
├── perfil.exemplo.json    # modelo de perfil (o seu perfil.json não vai para o git)
├── exemplos/              # vagas de exemplo para o modo offline
├── instalar.bat/.ps1      # instalador sem admin
├── agendar.ps1            # tarefa agendada do Windows
└── docs/                  # imagens do README
```

Gerados em tempo de execução (e ignorados pelo git): `perfil.json`,
`perfil.backup.json`, `curriculo_original.txt`, `resultados/`, `curriculos/`,
`importadas.json`, `candidaturas.csv`.

## 🔒 Privacidade

Seu currículo tem dado pessoal. Aqui ele **não sai do seu computador**:

- não há servidor, conta, login ou telemetria;
- a única coisa enviada à internet são os termos de busca para as APIs de vagas;
- nada de `perfil.json`, currículo ou histórico é enviado para o GitHub.
  O `.gitignore` bloqueia e os arquivos de release contêm só o programa.

## ⚠️ O que ele **não** faz (de propósito)

- **Não envia candidatura automática** em LinkedIn, Gupy, InfoJobs, Catho ou Indeed.
  Isso exigiria controlar sua conta por script, contornar CAPTCHA e violar os termos
  dessas plataformas — o resultado prático é conta restringida, candidatura marcada
  como spam e seu nome queimado com recrutadores. O envio continua sendo seu, em
  dois cliques.
- **Não inventa experiência.** O currículo só reordena e destaca o que está no perfil.

## 🧭 Limitações conhecidas

- Quando o PDF vem em parágrafo corrido, o par cargo/empresa da importação pode sair
  trocado — sempre confira o `perfil.json` depois de importar.
- As APIs públicas mudam sem aviso (a antiga API da Gupy foi desligada). Se uma fonte
  falhar, o agente avisa `[aviso] ... falhou` e segue com as outras.
- O foco é o mercado brasileiro e vagas remotas internacionais em inglês.

## 📄 Licença

Projeto pessoal, ainda sem licença definida — abra uma issue se quiser usar ou
adaptar, que a gente resolve.
