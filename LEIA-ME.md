# Gerador de Manuais

Transforma um vídeo de tutorial em manual no padrão visual da ONRTDPJ (Word e PDF), com IA.
Funciona de dois jeitos: **site** (etapa 2, para o servidor via Docker/Portainer) e **comando** (etapa 1, no PC).

## Como funciona
1. **Preparar** (na própria máquina): o ffmpeg tira 1 quadro por segundo e guarda só as telas que mudam
   (no máximo 60). O Whisper transcreve a fala localmente.
2. **Revisar** (pessoa): escolher as telas, cobrir dados pessoais com tarjas, definir o recorte e corrigir a transcrição.
3. **Conferir**: grava em `envio/` exatamente o que vai sair da máquina. As tarjas são sólidas, os metadados são
   removidos e CPF, CNPJ, e-mail e telefone são mascarados no texto.
4. **Gerar**: envia as telas tarjadas e a transcrição ao Claude (API da Anthropic), que devolve o manual
   estruturado e os "pontos a confirmar", que só a equipe vê.
5. **Exportar**: monta o Word com capa, índice, passos numerados, figuras, tabelas e suporte, e converte em PDF
   (Word no Windows, LibreOffice no contêiner).

## Site no servidor (Docker / Portainer)

### Variáveis da stack (veja `stack.env.exemplo`)
| Variável | Para quê |
|---|---|
| `ANTHROPIC_API_KEY` | Chave da conta da empresa (console.anthropic.com). Obrigatória. |
| `APP_SENHA` | Senha de acesso ao site. Obrigatória. |
| `APP_USUARIO` | Usuário de acesso (padrão `admin`). |
| `MODELO_IA` | `claude-opus-5-5` (padrão) ou `claude-sonnet-5-5` (mais barato). |
| `ESFORCO` | `low`, `medium` ou `high` (padrão). |
| `PORTA` | Porta no servidor (padrão 8000). |
| `LIMITE_VIDEO_MB` | Tamanho máximo do vídeo (padrão 2048). |

### Opção A: pelo repositório Git (recomendada)
1. Envie esta pasta para um repositório Git privado que o servidor alcance (GitHub, GitLab, Gitea...).
2. No Portainer: **Stacks → Add stack → Repository**. Informe a URL, a branch, o caminho
   `docker-compose.yml` e, se o repositório for privado, as credenciais.
3. Em **Environment variables**, preencha as variáveis acima.
4. **Deploy the stack**. O Portainer constrói a imagem na primeira vez, o que leva de 10 a 20 minutos.
5. Acesse `http://<servidor>:8000`.

### Opção B: imagem construída no próprio servidor
1. Copie esta pasta para o servidor Docker e rode, dentro dela: `docker build -t gerador-manuais:latest .`
2. No Portainer: **Stacks → Add stack → Web editor**. Cole o `docker-compose.yml` **sem a linha `build: .`**.
3. Preencha as variáveis e clique em **Deploy the stack**.

### Bom saber
- **Recursos:** imagem de cerca de 3 GB. Reserve 4 a 6 GB de RAM (o limite da stack é 6 GB) e 2 CPUs ou mais.
  A transcrição roda na CPU, e um vídeo de 10 minutos leva alguns minutos.
- **Um vídeo por vez:** o site processa em fila e roda com um único processo. Não aumente `--workers` nem as réplicas.
- **Dados:** projetos, vídeos e arquivos gerados ficam no volume `dados` (em `/dados`). Inclua esse volume no backup.
- **HTTPS:** o acesso usa usuário e senha (HTTP Basic). Fora de uma rede interna confiável, publique atrás de um
  proxy com HTTPS (Nginx Proxy Manager, Traefik etc.).
- **Fonte:** no contêiner, a Calibri é substituída pela Carlito, que tem as mesmas medidas. O PDF pode ter
  pequenas diferenças em relação ao feito pelo Word.
- **Rede:** o servidor precisa de saída para `api.anthropic.com`.

## Rodar o site no PC (teste)
```
pip install -r requirements.txt
set APP_SENHA=uma-senha
python -m uvicorn web:app --port 8000
```

## Uso por comando (etapa 1)
Antes do primeiro uso, abra `%LOCALAPPDATA%\GeradorManuais\.env` e preencha `ANTHROPIC_API_KEY`
(ou defina a variável de ambiente). Não coloque a chave em arquivos desta pasta, que fica no OneDrive.

1. `python gerar.py preparar "caminho\do\video.mp4" --titulo "Manual de ..."`
   (use `--publico tecnico` para manual interno). O comando mostra a pasta do projeto.
2. Em `projeto.json`, na pasta do projeto:
   - `usar`: `false` nas telas que não devem ser enviadas;
   - `tarjas`: áreas a cobrir, `[x, y, largura, altura]` de 0 a 1;
   - `recorte`: parte da tela a manter (ex.: `[0, 0.115, 1, 0.815]` tira as barras do navegador e do Windows);
   - revise a `transcricao`.
3. `python gerar.py conferir "<pasta>"` e abra a pasta `envio`: é exatamente o que sairá do computador.
4. `python gerar.py gerar "<pasta>" --revisei-as-telas`
5. Para refazer o Word/PDF depois de editar `manual.json`: `python gerar.py exportar "<pasta>"`

Os arquivos saem em `<pasta>\saida`. Contatos de suporte, cores e logos ficam na pasta `modelo`.

## Arquivos
| Arquivo | Papel |
|---|---|
| `web.py` + `web/` | Site: envio do vídeo, revisão com tarjas desenhadas no mouse, fila e downloads |
| `gerar.py` | Comando (etapa 1) |
| `projeto.py` | Etapas de um projeto (preparar, conferir, gerar, exportar), usadas pelo site e pelo comando |
| `video.py` | Extração de telas (ffmpeg) e transcrição (Whisper) |
| `redacao.py` | Tarjas nas imagens e máscara de CPF/CNPJ/e-mail/telefone |
| `ia.py` | Instruções e chamada ao Claude, com o formato do manual |
| `documento.py` | Montagem do Word e conversão em PDF |
| `config.py` | Caminhos, chave e modelo (arquivo `.env` ou variáveis de ambiente) |
| `Dockerfile`, `docker-compose.yml` | Imagem e stack do Portainer |
