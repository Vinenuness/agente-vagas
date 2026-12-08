# Agente de Vagas

Busca vagas, calcula **compatibilidade com o seu perfil** (corte padrão: **65%**),
gera um **currículo adaptado por vaga** e um painel para você acompanhar a fila.

```
vagas/
├── agente_vagas.py          # o agente (Python 3.8+, so precisa de requests)
├── perfil.json              # SEU perfil: habilidades, experiências, cargos-alvo
├── exemplos/vagas_exemplo.json
├── resultados/              # painel.html + historico (gerado)
└── curriculos/              # curriculo.html/.md + carta.txt por vaga (gerado)
```

## O que ele faz e o que ele não faz

**Faz**

- Busca vagas em fontes com API pública: **Remotive**, **Jobicy** e **Himalayas**.
- Pontua cada vaga de 0 a 100 e descarta o que fica abaixo do corte (65% por padrão).
- Gera currículo em HTML (imprimir → PDF) e Markdown adaptado à vaga: competências
  que a vaga pede aparecem primeiro e os bullets mais relevantes sobem para o topo.
- Gera uma carta de apresentação curta com base em uma experiência real do perfil.
- Monta `resultados/painel.html` com nota, lacunas ("falta") e link direto da vaga.

**Não faz (de propósito)**

- Não faz login nem envia candidatura automática em **LinkedIn, Gupy, InfoJobs,
  Catho ou Indeed**. Essas plataformas proíbem automação, usam CAPTCHA e
  bloqueiam/banem a conta. Candidatura em massa também queima seu nome com os
  recrutadores.
- Não inventa experiência. O currículo só reordena e destaca o que está no
  `perfil.json`.

Para as plataformas que bloqueiam automação, o fluxo é: você vê a vaga lá,
cola o texto no agente (`importar`) e ele pontua + monta o currículo adaptado.
O envio continua sendo seu, em dois cliques.

## Como usar

```bash
# 1. Preencha o perfil (nome, habilidades com nivel 1-5, experiencias com bullets e tags)
notepad vagas/perfil.json

# 2. Rode: busca + pontua + gera curriculos + painel
python vagas/agente_vagas.py

# so as vagas com 75% ou mais, 30 por termo
python vagas/agente_vagas.py --min 75 --limite 30

# filtrar onde voce quer a vaga e o modelo de trabalho
python vagas/agente_vagas.py --cidade Garca --uf SP --modelo presencial
python vagas/agente_vagas.py --cidade Camacari --uf BA --modelo remoto
python vagas/agente_vagas.py --uf SP --modelo todos          # so o estado

# sem internet, com as 3 vagas de exemplo (para testar a pontuacao)
python vagas/agente_vagas.py --offline
```

Saída no terminal, currículos em `vagas/curriculos/` e painel em
`vagas/resultados/painel.html` (abra no navegador).

### Trazer vaga do LinkedIn / Gupy / InfoJobs / Catho / Indeed

Copie o texto da vaga em um `.txt`, com blocos separados por `---`:

```
Desenvolvedor Python Junior
Empresa X
https://link-da-vaga
Requisitos: Python, Flask, SQL, Git, Linux. Desejavel Docker.
---
Analista de Suporte N2
Empresa Y
https://outro-link
Atendimento a usuarios, redes, Windows Server.
```

```bash
python vagas/agente_vagas.py importar minhas-vagas.txt --fonte LinkedIn
python vagas/agente_vagas.py            # pontua as importadas junto com as da API
```

As importadas ficam em `vagas/importadas.json` (acumula; apague quando quiser zerar).

## Como a nota é calculada

| Componente | Peso | O que mede |
|---|---|---|
| Habilidades | 45% | Quanto das tecnologias pedidas na vaga você tem (nível conta) |
| Cargo/área | 20% | Se a vaga é da sua área (título + categoria da vaga) |
| Senioridade | 15% | Se está na faixa que você aceita (júnior/pleno/sênior) |
| Localização | 20% | Remoto, híbrido ou presencial na sua cidade/UF |

Duas travas evitam falso positivo:

- **Cargo é multiplicador**: vaga de outra área não chega a 65% só porque cita
  uma tecnologia que você conhece (uma vaga de redator que menciona "Git" não
  passa).
- **Pouca evidência não vale 100%**: se a descrição só cita 1 habilidade sua,
  a cobertura é amortecida em vez de virar nota cheia.

Ajuste os pesos em `perfil.json → pesos`. As lacunas aparecem como **"falta"** no
painel — é o que estudar antes da entrevista.

### Filtro de local e modelo

No app existe a linha **Onde: [cidade] [UF] [Modelo]**. O que você escolhe ali é
salvo no perfil e vale para as próximas buscas.

