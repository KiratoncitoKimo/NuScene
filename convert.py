import colorsys
import os.path
import random
import shutil

from main import *

import nuthouse01.core as core
import nuthouse01.pmx_parser as pmx_parser
import nuthouse01.pmx_struct as pmx_struct

def generate_pmx_header(nuscene: NuSceneBlock):
    info = nuscene.conversion_info
    username = info.username.strip(b"\x00").decode()
    timedate = info.timedate.strip(b"\x00").decode()

    comment = f"{username}\r\n{timedate}"

    header = pmx_struct.PmxHeader(
        ver=2.0,
        name_jp="NuScene",  name_en="NuScene",
        comment_jp=comment, comment_en=comment
    )

    return header

def generate_pmx_dummy_frames():
    temp = pmx_struct.PmxFrameItem(is_morph=False, idx=0)

    return [
        pmx_struct.PmxFrame(name_jp="Root", name_en="Root", is_special=True, items=[temp]),
        pmx_struct.PmxFrame(name_jp="表情",  name_en="Exp",  is_special=True, items=[])
    ]

def generate_pmx_dummy_bones():
    return [
        pmx_struct.PmxBone(
            name_jp="Root", name_en="Root",
            pos=[0.0, 0.0, 0.0], parent_idx=-1,
            tail_usebonelink=False, tail=[0.0, 0.0, 0.0],

            has_rotate=True, has_translate=True,
            has_visible=True, has_enabled=True,

            has_ik=False, has_fixedaxis=False,
            has_localaxis=False, has_externalparent=False,

            deform_layer=0, deform_after_phys=False,
            inherit_rot=False, inherit_trans=False,
        )
    ]

def generate_pmx_spline_unused_a(pmx: pmx_struct.Pmx, spline: NuSpline):
    bone_index = len(pmx.bones)

    aabb = [[spline.points[0].x, spline.points[0].y, spline.points[0].z],
            [spline.points[0].x, spline.points[0].y, spline.points[0].z]]

    for point in spline.points:
        pos = [point.x, point.y, point.z]

        for i, val in enumerate(pos):
            if val < aabb[0][i]:
                aabb[0][i] = val

            elif aabb[1][i] < val:
                aabb[1][i] = val

        pmx.verts.append(
            pmx_struct.PmxVertex(
                pos=pos, norm=[0.0, 1.0, 0.0], uv=[0.0, 0.0], edgescale=0.0,
                weighttype=pmx_struct.WeightMode.BDEF1, weight=[[bone_index, 1.0]]
            )
        )

    bone_pos = [(a + b) / 2 for a, b in zip(aabb[0], aabb[1])]

    pmx.bones.append(
        pmx_struct.PmxBone(
            name_jp=spline.name, name_en=spline.name, parent_idx=0,
            pos=bone_pos, tail_usebonelink=False, tail=[0.0, 0.0, 0.0],

            has_rotate=True, has_translate=True,
            has_visible=True, has_enabled=True,

            has_ik=False, has_fixedaxis=False,
            has_localaxis=False, has_externalparent=False,

            deform_layer=0, deform_after_phys=False,
            inherit_rot=False, inherit_trans=False,
        )
    )


def generate_pmx_spline_unused_b(pmx: pmx_struct.Pmx, spline: NuSpline):
    if not spline.points:
        return

    for idx, point in enumerate(spline.points):
        pos = [point.x, point.y, point.z]

        parent = 0 if idx == 0 else len(pmx.bones) - 1
        tail = -1 if idx == len(spline.points) - 1 else len(pmx.bones) + 1
        move = True if idx == 0 else False

        bone = pmx_struct.PmxBone(
            name_jp=spline.name, name_en=spline.name,
            pos=pos, parent_idx=parent,
            tail=tail, tail_usebonelink=True,

            has_rotate=True, has_translate=move,
            has_visible=True, has_enabled=True,

            has_ik=False, has_fixedaxis=False,
            has_localaxis=False, has_externalparent=False,

            deform_layer=0, deform_after_phys=False,
            inherit_rot=False, inherit_trans=False,
        )

        pmx.bones.append(bone)

    pmx.bones[-1].tail = -1



def generate_pmx_splines(pmx: pmx_struct.Pmx, nuscene: NuSceneBlock):
    if len(nuscene.splines) == 0:
        return

    # for spline in nuscene.splines:
    #     generate_pmx_spline_unused_a(pmx, spline)
    #     generate_pmx_spline_unused_b(pmx, spline)



