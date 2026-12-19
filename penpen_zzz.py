"""Mostra quanto uso ainda resta nos planos do Claude e do ChatGPT (Codex).

  penpen         painel no terminal, com os últimos dados recebidos
  penpen --mascote cabeca|corpo
                 escolhe o desenho do painel e do rodapé
  penpen --expressoes
                 mostra todas as expressões do mascote
  penpen --status
                 modo linha de status (o Claude Code envia um JSON pela entrada padrão)
  penpen --pensando, penpen --parou
                 usados pelos hooks do Claude Code para animar o mascote

Os dados vêm do próprio Claude Code e dos registros locais do Codex CLI;
o script não acessa a rede nem credenciais.
"""
import fcntl
import json
import os
import re
import sys
import time
from functools import lru_cache
from pathlib import Path

ARQUIVO = Path(os.environ.get("USO_CACHE", Path.home() / ".cache/uso-claude.json"))
JANELAS = [("five_hour", "5 horas", "5h"), ("seven_day", "7 dias", "7d")]
CONFIG = Path(os.environ.get("USO_CONFIG", Path.home() / ".config/uso-ia.json"))
CODEX = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]

# Pen Pen em pixel art: cada letra é um pixel, com a cor definida em CORES.
ROSTO = [
    "R...KKKKK...R",
    "RRRKKKKKKKRRR",
    ".RRRRKKKRRRR.",
    "RRKWWRKRWWKRR",
    ".RKWGWRWGWKR.",
    "R.KWPWYWPWK.R",
    "..KWWYYYWWK..",
    "...KKOOOKK...",
]
COLEIRA = [
    "..SST123TSS..",
    "..ssT123Tss..",
]
EM_PE = [
    ".KSST123TSSK.",
    "KKssT123TssKK",
    "KKWWsssssWWKK",
    "KWWWWWWWWWWWK",
    "..WWWWWWWWW..",
    "..YYY...YYY..",
]
ASA_ERGUIDA = [  # de capa, com uma asa para cima e a outra na cintura
    "..KKSST123TSSuu..",
    "..nKssT123TssKKu.",
    ".nuuWWsssssWWKKuu",
    ".nuuWWWWWWWWWKuuu",
    "nuu.WWWWWWWWWuunu",
    "n...YYY...YYY.u.n",
]
COLEIRA_COM_CAPA = [
    ".nuuSST123TSSuun.",
    "nuuussT123Tssuuun",
]
SENTADO = [
    ".KSST123TSSK.",
    "KKssT123TssKK",
    "KYYWWWWWWWYYK",
    "YYYYWWWWWYYYY",
]
NA_POCA = SENTADO[:-1] + ["YYYYtDDDtYYYY"]  # sentado em uma poça de lágrimas
NA_CAMINHA = [
    "................[Z].[Z]..",
    "................[Z].[Z]..",
    ".....KKKKK..R[z].........",
    "....KKKKRRRR.[z].........",
    "AA.KKKKRRRR..KKNBBBB.....",
    "AA.KWWWWRRRRKKKNBBBBBBB..",
    "AA.WWWWWWRSKKKKNBBBBBBBAA",
    "AAYWPPPWKKSSKKKNBBBBBBBAA",
    "AAYYYWWWKT123TWNBBBBBBBAA",
    "AAIOOKKKKT123TWNBBBBBBBAA",
    "AAIIIIIIIIIIIIINBBBBBBBAA",
    "AAWWWWWWWWWWWWWWWWWWWWWAA",
    "AAAAAAAAAAAAAAAAAAAAAAAAA",
    "AA.....................AA",
]
# De lado, andando para a direita; para a esquerda, o desenho é espelhado.
ANDANDO = [
    "R...KKKKK.....",
    "RR.KKKKKKK....",
    ".RRRRKKKKKK...",
    "RRRRRRKWWWK...",
    "..RRRKWWGWK...",
    "R.RRKKWWPWYYYY",
    "...KKKWWWWOOO.",
    "...KKSSSSTT...",
    "...KssssTTT...",
]
# Cada expressão também muda o rosto de lado: (colunas por passo no rodapé, duração
# do quadro no mod em ms, linhas que mudam)
COMEMORACAO = 30  # quadros
ROSTOS_DE_LADO = {
    "descolado": (3, 100, {0: "....KKKKK.....", 1: "a.rKKKKKKK....", 2: "aaPrrKKKKKK...",
                      3: "aaaaPPPPPPP...", 4: "PaaaaaaWaaP...", 5: "r.PPaaWaaPYYYY",
                      6: "...KKPddPWOOO."}),
    "tranquilo": (3, 95, {}),
    "cansado": (2, 145, {3: "RRRRRRKLLLK...", 4: "..RRRKLLLLK..."}),
    "preocupado": (3, 80, {0: "R...KKKKK..D..", 1: "RR.KKKKKKK.D..", 4: "..RRRKWWVWK..."}),
    "desesperado": (2, 120, {2: "DRRRRKKKKKK...", 4: "..RRRKPPPPK...", 5: "R.RRKKWDtWYYYY",
                        6: "D..KKKWDtWMMO."}),
}
# Tronco de lado: as posições da asa, para trás, no meio e para a frente.
TRONCOS = [
    [".wwKKWWWWWW...", "ww.KKWWWWWWW..", "..KKKWWWWWW..."],
    ["..KwwWWWWWW...", "..KwwWWWWWWW..", "..KKwWWWWWW..."],
    ["..KKwwWWWWW...", "..KKKwwWWWWW..", "..KKKWwwWWW..."],
]
# Com a capa, o desenho inclui a coleira.
TRONCOS_COM_CAPA = [
    [".....uuuuSSTT.....", "...nuuuuuussTT....", "..nuuuuuuuwWWWW...",
     ".nuunuuuuwwWWWWW..", "nuu.nuuunwWWWWWW.."],
    [".....uuuuSSTT.....", "....nuuuuussTT....", "...nuuuuuKwwWWW...",
     "..nuuunuuKKwwwWW..", "..nuunuunWWWWWWW.."],
    [".....uuuuSSTT.....", "...nuuuuuussTT....", ".nuuuuuuuwWWWWW...",
     "nuuunuuuuwWWWWWW..", "nu.nuuuunWWWWWWW.."],
]
# O pé de apoio recua em relação ao corpo, ou seja, fica parado no chão; depois
# sobe e avança. Cada item é (deslocamento, se está no ar). O outro pé faz o mesmo
# meio ciclo depois.
PE = [(2, 0), (1, 0), (0, 0), (-1, 0), (-2, 0), (-1, 1), (1, 1), (2, 1)]
LARGURA = 20  # do pinguim de lado, com espaço para a capa e a latinha
LATINHA = ["SSS", "gVg", "ggg", "SSS"]
CAMINHO = 10  # colunas livres para andar no rodapé
# A cena do mod: ele fuça a geladeira até achar a cerveja.
GELADEIRA = [
    "FFFFFFFFFF....",
    "FffffffffF....",
    "FfFfffyffF....",
    "FfFffffffF....",
    "FffffffffF....",
    "FFFFFFFFFF....",
    "FffffffffF....",
    "FfFffffffF....",
    "FfFfffVffF....",
    "FfFffffffF....",
    "FffffffffF....",
    "FffffffffF....",
    "FFFFFFFFFF....",
    ".FF....FF.....",
]
GELADEIRA_ABERTA = [
    "FFFFFFFFFFFF..",
    "FiiiiiiiiFffF.",
    "FiDiVViWWFffF.",
    "FiDiVViWWFfFF.",
    "FFFFFFFFFFffF.",
    "FiiiiiiiiFffF.",
    "FiGGiOiVVFffF.",
    "FGGGiOiVVFffF.",
    "FFFFFFFFFFffF.",
    "FiiiiiiiiFfFF.",
    "FWWiDDiGiFffF.",
    "FWWiDDiGiFffF.",
    "FFFFFFFFFFFF..",
    ".FF....FF.....",
]
# O que ele joga para trás enquanto procura: comida e easter eggs de Evangelion.
PEIXE = ["D.DDD", "DDDPD", "D.DDD"]
MACA = [".G.", "VVV", "VVV"]
LEITE = [".W.", "WWW", "DDD", "WWW"]
RAMIEL = ["...t...", "..tDt..", ".tDDDn.", "tDDDnnn", ".DDnnn.", "..Dnn..", "...n..."]
MASCARA_DO_ANJO = ["..WWW..", ".WWWWW.", "WPPWPPW", "WWWWWWW", "..WWW..", "...W..."]
EVA_01 = ["...B...", "...B...", ".BBBBB.", "BBBNBBB", "BYYBYYB", "BBBBBBB", ".NNBNN.", "..BBB.."]
LANCA_DE_LONGINUS = ["V...V", "V...V", "V...V", "V...V", ".V.V.", "..V..", "..V..", "..V..",
                     "..V..", "..V..", "..V..", "..V..", "..V.."]
