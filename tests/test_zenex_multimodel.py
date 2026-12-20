"""Comprehensive tests for ZENEX AGENT v1.1 Hugging Face multi-model & shared memory."""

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

from zenex import __version__  # noqa: E402
from zenex.hardware_detect import _classify_tier, detect_hardware  # noqa: E402
from zenex.hf_manager import (  # noqa: E402
    check_license_status,
    download_catalog_model,
    evaluate_model_fit,
    list_catalog,
    list_installed_models,
    recommend_models_for_hardware,
    register_existing_gguf,
    remove_installed_model,
)
from zenex.multi_model import (  # noqa: E402
    _STATE,
    get_orchestrator_state,
    handoff_task,
    infer_role_from_prompt,
    record_model_failure,
    resume_task,
    select_model,
)
from zenex.ram_guard import measure_memory  # noqa: E402
from zenex.shared_memory import (  # noqa: E402
    build_handoff_prompt,
    get_memory,
    init_memory,
    update_memory,
)


class TestZenexMultiModel(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_state = os.environ.get("ZENEX_STATE_DIR")
        self._old_models = os.environ.get("ZENEX_MODELS_DIR")
        os.environ["ZENEX_STATE_DIR"] = self._tmp.name
        os.environ["ZENEX_MODELS_DIR"] = str(Path(self._tmp.name) / "gguf")
        _STATE.update(
            active_model="",
            active_role="",
            active_task_id="",
            loaded_at=0.0,
            switch_count=0,
            failures=[],
            cooldowns={},
            history=[],
        )

    def tearDown(self) -> None:
        if self._old_state is None:
            os.environ.pop("ZENEX_STATE_DIR", None)
        else:
            os.environ["ZENEX_STATE_DIR"] = self._old_state
        if self._old_models is None:
            os.environ.pop("ZENEX_MODELS_DIR", None)
        else:
            os.environ["ZENEX_MODELS_DIR"] = self._old_models
        self._tmp.cleanup()

    def test_version_and_hardware_tiering(self) -> None:
        self.assertEqual(__version__, "1.1.0")
        hw = detect_hardware(force=True)
        self.assertGreater(hw.ram_total_mb, 0)
        self.assertIn(hw.architecture, ("x64", "ARM64", "unknown"))
        self.assertIn(hw.tier, ("ultra_low", "low", "mid", "high"))

        # Explicit tier classification checks
        self.assertEqual(_classify_tier(4096, 20.0, False, [])[0], "ultra_low")
        self.assertEqual(_classify_tier(8192, 20.0, False, [])[0], "low")
        self.assertEqual(_classify_tier(16384, 50.0, False, [{"name": "AMD Radeon", "vram_mb": 512}])[0], "mid")
        self.assertEqual(_classify_tier(32768, 100.0, True, [{"name": "NVIDIA RTX 4070", "vram_mb": 12000}])[0], "high")
        # Low disk forces ultra_low
        self.assertEqual(_classify_tier(32768, 1.5, False, [])[0], "ultra_low")

    def test_license_and_oversized_model_rejection(self) -> None:
        self.assertTrue(check_license_status("apache-2.0")["allowed"])
        self.assertTrue(check_license_status("mit")["allowed"])
        self.assertFalse(check_license_status("")["allowed"])
        self.assertFalse(check_license_status("proprietary-paid")["allowed"])

        rec = recommend_models_for_hardware()
        self.assertIn("recommended_by_role", rec)
        catalog = list_catalog(include_incompatible=True)
        self.assertGreaterEqual(len(catalog), 4)

        # Oversized model must be rejected before download
        huge = {"id": "huge-70b", "ram_mb": 42000, "disk_mb": 40000, "license": "apache-2.0"}
        fit = evaluate_model_fit(huge)
        self.assertFalse(fit["compatible"])
        self.assertTrue(fit["reasons"])

    def test_reuse_existing_gguf_and_delete(self) -> None:
        gguf_dir = Path(os.environ["ZENEX_MODELS_DIR"])
        gguf_dir.mkdir(parents=True, exist_ok=True)
        fake_path = gguf_dir / "qwen2.5-0.5b-instruct-q4_k_m.gguf"
        fake_path.write_bytes(b"G" * (2 * 1024 * 1024))  # 2 MB stub file

        res = download_catalog_model("qwen2.5-0.5b-instruct-q4_k_m", background=False)
        self.assertEqual(res["state"], "already_installed")
        installed = list_installed_models()
        self.assertEqual(len(installed), 1)
        self.assertTrue(remove_installed_model("qwen2.5-0.5b-instruct-q4_k_m"))
        self.assertEqual(len(list_installed_models()), 0)

    def test_full_multimodel_handoff_crash_recovery_and_persistence(self) -> None:
        # Register 3 lightweight local models (planner A, coder B, tester C)
        gguf_dir = Path(os.environ["ZENEX_MODELS_DIR"])
        gguf_dir.mkdir(parents=True, exist_ok=True)
        for mid, name, roles, ram_mb in (
            ("model-a-planner", "Model A Planner", ["planning", "review"], 1200),
            ("model-b-coder", "Model B Coder", ["coding", "android", "web"], 1800),
            ("model-c-tester", "Model C Tester", ["testing", "review"], 1400),
        ):
            p = gguf_dir / f"{mid}.gguf"
            p.write_bytes(b"X" * (1024 * 1024))
            register_existing_gguf(str(p), mid, display_name=name, license_name="apache-2.0", roles=roles, ram_mb=ram_mb)

        # 1. Task starts with Model A (planning)
        task_id = "android-app-01"
        init_memory(
            task_id,
            original_goal="Android-Notiz-App erstellen und testen",
            project_dir=r"C:\Projects\NotizApp",
            open_tasks=["Analyse", "UI bauen", "Tests schreiben", "Gesamtprüfung"],
        )
        sel_a = select_model(prompt="Bitte plane und analysiere die Android-Architektur", task_id=task_id)
        self.assertEqual(sel_a["selected_model"], "model-a-planner")
        # Calling again for same role must NOT switch unnecessarily
        sel_a2 = select_model(role="planning", task_id=task_id)
        self.assertFalse(sel_a2["switched"])
        self.assertEqual(sel_a2["selected_model"], "model-a-planner")

        update_memory(
            task_id,
            {
                "active_model": sel_a["selected_model"],
                "active_role": "planning",
                "progress_pct": 25,
                "steps_done": ["Projektstruktur analysiert", "Arbeitsplan erstellt"],
                "analyzed_files": ["settings.gradle.kts", "app/build.gradle.kts"],
                "project_structure": {"modules": ["app"], "language": "Kotlin"},
                "decisions": ["Jetpack Compose + Room DB verwenden"],
                "open_tasks": ["UI bauen", "Tests schreiben", "Gesamtprüfung"],
                "next_steps": ["MainActivity.kt und NoteListScreen.kt implementieren"],
            },
        )

        # 2. Automatic handoff to Model B (coding/android)
        ho_b = handoff_task(
            task_id,
            to_role="android",
            reason="Planung fertig — Implementierung an Coder-Modell übergeben",
            summary="Compose + Room festgelegt.",
        )
        self.assertEqual(ho_b["from_model"], "model-a-planner")
        self.assertEqual(ho_b["to_model"], "model-b-coder")
        # 3. Verify Model B receives COMPLETE state from Model A
        prompt_b = ho_b["handoff_prompt"]
        self.assertIn("Android-Notiz-App erstellen und testen", prompt_b)
        self.assertIn("settings.gradle.kts", prompt_b)
        self.assertIn("Jetpack Compose + Room DB verwenden", prompt_b)
        self.assertIn("MainActivity.kt", prompt_b)

        # 4. Model B continues and updates created/modified files
        update_memory(
            task_id,
            {
                "progress_pct": 65,
                "steps_done": ["NoteListScreen.kt erstellt"],
                "created_files": ["app/src/main/java/NoteListScreen.kt"],
                "modified_files": ["app/src/main/java/MainActivity.kt"],
                "open_tasks": ["Tests schreiben", "Gesamtprüfung"],
                "next_steps": ["Unit-Tests ausführen und Fehler beheben"],
            },
        )

        # 5. Simulate Model B crash -> progress MUST survive & auto-failover happens!
        fail = record_model_failure("model-b-coder", "OutOfMemory / Process exited", task_id=task_id, auto_failover=True)
        self.assertTrue(fail["recorded"])
        self.assertIsNotNone(fail["failover"])
        self.assertNotEqual(fail["failover"]["to_model"], "model-b-coder")

        # 6. Model C takes over testing & verification and sees EVERYTHING
        ho_c = handoff_task(task_id, to_role="testing", reason="Tests und Fehlerbehebung", to_model="model-c-tester")
        update_memory(
            task_id,
            {
                "progress_pct": 100,
                "status": "completed",
                "steps_done": ["Tests grün", "Gesamtergebnis geprüft"],
                "tests_run": ["gradlew testDebugUnitTest: PASSED"],
                "open_tasks": [],
                "next_steps": [],
            },
        )
        # Re-read from disk (persistence check)
        persisted = get_memory(task_id)
        self.assertEqual(persisted["progress_pct"], 100)
        self.assertEqual(len(persisted["handoffs"]), 3)
        self.assertIn("app/src/main/java/NoteListScreen.kt", persisted["created_files"])
        self.assertIn("gradlew testDebugUnitTest: PASSED", persisted["tests_run"])
        self.assertTrue(any("OutOfMemory" in e for e in persisted["errors"]))

        # Resume builds a valid context without losing state
        resumed = resume_task(task_id)
        self.assertIn("NoteListScreen.kt", resumed["handoff_prompt"])
        self.assertEqual(infer_role_from_prompt("Bitte teste und debugge den Crash"), "testing")
        self.assertEqual(infer_role_from_prompt("Erstelle eine React Website"), "web")

        # 7. RAM budget stays strictly under 8 GB
        mem = measure_memory(force=True)
        self.assertLessEqual(mem.total_process_rss_mb, mem.budget_mb)
        self.assertGreaterEqual(get_orchestrator_state()["switch_count"], 2)


if __name__ == "__main__":
    unittest.main()
