import os
import struct
from typing import BinaryIO, Generic, TypeVar


ElementT = TypeVar("ElementT")
ReferencedT = TypeVar("ReferencedT", bound="Referenced")


class Referenced:
    def __init__(self):
        super().__init__()
        self._reference_value_ = 0

    def __bool__(self):
        return bool(self._reference_value_)

    @classmethod
    def Dereference(cls: type[ReferencedT], bp: "BinaryParser") -> ReferencedT:
        return bp.dereference(cls)

    def deserialize(self, bp: "BinaryParser"):
        raise NotImplementedError()


class ChunkBlock:
    def __init__(self):
        self.chunk_fourcc = " " * 4
        self.chunk_version = 0

    def __repr__(self):
        return f"<{self.__class__.__name__} {self.chunk_fourcc} version {self.chunk_version}>"

class BinaryParser:
    def __init__(self, handle: BinaryIO, order="<"):
        self.handle = handle
        self.order = order

        self.nuscene: NuSceneBlock | None = None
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

    def dereference(self, cls: type[ReferencedT]) -> ReferencedT:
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
                instance._reference_value_ = value
                self.reference_table.append(instance)
                instance.deserialize(bp=self)

            case 2, _:
                instance = self.reference_table[value]

            case _, _:
                new_value = self.read_fmt("I")
                instance = self.reference_table[value]

                # if new_value != 1:
                #       # TODO: [:new_value]??

        return instance

    def read_version_chunk(self, block: ChunkBlock):
        fourcc = self.read_bytes(4)
        version = self.read_fmt("I")

        if self.order == ">":
            fourcc = fourcc[::-1]

        block.chunk_fourcc  = fourcc.decode()
        block.chunk_version = version

        if self.root_version == 0:
            self.root_version = version

        else:
            self.last_version = version


class NuAlignedBuffer(Referenced, bytearray):
    def __init__(self):
        super().__init__()

    def deserialize(self, bp: BinaryParser):
        reference_value = self._reference_value_

        # NuAlignedBuffer might be the only
        # vector-like type that is read all at once.

        self[:] = bp.read_bytes(reference_value)


class NuConvInfoSceneBlock(ChunkBlock):
    def __init__(self):
        super().__init__()

        self.username = NuAlignedBuffer()
        self.timedate = NuAlignedBuffer()

    def deserialize(self, bp: BinaryParser):
        bp.read_version_chunk(self)

        self.username = NuAlignedBuffer.Dereference(bp=bp)
        self.timedate = NuAlignedBuffer.Dereference(bp=bp)


class NuNameTableSceneBlock(ChunkBlock):
    def __init__(self):
        super().__init__()

        self.buffer = NuAlignedBuffer()

    def deserialize(self, bp: BinaryParser):
        bp.read_version_chunk(self)

        self.buffer = NuAlignedBuffer.Dereference(bp=bp)

    def get_string(self, offset: int):
        return self.buffer[offset:].split(b"\x00", 1)[0].decode()


class NuVector(Referenced, list[ElementT], Generic[ElementT]):
    _element_type_: str | type | None = None

    def __init__(self):
        super().__init__()

    def __repr__(self):
        temp = (f"with {len(self)} element" +
                "s") if len(self) != 1 else ""

        return f"<{self.__class__.__name__} {temp}>"

    @classmethod
    def __class_getitem__(cls, element_type: str | type[ElementT]) -> "type[NuVector[ElementT]]":
        if isinstance(element_type, type) and issubclass(element_type, Referenced):
            raise TypeError(f"Referenced type {element_type.__name__} cannot be vectorized")

        name = element_type if isinstance(element_type, str) else getattr(element_type, "__name__", str(element_type))
        return type(f"NuVector[{name}]", (cls,), {"_element_type_": element_type})

    def deserialize(self, bp: BinaryParser):
        element_type    = self._element_type_
        reference_value = self._reference_value_

        if isinstance(element_type, str):
            self[:] = [bp.read_fmt(element_type, ensure_list=True)
                       for _ in range(reference_value)]

        else:
            for _ in range(reference_value):
                instance = element_type()
                instance.deserialize(bp=bp)
                self.append(instance)


