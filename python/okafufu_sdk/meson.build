destdir = 'okafufu_sdk'

python_sources = [
  'version.py', # Generated during +build target.
  'py.typed',   # For mypy
  '__init__.py',
  'client.py',
  'proto.py',
]

py3.install_sources(
  python_sources,
  pure: false,
  subdir: destdir,
  preserve_path: true
)
