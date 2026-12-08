# Gerador de Manuais (etapa 1: por comando)

## Antes do primeiro uso
Abra `%LOCALAPPDATA%\GeradorManuais\.env` e preencha `ANTHROPIC_API_KEY` com a chave da empresa
(console.anthropic.com). Não coloque a chave em arquivos desta pasta, que fica no OneDrive.

## Uso (no terminal, dentro de `manual-app`)
1. `python gerar.py preparar "caminho\do\video.mp4" --titulo "Manual de ..."`
   (`--publico tecnico` para manual interno). Mostra a pasta do projeto.
2. Em `projeto.json`, na pasta do projeto:
   - `usar`: `false` nas telas que não devem ser enviadas;
   - `tarjas`: áreas a cobrir, `[x, y, largura, altura]` de 0 a 1;
   - `recorte`: parte da tela a manter (ex.: `[0, 0.115, 1, 0.815]` tira as barras do navegador e do Windows);
   - revise a `transcricao`.
3. `python gerar.py conferir "<pasta>"` e abra a pasta `envio`: é exatamente o que sairá do computador.
4. `python gerar.py gerar "<pasta>" --revisei-as-telas`
5. Para refazer o Word/PDF depois de editar `manual.json`: `python gerar.py exportar "<pasta>"`

Os arquivos saem em `<pasta>\saida`. Contatos de suporte, cores e logos: pasta `modelo`.