class NuTexGenHdr:
    def __init__(self):
        self.texture_val = b"\x00" * 16
        self.width = 0
        self.height = 0
        self.unused_ref_count = 0
        self.texture_id = 0
        self.unused_remap_id = 0
        self.unused_is_streaming = False
        self.is_cubemap = False
        self.is_from_scene = False
        self.is_composite_cubemap = False
        self.is_volume_texture = False
        self.image_format = 0
        self.number_mipmap = 0
        self.unused_data_size = 0
        self.unused_pitch = 0
        self.texture_version = 0
        self.depth = 0
        self.is_shared_texture = False
        self.flags = 0

    def deserialize(self, bp: BinaryParser):
        self.texture_val = bp.read_bytes(16)
        self.width, self.height = bp.read_fmt("II")

        if bp.last_version < 4:
            self.unused_ref_count = bp.read_fmt("I")

        self.texture_id = bp.read_fmt("I")

        if bp.last_version < 4:
            self.unused_remap_id = bp.read_fmt("I")
            self.unused_is_streaming = bp.read_fmt("b") > 0

        self.is_cubemap = bp.read_fmt("b") > 0
        self.is_from_scene = bp.read_fmt("b") > 0
        self.is_composite_cubemap = bp.read_fmt("b") > 0
        self.is_volume_texture = bp.read_fmt("b") > 0

        # TODO: The devs did a signed comparison for bools...
        # Maybe this changes for future game titles......

        # All of them are 0-1 anyway

        self.image_format = bp.read_fmt("I")
        self.number_mipmap = bp.read_fmt("I")

        if bp.last_version < 4:
            self.unused_data_size = bp.read_fmt("I")
            self.unused_pitch = bp.read_fmt("I")

        self.texture_version = bp.read_fmt("I")
        self.depth = bp.read_fmt("I")

        self.is_shared_texture = False if bp.last_version < 2 else bp.read_fmt("?")

        self.flags = 0 if bp.last_version < 3 else bp.read_fmt("I")


class NuTexAuxData:
    def __init__(self):
        self.max_anisotropy = 0

    def deserialize(self, bp: BinaryParser):
        self.max_anisotropy = bp.read_fmt("I")


class NuTexHdrSceneBlock(Referenced, ChunkBlock):
    def __init__(self):
        super().__init__()

        self.indices: NuVector[int] = NuVector["I"]()
        self.generated = NuVector[NuTexGenHdr]()
        self.auxiliary = NuVector[NuTexAuxData]()

    def deserialize(self, bp: BinaryParser):
        bp.read_version_chunk(self)

        self.indices   = NuVector["I"].Dereference(bp=bp)
        self.generated = NuVector[NuTexGenHdr].Dereference(bp=bp)
        self.auxiliary = NuVector[NuTexAuxData].Dereference(bp=bp)


# Actual name NUVEC
class NuVector3:
    def __init__(self):
        self.x = 0.0
        self.y = 0.0
        self.z = 0.0

    def __repr__(self):
        temp = [round(v, 4) for v in [self.x, self.y, self.z]]
        return f"<{self.__class__.__name__} {temp}>"

    def deserialize(self, bp: BinaryParser):
        self.x = bp.read_fmt("f")
        self.y = bp.read_fmt("f")
        self.z = bp.read_fmt("f")


class NuVector4:
    def __init__(self):
        self.x = 0.0
        self.y = 0.0
        self.z = 0.0
        self.w = 0.0

    def __repr__(self):
        temp = [round(v, 4) for v in [self.x, self.y, self.z, self.w]]
        return f"<{self.__class__.__name__} {temp}>"

    def deserialize(self, bp: BinaryParser):
        self.x = bp.read_fmt("f")
        self.y = bp.read_fmt("f")
        self.z = bp.read_fmt("f")
        self.w = bp.read_fmt("f")


