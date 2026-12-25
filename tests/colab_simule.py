"""Fausse machine Colab : execute pour de vrai le code envoye, avec un faux modele."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import colab_sigma

SECRET_QUESTION = "Mon code secret est AZERTY-42"
SECRET_REPONSE = "Bonjour depuis Colab, AZERTY-42."


class ColabSimule:
    def __enter__(self):
        self.codes: list[str] = []
        self.sorties: list[str] = []
        self.recu_par_le_modele = ""
        self.alterer = None
        simule = self

        class Modele(BaseHTTPRequestHandler):
            def do_POST(self):
                taille = int(self.headers["Content-Length"])
                simule.recu_par_le_modele = self.rfile.read(taille).decode("utf-8")
                self.send_response(200)
                self.end_headers()
                for mot in SECRET_REPONSE.split(" "):
                    delta = mot if SECRET_REPONSE.startswith(mot) else " " + mot
                    ligne = json.dumps({"choices": [{"delta": {"content": delta}}]})
                    self.wfile.write(f"data: {ligne}\n\n".encode())
                self.wfile.write(b"data: [DONE]\n\n")

            def log_message(self, *args):
                return None

        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.dossier = base / "content"
        self.dossier.mkdir()
        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Modele)
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()
        self.patchs = [
            mock.patch.object(colab_sigma, "DOSSIER_APP", base),
            mock.patch.object(colab_sigma, "PORT_LLAMA", self.serveur.server_address[1]),
            mock.patch.object(colab_sigma, "connecte", return_value=True),
            mock.patch.object(colab_sigma, "session_prete", return_value=True),
            mock.patch.object(colab_sigma, "executer", side_effect=self.executer),
        ]
        for patch in self.patchs:
            patch.start()
        return self

    def executer(self, code, timeout=200):
        self.codes.append(code)
        local = code.replace("/content/sigma", self.dossier.as_posix())
        sortie = subprocess.run(
            [sys.executable, "-c", local], capture_output=True, text=True, timeout=60, check=True
        ).stdout
        if self.alterer and sortie.startswith("SIGMA_FLUX:"):
            flux = json.loads(sortie[len("SIGMA_FLUX:") :])
            if flux.get("fini"):
                sortie = "SIGMA_FLUX:" + json.dumps(self.alterer(flux))
        self.sorties.append(sortie)
        return {"stdout": sortie}

    def disque(self) -> str:
        return "".join(
            p.read_text(encoding="utf-8", errors="replace")
            for p in self.dossier.iterdir()
            if p.name != "cle_x25519"
        )

    def __exit__(self, *args):
        for patch in reversed(self.patchs):
            patch.stop()
        self.serveur.shutdown()
        self.serveur.server_close()
        self.tmp.cleanup()
