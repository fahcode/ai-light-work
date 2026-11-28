"""Install a complete, versioned set of Python modules for the CLI."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

# Each release is immutable. A small launcher selects it only after every module
# has been written, so concurrent sessions cannot observe a mixed installation.
MODULES = (
    'lw.py', 'lw_commands.py', 'lw_git.py', 'lw_record.py', 'lw_analysis.py',
    'lw_state.py', 'lw_hooks.py', 'lw_install.py', 'lw_report.py',
)


def install_release():
    source = Path(__file__).resolve().parent
    home = Path.home() / '.light-work'
    releases = home / 'releases'
    payload = {name: (source / name).read_bytes() for name in MODULES}
    digest = hashlib.sha256()
    for name, content in payload.items():
        digest.update(name.encode('utf-8') + b'\0' + content + b'\0')
    version = digest.hexdigest()
    target = releases / version
    releases.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        temporary = Path(tempfile.mkdtemp(prefix='.install-', dir=str(releases)))
        try:
            for name, content in payload.items():
                (temporary / name).write_bytes(content)
            try:
                os.replace(str(temporary), str(target))
            except OSError:
                # Another session may have published the same immutable version.
                if not target.is_dir():
                    raise
        finally:
            if temporary.exists():
                shutil.rmtree(str(temporary))
    if not target.is_dir() or any(not (target / name).is_file() or
                                   (target / name).read_bytes() != content
                                   for name, content in payload.items()):
        raise RuntimeError('Installed module set is incomplete or corrupted')
    launcher = ("#!/usr/bin/env python3\n"
                "import sys\nfrom pathlib import Path\n"
                "sys.path.insert(0, str(Path(__file__).resolve().parent / 'releases' / %r))\n"
                "from lw_commands import main\nmain()\n" % version).encode('utf-8')
    entry = home / 'lw.py'
    if entry.exists() and entry.read_bytes() == launcher:
        return
    fd, name = tempfile.mkstemp(prefix='.launcher-', suffix='.tmp', dir=str(home))
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(launcher)
        os.chmod(name, 0o755)
        os.replace(name, str(entry))
    finally:
        if os.path.exists(name):
            os.unlink(name)
