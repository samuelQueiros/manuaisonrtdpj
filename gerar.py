"""Etapa 1: gerar um manual por comando.

  python gerar.py preparar "video.mp4" --titulo "Manual de ..." [--publico simples|tecnico]
  python gerar.py conferir "<pasta do projeto>"   (mostra em envio/ o que sairá do PC)
  python gerar.py gerar    "<pasta do projeto>" --revisei-as-telas
  python gerar.py exportar "<pasta do projeto>"
"""
import argparse
import sys
from pathlib import Path

import anthropic

import config
import projeto


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("preparar")
    p.add_argument("video")
    p.add_argument("--titulo", required=True)
    p.add_argument("--publico", choices=["simples", "tecnico"], default="simples")
    g = sub.add_parser("gerar")
    g.add_argument("pasta")
    g.add_argument("--revisei-as-telas", action="store_true")
    c = sub.add_parser("conferir")
    c.add_argument("pasta")
    e = sub.add_parser("exportar")
    e.add_argument("pasta")
    args = ap.parse_args()

    if args.comando == "preparar":
        pasta = projeto.preparar(args.video, args.titulo, args.publico)
        print(f"\nProjeto criado em:\n  {pasta}\n"
              "Antes de gerar, abra a pasta 'telas' e confira se há dados pessoais.\n"
              "Apague as telas que não devem ser enviadas (ou ajuste 'tarjas' em projeto.json)\n"
              "e revise a transcrição em projeto.json.\n"
              f"Chave de API: {config.ARQUIVO_ENV}")
    elif args.comando == "gerar":
        if not args.revisei_as_telas:
            sys.exit("Confira as telas e a transcrição e repita com --revisei-as-telas.")
        try:
            manual, uso = projeto.gerar(args.pasta)
        except anthropic.AuthenticationError:
            sys.exit(f"Chave de API inválida. Confira {config.ARQUIVO_ENV}")
        except anthropic.RateLimitError:
            sys.exit("Limite de uso da API atingido. Tente novamente em alguns minutos.")
        except anthropic.APIStatusError as erro:
            sys.exit(f"A API respondeu com erro {erro.status_code}: {erro.message}")
        except anthropic.APIConnectionError:
            sys.exit("Sem conexão com a API. Verifique a internet.")
        except RuntimeError as erro:
            sys.exit(str(erro))
        custo = f"US$ {uso['custo_usd']:.2f}" if uso["custo_usd"] is not None else "não calculado"
        print(f"Modelo: {uso['modelo']} | custo estimado: {custo}")
        for ponto in manual["pontos_a_confirmar"]:
            print(f"  A confirmar: {ponto}")
        docx, pdf = projeto.exportar(args.pasta)
        print(f"\n{docx}\n{pdf}")
    elif args.comando == "conferir":
        _, telas, _ = projeto.preparar_envio(args.pasta)
        print(f"{len(telas)} telas prontas para conferência em:")
        print(Path(args.pasta) / "envio")
        print("Nada foi enviado.")
    else:
        docx, pdf = projeto.exportar(args.pasta)
        print(f"{docx}\n{pdf}")


if __name__ == "__main__":
    main()
