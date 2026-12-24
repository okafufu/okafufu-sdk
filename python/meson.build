project(
  'okafufu_sdk',
  'c', 'cpp',
  version: '0.0',
  license: 'Private',
  meson_version: '>= 0.64',
  default_options: [
    'buildtype=debugoptimized',
    'c_std=c17',
    'cpp_std=c++17',
  ],
)

py_mod = import('python')
py3 = py_mod.find_installation()
py3_dep = py3.dependency()

subdir('okafufu_sdk')
