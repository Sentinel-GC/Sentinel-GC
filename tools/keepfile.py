"""Part of Sentinel GC (see README.md). usage: options:  env: -"""




import io
import os


class keep(io.StringIO):
    written = kept = 0

    def __init__(self, path):
        super().__init__()
        self.path = path

    def close(self):
        if self.closed:
            return
        text = self.getvalue()
        try:
            with open(self.path, encoding='utf-8', newline='') as f:
                same = f.read() == text
        except (OSError, UnicodeDecodeError):
            same = False
        if same:
            keep.kept += 1
        else:
            tmp = self.path + '.tmp'
            with open(tmp, 'w', encoding='utf-8', newline='') as f:
                f.write(text)
            os.replace(tmp, self.path)
            keep.written += 1
        super().close()

    def __exit__(self, *a):
        self.close()
        return False


if __name__ == '__main__':
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__ + '\n(a library: used by tools/recomp.py; no command line)')
    print(__doc__ + '\n(a library: used by tools/recomp.py; no command line)'); sys.exit(2)
