"""lzx.py: pure-Python LZX decoder with reference (delta) data, as used by XEX2 delta patches.

Port of the decoder Xenia runs for XEX patches (xenia-project/xenia master):
  src/xenia/cpu/lzx.cc            lzx_decompress (line 96), lzxdelta_apply_patch (line 148)
  third_party/mspack/lzxd.c       lzxd_init (284), lzxd_read_lens (143), lzxd_decompress (399)
  third_party/mspack/readbits.h   MSB-first bit buffer over 16-bit little-endian words
  third_party/mspack/readhuff.h   make_decode_table (line 78): canonical codes, incomplete tree = error

This module is self-contained with no external dependencies beyond Python stdlib.
"""

import struct

NUM_CHARS = 256
MIN_MATCH = 2
MAX_MATCH = 257
NUM_PRIMARY_LENGTHS = 7
NUM_SECONDARY_LENGTHS = 249
FRAME_SIZE = 0x8000
BLOCKTYPE_VERBATIM = 1
BLOCKTYPE_ALIGNED = 2
BLOCKTYPE_UNCOMPRESSED = 3
PRETREE_TABLEBITS = 6
MAINTREE_MAXSYMBOLS = NUM_CHARS + 290 * 8
LENGTH_MAXSYMBOLS = NUM_SECONDARY_LENGTHS + 1
ALIGNED_MAXSYMBOLS = 8
FAST_BITS = 12

# lzxd.c: position_slots[], extra_bits[], position_base[]
POSITION_SLOTS = (30, 32, 34, 36, 38, 42, 50, 66, 98, 162, 290)
EXTRA_BITS = (0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8,
              9, 9, 10, 10, 11, 11, 12, 12, 13, 13, 14, 14, 15, 15, 16, 16)
POSITION_BASE = (
    0, 1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384, 512,
    768, 1024, 1536, 2048, 3072, 4096, 6144, 8192, 12288, 16384, 24576, 32768,
    49152, 65536, 98304, 131072, 196608, 262144, 393216, 524288, 655360,
    786432, 917504, 1048576, 1179648, 1310720, 1441792, 1572864, 1703936,
    1835008, 1966080, 2097152, 2228224, 2359296, 2490368, 2621440, 2752512,
    2883584, 3014656, 3145728, 3276800, 3407872, 3538944, 3670016, 3801088,
    3932160, 4063232, 4194304, 4325376, 4456448, 4587520, 4718592, 4849664,
    4980736, 5111808, 5242880, 5373952, 5505024, 5636096, 5767168, 5898240,
    6029312, 6160384, 6291456, 6422528, 6553600, 6684672, 6815744, 6946816,
    7077888, 7208960, 7340032, 7471104, 7602176, 7733248, 7864320, 7995392,
    8126464, 8257536, 8388608, 8519680, 8650752, 8781824, 8912896, 9043968,
    9175040, 9306112, 9437184, 9568256, 9699328, 9830400, 9961472, 10092544,
    10223616, 10354688, 10485760, 10616832, 10747904, 10878976, 11010048,
    11141120, 11272192, 11403264, 11534336, 11665408, 11796480, 11927552,
    12058624, 12189696, 12320768, 12451840, 12582912, 12713984, 12845056,
    12976128, 13107200, 13238272, 13369344, 13500416, 13631488, 13762560,
    13893632, 14024704, 14155776, 14286848, 14417920, 14548992, 14680064,
    14811136, 14942208, 15073280, 15204352, 15335424, 15466496, 15597568,
    15728640, 15859712, 15990784, 16121856, 16252928, 16384000, 16515072,
    16646144, 16777216, 16908288, 17039360, 17170432, 17301504, 17432576,
    17563648, 17694720, 17825792, 17956864, 18087936, 18219008, 18350080,
    18481152, 18612224, 18743296, 18874368, 19005440, 19136512, 19267584,
    19398656, 19529728, 19660800, 19791872, 19922944, 20054016, 20185088,
    20316160, 20447232, 20578304, 20709376, 20840448, 20971520, 21102592,
    21233664, 21364736, 21495808, 21626880, 21757952, 21889024, 22020096,
    22151168, 22282240, 22413312, 22544384, 22675456, 22806528, 22937600,
    23068672, 23199744, 23330816, 23461888, 23592960, 23724032, 23855104,
    23986176, 24117248, 24248320, 24379392, 24510464, 24641536, 24772608,
    24903680, 25034752, 25165824, 25296896, 25427968, 25559040, 25690112,
    25821184, 25952256, 26083328, 26214400, 26345472, 26476544, 26607616,
    26738688, 26869760, 27000832, 27131904, 27262976, 27394048, 27525120,
    27656192, 27787264, 27918336, 28049408, 28180480, 28311552, 28442624,
    28573696, 28704768, 28835840, 28966912, 29097984, 29229056, 29360128,
    29491200, 29622272, 29753344, 29884416, 30015488, 30146560, 30277632,
    30408704, 30539776, 30670848, 30801920, 30932992, 31064064, 31195136,
    31326208, 31457280, 31588352, 31719424, 31850496, 31981568, 32112640,
    32243712, 32374784, 32505856, 32636928, 32768000, 32899072, 33030144,
    33161216, 33292288, 33423360)