class NuSpline:
    def __init__(self):
        self.name = ""
        self.points = NuVector[NuVector3]()

    def deserialize(self, bp: BinaryParser):
        name_idx = bp.read_fmt("H" if bp.root_version < 12 else "I")

        self.name = bp.nuscene.name_table.get_string(name_idx)
        self.points = NuVector[NuVector3].Dereference(bp=bp)


class NuBound(NuVector4):
    def __init__(self):
        super().__init__()


class NuBoundsSceneBlock(ChunkBlock):
    def __init__(self):
        super().__init__()

        self.number_spheres = 0
        self.number_boxes   = 0

        self.spheres = NuVector[NuBound]()
        self.boxes   = NuVector[NuBound]()

    def deserialize(self, bp: BinaryParser):
        bp.read_version_chunk(self)

        self.number_spheres = bp.read_fmt("I")
        self.number_boxes   = bp.read_fmt("I")

        self.spheres = NuVector[NuBound].Dereference(bp=bp)
        self.boxes   = NuVector[NuBound].Dereference(bp=bp)


class VertexAttribute:
    def __init__(self):
        self.data_type = 0
        self.data_offset = 0

    def __repr__(self):
        return f"<{self.__class__.__name__} {self.data_type} {self.data_offset}>"

    def deserialize(self, bp: BinaryParser):
        value = bp.read_fmt("H")

        self.data_type   = value >> 8
        self.data_offset = value & 0xFF

    def calculate_size(self):
        assert self.data_type in [0, 2, 3, 4, 5, 6, 7, 8, 9]

        if self.data_type <= 4:
            return self.data_type * 4

        elif self.data_type == 6:
            return 8

        return 4

    def unpack_value(self, data):
        size = self.calculate_size()
        data = data[self.data_offset : (self.data_offset + size)]

        if self.data_type == 0:
            value = []

        elif self.data_type <= 4:
            fmt = ">" + "f" * self.data_type
            value = struct.unpack(fmt, data)

        elif self.data_type <= 6:
            fmt = ">" + "ee" * (self.data_type - 4)
            value = struct.unpack(fmt, data)

        elif self.data_type == 7:  # IDXs
            value = struct.unpack(">BBBB", data)

        elif self.data_type == 8:  # VEC4
            value = struct.unpack(">BBBB", data)
            value = [v / 0xFF * 2 - 1 for v in value]

            # TODO: No way to encode a 0?
            # Check code if possible (dunno where yet)

        elif self.data_type == 9:  # RGBA
            value = struct.unpack(">BBBB", data)
            value = [v / 0xFF for v in value]

        else:
            raise ValueError

        return list(value)


class NuVertexBuffer(Referenced):
    def __init__(self):
        super().__init__()

        self.flags = 0
        self.count = 0
        self.attr = [VertexAttribute() for _ in range(16)]
        self.raw_data = b""
        self.unpacked_data = []

    def deserialize(self, bp: BinaryParser):
        self.flags = bp.read_fmt("I")
        self.count = bp.read_fmt("I")

        data_offset = 0
        for attr in self.attr:
            attr.deserialize(bp)
            attr.data_offset = data_offset
            data_offset += attr.calculate_size()

        self.raw_data = bp.read_bytes(self.count * data_offset)

    def extract_data(self):
        if self.unpacked_data:
            return self.unpacked_data

        vertex_list = []

        size = sum(attr.calculate_size() for attr in self.attr)

        for i in range(self.count):
            value_data = self.raw_data[i * size: (i + 1) * size]
            value_list = [attr.unpack_value(value_data) for attr in self.attr]

            vertex_list.append(value_list)

        print("I am new!!")
        self.unpacked_data = vertex_list  # Temp

        return vertex_list


