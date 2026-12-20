# -*- coding: utf-8 -*-
"""python -m vct"""
import os
import sys

from . import force_utf8_console


def main(argv=None):
    force_utf8_console()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ('-h', '--help'):
        from .cli import main as cli_main
        return cli_main(argv)
    if argv and argv[0] in ('info', 'set', 'undo', 'batch', 'scan', '--version', 'version'):
        from .cli import main as cli_main
        return cli_main(argv)

    from .ui.app import App, make_root
    initial = None
    for arg in argv:
        if not arg.startswith('-') and os.path.isfile(arg):
            initial = arg
            break
    try:
        root = make_root()
    except Exception as exc:
        sys.stderr.write('图形界面启动失败：%s\n' % exc)
        return 1
    try:
        root.tk.call('tk', 'scaling', 1.25)
    except Exception:
        pass
    App(root, initial)
    root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
