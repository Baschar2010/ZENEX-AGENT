"""Integration tests for ZENEX AGENT (OpenJarvis + OpenUltron unification)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ultron.core.ollama_host import normalize_ollama_host, ollama_host_from_env  # noqa: E402
from zenex import UPSTREAM_VERSIONS, __version__  # noqa: E402
from zenex.de_locale import NO_RE, STOP_RE, YES_RE, is_german  # noqa: E402
from zenex.dev_tools import (  # noqa: E402
    analyze_project,
    authorize_dir,
    create_task,
    delete_project_file,
    delete_task,
    is_command_destructive,
    list_tasks,
    read_project_file,
    run_dev_command,
    update_task,
    write_project_file,
)
from zenex.ram_guard import (  # noqa: E402
    apply_low_ram_defaults,
    can_load_local_model,
    measure_memory,
    release_unused_memory,
)
from zenex.windows_env import detect_windows_tools  # noqa: E402


class TestZenexIntegration(unittest.TestCase):
    def test_metadata_and_upstream_refs(self) -> None:
        self.assertEqual(__version__, "1.1.0")
        self.assertEqual(UPSTREAM_VERSIONS["openjarvis"]["license"], "Apache-2.0")
        self.assertEqual(UPSTREAM_VERSIONS["openultron"]["license"], "Apache-2.0")

    def test_ollama_host_normalization(self) -> None:
        self.assertEqual(normalize_ollama_host("127.0.0.1:11434"), "http://127.0.0.1:11434")
        self.assertEqual(normalize_ollama_host("http://localhost:11434/"), "http://localhost:11434")
        self.assertEqual(ollama_host_from_env("http://localhost:11434"), "http://localhost:11434")

    def test_ram_guard_and_defaults(self) -> None:
        apply_low_ram_defaults()
        self.assertEqual(os.environ.get("ULTRON_NUM_GPU"), "0")
        self.assertEqual(os.environ.get("ULTRON_NUM_CTX"), "4096")
        self.assertEqual(os.environ.get("ZENEX_MAX_CONCURRENT_INFERENCE"), "1")

        report = measure_memory(force=True)
        self.assertEqual(report.budget_mb, 8192)
        self.assertIn(report.status, ("ok", "warn", "critical"))

        # Huge model beyond budget must be refused automatically.
        ok, reason = can_load_local_model(estimated_model_mb=20000)
        self.assertFalse(ok)
        self.assertIn("RAM", reason)

        gc_info = release_unused_memory()
        self.assertIn("collected_objects", gc_info)

    def test_german_locale_detection_and_commands(self) -> None:
        self.assertTrue(is_german("Bitte prüfe das Projekt und zeige mir den Fehler."))
        self.assertTrue(is_german("Erstelle eine neue Datei"))
        self.assertFalse(is_german("Open Calculator and add twelve and thirty"))

        for phrase in ("ja", "ja, bitte", "klar", "yes", "go ahead", "haan"):
            self.assertRegex(phrase, YES_RE)
        for phrase in ("nein", "abbrechen", "stopp", "no", "cancel"):
            self.assertRegex(phrase, NO_RE)
        for phrase in ("stopp", "warte", "ruhe", "stop", "quiet"):
            self.assertRegex(phrase, STOP_RE)

    def test_windows_toolchain_detection(self) -> None:
        tools = detect_windows_tools(force=True)
        self.assertIn("python", tools)
        self.assertTrue(tools["python"]["available"])
        self.assertTrue(tools["powershell"]["available"])
        self.assertTrue(tools["git"]["available"])

    def test_dev_tools_and_safety_gates(self) -> None:
        with tempfile.TemporaryDirectory() as state_tmp, tempfile.TemporaryDirectory() as tmp:
            old_state = os.environ.get("ZENEX_STATE_DIR")
            os.environ["ZENEX_STATE_DIR"] = state_tmp
            try:
                root = authorize_dir(tmp)
                # Write & read
                write_res = write_project_file(root, "app.py", "print('hallo')\nAPI_KEY = 'sk-1234567890abcdef1234567890'\n")
                self.assertGreater(write_res["bytes_written"], 0)

                read_res = read_project_file(root, "app.py")
                self.assertIn("hallo", read_res["content"])
                # Secret must be redacted!
                self.assertNotIn("sk-1234567890abcdef1234567890", read_res["content"])

                # Path traversal must fail!
                with self.assertRaises(PermissionError):
                    read_project_file(root, "../outside.txt")

                # Project analysis
                analysis = analyze_project(root)
                self.assertEqual(analysis["file_count"], 1)
                self.assertEqual(analysis["languages"].get("Python"), 1)

                # Safe command executes
                cmd_ok = run_dev_command(root, "Write-Output 'ZENEX_OK'", shell="powershell", timeout=15)
                self.assertTrue(cmd_ok["executed"])
                self.assertEqual(cmd_ok["exit_code"], 0)
                self.assertIn("ZENEX_OK", cmd_ok["stdout"])

                # Destructive command requires approval
                self.assertTrue(is_command_destructive("rm -rf /tmp/foo"))
                self.assertTrue(is_command_destructive("git reset --hard HEAD~1"))
                cmd_blocked = run_dev_command(root, "rm -rf foo", shell="powershell", confirmed=False)
                self.assertFalse(cmd_blocked["executed"])
                self.assertTrue(cmd_blocked["requires_approval"])

                # Delete file requires approval
                del_blocked = delete_project_file(root, "app.py", confirmed=False)
                self.assertFalse(del_blocked["deleted"])
                self.assertTrue(del_blocked["requires_approval"])

                del_ok = delete_project_file(root, "app.py", confirmed=True)
                self.assertTrue(del_ok["deleted"])
            finally:
                if old_state is None:
                    os.environ.pop("ZENEX_STATE_DIR", None)
                else:
                    os.environ["ZENEX_STATE_DIR"] = old_state

    def test_persistent_task_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as state_tmp:
            old_state = os.environ.get("ZENEX_STATE_DIR")
            os.environ["ZENEX_STATE_DIR"] = state_tmp
            try:
                task = create_task("Integrationstest", steps=["Schritt 1", "Schritt 2"])
                tid = task["id"]
                self.assertEqual(task["status"], "pending")
                self.assertTrue(any(t["id"] == tid for t in list_tasks()))

                updated = update_task(
                    tid,
                    {"status": "in_progress", "notes": "Fortgesetzt nach Neustart"},
                )
                self.assertEqual(updated["status"], "in_progress")
                self.assertEqual(updated["notes"], "Fortgesetzt nach Neustart")
                self.assertTrue(delete_task(tid))
            finally:
                if old_state is None:
                    os.environ.pop("ZENEX_STATE_DIR", None)
                else:
                    os.environ["ZENEX_STATE_DIR"] = old_state


if __name__ == "__main__":
    unittest.main()