class LzxError(Exception):
    pass


class _Bits:
    """mspack readbits.h, BITS_ORDER_MSB. bit_buffer is 32 bits; bits_left counts valid top bits.
    READ_BYTES takes two bytes b0 (at ptr) and b1 (ptr+1), little-endian word (b1<<8)|b0."""

    def __init__(self, data):
        self.data = data
        self.limit = len(data) + 2  # mspack fakes two zero bytes once at end of input
        self.ptr = 0
        self.buf = 0
        self.left = 0

    def _byte(self, i):
        if i >= self.limit:
            raise LzxError('input overrun at byte %d (length %d)' % (i, len(self.data)))
        return self.data[i] if i < len(self.data) else 0

    def _read_bytes(self):
        b0 = self._byte(self.ptr)
        b1 = self._byte(self.ptr + 1)
        self.ptr += 2
        self._inject((b1 << 8) | b0, 16)

    def _inject(self, v, n):
        self.buf |= v << (32 - n - self.left)
        self.left += n

    def ensure(self, n):
        while self.left < n:
            self._read_bytes()

    def peek(self, n):
        return self.buf >> (32 - n)

    def remove(self, n):
        self.buf = (self.buf << n) & 0xFFFFFFFF
        self.left -= n

    def read(self, n):
        if n == 0:
            return 0
        self.ensure(n)
        v = self.peek(n)
        self.remove(n)
        return v

    def read_raw_byte(self):
        b = self._byte(self.ptr)
        self.ptr += 1
        return b


class _Huff:
    """Canonical MSB-first Huffman code, built the way make_decode_table does. An incomplete code is
    an error there (returns 1), so it is an error here too."""

    def __init__(self, lengths, allow_empty=False):
        self.lengths = list(lengths)
        self.empty = not any(self.lengths)
        if self.empty:
            if not allow_empty:
                raise LzxError('empty Huffman tree')
            self.fast = [None] * (1 << FAST_BITS)
            self.slow = {}
            return
        kraft = 0
        count = [0] * 17
        for ln in self.lengths:
            if ln > 16:
                raise LzxError('code length %d > 16' % ln)
            if ln:
                count[ln] += 1
                kraft += 1 << (16 - ln)
        if kraft != 1 << 16:
            raise LzxError('incomplete or oversubscribed Huffman tree (kraft %d/65536)' % kraft)
        next_code = [0] * 17
        code = 0
        for bits in range(1, 17):
            code = (code + count[bits - 1]) << 1 if bits > 1 else 0
            next_code[bits] = code
        self.fast = [None] * (1 << FAST_BITS)
        self.slow = {}
        for sym, ln in enumerate(self.lengths):
            if not ln:
                continue
            c = next_code[ln]
            next_code[ln] += 1
            if ln <= FAST_BITS:
                shift = FAST_BITS - ln
                start = c << shift
                self.fast[start:start + (1 << shift)] = [(sym, ln)] * (1 << shift)
            else:
                self.slow[(ln, c)] = sym

    def decode(self, bits):
        bits.ensure(16)
        v = bits.peek(16)
        e = self.fast[v >> (16 - FAST_BITS)]
        if e is None:
            for ln in range(FAST_BITS + 1, 17):
                sym = self.slow.get((ln, v >> (16 - ln)))
                if sym is not None:
                    e = (sym, ln)
                    break
            if e is None:
                raise LzxError('invalid Huffman code')
        bits.remove(e[1])
        return e[0]


def _copy_fwd(w, dst, src, n):
    """Forward byte copy with the semantics of the C loop 'while (n--) *dst++ = *src++'."""
    if n <= 0:
        return
    if src >= dst:
        w[dst:dst + n] = w[src:src + n]
        return
    d = dst - src  # overlapping: copy in chunks no longer than the distance
    while n > 0:
        s = min(n, d)
        w[dst:dst + s] = w[src:src + s]
        dst += s
        src += s
        n -= s


