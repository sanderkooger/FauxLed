"""A git repository in a temporary directory, for the tests of what works with commits."""

import os
import subprocess
from collections.abc import Mapping
from pathlib import Path

# Whoever runs the tests may have hooks, a signing key or another name for the first branch.
ALONE = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Somebody",
    "GIT_AUTHOR_EMAIL": "somebody@example.org",
    "GIT_COMMITTER_NAME": "Somebody",
    "GIT_COMMITTER_EMAIL": "somebody@example.org",
}


def without_git(environment: Mapping[str, str]) -> dict[str, str]:
    """Return an environment that names no repository, as it does while a hook runs the tests."""
    return {name: value for name, value in environment.items() if not name.startswith("GIT_")}


class Repository:
    """A repository that knows nothing of the real one, nor of its remote."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir(parents=True, exist_ok=True)
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *command: str) -> str:
        done = subprocess.run(
            ["git", *command],
            cwd=self.path,
            env={**without_git(os.environ), **ALONE},
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.strip()

    def commit(self, message: str) -> str:
        """Commit all changes, or none, and return the short number of the commit."""
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "--message", message)
        return self.git("rev-parse", "--short", "HEAD")
