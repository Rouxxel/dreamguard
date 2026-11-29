"""Print the yam_sim decision string ('A' approve / 'B' block, one letter per reply) for
recorded Dream-1 fixtures, to paste into EXPECTED in tests/test_dream1_fixtures.py.

Usage:
    python scripts/pin_fixture_decisions.py                 # every fixture missing from EXPECTED
    python scripts/pin_fixture_decisions.py <session-id>    # one fixture

Blocks should come only from real joint-limit excursions; this script warns when a block
has any other cause, because pinning such a decision would hide a regression.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from dreamguard import Decision, SafetyGuard, load_builtin_profile
from dreamguard.events import read_session

FIXTURES_DIR = REPO_ROOT / "fixtures" / "dream1"
TEST_FILE = REPO_ROOT / "tests" / "test_dream1_fixtures.py"


def decisions_for(guard, path):
    letters = ""
    warnings = []
    for reply in read_session(path):
        if not reply.get("action"):
            continue
        state = reply["observation_state"]
        current = {"right": state["state.right_arm"], "left": state["state.left_arm"]}
        report = guard.inspect(reply["action"], current_joints=current)
        letters += "A" if report.decision is Decision.APPROVE else "B"
        if not report.approved and {f.check for f in report.violations} != {"joint_limit"}:
            warnings.append(
                f"  sequence {reply.get('sequence')}: blocked by "
                f"{sorted({f.check for f in report.violations})} (expected only joint_limit)"
            )
    return letters, warnings


def pinned_ids():
    ids = set()
    for line in TEST_FILE.read_text(encoding="utf-8").splitlines():
        stripped = line.strip().strip(",")
        if stripped.startswith('"20'):
            ids.add(stripped.split('"')[1])
    return ids


def main():
    try:
        from dreamguard.sim import SimKinematics
    except ImportError:
        print("warning: mujoco missing, FK-dependent checks will block; install '.[sim]'")
        return 1
    guard = SafetyGuard(load_builtin_profile("yam_sim"), forward_kinematics=SimKinematics())

    if len(sys.argv) > 1:
        candidates = [FIXTURES_DIR / f"{sys.argv[1]}.jsonl"]
    else:
        already = pinned_ids()
        candidates = sorted(p for p in FIXTURES_DIR.glob("*.jsonl") if p.stem not in already)
        if not candidates:
            print("every fixture is already pinned in EXPECTED")
            return 0

    for path in candidates:
        if not path.is_file():
            print(f"no such fixture: {path}")
            return 1
        letters, warnings = decisions_for(guard, path)
        print(f'    "{path.stem}": "{letters}",')
        for warning in warnings:
            print(f"  WARNING — review before pinning:\n{warning}")
    print("\nPaste the quoted lines into EXPECTED in tests/test_dream1_fixtures.py.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