class _Decoder:
    def __init__(self, src, window_size, dest_len, ref):
        window_bits = window_size.bit_length() - 1
        if window_size != 1 << window_bits or not (15 <= window_bits <= 21):
            raise LzxError('window size 0x%X not a regular LZX window (2^15..2^21)' % window_size)
        self.bits = _Bits(src)
        self.window_size = window_size
        self.window = bytearray(window_size)
        self.num_offsets = POSITION_SLOTS[window_bits - 15] << 3
        self.length = dest_len
        self.offset = 0          # bytes output so far
        self.frame = 0
        self.frame_posn = 0
        self.window_posn = 0
        self.ref_data_size = 0
        if ref is not None:
            # lzx.cc: zero the window and copy window_data to its end; ref_data_size = window_size
            pad = window_size - len(ref)
            if pad < 0:
                raise LzxError('reference data longer than window')
            self.window[pad:] = ref
            self.ref_data_size = window_size
        self.R0 = self.R1 = self.R2 = 1
        self.header_read = False
        self.block_type = 0
        self.block_remaining = 0
        self.block_length = 0
        self.intel_started = False
        self.intel_filesize = 0
        self.intel_curpos = 0
        self.MAINTREE_len = [0] * MAINTREE_MAXSYMBOLS
        self.LENGTH_len = [0] * LENGTH_MAXSYMBOLS
        self.ALIGNED_len = [0] * ALIGNED_MAXSYMBOLS
        self.PRETREE_len = [0] * 20
        self.length_empty = False
        self.maintree = None
        self.lengthtree = None
        self.alignedtree = None
        self.out = bytearray()

    # lzxd_read_lens
    def read_lens(self, lens, first, last):
        b = self.bits
        for x in range(20):
            self.PRETREE_len[x] = b.read(4)
        pre = _Huff(self.PRETREE_len)
        x = first
        while x < last:
            z = pre.decode(b)
            if z == 17:
                y = b.read(4) + 4
                for _ in range(y):
                    lens[x] = 0
                    x += 1
            elif z == 18:
                y = b.read(5) + 20
                for _ in range(y):
                    lens[x] = 0
                    x += 1
            elif z == 19:
                y = b.read(1) + 4
                z = pre.decode(b)
                z = lens[x] - z
                if z < 0:
                    z += 17
                for _ in range(y):
                    lens[x] = z
                    x += 1
            else:
                z = lens[x] - z
                if z < 0:
                    z += 17
                lens[x] = z
                x += 1
            if x > len(lens):
                raise LzxError('code length run past table end')

    def read_block_header(self):
        b = self.bits
        # realign if previous block was an odd-sized uncompressed block
        if self.block_type == BLOCKTYPE_UNCOMPRESSED and (self.block_length & 1):
            b.read_raw_byte()
        self.block_type = b.read(3)
        i = b.read(16)
        j = b.read(8)
        self.block_remaining = self.block_length = (i << 8) | j
        bt = self.block_type
        if bt == BLOCKTYPE_ALIGNED:
            for i in range(8):
                self.ALIGNED_len[i] = b.read(3)
            self.alignedtree = _Huff(self.ALIGNED_len)
            bt = BLOCKTYPE_VERBATIM  # rest of the aligned header is the verbatim header
        if bt == BLOCKTYPE_VERBATIM:
            self.read_lens(self.MAINTREE_len, 0, NUM_CHARS)
            self.read_lens(self.MAINTREE_len, NUM_CHARS, NUM_CHARS + self.num_offsets)
            self.maintree = _Huff(self.MAINTREE_len)
            if self.MAINTREE_len[0xE8] != 0:
                self.intel_started = True
            self.read_lens(self.LENGTH_len, 0, NUM_SECONDARY_LENGTHS)
            self.lengthtree = _Huff(self.LENGTH_len, allow_empty=True)
            self.length_empty = self.lengthtree.empty
        elif self.block_type == BLOCKTYPE_UNCOMPRESSED:
            self.intel_started = True
            # align to 16 bits: discard the rest of the current word, or one whole word if none is left
            if b.left == 0:
                b.ensure(16)
            b.left = 0
            b.buf = 0
            raw = bytes(b.read_raw_byte() for _ in range(12))
            self.R0 = int.from_bytes(raw[0:4], 'little')
            self.R1 = int.from_bytes(raw[4:8], 'little')
            self.R2 = int.from_bytes(raw[8:12], 'little')
        else:
            raise LzxError('bad block type %d' % self.block_type)

    def run_compressed(self, this_run, aligned):
        """Verbatim / aligned block body. Returns nothing; updates window_posn, R0..R2 and this_run."""
        b = self.bits
        w = self.window
        ws = self.window_size
        wp = self.window_posn
        R0, R1, R2 = self.R0, self.R1, self.R2
        while this_run > 0:
            me = self.maintree.decode(b)
            if me < NUM_CHARS:
                w[wp] = me
                wp += 1
                this_run -= 1
                continue
            me -= NUM_CHARS
            match_length = me & NUM_PRIMARY_LENGTHS
            if match_length == NUM_PRIMARY_LENGTHS:
                if self.length_empty:
                    raise LzxError('LENGTH symbol needed but tree is empty')
                match_length += self.lengthtree.decode(b)
            match_length += MIN_MATCH
            slot = me >> 3
            if slot == 0:
                match_offset = R0
            elif slot == 1:
                match_offset = R1
                R1 = R0
                R0 = match_offset
            elif slot == 2:
                match_offset = R2
                R2 = R0
                R0 = match_offset
            elif not aligned and slot == 3:
                match_offset = 1
                R2 = R1
                R1 = R0
                R0 = match_offset
            else:
                extra = 17 if slot >= 36 else EXTRA_BITS[slot]
                if aligned:
                    match_offset = POSITION_BASE[slot] - 2
                    if extra > 3:
                        extra -= 3
                        match_offset += b.read(extra) << 3
                        match_offset += self.alignedtree.decode(b)
                    elif extra == 3:
                        match_offset += self.alignedtree.decode(b)
                    elif extra > 0:
                        match_offset += b.read(extra)
                    else:
                        match_offset = 1
                else:
                    match_offset = POSITION_BASE[slot] - 2 + b.read(extra)
                R2 = R1
                R1 = R0
                R0 = match_offset
            if wp + match_length > ws:
                raise LzxError('match ran over window wrap')
            if match_offset > wp:
                if match_offset > self.offset and (match_offset - wp) > self.ref_data_size:
                    raise LzxError('match offset beyond LZX stream')
                j = match_offset - wp
                if j > ws:
                    raise LzxError('match offset beyond window boundaries')
                src = ws - j
                n = match_length
                if j < n:
                    _copy_fwd(w, wp, src, j)
                    _copy_fwd(w, wp + j, 0, n - j)
                else:
                    _copy_fwd(w, wp, src, n)
            else:
                _copy_fwd(w, wp, wp - match_offset, match_length)
            this_run -= match_length
            wp += match_length
        self.window_posn = wp
        self.R0, self.R1, self.R2 = R0, R1, R2
        return this_run

    def run_uncompressed(self, n):
        """Stored bytes straight from the input (the bit buffer is empty here, see read_block_header)."""
        b = self.bits
        start = b.ptr
        end = start + n
        if end > b.limit:
            raise LzxError('uncompressed block runs past end of input')
        raw = b.data[start:end]
        raw += bytes(n - len(raw))  # the two faked bytes past the end read as zero
        b.ptr = end
        wp = self.window_posn
        self.window[wp:wp + n] = raw
        self.window_posn = wp + n

    def decode_frame(self, out_bytes_left):
        b = self.bits
        if not self.header_read:
            # lzxd.c: one bit; if set, a 32-bit E8 file size follows (two 16-bit halves)
            i = 0
            j = 0
            if b.read(1):
                i = b.read(16)
                j = b.read(16)
            self.intel_filesize = (i << 16) | j
            self.header_read = True
        frame_size = FRAME_SIZE
        if self.length and (self.length - self.offset) < frame_size:
            frame_size = self.length - self.offset
        bytes_todo = self.frame_posn + frame_size - self.window_posn
        while bytes_todo > 0:
            if self.block_remaining == 0:
                self.read_block_header()
            this_run = min(self.block_remaining, bytes_todo)
            bytes_todo -= this_run
            self.block_remaining -= this_run
            if self.block_type == BLOCKTYPE_VERBATIM:
                this_run = self.run_compressed(this_run, aligned=False)
            elif self.block_type == BLOCKTYPE_ALIGNED:
                this_run = self.run_compressed(this_run, aligned=True)
            elif self.block_type == BLOCKTYPE_UNCOMPRESSED:
                self.run_uncompressed(this_run)
                this_run = 0
            else:
                raise LzxError('bad block type')
            if this_run < 0:
                if -this_run > self.block_remaining:
                    raise LzxError('overrun went past end of block')
                self.block_remaining -= -this_run
        if self.window_posn - self.frame_posn != frame_size:
            raise LzxError('decode beyond output frame limits')
        # re-align the input bitstream to 16 bits (lzxd.c: ENSURE_BITS(16) / REMOVE_BITS(left & 15))
        if b.left > 0:
            b.ensure(16)
        if b.left & 15:
            b.remove(b.left & 15)
        fp = self.frame_posn
        if self.intel_started and self.intel_filesize and self.frame <= 32768 and frame_size > 10:
            data = bytearray(self.window[fp:fp + frame_size])
            dataend = frame_size - 10
            curpos = self.intel_curpos
            filesize = self.intel_filesize
            k = 0
            while k < dataend:
                c = data[k]
                k += 1
                if c != 0xE8:
                    curpos += 1
                    continue
                abs_off = int.from_bytes(data[k:k + 4], 'little', signed=True)
                if -curpos <= abs_off < filesize:
                    rel_off = abs_off - curpos if abs_off >= 0 else abs_off + filesize
                    data[k:k + 4] = (rel_off & 0xFFFFFFFF).to_bytes(4, 'little')
                k += 4
                curpos += 5
            self.intel_curpos += frame_size
            out = data
        else:
            out = self.window[fp:fp + frame_size]
            if self.intel_filesize:
                self.intel_curpos += frame_size
        i = min(out_bytes_left, frame_size)
        self.out += out[:i]
        self.offset += i
        out_bytes_left -= i
        self.frame_posn += frame_size
        self.frame += 1
        if self.window_posn == self.window_size:
            self.window_posn = 0
        if self.frame_posn == self.window_size:
            self.frame_posn = 0
        return out_bytes_left

    def run(self):
        out_bytes = self.length
        if out_bytes == 0:
            return bytes()
        end_frame = out_bytes // FRAME_SIZE + 1
        while self.frame < end_frame:
            out_bytes = self.decode_frame(out_bytes)
        if out_bytes:
            raise LzxError('bytes left to output')
        return bytes(self.out)


