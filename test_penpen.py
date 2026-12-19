import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

PENPEN = Path(__file__).with_name("penpen")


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
                      .rsplit("5h", 1)[0] for usado in (0, 25, 50, 80, 95, 100)]
            self.assertEqual(len(set(rostos)), 6)
        resposta = self.rodar("--expressoes")
        self.assertEqual((resposta.returncode, resposta.stderr), (0, ""))
        for nome in ("feliz", "tranquilo", "cansado", "preocupado", "desesperado", "dormindo"):
            self.assertIn(nome, resposta.stdout)

    def test_desenhos_alinhados(self):
        uso = runpy.run_path(str(PENPEN))
        base = uso["ROSTO"]
        for desenho in (uso["CABECA"], uso["CORPO"], uso["DORMINDO"]):
            self.assertEqual((len({len(linha) for linha in desenho}), len(desenho) % 2), (1, 0))
            for letra in set("".join(desenho)) - {"."}:
                self.assertTrue(letra in uso["CORES"] or letra in uso["CELULAS"], letra)
        for _, nome, linhas in uso["EXPRESSOES"]:
            for i, linha in linhas.items():
                self.assertEqual(len(linha), len(base[i]), nome)
                self.assertLessEqual(set(linha) - {"."}, set(uso["CORES"]), nome)


if __name__ == "__main__":
    unittest.main()
