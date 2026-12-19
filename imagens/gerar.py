#!/usr/bin/env python3
"""Gera as imagens do README a partir dos desenhos do programa.

Rode de novo quando mudar algum desenho: python3 imagens/gerar.py"""
import struct
import sys
import zlib
from pathlib import Path

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA.parent))
import penpen_zzz as penpen  # noqa: E402

FUNDO = 0x0D1117
PIXEL = 8  # tamanho de cada pixel do desenho; as letras contam com 8
MARGEM = 2  # em pixels do desenho
LETRAS = {
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "N": ["#...#", "##..#", "##..#", "#.#.#", "#..##", "#..##", "#...#"],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "z": [".....", ".....", "#####", "...#.", "..#..", ".#...", "#####"],
    "(": ["..##.", ".#...", "#....", "#....", "#....", ".#...", "..##."],
    ")": [".##..", "...#.", "....#", "....#", "....#", "...#.", ".##.."],
}


def ampliar(pixels):
    """Linhas de cores 0xRRGGBB, com margem e as letras desenhadas."""
    largura = len(pixels[0]) + 2 * MARGEM
    vazia = "." * largura
    pixels = [vazia] * MARGEM + ["." * MARGEM + p + "." * MARGEM for p in pixels] + [vazia] * MARGEM
    cores = {letra: penpen.cor_rgb(codigo) for letra, codigo in penpen.CORES.items()}
    linhas = [[cores.get(p, FUNDO) for p in linha for _ in range(PIXEL)]
              for linha in pixels for _ in range(PIXEL)]
    for y in range(0, len(pixels), 2):  # cada letra ocupa dois pixels de altura
        for x, pixel in enumerate(pixels[y]):
            if pixel not in penpen.CELULAS:
                continue
            letra, frente, fundo = penpen.CELULAS[pixel]
            for j in range(2 * PIXEL):
                for i in range(PIXEL):
                    tinta = (1 <= j < 15 and 1 <= i < 6 and LETRAS[letra][(j - 1) // 2][i - 1] == "#")
                    linhas[y * PIXEL + j][x * PIXEL + i] = (
                        penpen.cor_rgb(frente) if tinta else penpen.cor_rgb(fundo) if fundo else FUNDO)
    return linhas


def png(linhas):
    def bloco(tipo, dados):
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", zlib.crc32(tipo + dados))

    cru = b"".join(b"\0" + b"".join(cor.to_bytes(3, "big") for cor in linha) for linha in linhas)
    return (b"\x89PNG\r\n\x1a\n"
            + bloco(b"IHDR", struct.pack(">IIBBBBB", len(linhas[0]), len(linhas), 8, 2, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(cru, 9)) + bloco(b"IEND", b""))


def lzw(indices, bits):
    """A compressão usada pelo GIF."""
    limpar = 1 << bits
    tabela, tamanho = {bytes([i]): i for i in range(limpar)}, bits + 1
    proximo = limpar + 2
    acumulado, usados, saida = limpar, tamanho, bytearray()

    def escrever(codigo):
        nonlocal acumulado, usados
        acumulado |= codigo << usados
        usados += tamanho
        while usados >= 8:
            saida.append(acumulado & 255)
            acumulado >>= 8
            usados -= 8

    atual = b""
    for i in indices:
        maior = atual + bytes([i])
        if maior in tabela:
            atual = maior
            continue
        escrever(tabela[atual])
        if proximo < 4096:
            tabela[maior] = proximo
            if proximo == 1 << tamanho:
                tamanho += 1
            proximo += 1
        else:
            escrever(limpar)
            tabela, tamanho, proximo = {bytes([i]): i for i in range(limpar)}, bits + 1, limpar + 2
        atual = bytes([i])
    escrever(tabela[atual])
    if proximo == 1 << tamanho and tamanho < 12:
        tamanho += 1
    escrever(limpar + 1)
    if usados:
        saida.append(acumulado & 255)
    partes = [saida[i:i + 255] for i in range(0, len(saida), 255)]
    return bytes([bits]) + b"".join(bytes([len(p)]) + p for p in partes) + b"\0"


def gif(quadros, ms):
    """GIF em repetição; cada quadro guarda só a área que mudou."""
    cores = sorted({cor for quadro in quadros for linha in quadro for cor in linha})
    bits = max(2, (len(cores) - 1).bit_length())
    indice = {cor: i for i, cor in enumerate(cores)}
    quadros = [[bytes(indice[cor] for cor in linha) for linha in quadro] for quadro in quadros]
    largura, altura = len(quadros[0][0]), len(quadros[0])
    saida = [b"GIF89a", struct.pack("<HHBBB", largura, altura, 0xF0 | (bits - 1), 0, 0),
             b"".join(cor.to_bytes(3, "big") for cor in cores).ljust(3 << bits, b"\0"),
             b"\x21\xFF\x0BNETSCAPE2.0\x03\x01\0\0\0"]
    anterior = None
    for quadro in quadros:
        y0, y1, x0, x1 = 0, altura, 0, largura
        if anterior:
            mudou = [y for y in range(altura) if quadro[y] != anterior[y]] or [0]
            y0, y1 = mudou[0], mudou[-1] + 1
            colunas = [x for x in range(largura)
                       if any(quadro[y][x] != anterior[y][x] for y in mudou)] or [0]
            x0, x1 = colunas[0], colunas[-1] + 1
        saida += [b"\x21\xF9\x04\x04", struct.pack("<H", round(ms / 10)), b"\0\0",
                  b"\x2C", struct.pack("<HHHHB", x0, y0, x1 - x0, y1 - y0, 0),
                  lzw(b"".join(linha[x0:x1] for linha in quadro[y0:y1]), bits)]
        anterior = quadro
    return b"".join(saida) + b"\x3B"


def main():
    penpen.mascote_escolhido = lambda: "corpo"
    poses = {nome: minimo + 1 for minimo, nome, _ in penpen.EXPRESSOES}
    for nome, livre in {**poses, "dormindo": 0}.items():
        (PASTA / f"{nome}.png").write_bytes(png(ampliar(penpen.desenho_do_mascote(livre))))
    (PASTA / "descolado.png").write_bytes(png(ampliar(penpen.desenho_do_mascote(100, capa=True))))

    nome = "tranquilo"
    eggs = [egg for _, egg in penpen.SORTEIOS]
    quadros = []
    for egg in ("ramiel", "walkman", "campo_at"):
        cena, inicio, fim = penpen.cena_da_geladeira(nome, 16, eggs.index(egg))
        quadros += cena[inicio if quadros else 0:fim]
    quadros += cena[fim:]
    (PASTA / "geladeira.gif").write_bytes(
        gif([ampliar(quadro) for quadro in quadros], penpen.ROSTOS_DE_LADO[nome][1]))


if __name__ == "__main__":
    main()
