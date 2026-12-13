import os
import struct
from typing import BinaryIO


class Referenced:
    def __init__(self):
        pass

    @classmethod
    def Dereference(cls, bp: "BinaryParser"):
        return bp.dereference(cls)

    def deserialize(self, bp: "BinaryParser", value: int):
        raise NotImplementedError()


class ChunkBlock:
    def __init__(self):
        self.chunk_fourcc = b"\x00\x00\x00\x00"
        self.chunk_version = 0


class BinaryParser:
    def __init__(self, handle: BinaryIO, order="<"):
        self.handle = handle
        self.order = order

        self.reference_table: list[Referenced] = []
        self.root_version, self.last_version = 0, 0

    def read_bytes(self, n: int):
        return self.handle.read(n)

    def read_fmt(self, fmt: str, ensure_list=False):
        fmt = self.order + fmt
        size = struct.calcsize(fmt)
        raw = self.read_bytes(size)
        data = struct.unpack(fmt, raw)

        if not ensure_list and len(data) == 1:
            return data[0]

        return list(data)

    def dereference(self, cls: type[Referenced]) -> Referenced | None:
        raw = self.read_fmt("I")

        # MSB    Reference mask guide     LSB
        # AB111111 11111111 11111122 22222222
        # MMVVVVVV VVVVVVVV VVVVVVVV VVVVVVVV
        # 32:30 Reference Mode (AB)
        # 30:00 Reference Value
        # 30:10 Reference Index 1
        # 10:00 Reference Index 2

        # When the mode is set to 0, no additional logic is required.
        # Value refers to the presence or number of elements of a given class.

        # Before deserializing a class, we must append its reference to the array.

        # The game engine splits the index into 2 for its flexible 2D array,
        # but the indices of successive elements are always incremental.

        # When the mode is non 0, we return a reference to the already deserialize class at the specified index.
        # Mode 2 (0b10) sets the new value to 1 / truthy, the others set it to the next consecutive integer.
        # Known game formats use mode 3 (0b11), leaving 1 (0b01) unused but identical in behavior.

        # The use of bitfields cannot be confirmed at present without knowing what happens in little-endian files.
        # Unless strongly optimized by the compiler, the developers likely performed manual extraction, like here.

        mode = raw >> 30
        value = raw & 0x3FFFFFFF

        match mode, value:
            case 0, 0:
                instance = cls()  # Todo: cls() or None????

            case 0, _:
                instance = cls()
                self.reference_table.append(instance)
                instance.deserialize(bp=self, value=value)

            case 2, _:
                instance = self.reference_table[value]

            case _, _:
                new_value = self.read_fmt("I")
                instance = self.reference_table[value][:new_value]

        return instance

    def read_version_chunk(self, block: ChunkBlock, synced=False):
        fourcc = self.read_bytes(4)
        version = self.read_fmt("I")

        if self.order == ">":
            fourcc = fourcc[::-1]

        block.chunk_fourcc  = fourcc
        block.chunk_version = version

        if self.root_version == 0:
            self.root_version = version

        else:
            self.last_version = version

        if synced:
            assert self.root_version == self.last_version  # TODO: Proper error


class NuAlignedBuffer(bytearray, Referenced):
    def __init__(self):
        super().__init__()

    def deserialize(self, bp: BinaryParser, value: int):
        # NuAlignedBuffer might be the only
        # vector-like type that is read all at once.

        self[:] = bp.read_bytes(value)


class NuInfoBlock(ChunkBlock):
    def __init__(self):
        super().__init__()

        self.username = NuAlignedBuffer()
        self.timedate = NuAlignedBuffer()

    def deserialize(self, bp: BinaryParser):
        bp.read_version_chunk(self, synced=False)

        self.username = NuAlignedBuffer.Dereference(bp=bp)
        self.timedate = NuAlignedBuffer.Dereference(bp=bp)


class NuNameTableBlock(ChunkBlock):
    def __init__(self):
        super().__init__()

        self.buffer = NuAlignedBuffer()

    def deserialize(self, bp: BinaryParser):
        bp.read_version_chunk(self, synced=True)

        self.buffer = NuAlignedBuffer.Dereference(bp=bp)


