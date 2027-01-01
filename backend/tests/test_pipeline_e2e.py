from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

# Configure isolated SQLite DB & storage BEFORE importing app modules
TMP_ROOT = Path(tempfile.mkdtemp(prefix="ec2rust_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(TMP_ROOT / 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(TMP_ROOT / "storage")
os.environ["LLM_PROVIDER"] = "mock"
os.environ["APP_ENV"] = "test"

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.file_utils import sanitize_filename  # noqa: E402
from app.main import app  # noqa: E402
from app.services.svd_parser import parse_svd_bytes  # noqa: E402


def test_sanitize_filename_blocks_traversal():
    assert sanitize_filename("../../etc/passwd.c") == "passwd.c"
    assert sanitize_filename("..\\..\\drivers\\uart$1.c") == "uart_1.c"


def test_sample_svd_xml_valid():
    svd_path = PROJECT_ROOT / "samples" / "STM32F401.svd"
    assert svd_path.exists()
    parsed = parse_svd_bytes(svd_path.read_bytes())
    assert parsed["device_name"] == "STM32F401"
    assert parsed["total_peripherals"] == 4
    names = {p["name"] for p in parsed["peripherals"]}
    assert {"GPIOA", "USART1", "SPI1", "TIM2"} == names


def test_full_e2e_migration_pipeline():
    with TestClient(app) as client:
        # 1. Health & tool detection
        health = client.get("/api/health")
        assert health.status_code == 200
        tools = client.get("/api/system/tools")
        assert tools.status_code == 200
        assert "tools" in tools.json()
        assert "c2rust" in tools.json()["tools"]

        # 2. Register, login, /me
        reg = client.post(
            "/api/auth/register",
            json={
                "username": "Test Researcher",
                "email": "researcher@example.com",
                "password": "StrongPassword123!",
                "institution": "Test Lab",
            },
        )
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        me = client.get("/api/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["email"] == "researcher@example.com"

        # 3. Create project
        proj = client.post(
            "/api/projects",
            headers=headers,
            json={"project_name": "STM32 UART Migration", "target_architecture": "ARM_CORTEX_M"},
        )
        assert proj.status_code == 201, proj.text
        project_id = proj.json()["project_id"]

        # 4. Upload sample C source & SVD
        uart_bytes = (PROJECT_ROOT / "samples" / "uart_driver.c").read_bytes()
        svd_bytes = (PROJECT_ROOT / "samples" / "STM32F401.svd").read_bytes()

        up_src = client.post(
            f"/api/projects/{project_id}/source",
            headers=headers,
            files={"file": ("uart_driver.c", uart_bytes, "text/plain")},
        )
        assert up_src.status_code == 201, up_src.text
        assert up_src.json()["unsafe_pointer_count"] > 0

        up_svd = client.post(
            f"/api/projects/{project_id}/svd",
            headers=headers,
            files={"file": ("STM32F401.svd", svd_bytes, "application/xml")},
        )
        assert up_svd.status_code == 201, up_svd.text
        assert up_svd.json()["validation_summary"]["total_peripherals"] == 4

        regs = client.get(f"/api/projects/{project_id}/registers", headers=headers)
        assert regs.status_code == 200
        assert regs.json()["total_registers"] >= 16

        # 5. Start migration (BackgroundTasks runs inline in TestClient)
        mig = client.post(f"/api/projects/{project_id}/migrate", headers=headers)
        assert mig.status_code == 202, mig.text
        job_id = mig.json()["job_id"]

        # Poll briefly if needed
        detail = None
        for _ in range(20):
            r = client.get(f"/api/migration/{job_id}", headers=headers)
            assert r.status_code == 200
            detail = r.json()
            if detail["status"] in {"COMPLETED", "FAILED"}:
                break
            time.sleep(0.1)

        assert detail is not None
        if detail["status"] != "COMPLETED":
            err_logs = client.get(f"/api/migration/{job_id}/logs?token={token}").text
            raise AssertionError(f"Expected COMPLETED, got {detail['status']}. Logs:\n{err_logs}")
        assert detail["c2rust_translation"] is not None
        assert detail["svd_mapping"]["mapped_registers_count"] > 0
        assert detail["llm_session"] is not None
        assert len(detail["repair_loops"]) >= 1
        assert detail["final_driver"] is not None
        assert "read_volatile" in detail["final_driver"]["code"]
        assert detail["verification"]["timing_available"] is False
        assert detail["verification"]["cycle_overhead_percent"] is None

        # 6. SSE log stream contains stage events
        sse_resp = client.get(f"/api/migration/{job_id}/logs?token={token}")
        assert sse_resp.status_code == 200
        assert "STAGE_1_C2RUST" in sse_resp.text
        assert "STAGE_6_VERIFY" in sse_resp.text
        assert "event: complete" in sse_resp.text

        # 7. Download generated Rust driver
        dl = client.get(f"/api/migration/{job_id}/download", headers=headers)
        assert dl.status_code == 200
        assert "#![no_std]" in dl.text

        # 8. Re-run verification
        verif = client.post(f"/api/migration/{job_id}/verify", headers=headers)
        assert verif.status_code == 200
        assert verif.json()["tests_total"] if "tests_total" in verif.json() else verif.json()["total_tests_count"] == 6

        # 9. Evaluation report
        rep = client.get(f"/api/reports/{job_id}", headers=headers)
        assert rep.status_code == 200
        rep_json = rep.json()
        assert rep_json["kpis"]["timing_available"] is False
        assert rep_json["kpis"]["cycle_overhead_percent"] is None
        assert len(rep_json["charts"]["unsafe_by_peripheral"]) == 4
        assert len(rep_json["charts"]["repair_convergence"]) >= 1

        # 10. Ownership guard: second user cannot access first user's project
        reg2 = client.post(
            "/api/auth/register",
            json={"username": "Other", "email": "other@example.com", "password": "OtherPassword123!"},
        )
        assert reg2.status_code == 201
        h2 = {"Authorization": f"Bearer {reg2.json()['access_token']}"}
        assert client.get(f"/api/projects/{project_id}", headers=h2).status_code == 403
        assert client.get(f"/api/reports/{job_id}", headers=h2).status_code == 403

        # 11. Delete project cascades cleanly
        assert client.delete(f"/api/projects/{project_id}", headers=headers).status_code == 204
        assert client.get(f"/api/projects/{project_id}", headers=headers).status_code == 404
