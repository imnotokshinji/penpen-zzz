import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

USO = Path(__file__).with_name("uso")


class TesteUso(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.env = {**os.environ, "USO_CACHE": str(self.pasta / "cache.json"),
                    "USO_CONFIG": str(self.pasta / "config/uso.json"),
                    "CODEX_HOME": str(self.pasta / "codex")}

    def rodar(self, *args, entrada=""):
        return subprocess.run([sys.executable, str(USO), *args], input=entrada,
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


if __name__ == "__main__":
    unittest.main()
