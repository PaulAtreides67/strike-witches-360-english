"""xexbuild.py: rebuild a XEX2 from a target header and a loaded image.

  python xexbuild.py <target_header.bin> <image.bin> <out.xex>
  build_xex(target_header, image) -> bytes   (header + image)

The output uses the format xsdk's elf2xex writes and the user's console boots (elf2xex.py build_xex,
optional header 0x3FF): encryption NONE (0), compression BASIC (1), ONE block {data_size = len(image),
zero_size = 0}. The file-format-info struct is written in place at its existing optional-header
offset (>IHHII = 16, 0, 1, len(image), 0); the rest of the old struct is zeroed. No other header
field moves or changes except:
  - the page-descriptor digests (the chain is recomputed over the new image, counts/info kept),
  - the security info image digest at sec+0x114 (digest of block 0, covering the first descriptor),
  - the informational header digest at sec+0x164 (elf2xex's formula, as xexverify checks it).
The RSA signature is left as it was (the RGH console does not check it).

This module is self-contained with no external dependencies beyond Python stdlib.
"""

import hashlib
import struct

from lib.xexcommon import COMP_BASIC, ENC_NONE, IMAGE_FLAG_PAGE_SIZE_4KB, OPT_FILE_FORMAT_INFO, Xex2, be32


def build_xex(target_header, image):
    target_header = bytes(target_header)
    image = bytes(image)
    hsize = be32(target_header, 8)
    h = bytearray(target_header[:hsize])
    if len(h) != hsize:
        raise ValueError('target header shorter than its header_size field')
    x = Xex2(bytes(h))
    s = x.security_offset
    sec = x.security(bytes(h))
    ps = 0x1000 if sec['image_flags'] & IMAGE_FLAG_PAGE_SIZE_4KB else 0x10000
    descs = x.page_descriptors(bytes(h))
    total = sum(pc for pc, _, _, _ in descs) * ps
    if len(image) != total:
        raise ValueError('image is %d bytes; the descriptors cover %d' % (len(image), total))
    if len(image) != sec['image_size']:
        raise ValueError('image is %d bytes; image_size field is %d' % (len(image), sec['image_size']))

    # 1. file format info (basic compression, no encryption, one block)
    off = x.opt(OPT_FILE_FORMAT_INFO)
    old_size = be32(h, off)
    if old_size < 16:
        raise ValueError('old file format info too small')
    h[off:off + old_size] = bytes(old_size)
    struct.pack_into('>IHHII', h, off, 16, ENC_NONE, COMP_BASIC, len(image), 0)

    # 2. page-descriptor digest chain (elf2xex page_descriptors): block i = its pages, then its own
    #    descriptor; descriptor i stores the digest of block i+1; the last one stores zero.
    offsets = []
    o = 0
    for pc, _, _, _ in descs:
        offsets.append(o)
        o += pc * ps
    nxt = bytes(20)
    for i in reversed(range(len(descs))):
        pc, info, _, _ = descs[i]
        raw = struct.pack('>I', (pc << 4) | info) + nxt
        h[s + 0x184 + 24 * i:s + 0x184 + 24 * i + 24] = raw
        nxt = hashlib.sha1(image[offsets[i]:offsets[i] + pc * ps] + raw).digest()
    # nxt is now the digest of block 0: the security info image digest
    h[s + 0x114:s + 0x128] = nxt

    # 3. informational header digest (elf2xex build_xex: sha1(header[sec+0x17C:] + header[:sec+8]))
    h[s + 0x164:s + 0x178] = hashlib.sha1(bytes(h[s + 0x17C:]) + bytes(h[:s + 8])).digest()
    return bytes(h) + image


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    hdr = open(argv[0], 'rb').read()
    img = open(argv[1], 'rb').read()
    out = build_xex(hdr, img)
    with open(argv[2], 'wb') as f:
        f.write(out)
    print('wrote %s (%d bytes: header %d + image %d)' % (argv[2], len(out), be32(hdr, 8), len(img)))
    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main(sys.argv[1:]))