WALKMAN_DO_SHINJI = ["FFFFFFF", "FPPPPPF", "FPWPWPF", "FPPPPPF", "FFFVFFF"]
MONOLITO_DA_SEELE = ["LLLLL", "LVVVL", "LPPPL", "LVPVL", "LVPVL", "LPPPL", "LVVVL", "LPPPL",
                     "LPPPL", "LLLLL"]
PLUG_DE_ENTRADA = [".WWW.", "WWWWW", "WVVVW", "WWWWW", "WWWWW", "WWWWW", "WFFFW", ".FFF."]
CAMPO_AT = ["...aaa...", "..a...a..", ".a.aaa.a.", "a.a...a.a", "a.a.a.a.a", "a.a...a.a",
            ".a.aaa.a.", "..a...a..", "...aaa..."]
NOTA = ["tt", "t.", "t."]
ESTRELAS = ["Y...Y", "..Y.."]
FUMACA = [".L.", "L.L"]
# Rostos de lado para as reações.
SORRINDO = {4: "..RRRKWPPWK...", 5: "R.RRKKPWWPYYYY"}
ASSUSTADO = {3: "RRRRRRWWWWK...", 4: "..RRRKWWPWK...", 5: "R.RRKKWWWWYYYY"}
DE_MASCARA = {0: "R...KKKKK.....", 1: "RR.KKKKKKK....", 2: ".RRRRKKWWWW...", 3: "RRRRRWWWWWWW..",
              4: "..RRRWPPWWWWW.", 5: "R.RRKWPPWWWWWW", 6: "...KKWWWWWW..."}
CHAMUSCADO = str.maketrans({"W": "L", "R": "r", "Y": "O", "S": "F", "T": "F", "u": "n", "a": "d",
                            "G": "W", "V": "W"})
# Cada mensagem sorteia uma comida e um easter egg, com a reação do Pen Pen.
SORTEIOS = [(PEIXE, "ramiel"), (MACA, "walkman"), (LEITE, "lanca"), (PEIXE, "mascara"),
            (MACA, "eva"), (LEITE, "monolito"), (PEIXE, "plug"), (MACA, "campo_at")]