def generate_pmx_meshes(pmx: pmx_struct.Pmx, nuscene: NuSceneBlock):
    known_buffer_positions: dict[tuple[NuVertexBuffer, ...], int] = {}
    material_name_align = len(str(max(len(nuscene.meshes.mesh_array) - 1, 0)))

    for mesh_index, mesh in enumerate(nuscene.meshes.mesh_array):
        buffers = tuple(item.vertex_buffer for item in mesh.default_vbs)

        ## VERTICES ##########################################################

        if buffers not in known_buffer_positions:
            known_buffer_positions[buffers] = len(pmx.verts)
            data = mesh.extract_vertex_data(default_vbs=True)

            pmx.verts.extend(
                pmx_struct.PmxVertex(
                    pos  = [0.0, 0.0, 0.0] if not position else position[:3],
                    norm = [0.0, 0.0, 0.0] if not normal   else normal[:3],
                    uv   = [0.0, 0.0]      if not uv       else uv[:2],
                    edgescale=1.0, weighttype=pmx_struct.WeightMode.BDEF1,
                    weight=[[0, 1.0]],
                )
                for position, normal, v02, v03,
                    v04,      uv,     v06, v07,
                    v08,      v09,    v10, v11,
                    v12,      v13,    v14, v15 in data
            )

        ## FACES #############################################################

        buffer_position = known_buffer_positions[buffers]
        raw_indices_data = mesh.extract_indices_data()

        faces = [[buffer_position + index for index in raw_indices_data[i: i + 3]]
                 for i in range(0, len(raw_indices_data), 3)]

        pmx.faces.extend(faces)

        ## MATERIALS #########################################################

        material_name = f"mesh {mesh_index:>{material_name_align}}"

        diffuse_hsv = list(colorsys.hsv_to_rgb(
                    h=random.uniform(0.00, 1.00),
                    s=random.uniform(0.80, 1.00),
                    v=random.uniform(0.75, 1.00)))

        pmx.materials.append(
            pmx_struct.PmxMaterial(
                name_jp=material_name, name_en=material_name, faces_ct=len(faces),
                matflags=pmx_struct.MaterialFlags(0), alpha=1.0, specpower=20, comment="",

                diffRGB=diffuse_hsv, specRGB=[0.5, 0.5, 0.5], ambRGB=[0.2, 0.2, 0.2],

                edgeRGB=[0.0, 0.0, 0.0], edgealpha=1.0, edgesize=0.0,

                tex_path="", toon_path="toon01.bmp",
                sph_path="", sph_mode=pmx_struct.SphMode.DISABLE,
            )
        )

    # 		# sph_mode: see SphMode definition
    # 		self.sph_mode = sph_mode
    # 		self.comment = comment
    # 		self.faces_ct = faces_ct
    # 		# flaglist: see MaterialFlags definition
    # 		self.matflags = matflags


def generate_pmx(nuscene: NuSceneBlock):
    pmx = pmx_struct.Pmx(
        header = generate_pmx_header(nuscene),
        frames = generate_pmx_dummy_frames(),
        bones  = generate_pmx_dummy_bones(),
        verts=[], faces=[], mats=[],
        morphs=[], rbodies=[], joints=[],
    )

    generate_pmx_splines(pmx, nuscene)
    generate_pmx_meshes(pmx, nuscene)

    for vert in pmx.verts:
        vert.pos = [40 * xyz for xyz in vert.pos]

    return pmx

def dummy_print(*args, is_progress=False):
    pass

if __name__ == "__main__":
    working_dir = os.path.join(os.path.dirname(__file__), "GIT-IGNORE")
    steam_dir = "C:\\Program Files (x86)\\Steam\\steamapps\\common"

    os.makedirs(working_dir, exist_ok=True)

    game_table = [
        #["LEGO Indiana Jones 2 [PC]",         os.path.join(steam_dir, "Lego Indiana Jones 2\\Extract")],
        ["LEGO Harry Potter Years 1-4 [PC]",  os.path.join(steam_dir, "LEGO Harry Potter\\Extract")],
        ["LEGO Harry Potter Years 1-4 [WII]", os.path.join(steam_dir, "LEGO Harry Potter\\Extract Wii")]
    ]

    spline_records, spline_report_path = [], os.path.join(working_dir, "splines.txt")

    with open(spline_report_path, "w+", encoding="utf-8") as report:
        report.write("")

    core.MY_PRINT_FUNC = dummy_print  # core.basic_print

    for game_title, _ in game_table:
        game_working_dir = os.path.join(working_dir, game_title)
        if os.path.isdir(game_working_dir):
            shutil.rmtree(game_working_dir)

    for game_title, game_dir in game_table:
        game_working_dir = os.path.join(working_dir, game_title)
        os.makedirs(game_working_dir, exist_ok=True)

        for root, _, files in os.walk(game_dir):
            for file in files:
                ext = os.path.splitext(file)[1].upper()

                if ext not in [".GSC", ".GHG"]:
                    continue

                filepath = os.path.join(root, file)
                rel_path = os.path.relpath(filepath, game_dir)

                print(f"<{game_title}> {rel_path}")

                # if "CAT" not in rel_path:
                #     continue

                if "CHARS" not in rel_path:
                    continue

                if "WHOMPINGWILLOW_NXG" not in rel_path:
                    continue

                nuscene = read_nuscene(filepath)

                pass

                # if len(nuscene.splines) == 0:
                #     continue  # TEMP

                # if nuscene.splines:
                #     point_counts = [len(spline.points) for spline in nuscene.splines]
                #     spline_records.append((
                #         len(nuscene.splines), min(point_counts),
                #         max(point_counts), f"<{game_title}> {rel_path}",
                #     ))
                #
                #     with open(spline_report_path, "w", encoding="utf-8") as report:
                #         report.write("  LEN   MIN   MAX  Scene\n")
                #
                #         for spline_count, min_points, max_points, scene_path in sorted(
                #             spline_records, key=lambda item: (-item[2], item[3])
                #         ):
                #             report.write(f"{spline_count:>5} {min_points:>5} {max_points:>5}  {scene_path}\n")

                pmx = generate_pmx(nuscene)

                pmx_path = os.path.join(game_working_dir,
                        os.path.splitext(rel_path)[0] + ".PMX")
                os.makedirs(os.path.dirname(pmx_path), exist_ok=True)

                pmx_parser.write_pmx(pmx_path, pmx)

                print()