class NuVector(list, Referenced):
    _element_type_: str | type = None

    @classmethod
    def __class_getitem__(cls, element_type: str | type):
        if isinstance(element_type, type) and issubclass(element_type, Referenced):
            raise TypeError(f"Referenced type {element_type.__name__} cannot be vectorized")

        name = element_type if isinstance(element_type, str) else element_type.__name__
        return type(f"NuVector[{name}]", (cls,), {"_element_type_": element_type})

    def deserialize(self, bp: BinaryParser, value: int):
        element_type = self._element_type_

        if isinstance(element_type, str):
            self[:] = bp.read_fmt(f"{value}{element_type}", ensure_list=True)

        else:
            for _ in range(value):
                instance = element_type()
                instance.deserialize(bp=bp)
                self.append(instance)


class NuTextureHeader:
    def __init__(self):
        pass

    def deserialize(self, bp: BinaryParser):
        bp.read_bytes(16)
        bp.read_fmt("I")
        bp.read_fmt("I")

        if bp.last_version < 4:
            bp.read_bytes(4)

        bp.read_fmt("I")

        if bp.last_version < 4:
            bp.read_bytes(4)
            bp.read_bytes(1)

        bp.read_fmt("?")
        bp.read_fmt("?")
        bp.read_fmt("?")
        bp.read_fmt("?")

        bp.read_fmt("I")
        bp.read_fmt("I")

        if bp.last_version < 4:
            bp.read_bytes(4)
            bp.read_bytes(4)

        bp.read_fmt("I")
        bp.read_fmt("I")

        if bp.last_version < 2:
            a = False

        else:
            a = bp.read_fmt("?")

        if bp.last_version < 3:
            b = 0

        else:
            b = bp.read_fmt("I")


class NuTextureAuxData:
    def __init__(self):
        self.a = 0

    def deserialize(self, bp: BinaryParser):
        self.a = bp.read_fmt("I")


class NuTexHdrBlock(Referenced, ChunkBlock):
    def __init__(self):
        super().__init__()

        self.indices   = NuVector[int]()
        self.headers   = NuVector[NuTextureHeader]()
        self.auxiliary = NuVector[NuTextureAuxData]()

    def deserialize(self, bp: BinaryParser, value: int):
        bp.read_version_chunk(self, synced=False)

        self.indices   = NuVector["I"].Dereference(bp=bp)
        self.headers   = NuVector[NuTextureHeader].Dereference(bp=bp)
        self.auxiliary = NuVector[NuTextureAuxData].Dereference(bp=bp)


class NuSceneBlock(Referenced, ChunkBlock):
    def __init__(self):
        super().__init__()

        self.info_block = NuInfoBlock()
        self.ntbl_block = NuNameTableBlock()
        self.txgh_block: None | NuTexHdrBlock = None

    def deserialize(self, bp: BinaryParser, value: int):
        bp.read_version_chunk(self, synced=False)

        self.info_block.deserialize(bp)
        self.ntbl_block.deserialize(bp)

        self.txgh_block = NuTexHdrBlock.Dereference(bp=bp)


def read_nuscene(filepath: str):
    with open(filepath, "rb") as handle:
        bp = BinaryParser(handle, order=">")

        if bp.handle.read(4) in [b"NU20", b"02UN"]:
            print("Leftover older format, TEMP")
            return None

        bp.handle.seek(0)

        dds_offset = bp.read_fmt("I")

        root_obj = NuSceneBlock.Dereference(bp=bp)

        print(root_obj.info_block.username, root_obj.info_block.timedate)

        return root_obj



if __name__ == "__main__":
    for game_folder in [
        r"C:\Program Files (x86)\Steam\steamapps\common\Lego Indiana Jones 2\Extract",
        r"C:\Program Files (x86)\Steam\steamapps\common\LEGO Harry Potter\Extract",
        r"C:\Program Files (x86)\Steam\steamapps\common\LEGO Harry Potter\Extract Wii"
    ]:
        for root, _, files in os.walk(game_folder):
            for file in files:
                ext = os.path.splitext(file)[1].upper()

                if ext not in [".GSC", ".GHG"]:
                    continue

                filepath = os.path.join(root, file)

                print(filepath)

                nuscene = read_nuscene(filepath)

                print()