def lzx_decompress(src, dest_len, window_size, ref=None):
    """Decode an LZX stream of dest_len output bytes. ref (bytes) pre-loads the window as Xenia's
    lzx_decompress does with window_data. Returns the decoded bytes (length dest_len)."""
    dec = _Decoder(bytes(src), window_size, dest_len, ref)
    out = dec.run()
    if len(out) != dest_len:
        raise LzxError('decoded %d bytes, expected %d' % (len(out), dest_len))
    return out


def lzxdelta_apply_patch(recs, dest, window_size):
    """lzx.cc lzxdelta_apply_patch. recs: the records (patch_len bytes); dest: bytearray, written in place.

    Record layout (xex2_delta_patch): old_addr be32, new_addr be32, uncompressed_len be16,
    compressed_len be16, patch_data. Advance is 12 + compressed_len for an LZX record (the
    struct is 16 bytes and cur_patch += compressed_len - 4), and 12 for fill (0) and copy (1)."""
    pos = 0
    n = len(recs)
    while pos < n:
        if pos + 12 > n:
            raise LzxError('truncated delta record at %d' % pos)
        old, new, ulen, clen = struct.unpack_from('>IIHH', recs, pos)
        if clen == 0 and ulen == 0 and new == 0 and old == 0:
            break  # terminator record
        if new + ulen > len(dest):
            raise LzxError('delta writes past the image: new 0x%X len 0x%X' % (new, ulen))
        if clen == 0:  # fill with zero
            dest[new:new + ulen] = bytes(ulen)
            pos += 12
        elif clen == 1:  # copy old -> new (memcpy; source snapshot taken first)
            if old + ulen > len(dest):
                raise LzxError('delta copy source past the image')
            dest[new:new + ulen] = bytes(dest[old:old + ulen])
            pos += 12
        else:  # LZX delta record, reference data = the old bytes at old_addr
            if old + ulen > len(dest):
                raise LzxError('delta reference past the image')
            ref = bytes(dest[old:old + ulen])
            out = lzx_decompress(recs[pos + 12:pos + 12 + clen], ulen, window_size, ref)
            dest[new:new + ulen] = out
            pos += 12 + clen