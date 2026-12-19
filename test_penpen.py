import base64
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
import uuid
from datetime import datetime, timezone
from pathlib import Path

PENPEN = Path(__file__).with_name("penpen")
MODULO = Path(__file__).with_name("penpen_zzz.py")


class TestePenpen(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.env = {**os.environ, "USO_CACHE": str(self.pasta / "cache.json"),
                    "USO_CONFIG": str(self.pasta / "config/uso.json"),
                    "CODEX_HOME": str(self.pasta / "codex")}

    def rodar(self, *args, entrada=""):
        return subprocess.run([sys.executable, str(PENPEN), *args], input=entrada,
                              env=self.env, capture_output=True, text=True)

    def claude(self, sessao, usado, renova=9000):
        limites = {"five_hour": {"used_percentage": usado, "resets_at": time.time() + renova}}
        return json.dumps({"session_id": sessao, "rate_limits": limites})

    def codex(self, nome, usado, idade=0, limite="codex", extra=""):
        pasta = self.pasta / "codex/sessions/2026/01/01"
        pasta.mkdir(parents=True, exist_ok=True)
        agora = time.time()
        evento = {
            "timestamp": datetime.fromtimestamp(agora - idade, timezone.utc)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "type": "event_msg",
            "payload": {"type": "token_count", "info": None, "rate_limits": {
                "limit_id": limite,
                "primary": {"used_percent": usado, "window_minutes": 300,
                            "resets_at": int(agora + 5000)},
                "secondary": {"used_percent": 10.0, "window_minutes": 10080,
                              "resets_at": int(agora + 90000)}}},
        }
        with open(pasta / f"rollout-{nome}.jsonl", "a") as arquivo:
            arquivo.write(json.dumps(evento) + "\n" + extra)

    def test_sem_dados(self):
        self.assertEqual(self.rodar().returncode, 1)
        self.assertIn("aguardando", self.rodar("--status", entrada="{}").stdout)

    def test_sessao_parada_nao_sobrescreve(self):
        antiga = self.claude("A", 20)
        self.rodar("--status", entrada=antiga)
        self.rodar("--status", entrada=self.claude("B", 60))
        self.assertIn("40% livre", self.rodar("--status", entrada=antiga).stdout)

    def test_janela_expirada(self):
        self.rodar("--status", entrada=self.claude("A", 95, renova=-10))
        self.assertIn("100% livre   já renovado", self.rodar().stdout)

    def test_codex(self):
        self.codex("a", 70, idade=600)
        self.codex("b", 25, extra='{"type":"token_count"}\n"token_count" quebrado\n')
        self.codex("b", 99, limite="outro_modelo")
        saida = self.rodar().stdout
        self.assertNotIn("Claude ·", saida)
        self.assertRegex(saida, r"5 horas .* 75% livre")
        self.assertRegex(saida, r"7 dias .* 90% livre")

    def test_os_dois(self):
        self.rodar("--status", entrada=self.claude("A", 50))
        self.codex("a", 70)
        saida = self.rodar().stdout
        self.assertIn("50% livre", saida)
        self.assertIn("30% livre", saida)

    def test_escolha_do_mascote(self):
        def altura():
            return len(self.rodar("--status", entrada=self.claude("A", 50)).stdout.splitlines())
        self.assertEqual(altura(), 5)
        self.assertEqual(self.rodar("--mascote", "corpo").returncode, 0)
        self.assertEqual(altura(), 7)
        self.assertEqual(self.rodar("--mascote", "gato").returncode, 2)
        self.assertEqual(altura(), 7)
        self.rodar("--mascote", "cabeça")
        self.assertEqual(altura(), 5)

    def test_dorme_so_quando_acaba(self):
        for mascote in ("cabeca", "corpo"):
            self.rodar("--mascote", mascote)
            for usado, dorme in [(50, False), (97, False), (100, True), (104, True)]:
                saida = self.rodar("--status", entrada=self.claude("A", usado)).stdout
                self.assertEqual("(Z)" in re.sub(r"\x1b\[[0-9;]*m", "", saida), dorme, (mascote, usado))
        self.rodar("--status", entrada=self.claude("A", 100, renova=-10))
        saida = self.rodar("--status", entrada="{}").stdout
        self.assertNotIn("(Z)", re.sub(r"\x1b\[[0-9;]*m", "", saida))

    def test_entrada_malformada(self):
        janela = '{"rate_limits": {"five_hour": %s}}'
        for entrada in ["[]", "null", "lixo", '{"rate_limits": []}', '{"rate_limits": "x"}',
                        janela % '"x"', janela % '{"used_percentage": "\\u001b]0;x\\u0007"}',
                        janela % '{"used_percentage": NaN}', janela % '{"used_percentage": true}',
                        janela % '{"used_percentage": 1%s}' % ("0" * 400)]:
            with self.subTest(entrada=entrada[:70]):
                resposta = self.rodar("--status", entrada=entrada)
                self.assertEqual((resposta.returncode, resposta.stderr), (0, ""))
                self.assertIn("aguardando", resposta.stdout)
                self.assertEqual(self.rodar().stderr, "")

    def test_renovacao_invalida(self):
        for renova in ['"x"', "1e30", "NaN", "-5", "[]"]:
            with self.subTest(renova=renova):
                self.rodar("--status", entrada='{"session_id": ["a"], "rate_limits": {"five_hour": '
                           '{"used_percentage": 10, "resets_at": %s}}}' % renova)
                resposta = self.rodar()
                self.assertEqual((resposta.returncode, resposta.stderr), (0, ""))
                self.assertIn("90% livre", resposta.stdout)

    def test_cache_corrompido(self):
        for cache in ["", "[]", '{"limites": null}', '{"limites": {"five_hour": {"used_percentage": 5}}}',
                      '{"atualizado": 1, "limites": [], "sessoes": []}',
                      '{"atualizado": 1, "limites": {"five_hour": "x"}, "sessoes": 3}']:
            with self.subTest(cache=cache):
                (self.pasta / "cache.json").write_text(cache)
                resposta = self.rodar()
                self.assertEqual((resposta.returncode, resposta.stderr), (1, ""))
                self.assertIn("40% livre", self.rodar("--status", entrada=self.claude("A", 60)).stdout)

    def test_codex_malformado(self):
        self.codex("a", 70, idade=600)
        arquivo = self.pasta / "codex/sessions/2026/01/01/rollout-b.jsonl"
        modelo = ('{"timestamp": "2099-01-01T00:00:00Z", "payload": {"type": "token_count", '
                  '"rate_limits": {"primary": %s}}}\n')
        arquivo.write_text("".join(modelo % j for j in [
            '"x"', "[1]", '{"used_percent": "x"}', '{"used_percent": NaN}']))
        resposta = self.rodar()
        self.assertEqual((resposta.returncode, resposta.stderr), (0, ""))
        self.assertIn("30% livre", resposta.stdout)
        arquivo.write_text(modelo.replace("2099", "2026") %
                           '{"used_percent": 5, "window_minutes": 1e30, "resets_at": 1e30}')
        self.assertEqual(self.rodar().stderr, "")

    def test_cache_sem_permissao(self):
        self.env["USO_CACHE"] = "/dev/null/cache.json"
        resposta = self.rodar("--status", entrada=self.claude("A", 60))
        self.assertEqual((resposta.returncode, resposta.stderr), (0, ""))
        self.assertIn("40% livre", resposta.stdout)

    def test_expressoes(self):
        for mascote in ("cabeca", "corpo"):
            self.rodar("--mascote", mascote)
            rostos = [self.rodar("--status", entrada=self.claude("A", usado)).stdout.split("livre")[0]
                      .rsplit("5h", 1)[0] for usado in (0, 50, 80, 95, 100)]
            self.assertEqual(len(set(rostos)), 5)
        resposta = self.rodar("--expressoes")
        self.assertEqual((resposta.returncode, resposta.stderr), (0, ""))
        for nome in ("descolado", "tranquilo", "cansado", "preocupado", "desesperado", "dormindo"):
            self.assertIn(nome, resposta.stdout)

    def test_desenhos_alinhados(self):
        for mascote, altura in (("cabeca", 10), ("corpo", 14)):
            self.rodar("--mascote", mascote)
            with unittest.mock.patch.dict(os.environ, self.env):
                m = runpy.run_path(str(MODULO))
            for livre, capa in ((90, True), (90, False), (40, True), (10, False), (3, False), (0, True)):
                for passo in (None, *range(m["CAMINHO"] * 2)):
                    with self.subTest(mascote=mascote, livre=livre, passo=passo, capa=capa):
                        desenho = m["desenho_do_mascote"](livre, passo, capa)
                        self.assertEqual(len(desenho), altura if livre else 14)
                        self.assertEqual(len({len(linha) for linha in desenho}), 1)
                        letras = set("".join(desenho)) - {"."}
                        self.assertLessEqual(letras, set(m["CORES"]) | set(m["CELULAS"]))

    def test_poses_do_corpo(self):
        self.rodar("--mascote", "corpo")
        for usado, sentado in [(20, False), (49, False), (50, True), (97, True)]:
            linhas = self.rodar("--status", entrada=self.claude("A", usado)).stdout.splitlines()
            self.assertEqual(len(linhas), 7)
            # Sentado, ele fica mais baixo: a primeira linha é vazia.
            self.assertEqual(not re.sub(r"\x1b\[[0-9;]*m", "", linhas[0]).strip(), sentado, usado)

    def test_anda_enquanto_pensa(self):
        def largura(sessao, usado=10):
            saida = self.rodar("--status", entrada=self.claude(sessao, usado)).stdout
            linha = next(l for l in saida.splitlines() if "5h" in l)
            return re.sub(r"\x1b\[[0-9;]*m", "", linha).index("5h")
        parado, outra = largura("A"), largura("B")  # a capa sorteada muda a largura
        for args in ("--pensando", "--parou"):
            for entrada in ("", "[]", "{}", '{"session_id": "../.."}', '{"session_id": "A"}'):
                resposta = self.rodar(args, entrada=entrada)
                self.assertEqual((resposta.returncode, resposta.stdout, resposta.stderr), (0, "", ""))
            if args == "--pensando":
                self.assertGreater(largura("A"), parado)
                self.assertEqual(largura("B"), outra)  # outra sessão, parada
        self.assertEqual(largura("A"), parado)
        self.rodar("--pensando", entrada='{"session_id": "A"}')
        os.utime(self.pasta / "cache.ativas/A", (0, 0))  # marca esquecida
        self.assertEqual(largura("A"), parado)

    def test_caminhada_vai_e_volta(self):
        m = runpy.run_path(str(MODULO))
        for corpo in (True, False):
            for livre, capa in ((90, True), (90, False), (40, False), (10, False), (3, False)):
                quadros = [m["andando"](livre, passo, corpo, capa) for passo in range(40)]
                inicios = [min(len(l) - len(l.lstrip(".")) for l in q) for q in quadros]
                self.assertGreaterEqual(max(inicios) - min(inicios), m["CAMINHO"] - 4)
                self.assertGreater(len({"\n".join(q) for q in quadros}), 8)

    def test_caminhada_segue_a_expressao(self):
        m = runpy.run_path(str(MODULO))
        self.assertEqual(["descolado"] + [nome for _, nome, _ in m["EXPRESSOES"]],
                         list(m["ROSTOS_DE_LADO"]))
        for capa, diferentes in ((False, 4), (True, 4)):
            quadros = {livre: "\n".join(m["andando"](livre, 0, True, capa))
                       for livre in (100, 51, 50, 20, 5)}
            self.assertEqual(len(set(quadros.values())), diferentes)
            for livre, quadro in quadros.items():
                for letra in "au":  # óculos e capa só no easter egg, e com uso de sobra
                    self.assertEqual(letra in quadro, capa and livre > 50, (livre, capa))

    def test_capa_sorteada_por_sessao(self):
        m = runpy.run_path(str(MODULO))
        sorteada = m["sessao_de_capa"]
        sessoes = [str(uuid.UUID(int=i * 0x9E3779B97F4A7C15F39CC0605CEDC835 % 2**128)) for i in range(5000)]
        self.assertAlmostEqual(sum(map(sorteada, sessoes)) / 5000, 1 / m["CHANCE_DA_CAPA"], delta=0.03)
        for vazia in ("", None, []):
            self.assertFalse(sorteada(vazia))
        com, sem = next(filter(sorteada, sessoes)), next(s for s in sessoes if not sorteada(s))
        self.rodar("--mascote", "corpo")
        for sessao, capa in ((com, True), (sem, False)):
            for _ in range(2):  # não muda no meio da sessão
                rodape = self.rodar("--status", entrada=self.claude(sessao, 10)).stdout
                self.assertEqual("38;5;33" in rodape, capa)
            self.env["CLAUDE_CODE_SESSION_ID"] = sessao  # o mod combina com o rodapé
            ms = json.loads(self.rodar("--quadros").stdout)["ms"]
            self.assertEqual(ms, m["ROSTOS_DE_LADO"]["descolado" if capa else "tranquilo"][1])

    def test_quadros_do_mod(self):
        self.rodar("--mascote", "corpo")
        self.env["CLAUDE_CODE_SESSION_ID"] = "A"
        self.rodar("--status", entrada=self.claude("A", 60))
        self.rodar("--pensando", entrada='{"session_id": "A"}')
        dados = json.loads(self.rodar("--quadros").stdout)
        larguras = [cena["columns"] for cena in dados["scenes"]]
        self.assertEqual(larguras, sorted(larguras, reverse=True))
        for cena in dados["scenes"]:
            self.assertEqual(cena["rows"], 7)
            self.assertGreater(len(cena["frames"]), 30)
            self.assertEqual(len(cena["frames"]), len(set(cena["frames"])))
            self.assertEqual(set(cena["order"]), set(range(len(cena["frames"]))))
            self.assertTrue(0 < cena["loopStart"] < cena["loopEnd"] < len(cena["order"]))
            for quadro in cena["frames"]:
                self.assertEqual(len(base64.b64decode(quadro)), cena["columns"] * cena["rows"] * 12)
        # Com o mod mostrando o mascote, o rodapé fica só com as barras.
        self.assertEqual(len(self.rodar("--status", entrada=self.claude("A", 60)).stdout.splitlines()), 1)
        self.rodar("--parou", entrada='{"session_id": "A"}')
        # Ainda na comemoração; alguns segundos depois, ele volta ao rodapé.
        self.assertEqual(len(self.rodar("--status", entrada=self.claude("A", 60)).stdout.splitlines()), 1)
        fim = self.pasta / "cache.ativas/A.fim"
        cena = dados["scenes"][0]
        comemoracao = (len(cena["order"]) - cena["loopEnd"]) * dados["ms"] / 1000
        os.utime(fim, (time.time() - comemoracao + 0.3,) * 2)
        self.assertEqual(len(self.rodar("--status", entrada=self.claude("A", 60)).stdout.splitlines()), 1)
        os.utime(fim, (time.time() - comemoracao - 1,) * 2)
        self.assertEqual(len(self.rodar("--status", entrada=self.claude("A", 60)).stdout.splitlines()), 7)
        self.rodar("--parou", entrada='{"session_id": "A"}')
        self.assertEqual(list((self.pasta / "cache.ativas").iterdir()), [])
        self.rodar("--status", entrada=self.claude("A", 100))
        self.assertEqual(self.rodar("--quadros").stdout, "null\n")

    def test_pe_de_apoio_nao_desliza(self):
        m = runpy.run_path(str(MODULO))
        for i, (passo, no_ar) in enumerate(m["PE"]):
            seguinte, seguinte_no_ar = m["PE"][(i + 1) % 8]
            if not no_ar and not seguinte_no_ar:
                # O corpo avança uma coluna por quadro; o pé no chão compensa.
                self.assertEqual(seguinte, passo - 1)

    def test_cena_da_geladeira(self):
        m = runpy.run_path(str(MODULO))
        for nome in m["ROSTOS_DE_LADO"]:
            for percurso, sorteio in ((p, s) for p in (16, 8) for s in range(len(m["SORTEIOS"]))):
                quadros, inicio, fim = m["cena_da_geladeira"](nome, percurso, sorteio)
                self.assertTrue(0 < inicio < fim < len(quadros))
                self.assertEqual({(len(q), len(linha)) for q in quadros for linha in q},
                                 {(14, len(quadros[0][0]))})
                self.assertLessEqual({p for q in quadros for linha in q for p in linha},
                                     set(m["CORES"]) | {"."})
                # A cerveja só aparece depois que a resposta chega.
                for i, quadro in enumerate(quadros):
                    self.assertEqual("gVg" in "".join(quadro), i >= fim, (nome, i))

    def test_interrupcao_nao_espera_comemoracao(self):
        self.env["CLAUDE_CODE_SESSION_ID"] = "A"
        pasta = self.pasta / "cache.ativas"
        for evento, sobra in (("Interrupt", []), ("StopFailure", []), ("Stop", ["A.fim"])):
            self.rodar("--pensando", entrada='{"session_id": "A"}')
            self.rodar("--quadros")
            self.rodar("--parou", entrada=json.dumps({"session_id": "A", "hook_event_name": evento}))
            self.assertEqual([a.name for a in pasta.iterdir()], sobra)

    def test_limpa_marcas_esquecidas(self):
        pasta = self.pasta / "cache.ativas"
        pasta.mkdir()
        for nome, idade in (("velha", 90000), ("velha.mod", 90000), ("recente", 60)):
            (pasta / nome).touch()
            os.utime(pasta / nome, (time.time() - idade,) * 2)
        self.rodar("--pensando", entrada='{"session_id": "A"}')
        self.assertEqual({a.name for a in pasta.iterdir()}, {"A", "recente"})

    def test_sorteio_sem_repeticao(self):
        self.env["USO_CACHE"] = str(self.pasta / "outro.json")
        codigo = (f"import sys; sys.path.insert(0, {str(MODULO.parent)!r}); import penpen_zzz as p; "
                  "print(len(p.SORTEIOS), *(p.sortear() for _ in range(80)))")
        saida = subprocess.run([sys.executable, "-c", codigo], env=self.env, capture_output=True,
                               text=True, check=True).stdout
        total, *ordem = map(int, saida.split())
        self.assertEqual(set(ordem[:total]), set(range(total)))
        for i in range(0, len(ordem), total):  # cada rodada tem todos
            self.assertEqual(set(ordem[i:i + total]), set(range(total)))
        self.assertTrue(all(len(set(ordem[i:i + 4])) == 4 for i in range(len(ordem) - 3)))
        for estragado in ("", "[]", "{}", '{"recentes": 1, "faltam": 3}',
                          '{"recentes": [1], "faltam": [99]}', '{"ultimo": 1, "faltam": [2]}'):
            (self.pasta / "outro.sorteio").write_text(estragado)
            subprocess.run([sys.executable, "-c", codigo], env=self.env, capture_output=True, check=True)

    def test_cenas_guardadas(self):
        self.rodar("--status", entrada=self.claude("A", 60))
        m = runpy.run_path(str(MODULO))
        possiveis = {m["cenas_em_json"]("cansado", i) + "\n" for i in range(len(m["SORTEIOS"]))}
        self.assertEqual(len(possiveis), len(m["SORTEIOS"]))
        pasta = self.pasta / "cache.cenas"
        pasta.mkdir()
        for i in range(len(m["SORTEIOS"])):  # desenhos de outra versão do programa
            (pasta / f"cansado{i}-1.json").write_text("antigo")
        for _ in range(12):
            self.assertIn(self.rodar("--quadros").stdout, possiveis)
        self.assertFalse(list(pasta.glob("*-1.json")))
        for guardada in pasta.iterdir():  # um arquivo estragado é refeito
            guardada.write_bytes(b"lixo")
        self.assertIn(self.rodar("--quadros").stdout, possiveis)
        self.assertLessEqual(len(list(pasta.iterdir())), len(m["SORTEIOS"]))


if __name__ == "__main__":
    unittest.main()
