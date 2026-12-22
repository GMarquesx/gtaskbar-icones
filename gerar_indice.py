"""Gera o index.json do repositório de ícones do gTaskbar.

Só usa o que já vem com o Python: não precisa instalar nada.

Como usar, dentro da pasta do repositório de ícones:

    python gerar_indice.py

Ou apontando para a pasta:

    python gerar_indice.py C:\\caminho\\gtaskbar-icones

Lê `creditos.csv` (arquivo, nome, executaveis, autor, licenca, origem) e a pasta `icones/`.
Se qualquer ícone estiver sem autor, licença ou link de origem, ou fora das regras que o app
exige, nada é gravado e a lista de problemas aparece na tela.

As regras são as mesmas de `crates/gm-core/src/loja_de_icones.rs`: o app ignora o que fugir delas.
"""

import csv
import hashlib
import io
import json
import os
import struct
import sys
import unicodedata
import zlib

VERSAO = 1
COLUNAS = ("arquivo", "nome", "executaveis", "autor", "licenca", "origem")
MAX_INDICE = 1024 * 1024
MAX_ICONES = 2000
MAX_PNG = 2 * 1024 * 1024
MIN_LADO = 256
MAX_LADO = 1024
MAX_NOME = 120
MAX_CREDITO = 200
MAX_ORIGEM = 500
MAX_EXECUTAVEIS = 20
ASSINATURA_PNG = b"\x89PNG\r\n\x1a\n"
# Nomes que o Windows não aceita como arquivo.
RESERVADOS = {"con", "prn", "aux", "nul"} | {f"{p}{n}" for p in ("com", "lpt") for n in range(1, 10)}
LETRAS_DO_ARQUIVO = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.")


def texto_serve(texto, maximo):
    return (
        bool(texto.strip())
        and len(texto) <= maximo
        and not any(unicodedata.category(c) == "Cc" for c in texto)
    )


def nome_de_arquivo_serve(nome):
    if len(nome) > MAX_NOME or not nome.lower().endswith(".png"):
        return False
    if any(c not in LETRAS_DO_ARQUIVO for c in nome):
        return False
    miolo = nome[:-4]
    if not miolo or miolo.startswith("."):
        return False
    return miolo.split(".")[0].lower() not in RESERVADOS