INTERROGACAO = ["ttt", "..t", ".t.", "...", ".t."]
EXCLAMACAO = ["Y", "Y", "Y", ".", "Y"]
# O easter egg das sessões sorteadas: capa e óculos escuros pontudos, inspirados nos do
# Kamina, de Gurren Lagann. O contorno preto e as penas mais escuras destacam a lente.
DESCOLADO = ("descolado", {
    0: "..r..KKKKKKK..r..", 1: "a.rrrKKKKKKKrrr.a", 2: "aaPPrrKKKKKrrPPaa",
    3: "PaaaPPPPPPPPPaaaP", 4: ".PaaaaWaaaaaWaaP.", 5: "..PaaWaaPaaWaaP..",
    6: "...KPddYYYddPK...", 7: "...KWWOWWWOWWK..."})
CHANCE_DA_CAPA = 5  # uma em cada tantas sessões
# (uso livre acima de, nome, linhas do rosto que mudam)
EXPRESSOES = [
    (50, "tranquilo", {}),
    (20, "cansado", {3: "RRKLLRKRLLKRR", 4: ".RKLLLRLLLKR."}),
    (5, "preocupado", {1: "RRRKKKKDKKRRR", 2: ".RRRRKKDRRRR.", 4: ".RKWVWRWVWKR."}),
    (0, "desesperado", {3: "RRKLWRKRWLKRR", 4: ".RKPPPRPPPKR.", 5: "R.KDtDYDtDK.R",
                        6: "..KDtYYYtDK..", 7: "..DKOMMMOKD.."}),
]
MASCOTES = ("cabeca", "corpo")
CORES = {"R": 160, "K": 236, "W": 255, "Y": 214, "O": 172, "S": 253, "s": 243,
         "T": 250, "P": 16, "G": 34, "V": 196,
         "L": 244, "a": 202, "g": 178, "F": 245, "f": 252, "i": 230, "y": 75,
         "u": 33, "n": 25, "d": 166, "r": 124, "w": 241, "M": 88, "D": 75, "t": 117,
         "A": 94, "B": 97, "N": 118, "I": 189}
# Caracteres que ocupam a célula inteira (dois pixels): (texto, cor, cor de fundo)
CELULAS = {
    "1": ("P", 16, 250), "2": ("E", 16, 250), "3": ("N", 16, 250),
    "[": ("(", 117, None), "z": ("z", 117, None), "Z": ("Z", 117, None), "]": (")", 117, None),
}


def numero(valor, minimo, maximo):
    """O próprio valor, se for um número dentro da faixa; senão, None."""
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if minimo <= valor <= maximo:  # também recusa NaN e infinito
            return valor
    return None


def horario(valor):
    return numero(valor, 1, 4102444800)  # até o ano 2100


def validar(limites):
    """Só as janelas conhecidas e com números válidos; o resto é descartado."""
    validas = {}
    for chave, _, _ in JANELAS:
        janela = limites.get(chave) if isinstance(limites, dict) else None
        if isinstance(janela, dict):
            usado = numero(janela.get("used_percentage"), 0, 1e6)
            if usado is not None:
                validas[chave] = {"used_percentage": usado,
                                  "resets_at": horario(janela.get("resets_at"))}
    return validas


def ler():
    vazio = {"atualizado": None, "limites": {}, "sessoes": {}}
    try:
        dados = json.loads(ARQUIVO.read_text())
    except (OSError, ValueError):
        return vazio
    if not isinstance(dados, dict) or not horario(dados.get("atualizado")):
        return vazio
    sessoes = dados.get("sessoes")
    return {"atualizado": dados["atualizado"], "limites": validar(dados.get("limites")),
            "sessoes": sessoes if isinstance(sessoes, dict) else {}}


