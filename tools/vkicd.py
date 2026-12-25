"""Part of Sentinel GC (see README.md). usage: options:  env: -"""



import glob
import os

ROOTS = '/opt/pw-browsers'
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)


def find():
    e = os.environ.get('SENTINEL_VK_ICD')
    if e:
        return e
    c = sorted(glob.glob(ROOTS + '/chromium*/chrome-linux*/vk_swiftshader_icd.json'))
    return c[-1] if c else None


def everywhere():
    ""
    return sorted(glob.glob(ROOTS + '/**/vk_swiftshader_icd.json', recursive=True))


if __name__ == '__main__':
    print(find() or 'no software Vulkan driver on this machine')