def problema_do_png(dados):
    """Devolve o motivo da recusa, ou None se o PNG estiver inteiro e no tamanho certo."""
    if len(dados) > MAX_PNG:
        return "passa de 2 MB"
    if len(dados) < 33 or dados[:8] != ASSINATURA_PNG or dados[8:16] != b"\x00\x00\x00\rIHDR":
        return "não é um PNG"
    largura, altura, bits, cor, _, _, entrelacado = struct.unpack(">IIBBBBB", dados[16:29])
    if not (MIN_LADO <= largura <= MAX_LADO and MIN_LADO <= altura <= MAX_LADO):
        return f"tem {largura}x{altura}; precisa ser de 256x256 a 1024x1024"
    canais = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(cor)
    if canais is None or bits not in (1, 2, 4, 8, 16):
        return "PNG estragado"

    posicao, comprimidos, terminou = 8, [], False
    while posicao + 12 <= len(dados) and not terminou:
        tamanho = struct.unpack(">I", dados[posicao : posicao + 4])[0]
        fim = posicao + 12 + tamanho
        if fim > len(dados):
            return "PNG cortado"
        tipo_e_corpo = dados[posicao + 4 : fim - 4]
        if zlib.crc32(tipo_e_corpo) != struct.unpack(">I", dados[fim - 4 : fim])[0]:
            return "PNG estragado"
        if tipo_e_corpo[:4] == b"IDAT":
            comprimidos.append(tipo_e_corpo[4:])
        terminou = tipo_e_corpo[:4] == b"IEND"
        posicao = fim
    if not terminou or not comprimidos:
        return "PNG cortado"

    # O limite impede que um PNG pequeno vire gigabytes na memória.
    limite = MAX_LADO * (MAX_LADO * 8 + 16)
    descompactador = zlib.decompressobj()
    try:
        pixels = descompactador.decompress(b"".join(comprimidos), limite)
    except zlib.error:
        return "PNG estragado"
    if not descompactador.eof:
        return "PNG estragado"
    if not entrelacado and len(pixels) < altura * (1 + (largura * bits * canais + 7) // 8):
        return "PNG cortado"
    return None


def ler_creditos(caminho):
    with open(caminho, "rb") as arquivo:
        dados = arquivo.read()
    try:
        texto = dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = dados.decode("cp1252")  # o Excel em português às vezes salva assim
    cabecalho = texto.split("\n", 1)[0]
    separador = ";" if cabecalho.count(";") > cabecalho.count(",") else ","
    leitor = csv.DictReader(io.StringIO(texto, newline=""), delimiter=separador)
    faltando = [c for c in COLUNAS if c not in (leitor.fieldnames or [])]
    if faltando:
        raise ValueError("creditos.csv sem a(s) coluna(s): " + ", ".join(faltando))
    linhas = [{c: (linha.get(c) or "").strip() for c in COLUNAS} for linha in leitor]
    return [linha for linha in linhas if any(linha.values())]


def montar_indice(pasta):
    """Devolve (índice, problemas). Com qualquer problema, o índice não deve ser gravado."""
    pasta_dos_icones = os.path.join(pasta, "icones")
    try:
        linhas = ler_creditos(os.path.join(pasta, "creditos.csv"))
        no_disco = set(os.listdir(pasta_dos_icones))
    except (OSError, ValueError, csv.Error) as erro:
        return None, [str(erro)]

    problemas, icones, vistos = [], [], set()
    for linha in linhas:
        nome_do_arquivo = linha["arquivo"]
        rotulo = nome_do_arquivo or "(linha sem arquivo)"
        erros = []
        if not nome_de_arquivo_serve(nome_do_arquivo):
            erros.append("nome de arquivo não serve (use letras sem acento, números, - _ . e .png)")
        if nome_do_arquivo.lower() in vistos:
            erros.append("aparece duas vezes em creditos.csv")
        vistos.add(nome_do_arquivo.lower())
        for campo, como_se_chama, maximo in (
            ("nome", "nome do app", MAX_NOME),
            ("autor", "autor", MAX_CREDITO),
            ("licenca", "licença", MAX_CREDITO),
            ("origem", "link de origem", MAX_ORIGEM),
        ):
            if not linha[campo]:
                erros.append(f"sem {como_se_chama}")
            elif not texto_serve(linha[campo], maximo):
                erros.append(f"{como_se_chama} grande demais ou com quebra de linha")
        if linha["origem"] and not linha["origem"].startswith(("https://", "http://")):
            erros.append("o link de origem precisa começar com https:// ou http://")
        executaveis = [e.strip() for e in linha["executaveis"].split(";") if e.strip()]
        if len(executaveis) > MAX_EXECUTAVEIS or not all(texto_serve(e, MAX_NOME) for e in executaveis):
            erros.append("lista de executáveis grande demais")

        dados = b""
        if nome_do_arquivo not in no_disco:
            erros.append("não está na pasta icones (confira maiúsculas e minúsculas)")
        else:
            try:
                with open(os.path.join(pasta_dos_icones, nome_do_arquivo), "rb") as arquivo:
                    dados = arquivo.read(MAX_PNG + 1)
                motivo = problema_do_png(dados)
                if motivo:
                    erros.append(motivo)
            except OSError as erro:
                erros.append(f"não deu para ler ({erro.strerror})")

        if erros:
            problemas.extend(f"{rotulo}: {erro}" for erro in erros)
            continue
        icones.append(
            {
                "arquivo": nome_do_arquivo,
                "nome": linha["nome"],
                "executaveis": executaveis,
                "autor": linha["autor"],
                "licenca": linha["licenca"],
                "origem": linha["origem"],
                "tamanho": len(dados),
                "sha256": hashlib.sha256(dados).hexdigest(),
            }
        )

    listados = {linha["arquivo"] for linha in linhas}
    for sobra in sorted(no_disco - listados):
        problemas.append(f"{sobra}: está na pasta icones sem autor, licença e origem em creditos.csv")
    if len(icones) > MAX_ICONES:
        problemas.append(f"ícones demais (o máximo é {MAX_ICONES})")

    icones.sort(key=lambda icone: icone["arquivo"].lower())
    return {"versao": VERSAO, "icones": icones}, problemas


def gerar(pasta):
    """Grava o index.json. Devolve a lista de problemas (vazia quando deu certo)."""
    indice, problemas = montar_indice(pasta)
    if problemas:
        return problemas
    dados = (json.dumps(indice, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(dados) > MAX_INDICE:
        return ["a lista passa de 1 MB, o app não aceita"]
    destino = os.path.join(pasta, "index.json")
    try:
        with open(destino + ".novo", "wb") as arquivo:
            arquivo.write(dados)
        os.replace(destino + ".novo", destino)
    except OSError as erro:
        return [f"não deu para gravar o index.json ({erro.strerror})"]
    return []


def main(argumentos):
    for saida in (sys.stdout, sys.stderr):
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(errors="replace")
    pasta = argumentos[0] if argumentos else "."
    problemas = gerar(pasta)
    if problemas:
        print("Nada foi gravado. Corrija e rode de novo:", file=sys.stderr)
        for problema in problemas:
            print("  - " + problema, file=sys.stderr)
        return 1
    with open(os.path.join(pasta, "index.json"), encoding="utf-8") as arquivo:
        total = len(json.load(arquivo)["icones"])
    print(f"index.json gravado com {total} ícone(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
