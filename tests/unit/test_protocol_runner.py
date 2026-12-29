"""The hardware test cases, run against the firmware simulator. No hardware.

These prove that the runner and its checks work, including that they can fail.
They are not hardware evidence.
"""
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "hardware"))

import protocol_cases                                              # noqa: E402
import run_protocol_tests as runner                                # noqa: E402
from tools.hostproto import sim                                    # noqa: E402

PLAN = ROOT / "docs" / "validation" / "stage7_hardware_test_plan.md"

SIMULATABLE = {"TC-PROTO-016", "TC-PROTO-018", "TC-PROTO-019", "TC-PROTO-023", "TC-PROTO-026",
               "HW-7-02", "HW-7-03", "HW-7-04", "HW-7-05", "HW-7-09"}
BOARD_ONLY = {"TC-PROTO-015", "TC-PROTO-017", "TC-PROTO-042", "HW-7-01", "HW-7-06",
              "HW-7-07", "HW-7-08", "HW-7-10"}


@pytest.fixture(scope="module")
def sim_exe(tmp_path_factory):
    return sim.build(ROOT, tmp_path_factory.mktemp("sim"))


def results_by_id(exe, only=None):
    with runner.SimBench(exe) as bench:
        return {r["id"]: r for r in runner.run_cases(bench, protocol_cases.select(only=only))}


def test_registry_covers_every_pending_test():
    ids = [c.id for c in protocol_cases.CASES]
    assert len(ids) == len(set(ids))
    assert set(ids) == SIMULATABLE | BOARD_ONLY
    for case in protocol_cases.CASES:
        assert case.equipment in ("nucleo", "analyzer", "servo"), case.id
        assert case.requirements and case.stimulus and case.expected, case.id


def test_selection_by_equipment():
    nucleo = protocol_cases.select(equipment={"nucleo"})
    assert nucleo and all(c.equipment == "nucleo" for c in nucleo)
    assert {c.id for c in protocol_cases.select(equipment={"analyzer"})} == {
        "TC-PROTO-015", "TC-PROTO-017", "TC-PROTO-042", "HW-7-10"}


def test_simulated_cases_pass_and_board_cases_are_not_run(sim_exe):
    results = results_by_id(sim_exe)
    for case_id in SIMULATABLE:
        assert results[case_id]["verdict"] == "SIM-PASS", results[case_id]
    for case_id in BOARD_ONLY:
        assert results[case_id]["verdict"] == "NOT RUN", results[case_id]
    # A simulated run must never produce a verdict that reads as hardware evidence.
    assert not [r for r in results.values() if r["verdict"] in ("PASS", "FAIL")]


MUTATIONS = [
    ("firmware/drivers/uart.c", "            uart_error_count++;\n", "", "HW-7-02"),
    ("firmware/drivers/ring_buffer.c", "dropped + 1U", "dropped", "HW-7-03"),
    ("firmware/drivers/parser.c",
     "< parser->timeout_ms) {", "< parser->timeout_ms || now_ms != 0U) {", "TC-PROTO-026"),
    ("firmware/drivers/dispatcher.c", "context->max_angle = DISPATCHER_ANGLE_LIMIT;",
     "context->max_angle = 170U;", "TC-PROTO-016"),
    ("firmware/drivers/parser.c", "if (parser->received_crc != parser->calculated_crc) {",
     "if (0) {", "TC-PROTO-019"),
]


@pytest.mark.parametrize("source,old,new,case_id", MUTATIONS)
def test_a_defective_firmware_fails_its_case(tmp_path, source, old, new, case_id):
    tree = tmp_path / "tree"
    shutil.copytree(ROOT / "firmware", tree / "firmware")
    shutil.copytree(ROOT / "tests" / "hardware" / "sim", tree / "tests" / "hardware" / "sim")
    path = tree / source
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1
    path.write_text(text.replace(old, new), encoding="utf-8")

    results = results_by_id(sim.build(tree, tmp_path), only={case_id})

    assert results[case_id]["verdict"] == "SIM-FAIL", results[case_id]


def test_report_of_a_simulated_run_says_so(sim_exe, tmp_path):
    assert runner.main(["--sim", "--out", str(tmp_path)]) == 0
    report = next(tmp_path.rglob("report.md")).read_text(encoding="utf-8")
    assert "SIMULATION" in report and "not hardware evidence" in report
    assert not re.search(r"\*\*(PASS|FAIL)\*\*", report)


def test_exit_code_reflects_failure():
    assert runner.exit_code([{"verdict": "SIM-PASS"}, {"verdict": "NOT RUN"}], simulated=True) == 0
    assert runner.exit_code([{"verdict": "SIM-FAIL"}], simulated=True) == 1
    assert runner.exit_code([{"verdict": "PASS"}, {"verdict": "NOT RUN"}], simulated=False) == 2
    assert runner.exit_code([{"verdict": "INCONCLUSIVE"}], simulated=False) == 2
    assert runner.exit_code([{"verdict": "PASS"}], simulated=False) == 0
    assert runner.exit_code([], simulated=False) == 2


def test_test_plan_table_matches_the_registry():
    assert protocol_cases.markdown_table() in PLAN.read_text(encoding="utf-8").replace("\r\n", "\n")