class NuRenderMeshVbArrayItem:
    def __init__(self):
        self.vertex_buffer = NuVertexBuffer()
        self.byte_offset = 0

    def deserialize(self, bp: BinaryParser):
        self.vertex_buffer = NuVertexBuffer.Dereference(bp=bp)
        self.byte_offset   = bp.read_fmt("I")

    def extract_data(self):
        return self.vertex_buffer.extract_data()


class NuIndexBuffer(Referenced):
    def __init__(self):
        super().__init__()

        self.flags = 0
        self.count = 0
        self.size = 0
        self.data = []

    def deserialize(self, bp: BinaryParser):
        self.flags = bp.read_fmt("I")

        self.count = bp.read_fmt("I")
        self.size = bp.read_fmt("I")

        self.data = [
            bp.read_fmt("HHH" if self.size == 2 else "III")
            for _ in range(self.count // 3)
        ]


class NuBlendOffset(NuVector3):
    def __init__(self):
        super().__init__()


class NuBlendOffsetAlpha(NuVector4):
    def __init__(self):
        super().__init__()


class NuBlendRunV1:
    def __init__(self):
        self.first = 0
        self.length = 0

    def deserialize(self, bp: BinaryParser):
        self.first = bp.read_fmt("H")
        self.length = bp.read_fmt("H")


class NuBlendShape(Referenced):
    def __init__(self):
        super().__init__()

        self.index = 0
        self.unused_size = 0
        self.next_shape: NuBlendShape | None = None
        self.offsets = NuVector[NuVector3]()
        self.has_alphas = 0
        self.offsets_alphas = NuVector[NuBlendOffsetAlpha]()
        self.is_compressed = 0
        self.runs_v1 = NuVector[NuBlendRunV1]()

    def deserialize(self, bp: BinaryParser):
        self.index = bp.read_fmt("I")

        if bp.last_version <= 2:
            self.unused_size = bp.read_fmt("I")

        self.next_shape = NuBlendShape.Dereference(bp=bp)
        self.offsets = NuVector[NuVector3].Dereference(bp=bp)

        if bp.last_version >= 4:
            self.has_alphas = bp.read_fmt("B")
            self.offsets_alphas = NuVector[NuBlendOffsetAlpha].Dereference(bp=bp)

        if bp.last_version >= 5:
            self.is_compressed = bp.read_fmt("B")
            self.runs_v1 = NuVector[NuBlendRunV1].Dereference(bp=bp)


class NuRenderMesh:
    def __init__(self):
        self.default_vbs    = NuVector[NuRenderMeshVbArrayItem]()
        self.fast_blend_vbs = NuVector[NuRenderMeshVbArrayItem]()
        self.indices = NuIndexBuffer()
        self.ib_offset = 0
        self.ib_count = 0
        self.ib_base = 0
        self.prim_type = 0
        self.vb_used_count = 0
        self.vb_inst_bits = 0
        self.skin_mtx_map: NuVector[int] = NuVector["B"]()
        self.unk68 = NuBlendShape()

        self.unpacked_data = []  # Temp

    def deserialize(self, bp: BinaryParser):
        self.default_vbs    = NuVector[NuRenderMeshVbArrayItem].Dereference(bp=bp)
        self.fast_blend_vbs = NuVector[NuRenderMeshVbArrayItem].Dereference(bp=bp)

        self.indices = NuIndexBuffer.Dereference(bp=bp)

        self.ib_offset = bp.read_fmt("I")
        self.ib_count  = bp.read_fmt("I")
        self.ib_base   = bp.read_fmt("I")

        self.prim_type = bp.read_fmt("H")

        self.vb_used_count = bp.read_fmt("I")
        self.vb_inst_bits  = bp.read_fmt("I")

        self.skin_mtx_map = NuVector["B"].Dereference(bp=bp)
        self.unk68 = NuBlendShape.Dereference(bp=bp)

    def extract_vertex_data(self, default_vbs=True):
        if self.unpacked_data:
            return self.unpacked_data

        vbs = self.default_vbs if default_vbs else self.fast_blend_vbs

        if not vbs:
            return []

        streams = [item.extract_data() for item in vbs]
        vertex_count = vbs[0].vertex_buffer.count

        attribute_sources = [0] * 16

        for stream_index, stream in enumerate(vbs):
            for attribute_index, attribute in enumerate(stream.vertex_buffer.attr):
                if attribute.data_type != 0:
                    attribute_sources[attribute_index] = stream_index

        result = [[
            streams[stream_index][vertex_index][attribute_index]
            for attribute_index, stream_index in enumerate(attribute_sources)
        ] for vertex_index in range(vertex_count)]

        # TODO: Looks like every instance of this class is new
        # Perhaps give each ArrayItem class a reference to merged data??
        # This function could check if ids match and return it if true

        # We can parse it once and just extract using proper ib data

        # Remember to try dumping mesh data to a PMX
        # Okay goodnight byeeeeee

        print("This mesh is freeeeeesh!")
        print([id(v.vertex_buffer) for v in vbs])  # Just v isn't unique either, buffers are!
        self.unpacked_data = result

        # This mesh is freeeeeesh!
        # [2006959297488, 2006959297744]
        #   12 /   67    17.91%
        # This mesh is freeeeeesh!
        # [2006959297488, 2006959297744]
        #   13 /   67    19.40%
        # This mesh is freeeeeesh!
        # [2006959297488, 2006959297744]  # SAME

        return result


class NuMeshSceneBlock(Referenced, ChunkBlock):
    def __init__(self):
        super().__init__()

        self.unknown_value = 0
        self.mesh_array = NuVector[NuRenderMesh]()

    def deserialize(self, bp: BinaryParser):
        bp.read_version_chunk(self)

        if bp.last_version < 3:
            self.unknown_value = bp.read_fmt("I")

        self.mesh_array = NuVector[NuRenderMesh].Dereference(bp=bp)


class NuSceneBlock(Referenced, ChunkBlock):
    def __init__(self):
        super().__init__()

        self.conversion_info = NuConvInfoSceneBlock()
        self.name_table = NuNameTableSceneBlock()
        self.texture_headers = NuTexHdrSceneBlock()
        self.splines = NuVector[NuSpline]()
        self.instance_idxs: NuVector[int] = NuVector["H"]()
        self.bounds = NuBoundsSceneBlock()
        self.meshes = NuMeshSceneBlock()

    def deserialize(self, bp: BinaryParser):
        bp.read_version_chunk(self)

        bp.nuscene = self

        self.conversion_info.deserialize(bp)
        self.name_table.deserialize(bp)

        self.texture_headers = NuTexHdrSceneBlock.Dereference(bp=bp)

        self.splines = NuVector[NuSpline].Dereference(bp=bp)
        self.instance_idxs = NuVector["H"].Dereference(bp=bp)

        self.bounds.deserialize(bp)

        self.meshes = NuMeshSceneBlock.Dereference(bp=bp)


def read_nuscene(filepath: str):
    with open(filepath, "rb") as handle:
        bp = BinaryParser(handle, order=">")

        if bp.handle.read(4) in [b"NU20", b"02UN"]:
            print("Leftover older format, TEMP")
            return None

        bp.handle.seek(0)

        dds_offset = bp.read_fmt("I")

        root_obj = NuSceneBlock.Dereference(bp=bp)

        mesh_count = len(root_obj.meshes.mesh_array)

        for idx, mesh in enumerate(root_obj.meshes.mesh_array):
            mesh.extract_vertex_data(default_vbs=True)
            print(f"{idx + 1:>4} / {mesh_count:>4}   {(idx + 1) / mesh_count * 100:>6.2f}%")

        # print(root_obj.conversion_info.username,
        #       root_obj.conversion_info.timedate)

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
