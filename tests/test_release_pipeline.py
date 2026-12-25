"""Tests du pipeline de release Windows et des SBOM SPDX/CycloneDX."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import sbom
from tests.commun import ROOT

_HORODATAGE = "2026-01-02T03:04:05Z"
_PAQUETS = [
    sbom.Paquet("PySide6", "6.12.1", ["b" * 64]),
    sbom.Paquet("anyio", "4.16.0", ["a" * 64, "c" * 64]),
]


class TestSbom(unittest.TestCase):
    def test_cyclonedx_deterministe(self):
        bom1 = sbom.cyclonedx(_PAQUETS, version="0.0.5", horodatage=_HORODATAGE)
        bom2 = sbom.cyclonedx(list(reversed(_PAQUETS)), version="0.0.5", horodatage=_HORODATAGE)
        self.assertEqual(bom1, bom2)
        self.assertEqual(bom1["bomFormat"], "CycloneDX")
        self.assertEqual(bom1["specVersion"], "1.5")
        self.assertEqual([c["name"] for c in bom1["components"]], ["anyio", "pyside6"])
        self.assertEqual(bom1["metadata"]["timestamp"], _HORODATAGE)
        self.assertTrue(bom1["serialNumber"].startswith("urn:uuid:"))
        anyio = bom1["components"][0]
        self.assertEqual(
            [h["content"] for h in anyio["hashes"]],
            ["a" * 64, "c" * 64],
        )
        self.assertEqual(anyio["purl"], "pkg:pypi/anyio@4.16.0")

    def test_spdx_23_deterministe_et_complet(self):
        doc1 = sbom.spdx(_PAQUETS, version="0.0.5", horodatage=_HORODATAGE)
        doc2 = sbom.spdx(list(reversed(_PAQUETS)), version="0.0.5", horodatage=_HORODATAGE)
        self.assertEqual(doc1, doc2)
        self.assertEqual(doc1["spdxVersion"], "SPDX-2.3")
        self.assertEqual(doc1["dataLicense"], "CC0-1.0")
        self.assertEqual(doc1["SPDXID"], "SPDXRef-DOCUMENT")
        self.assertEqual(doc1["creationInfo"]["created"], _HORODATAGE)
        self.assertIn("Sigma", doc1["name"])
        self.assertIn("/sbom/spdx/0.0.5/", doc1["documentNamespace"])
        self.assertEqual(len(doc1["packages"]), 3)
        noms = [p["name"] for p in doc1["packages"]]
        self.assertEqual(noms, ["Sigma", "anyio", "pyside6"])
        sigma = doc1["packages"][0]
        self.assertEqual(sigma["SPDXID"], "SPDXRef-Package-sigma")
        self.assertEqual(sigma["versionInfo"], "0.0.5")
        anyio = doc1["packages"][1]
        self.assertEqual(anyio["versionInfo"], "4.16.0")
        self.assertEqual(
            anyio["checksums"],
            [
                {"algorithm": "SHA256", "checksumValue": "a" * 64},
                {"algorithm": "SHA256", "checksumValue": "c" * 64},
            ],
        )
        self.assertEqual(
            anyio["externalRefs"][0]["referenceLocator"],
            "pkg:pypi/anyio@4.16.0",
        )
        types = {(r["spdxElementId"], r["relationshipType"]) for r in doc1["relationships"]}
        self.assertIn(("SPDXRef-DOCUMENT", "DESCRIBES"), types)
        self.assertIn(("SPDXRef-Package-sigma", "DEPENDS_ON"), types)
        ids = [p["SPDXID"] for p in doc1["packages"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_cli_spdx_ecrit_un_json_valide(self):
        with tempfile.TemporaryDirectory() as tmp:
            sortie = Path(tmp) / "Sigma.spdx.json"
            resultat = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "sbom.py"),
                    "--spdx",
                    str(sortie),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "SOURCE_DATE_EPOCH": "1767225600",
                    "PYTHONIOENCODING": "utf-8",
                },
                timeout=60,
            )
            self.assertEqual(resultat.returncode, 0, resultat.stderr)
            contenu = json.loads(sortie.read_text(encoding="utf-8"))
            self.assertEqual(contenu["spdxVersion"], "SPDX-2.3")
            self.assertEqual(contenu["creationInfo"]["created"], "2026-01-01T00:00:00Z")
            self.assertGreater(len(contenu["packages"]), 10)

    def test_cli_spdx_alias_stdout(self):
        resultat = subprocess.run(
            [sys.executable, str(ROOT / "sbom.py"), "--spdx-json"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "SOURCE_DATE_EPOCH": "1767225600",
                "PYTHONIOENCODING": "utf-8",
            },
            timeout=60,
        )
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(json.loads(resultat.stdout)["spdxVersion"], "SPDX-2.3")


class TestPipelineRelease(unittest.TestCase):
    def test_build_exe_reproductible_signe_et_hashing(self):
        script = (ROOT / "build_exe.ps1").read_text(encoding="utf-8")
        for attendu in (
            "SOURCE_DATE_EPOCH",
            "PYTHONHASHSEED",
            "[switch]$Repro",
            "[switch]$RequireSign",
            "Get-FileHash",
            "Set-AuthenticodeSignature",
            "SHA256",
            ".sha256",
            "build-manifest.json",
            "Get-Command python",
        ):
            self.assertIn(attendu, script)

    def test_build_setup_signe_et_hashing(self):
        script = (ROOT / "build_setup.ps1").read_text(encoding="utf-8")
        for attendu in (
            "[switch]$RequireSign",
            "Set-AuthenticodeSignature",
            "Get-FileHash",
            ".sha256",
            "installateur.cs",
        ):
            self.assertIn(attendu, script)

    def test_installateur_verifie_sha256(self):
        source = (ROOT / "installateur.cs").read_text(encoding="utf-8")
        for attendu in (
            "SHA256SUMS",
            "SIGMA_SETUP_SHA256",
            "SHA256.Create",
            "ComputeSha256",
            "VerifyHash",
            "ne correspond pas à l'empreinte SHA-256",
        ):
            self.assertIn(attendu, source)

    def test_installer_verifie_archive_source(self):
        script = (ROOT / "installer.ps1").read_text(encoding="utf-8")
        for attendu in (
            "$Commit =",
            "$ArchiveSha256 =",
            "$DefaultSourceSha256",
            "archive/$ref.zip",
            "Checksum mismatch for source archive",
            "Get-FileHash -LiteralPath $zipPath",
        ):
            self.assertIn(attendu, script)
        self.assertNotIn("refs/heads/$Branch.zip", script)

    def test_workflows_ci_et_release(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("build_exe.ps1", ci)
        self.assertIn("build_setup.ps1", ci)
        self.assertIn("sbom.py --cyclonedx", ci)
        self.assertIn("sbom.py --spdx", ci)
        self.assertIn("Get-FileHash", ci)
        self.assertIn("SHA256SUMS", ci)
        self.assertIn("sbom.py --cyclonedx", release)
        self.assertIn("sbom.py --spdx", release)
        self.assertIn("Get-FileHash", release)
        self.assertIn("RequireSign", release)
        self.assertIn("-Repro", release)
        self.assertIn("Get-AuthenticodeSignature", release)
        self.assertIn("SIGMA_SIGNING_PFX_BASE64", release)
        self.assertIn("actions/upload-artifact@v4", release)
        self.assertIn("gh release upload", release)

    def test_versions_coherentes_et_detecte_un_ecart(self):
        import verifier_version

        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            for nom in ("config.py", "README.md", "SECURITY.md"):
                (racine / nom).write_text(
                    (ROOT / nom).read_text(encoding="utf-8"), encoding="utf-8"
                )
            version = verifier_version.version_source(racine)
            dist = racine / "dist"
            dist.mkdir()
            manifeste = dist / "build-manifest.json"
            manifeste.write_text(json.dumps({"version": version}), encoding="utf-8")
            self.assertEqual(verifier_version.verifier(racine), [])
            manifeste.write_text(json.dumps({"version": "0.0.0"}), encoding="utf-8")
            erreurs = verifier_version.verifier(racine)
            self.assertTrue(any("build-manifest.json" in e for e in erreurs))
            manifeste.write_text(json.dumps({"version": version}), encoding="utf-8")
            security = racine / "SECURITY.md"
            security.write_text(
                security.read_text(encoding="utf-8").replace(version, "0.0.0"),
                encoding="utf-8",
            )
            erreurs = verifier_version.verifier(racine)
            self.assertTrue(any("SECURITY.md" in e for e in erreurs))

    def test_release_verifie_la_coherence_des_versions(self):
        release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("verifier_version.py", release)

    def test_audit_dependances_complet_avec_hashes(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("pip-audit==", ci)
        self.assertIn("python -m pip_audit -r requirements.lock", ci)
        self.assertIn("--require-hashes", ci)
        self.assertIn("--strict", ci)
        self.assertNotIn("--no-deps", ci)
        lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
        lignes = lock.splitlines()
        for i, ligne in enumerate(lignes):
            if re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9A-Za-z.+-]+ *", ligne):
                self.assertTrue(ligne.rstrip().endswith("\\"), f"ligne {i + 1} : hash non rattache")
                self.assertTrue(lignes[i + 1].lstrip().startswith("--hash=sha256:"), i + 1)

    def test_coverage_configure_et_seuil_ci(self):
        coveragerc = (ROOT / ".coveragerc").read_text(encoding="utf-8")
        for motif in (
            "tests/*",
            "tests_*.py",
            "shibokensupport*",
            "*/shibokensupport/*",
            "pyscript",
            "signature_bootstrap.py",
            "evals/*",
            "llama/*",
            "archive/*",
            "build/*",
            "dist/*",
        ):
            self.assertIn(motif, coveragerc, motif)
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("coverage==", ci)
        self.assertIn("-m coverage run", ci)
        self.assertIn("-m coverage report", ci)
        self.assertIn("--show-missing", ci)
        self.assertIn("--fail-under=65", ci)


if __name__ == "__main__":
    unittest.main()