O filtro é eliminatório:

- **Remoto** serve em qualquer cidade — só entra vaga remota.
- **Presencial/Híbrido** precisa ser na cidade ou UF escolhida.
- **Todos** aceita os três modelos, mas presencial/híbrido fora da sua região
  continua descartado.
- Vaga sem modelo informado não é descartada pelo filtro de modelo.

## Importar o currículo (qualquer pessoa)

No app: **Importar currículo** → escolha o arquivo (PDF, DOCX ou TXT). Ele lê o
currículo e monta o `perfil.json`:

- nome, e-mail, telefone, LinkedIn, GitHub e portfólio
- cidade/UF, título profissional, resumo e senioridade
- habilidades detectadas (nível 3 por padrão — ajuste o que for forte ou fraco)
- experiências com período e bullets, já com as tags de habilidade

Pelo terminal:

```bash
python vagas/agente_vagas.py importar-curriculo meu-curriculo.pdf
```

O perfil anterior vira `perfil.backup.json` e o texto extraído fica em
`curriculo_original.txt` (ambos fora do git). PDF escaneado como imagem não
tem texto: nesse caso salve em DOCX ou uma versão com texto selecionável.

## Instalar em qualquer PC (sem Python)

O `dist/AgenteVagas-1.0.zip` leva o app já compilado:

1. Extraia o zip em qualquer pasta.
2. Rode **`instalar.bat`** (não precisa de administrador).
3. Abra o atalho **Agente de Vagas** na Área de Trabalho.

O instalador coloca tudo em `%LOCALAPPDATA%\AgenteVagas` e cria atalhos no
Desktop e no Menu Iniciar. Se houver um `perfil.json` junto do instalador, ele
é copiado — é assim que você leva seu perfil de um PC para outro sem publicá-lo.

Sem perfil, o app cria um modelo e abre no Bloco de Notas no primeiro uso.

Para instalar em outra pasta: `instalar.bat -Destino "D:\Apps\AgenteVagas"`.
Para já subir com o Windows: `instalar.bat -IniciarComWindows`.

## App desktop

```bash
python vagas/app_vagas.py        # ou duplo clique em "Abrir Agente de Vagas.bat"
```

A janela lista as vagas aprovadas com nota, empresa e local. Selecionando uma vaga
você vê o que tem, o que falta e pode abrir a vaga, o currículo adaptado, a carta
ou marcar como enviada (grava em `candidaturas.csv`).

- **Buscar agora**: roda o agente sem terminal.
- **Busca a cada 4h**: registra/atualiza a tarefa do Windows para repetir sozinha.
- **Abrir com o Windows**: coloca o app na inicialização do usuário.

Atalho na Área de Trabalho:

```powershell
powershell -ExecutionPolicy Bypass -File vagas\criar-atalho.ps1
```

## Rodando sozinho

**Opção 1 — em segundo plano nesta sessão:**

```bash
python vagas/agente_vagas.py --loop 6      # busca a cada 6 horas (Ctrl+C encerra)
```

**Opção 2 — Agendador de Tarefas do Windows (sobrevive a reinicio):**

```powershell
powershell -ExecutionPolicy Bypass -File vagas\agendar.ps1
# remove: ... \agendar.ps1 -Remover
```

Agenda duas buscas por dia (08:00 e 18:00). Cada execução marca `[NOVA]` só no
que apareceu desde a última vez, para você não reler a mesma lista.

**Controle de candidaturas:** `vagas/candidaturas.csv` recebe uma linha por vaga
aprovada com `status=pendente`. Você edita para `enviada`, `recusada` ou
`entrevista` — o agente passa a mostrar esse status e não duplica a linha.

## Por que não candidatura automática

Automatizar o envio em LinkedIn, Indeed, Catho, Gupy e InfoJobs exigiria
controlar sua conta por script, contornar CAPTCHA e violar os termos dessas
plataformas. O resultado prático é conta restringida/banida, candidaturas
marcadas como spam e seu nome queimado com os recrutadores — o oposto do
objetivo. Além disso, formulário de vaga muda de layout toda semana: o robô
quebraria silenciosamente ou enviaria dados trocados.

O que o agente faz é tirar todo o trabalho de garimpo e adaptação: ele encontra,
pontua, escreve o currículo e a carta, e deixa o link pronto. O envio leva de 1
a 2 minutos por vaga.

## Manutenção

- As APIs públicas mudam sem aviso (a antiga API da Gupy foi desligada). Se uma
  fonte parar, o agente avisa `[aviso] ... falhou` e segue com as outras.
- Cada execução nova grava `resultados/vagas_AAAA-MM-DD_HHMM.json` com o
  histórico e sobrescreve `curriculos/` das vagas aprovadas.
