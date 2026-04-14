"""End-to-end runtime test for the full Dungeon Master Shack lifecycle."""

import asyncio
import os
import shutil
import sys
import tempfile

# Add the project root to the path so we can import local packages
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from main import ShackRunConfig, run_dungeon_master_shack


async def test_runtime_main_flow():
    """Verify the full orchestration entrypoint works in demo mode."""
    print("Testing full runtime orchestration via main entrypoint...")

    workspace = tempfile.mkdtemp(prefix="dms_runtime_main_")
    output_root = os.path.join(workspace, "final_package")

    try:
        outcome = await run_dungeon_master_shack(
            ShackRunConfig(
                master_quest=(
                    "Build a complete autonomous software factory runtime with elections, "
                    "coding, sandbox testing, role shifts, and final assembly."
                ),
                mode="demo",
                output_root=output_root,
                silent_bard=True,
            )
        )

        assert outcome.quest_complete is True
        assert outcome.verified_count >= 4
        assert outcome.emergency_quest_id is None
        assert os.path.isdir(outcome.output_root)

        readme_path = os.path.join(outcome.output_root, "README.md")
        entrypoint_path = os.path.join(outcome.output_root, "main.py")
        artifacts_path = os.path.join(outcome.output_root, "verified_artifacts")

        assert os.path.exists(readme_path)
        assert os.path.exists(entrypoint_path)
        assert os.path.isdir(artifacts_path)

        with open(readme_path, "r", encoding="utf-8") as readme_file:
            readme_content = readme_file.read()
        with open(entrypoint_path, "r", encoding="utf-8") as entrypoint_file:
            entrypoint_content = entrypoint_file.read()

        assert "Quest Complete" in readme_content
        assert "def main()" in entrypoint_content
        assert "Quest Complete" in outcome.final_report
        print("✓ Main runtime orchestrates milestones 1-10 into a complete autonomous run")
        print("✓ Final assembly artifacts are written and ready as a runnable package")
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


def main():
    asyncio.run(test_runtime_main_flow())


if __name__ == "__main__":
    main()