def salvar(limites, sessao):
    """Guarda os limites. Uma sessão parada, que só repete dados antigos,
    não sobrescreve os dados mais novos de outra sessão."""
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    with open(ARQUIVO.with_suffix(".lock"), "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        dados = ler()
        sessoes = dados["sessoes"]
        if not limites or sessoes.get(sessao) == limites:
            return dados
        sessoes.pop(sessao, None)
        sessoes[sessao] = limites
        dados = {
            "atualizado": time.time(),
            "limites": {**dados["limites"], **limites},
            "sessoes": dict(list(sessoes.items())[-20:]),
        }
        temp = ARQUIVO.with_suffix(".tmp")
        temp.write_text(json.dumps(dados))
        temp.replace(ARQUIVO)
        return dados


def nome_da_janela(minutos):
    if not minutos:
        return "limite"
    for tamanho, um, varios in [(1440, "dia", "dias"), (60, "hora", "horas")]:
        if minutos >= tamanho:
            n = round(minutos / tamanho)
            return f"{n} {um if n == 1 else varios}"
    return f"{minutos} min"


def ler_codex():
    """Último limite gravado pelo Codex: (janelas, horário) ou ([], None).

    O Codex grava eventos "token_count" em sessions/**/rollout-*.jsonl. É um
    formato interno, então qualquer linha inesperada é ignorada."""
    from datetime import datetime  # só o painel precisa; o rodapé abre mais rápido sem ela
    arquivos = []
    for caminho in (CODEX / "sessions").glob("**/rollout-*.jsonl"):
        try:
            arquivos.append((caminho.stat().st_mtime, caminho))
        except OSError:
            continue
    melhor = ([], None)
    for modificado, caminho in sorted(arquivos, reverse=True)[:20]:
        if melhor[1] and modificado < melhor[1]:
            break  # os arquivos restantes são mais antigos que o dado encontrado
        try:
            with open(caminho, encoding="utf-8", errors="replace") as arquivo:
                linhas = [linha for linha in arquivo if '"token_count"' in linha]
        except OSError:
            continue
        for linha in reversed(linhas):
            try:
                evento = json.loads(linha)
                limites = evento["payload"]["rate_limits"]
                if evento["payload"]["type"] != "token_count":
                    continue
                if limites.get("limit_id") not in (None, "codex"):
                    continue  # limite separado, de um modelo específico
                quando = datetime.fromisoformat(
                    evento["timestamp"].replace("Z", "+00:00")).timestamp()
                if not horario(quando):
                    continue
                encontradas = []
                for janela in (limites.get("primary"), limites.get("secondary")):
                    usado = numero(janela.get("used_percent"), 0, 1e6) if janela else None
                    if usado is not None:
                        minutos = numero(janela.get("window_minutes"), 1, 527040)
                        encontradas.append((nome_da_janela(minutos), *disponivel(
                            usado, horario(janela.get("resets_at")))))
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                continue
            if encontradas:
                if not melhor[1] or quando > melhor[1]:
                    melhor = (encontradas, quando)
                break
    return melhor


def disponivel(usado, renova):
    """(% disponível, horário da renovação ou None se a janela já renovou)."""
    if renova and renova <= time.time():
        return 100, None
    return min(100, max(0, 100 - usado)), renova


def duracao(segundos):
    minutos = max(1, int(segundos // 60))
    dias, resto = divmod(minutos, 1440)
    horas, minutos = divmod(resto, 60)
    if dias:
        return f"{dias}d {horas}h"
    return f"{horas}h {minutos:02}min" if horas else f"{minutos}min"


def cor(texto, livre, ativa):
    if not ativa:
        return texto
    codigo = 32 if livre > 50 else 33 if livre > 20 else 31
    return f"\033[{codigo}m{texto}\033[0m"


def barra(livre, largura):
    cheios = round(livre / 100 * largura)
    return "█" * cheios + "░" * (largura - cheios)


def mascote_escolhido():
    try:
        nome = json.loads(CONFIG.read_text())["mascote"]
    except (OSError, ValueError, KeyError, TypeError):
        nome = None
    return nome if nome in MASCOTES else "cabeca"


def desenho_do_mascote(livre, passo=None, capa=False):
    """Os pixels do mascote; "passo" é o instante da caminhada, se estiver andando."""
    if livre < 1:
        return NA_CAMINHA  # o uso de alguma janela acabou
    corpo = mascote_escolhido() == "corpo"
    if passo is not None:
        return andando(livre, passo, corpo, capa)
    nome, mudancas = expressao(livre, capa)
    rosto = [mudancas.get(i, linha) for i, linha in enumerate(ROSTO)]
    if not corpo:
        return rosto + (COLEIRA_COM_CAPA if nome == "descolado" else COLEIRA)
    if nome == "descolado":  # a ponta da asa erguida fica ao lado do rosto
        rosto[6] = "..K" + rosto[6][3:]
        rosto[7] = ".KK" + rosto[7][3:]
        return rosto + ASA_ERGUIDA
    if livre > 50:
        return rosto + EM_PE
    return ["." * len(ROSTO[0])] * 2 + rosto + (NA_POCA if nome == "desesperado" else SENTADO)


def sessao_de_capa(sessao):
    """Se a sessão foi sorteada para ter o Pen Pen de capa e óculos.

    O sorteio sai do próprio identificador, que é aleatório e novo a cada início do
    Claude Code: assim, o rodapé e o mod combinam sem guardar nada."""
    from binascii import crc32
    return bool(sessao) and crc32(str(sessao).encode("utf-8", "replace")) % CHANCE_DA_CAPA == 0


def expressao(livre, capa=False):
    """(nome, linhas do rosto que mudam). A capa só troca a expressão tranquila:
    com pouco uso, ele continua avisando pelo rosto."""
    if capa and livre > EXPRESSOES[0][0]:
        return DESCOLADO
    return next((nome, linhas) for minimo, nome, linhas in EXPRESSOES if livre > minimo)


def desenhar(tela, pixels, x, y):
    for i, linha in enumerate(pixels):
        for j, pixel in enumerate(linha):
            if pixel != "." and 0 <= y + i < len(tela) and 0 <= x + j < len(tela[0]):
                tela[y + i][x + j] = pixel


def de_lado(nome, fase=None, latinha=False, pulo=False, fucando=None, reacao=None):
    """O pinguim de lado, virado para a direita. Sem "fase", ele está parado.

    "fucando" é (avanço, descida) da cabeça e a posição da asa."""
    tela = [["."] * LARGURA for _ in range(14)]
    parado = fase is None
    fase = 0 if parado else fase % 8
    alto = pulo or (not parado and fase % 4 in (2, 3))  # o corpo sobe sobre o pé de apoio
    y = 0 if alto else 1
    capa = nome == "descolado"
    recuo = 2 if capa else 0
    # Os pés: primeiro o de trás, mais escuro.
    for cor_do_pe, atraso in (("O", 4), ("Y", 0)):
        passo, no_ar = PE[(fase + atraso) % 8]
        if parado:
            passo, no_ar = (1 if cor_do_pe == "O" else -1), 0
        x = 8 + recuo + passo
        desenhar(tela, [cor_do_pe * 4], x, 12 if no_ar or pulo else 13)
        if alto and not no_ar:
            desenhar(tela, [cor_do_pe * 2], x + 1, 12)
    avanco, descida, asa = fucando or (0, 0, 1)
    if not parado:
        asa = (2, 1, 0, 1)[fase // 2]
    if capa:
        desenhar(tela, TRONCOS_COM_CAPA[asa], 0, y + 7)
    else:
        desenhar(tela, ANDANDO[7:], 2, y + 7)
        desenhar(tela, TRONCOS[1 if latinha else asa], 2, y + 9)
    # A cabeça vai um pouco à frente quando o pé toca o chão: é o gingado.
    balanco = 0 if parado else (1, 1, 0, 0)[fase % 4]
    rosto = ROSTOS_DE_LADO[nome][2]
    if reacao and (not capa or len(reacao) == 7):  # os óculos só saem para a máscara
        rosto = {**rosto, **reacao}
    cabeca = [rosto.get(i, linha) for i, linha in enumerate(ANDANDO[:7])]
    desenhar(tela, cabeca, 2 + balanco + avanco + (1 if capa else 0), y + descida)
    if latinha:
        desenhar(tela, ["wwwwwwww"], 7 + recuo, y + 10)
        desenhar(tela, LATINHA, 15 + recuo, y + 8)
    return ["".join(linha) for linha in tela]


def espelhar(pixels):
    return [linha[::-1] for linha in pixels]


def andando(livre, passo, corpo, capa=False):
    """A caminhada do rodapé, com um quadro por segundo: vai e volta."""
    nome = expressao(livre, capa)[0]
    posicao = ROSTOS_DE_LADO[nome][0] * passo % (2 * CAMINHO)
    volta = posicao >= CAMINHO
    if volta:
        posicao = 2 * CAMINHO - posicao
    pixels = de_lado(nome, passo * 3)
    if not corpo:
        pixels = pixels[:10]
    if volta:
        pixels = espelhar(pixels)
    return ["." * posicao + linha + "." * (CAMINHO - posicao) for linha in pixels]


def reagir(nome, egg, i, chao):
    """A reação a um easter egg no instante i, de 0 a 25.

    Devolve o pinguim, virado para o easter egg, quanto ele recua e os desenhos
    em volta: (pixels, x, y), com x a partir do lugar do easter egg."""
    def pinguim(**opcoes):
        return espelhar(de_lado(nome, **opcoes))

    treme = i % 2
    if egg == "ramiel":  # carrega, atira e o deixa chamuscado
        y = 3 + (i // 4) % 2
        brilho = [[("W" if i % 2 else "t") * 3] * 3] if 5 <= i < 14 else []
        extras = [(RAMIEL, 0, y)] + [(b, 2, y + 2) for b in brilho]
        if 9 <= i < 14:
            extras.append((["t" * 8, "W" * 8, "t" * 8], 5, y + 2))
        if i < 9:
            return pinguim(reacao=ASSUSTADO if i >= 5 else None), 0, extras
        queimado = [linha.translate(CHAMUSCADO) for linha in pinguim()]
        if i >= 14:
            extras.append((FUMACA, 18, 1 - (i // 3) % 2))
        return queimado, treme if i < 14 else 0, extras
    if egg == "walkman":  # dança ao som da fita
        extras = [(WALKMAN_DO_SHINJI, 0, chao - 5)]
        extras += [(NOTA, 1 + 4 * k, 7 - (i + 4 * k) % 8) for k in range(2)]
        return pinguim(reacao=SORRINDO, pulo=i % 6 >= 3, fucando=(i // 3 % 2, 0, i // 3 % 3)), 0, extras
    if egg == "lanca":  # ela crava no chão, tremendo, e ele pula de susto
        lanca = (LANCA_DE_LONGINUS, 2 + (treme if i < 8 else 0), chao - 13)
        susto = [(EXCLAMACAO, 11 + min(i, 4), 0)] if i < 14 else []
        return pinguim(reacao=ASSUSTADO, pulo=i < 8 and i % 4 < 2), min(i, 4), [lanca, *susto]
    if egg == "mascara":  # veste a máscara e se exibe
        if i < 5:
            return pinguim(), 0, [(MASCARA_DO_ANJO, 1 + i, chao - 6 - i)]
        return pinguim(reacao=DE_MASCARA, pulo=i % 8 >= 6, fucando=(0, 0, i // 3 % 3)), 0, []
    if egg == "eva":  # os olhos acendem, ele ruge e o Pen Pen treme
        acesa = [linha.replace("Y", "V" if i % 4 < 2 else "W") for linha in EVA_01]
        ruge = i >= 6
        extras = [(acesa if ruge else EVA_01, 1 + (treme if ruge else 0), chao - 8)]
        if ruge:
            extras.append((["V..", ".V.", "V.."], 9, chao - 6))
        return pinguim(reacao=ASSUSTADO if ruge else None), 2 + treme if ruge else 0, extras
    if egg == "monolito":  # os monólitos surgem do chão, e ele não entende nada
        extras = [(MONOLITO_DA_SEELE, 6 * k, max(chao - 10, chao - 2 * (i - 5 * k)))
                  for k in range(2) if i > 5 * k]
        if i >= 12:
            extras.append((INTERROGACAO, 22, 0))
        return pinguim(fucando=(i // 6 % 2, 0, 1)), 2, extras
    # plug: acende e decola, e ele acompanha aos pulos
    subida = max(0, i - 8)
    y = chao - 8 - subida * subida // 4
    fogo = [(["YaY", ".a."] if treme else [".Y.", "aYa"], 2, y + 8)] if i >= 5 else []
    festa = i >= 10
    return (pinguim(reacao=SORRINDO if festa else None, pulo=festa and i % 4 < 2), 0,
            [(PLUG_DE_ENTRADA, 1, y), *fogo])


def cena_da_geladeira(nome, percurso, sorteio=0):
    """A cena do mod: (quadros, início e fim do trecho que se repete).

    Ele anda até a geladeira e a abre; fuça, em repetição, enquanto o Claude pensa;
    e, quando a resposta chega, acha a cerveja e comemora."""
    quadros = []
    chao = 14
    comida, egg = SORTEIOS[sorteio]
    x_geladeira = percurso + LARGURA
    perto = x_geladeira - 12  # com a cabeça dentro da geladeira
    virado = perto - 6  # onde ele fica quando se vira para o easter egg
    palco = virado - 10  # onde o easter egg cai

    def quadro(pinguim, x, aberta=True, extras=()):
        tela = [["."] * (x_geladeira + len(GELADEIRA[0])) for _ in range(chao)]
        desenhar(tela, GELADEIRA_ABERTA if aberta else GELADEIRA, x_geladeira, 0)
        desenhar(tela, pinguim, x, 0)
        for extra in extras:
            desenhar(tela, *extra)
        quadros.append(["".join(linha) for linha in tela])

    def fucar(i, extras=()):
        avanco, descida = ((1, 0), (2, 1), (2, 2), (1, 1))[i // 3 % 4]
        quadro(de_lado(nome, fucando=(avanco, descida, 2 if i // 2 % 2 else 0)), perto, extras=extras)

    for x in range(percurso):
        quadro(de_lado(nome, x), x, aberta=False)
    for i in range(4):
        quadro(de_lado(nome), percurso, aberta=i >= 2)
    inicio = len(quadros)

    for i in range(20):  # joga a comida por cima do ombro
        t = i - 4
        voando = [(comida, x_geladeira - 2 - round(2.2 * t), round(5 - 1.7 * t + 0.16 * t * t))]
        fucar(i, voando if 0 <= t < 15 else ())
    if egg == "campo_at":  # tenta entrar três vezes, e o campo o rebate
        for i in range(34):
            t = i % 11
            if i == 33:
                break
            x = virado - 8 + (t if t < 7 else 7 - 2 * (t - 6))
            campo = [(CAMPO_AT, x_geladeira - 4, 2)] if 6 <= t < 10 else []
            if t >= 8:
                campo.append((ESTRELAS, max(0, x) + 6, 0))
            quadro(de_lado(nome, i if t < 7 else None, reacao=ASSUSTADO if t >= 7 else None),
                   max(0, x), extras=campo)
    else:
        for i in range(26):
            pinguim, recuo, extras = reagir(nome, egg, i, chao)
            quadro(pinguim, virado + recuo, extras=[(d, palco + x, y) for d, x, y in extras])
    for i in range(8):
        fucar(i)
    fim = len(quadros)

    for i in range(COMEMORACAO):  # achou!
        pulo = i % 6 >= 3
        quadro(espelhar(de_lado(nome, latinha=True, pulo=pulo)), perto - 8, aberta=i < 10,
               extras=[(EXCLAMACAO, perto - 5, 0)])
    return quadros, inicio, fim


def marca_de_atividade(sessao):
    """Arquivo que existe enquanto o Claude trabalha na sessão."""
    nome = re.sub(r"[^A-Za-z0-9_-]", "", str(sessao))[:100]
    return ARQUIVO.with_suffix(".ativas") / nome if nome else None


def marcar_atividade(ativa):
    """Chamado pelos hooks do Claude Code; nunca escreve nada na saída."""
    try:
        entrada = json.load(sys.stdin)
        marca = marca_de_atividade(entrada["session_id"])
        if marca and ativa:
            marca.parent.mkdir(parents=True, exist_ok=True)
            marca.touch()
            for antiga in marca.parent.iterdir():  # de sessões que fecharam de repente
                if time.time() - antiga.stat().st_mtime > 86400:
                    antiga.unlink(missing_ok=True)
        elif marca:
            marca.unlink(missing_ok=True)
            # Só há comemoração quando a resposta chega, não em interrupções ou erros.
            respondeu = entrada.get("hook_event_name", "Stop") == "Stop"
            if respondeu and marca.with_suffix(".mod").exists():
                marca.with_suffix(".mod").replace(marca.with_suffix(".fim"))
                marca.with_suffix(".fim").touch()
            else:
                marca.with_suffix(".mod").unlink(missing_ok=True)
                marca.with_suffix(".fim").unlink(missing_ok=True)
    except (OSError, ValueError, KeyError, TypeError):
        pass


def cor_rgb(codigo):
    """Converte uma cor da paleta de 256 (16 em diante) para 0xRRGGBB."""
    if codigo == 16:
        return 0
    if codigo >= 232:
        return (8 + 10 * (codigo - 232)) * 0x010101
    r, g, b = ((n and 55 + 40 * n) for n in
               ((codigo - 16) // 36, (codigo - 16) // 6 % 6, (codigo - 16) % 6))
    return r << 16 | g << 8 | b


@lru_cache(maxsize=None)
def celula(cima, baixo):
    """Dois pixels verticais em uma célula: caractere, cor e cor de fundo."""
    padrao = 0x01000000  # a cor de fundo do terminal
    a, b = (cor_rgb(CORES[p]) if p in CORES else padrao for p in (cima, baixo))
    if a == b == padrao:
        valores = 32, padrao, padrao
    elif a == padrao:
        valores = 0x2584, b, padrao
    else:
        valores = 0x2580, a, b
    return b"".join(valor.to_bytes(4, "little") for valor in valores)


def celulas(pixels):
    """Os pixels no formato do elemento Raster dos mods do Claude Code."""
    from base64 import b64encode
    return b64encode(b"".join(celula(a, b) for cima, baixo in zip(pixels[::2], pixels[1::2])
                              for a, b in zip(cima, baixo))).decode()


def cenas_em_json(nome, sorteio):
    """As cenas do mod para uma expressão. Cada quadro repetido vai uma vez só:
    "order" diz qual quadro mostrar em cada instante."""
    cenas = []
    for percurso in (16, 8):
        quadros, inicio, fim = cena_da_geladeira(nome, percurso, sorteio)
        unicos = {}
        ordem = [unicos.setdefault("\n".join(quadro), len(unicos)) for quadro in quadros]
        cenas.append({"columns": len(quadros[0][0]), "rows": len(quadros[0]) // 2,
                      "loopStart": inicio, "loopEnd": fim, "order": ordem,
                      "frames": [celulas(quadro.split("\n")) for quadro in unicos]})
    return json.dumps({"ms": ROSTOS_DE_LADO[nome][1], "scenes": cenas})


def cenas_guardadas(nome, sorteio):
    """Como cenas_em_json, mas desenha só na primeira vez; mudar o programa refaz."""
    import zlib
    pasta = ARQUIVO.with_suffix(".cenas")
    versao = f"-{os.stat(__file__).st_mtime_ns}.z"
    arquivo = pasta / f"{nome}{sorteio}{versao}"
    try:
        return zlib.decompress(arquivo.read_bytes()).decode()
    except (OSError, ValueError, zlib.error):
        texto = cenas_em_json(nome, sorteio)
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        for antigo in pasta.iterdir():
            if not antigo.name.endswith((versao, ".tmp")):
                antigo.unlink(missing_ok=True)
        temp = arquivo.with_suffix(f".{os.getpid()}.tmp")
        temp.write_bytes(zlib.compress(texto.encode(), 6))
        temp.replace(arquivo)
    except OSError:
        pass  # sem espaço ou permissão: só não guarda
    return texto


def sortear():
    """O próximo easter egg. Saem em rodadas com todos, e nenhum volta antes de
    outros três aparecerem, mesmo na troca de rodada."""
    arquivo = ARQUIVO.with_suffix(".sorteio")
    todos = list(range(len(SORTEIOS)))
    try:
        dados = json.loads(arquivo.read_text())
        recentes = list(dados["recentes"])[-3:]
        faltam = [i for i in todos if i in dados["faltam"]]
    except (OSError, ValueError, TypeError, KeyError):
        recentes, faltam = [], []
    faltam = faltam or todos
    opcoes = [i for i in faltam if i not in recentes] or faltam
    escolhido = opcoes[int.from_bytes(os.urandom(4), "little") % len(opcoes)]
    faltam = [i for i in faltam if i != escolhido]
    try:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        temp = arquivo.with_suffix(f".{os.getpid()}.tmp")
        temp.write_text(json.dumps({"recentes": [*recentes, escolhido], "faltam": faltam}))
        temp.replace(arquivo)
    except OSError:
        pass  # sem espaço ou permissão: o sorteio só perde a memória
    return escolhido


def mostrar_quadros():
    """Chamado pelo mod: as animações em JSON, da mais larga para a mais estreita,
    ou null se ele estiver dormindo."""
    livre = min((livre for _, _, livre, _ in janelas(ler())), default=100)
    if livre < 1:
        print("null")
        return
    sessao = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    nome = expressao(livre, sessao_de_capa(sessao))[0]
    marca = marca_de_atividade(sessao)
    if marca:
        try:
            marca.parent.mkdir(parents=True, exist_ok=True)
            marca.with_suffix(".mod").touch()
        except OSError:
            pass
    print(cenas_guardadas(nome, sortear()))


def no_mod(sessao, livre):
    """Se o mod está mostrando o mascote, o rodapé fica só com as barras."""
    marca = marca_de_atividade(sessao)
    if not marca:
        return False
    if pensando(sessao):
        return marca.with_suffix(".mod").exists()
    try:  # a comemoração, logo depois da resposta
        nome = expressao(livre, sessao_de_capa(sessao))[0]
        duracao_dela = COMEMORACAO * ROSTOS_DE_LADO[nome][1] / 1000
        return time.time() - marca.with_suffix(".fim").stat().st_mtime < duracao_dela + 0.3
    except OSError:
        return False


def pensando(sessao):
    marca = marca_de_atividade(sessao)
    try:
        # O limite evita que ele ande para sempre se o Claude Code fechar de repente.
        return bool(marca) and time.time() - marca.stat().st_mtime < 3600
    except OSError:
        return False


def mostrar_expressoes():
    """Cada expressão parada e, ao lado, andando."""
    minimos = [100] + [minimo for minimo, _, _ in EXPRESSOES]
    for maximo, (minimo, nome, _) in zip(minimos, EXPRESSOES):
        faixa = f"de {minimo}% a {maximo}% livre" if minimo else f"até {maximo}% livre"
        print(f"\n{nome}: {faixa}")
        for parado, anda in zip(mascote(maximo), mascote(maximo, 0)):
            print(f"{parado}    {anda}".rstrip())
    print(f"\ndescolado: easter egg, em uma a cada {CHANCE_DA_CAPA} sessões, em média")
    for parado, anda in zip(mascote(100, capa=True), mascote(100, 0, capa=True)):
        print(f"{parado}    {anda}".rstrip())
    print("\ndormindo: o uso acabou\n" + "\n".join(mascote(0)) + "\n")


def escolher_mascote(nome):
    nome = nome.lower().replace("ç", "c")
    if nome not in MASCOTES:
        print(f"Mascote desconhecido. Opções: {', '.join(MASCOTES)}", file=sys.stderr)
        return 2
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps({"mascote": nome}) + "\n")
    print(f"Mascote escolhido: {nome}")
    return 0


def ao_lado(livre, textos, passo=None, capa=False):
    """Junta o mascote e os textos, centralizando os textos na vertical."""
    desenho = mascote(livre, passo, capa)
    largura = len(desenho_do_mascote(livre, passo, capa)[0])
    textos = [""] * ((len(desenho) - len(textos)) // 2) + textos
    altura = max(len(desenho), len(textos))
    desenho = desenho + [" " * largura] * (altura - len(desenho))
    textos = textos + [""] * (altura - len(textos))
    return [f"{d}  {t}".rstrip() for d, t in zip(desenho, textos)]


def mascote(livre, passo=None, capa=False):
    """Linhas do pinguim; cada caractere "▀" ou "▄" junta dois pixels verticais."""
    pixels = desenho_do_mascote(livre, passo, capa)
    linhas = []
    for cima, baixo in zip(pixels[::2], pixels[1::2]):
        linha = "\033[0m"  # evita que os espaços iniciais sejam cortados
        for a, b in zip(cima, baixo):
            if a in CELULAS:
                texto, frente, fundo = CELULAS[a]
                linha += f"\033[38;5;{frente}{f';48;5;{fundo};1' if fundo else ''}m{texto}\033[0m"
                continue
            a, b = CORES.get(a), CORES.get(b)
            if a and b:
                linha += f"\033[38;5;{a};48;5;{b}m▀\033[0m"
            elif a or b:
                linha += f"\033[38;5;{a or b}m{'▀' if a else '▄'}\033[0m"
            else:
                linha += " "
        linhas.append(linha)
    return linhas


def janelas(dados):
    """Gera (nome, sigla, % disponível, horário da renovação ou None)."""
    for chave, nome, sigla in JANELAS:
        janela = dados["limites"].get(chave)
        if not janela:
            continue
        yield nome, sigla, *disponivel(janela["used_percentage"], janela.get("resets_at"))


def linha_de_status():
    try:
        entrada = json.load(sys.stdin)
    except ValueError:
        entrada = {}
    if not isinstance(entrada, dict):
        entrada = {}
    limites = validar(entrada.get("rate_limits"))
    try:
        dados = salvar(limites, str(entrada.get("session_id", "")))
    except OSError:  # sem permissão ou sem espaço: mostra os dados sem guardar
        dados = {"limites": limites}
    textos = []
    menor = 100
    for _, sigla, livre, renova in janelas(dados):
        menor = min(menor, livre)
        texto = cor(f"{sigla} {barra(livre, 10)} {livre:.0f}% livre", livre, True)
        if renova:
            texto += f" (renova em {duracao(renova - time.time())})"
        textos.append(texto)
    textos = textos or ["Uso do plano: aguardando a primeira resposta"]
    sessao = entrada.get("session_id", "")
    passo = int(time.time()) if pensando(sessao) else None
    if menor >= 1 and no_mod(sessao, menor):
        print("\n".join(textos))
        return
    print("\n".join(ao_lado(menor, textos, passo, sessao_de_capa(sessao))))


def painel():
    claude = ler()
    servicos = [
        ("Claude", [(n, l, r) for n, _, l, r in janelas(claude)], claude.get("atualizado")),
        ("ChatGPT (Codex)", *ler_codex()),
    ]
    servicos = [servico for servico in servicos if servico[1]]
    if not servicos:
        print("Ainda não há dados. Envie uma mensagem no Claude Code ou no Codex e tente de novo.")
        return 1
    colorir = sys.stdout.isatty() and "NO_COLOR" not in os.environ
    textos = []
    for servico, linhas, atualizado in servicos:
        idade = time.time() - atualizado
        textos.append(f"{servico} · dados de "
                      f"{'agora há pouco' if idade < 60 else duracao(idade) + ' atrás'}")
        for nome, livre, renova in linhas:
            quando = ""
            if renova:
                t = time.localtime(renova)
                quando = (f"renova em {duracao(renova - time.time())} "
                          f"({DIAS[t.tm_wday]} {time.strftime('%d/%m %H:%M', t)})")
            elif livre == 100:
                quando = "já renovado"
            textos.append(f"{nome:<8} {cor(barra(livre, 25), livre, colorir)} "
                          f"{livre:>3.0f}% livre   {quando}".rstrip())
    # Sem cores o desenho vira um borrão, então só aparece no terminal colorido.
    menor = min(livre for _, linhas, _ in servicos for _, livre, _ in linhas)
    print()
    for linha in ao_lado(menor, textos) if colorir else textos:
        print(f"  {linha}")
    print()
    return 0


def main():
    if sys.argv[1:] == ["--status"]:
        linha_de_status()
    elif sys.argv[1:] in (["--pensando"], ["--parou"]):
        marcar_atividade(sys.argv[1] == "--pensando")
    elif sys.argv[1:] == ["--quadros"]:
        mostrar_quadros()
    elif sys.argv[1:] == ["--expressoes"]:
        mostrar_expressoes()
    elif len(sys.argv) == 3 and sys.argv[1] == "--mascote":
        sys.exit(escolher_mascote(sys.argv[2]))
    elif sys.argv[1:]:
        print(__doc__.strip())
    else:
        sys.exit(painel())
