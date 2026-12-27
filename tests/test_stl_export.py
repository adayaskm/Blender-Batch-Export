"""Run: blender -b --factory-startup --python-exit-code 1 --python tests/test_stl_export.py."""

import pathlib
import struct
import sys
import tempfile
import unittest

import addon_utils
import bpy

# Enable the checked-out add-on. Run only on a fresh factory-startup scene.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
addon_utils.enable(pathlib.Path(__file__).resolve().parents[1].name, default_set=True)


def stl_bounds(path):
    data = path.read_bytes()
    count, = struct.unpack_from('<I', data, 80)
    if len(data) != 84 + 50 * count:
        raise ValueError('Unexpected binary STL size')
    vertices = []
    for i in range(count):
        triangle = struct.unpack_from('<12fH', data, 84 + 50 * i)
        vertices.extend(triangle[j:j + 3] for j in (3, 6, 9))
    return (count, tuple(min(v[i] for v in vertices) for i in range(3)),
            tuple(max(v[i] for v in vertices) for i in range(3)))


class STLExportTests(unittest.TestCase):
    def setUp(self):
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        self.settings = bpy.context.scene.batch_export
        self.settings.file_format = 'STL'
        self.settings.fix_flip_normals = False
        self.settings.file_prefix = 'pre_'
        self.settings.file_suffix = '_post'

    def test_selected_objects_and_modifiers(self):
        bpy.ops.mesh.primitive_cube_add(size=2, location=(10, 0, 0))
        small = bpy.context.object
        small.name = 'Small'
        modifier = small.modifiers.new('Repeat', 'ARRAY')
        modifier.count = 3
        modifier.relative_offset_displace = (1.5, 0, 0)
        bpy.ops.mesh.primitive_cube_add(size=4, location=(20, 0, 0))
        large = bpy.context.object
        large.name = 'Large'
        bpy.ops.mesh.primitive_cube_add(size=6, location=(100, 0, 0))
        excluded = bpy.context.object
        excluded.name = 'Excluded'
        self.settings.export_mode = 'SELECTED'
        self.settings.move_to_origin = True
        for apply in (False, True):
            with self.subTest(apply_modifiers=apply), tempfile.TemporaryDirectory() as directory:
                excluded.select_set(False)
                small.select_set(True)
                large.select_set(True)
                bpy.context.view_layer.objects.active = small
                self.settings.apply_modifiers = apply
                self.settings.export_directory = directory
                self.assertEqual(bpy.ops.export.batch_export(), {'FINISHED'})
                paths = sorted(pathlib.Path(directory).glob('*.stl'))
                self.assertEqual([p.name for p in paths], ['pre_Large_post.stl', 'pre_Small_post.stl'])
                self.assertEqual(stl_bounds(paths[0]), (12, (-2, -2, -2), (2, 2, 2)))
                self.assertEqual(stl_bounds(paths[1]),
                                 (36 if apply else 12, (-1, -1, -1), (7 if apply else 1, 1, 1)))
                self.assertEqual(tuple(small.location), (10, 0, 0))
                self.assertEqual(tuple(large.location), (20, 0, 0))
                self.assertEqual(tuple(excluded.location), (100, 0, 0))

    def test_failed_export_restores_location(self):
        bpy.ops.mesh.primitive_cube_add(location=(3, 4, 5))
        obj = bpy.context.object
        self.settings.export_mode = 'SELECTED'
        self.settings.move_to_origin = True
        self.settings.file_prefix = 'missing_subdirectory/'
        with tempfile.TemporaryDirectory() as directory:
            self.settings.export_directory = directory
            with self.assertRaises(RuntimeError):
                bpy.ops.export.batch_export()
            self.assertEqual(tuple(obj.location), (3, 4, 5))
            self.assertEqual(list(pathlib.Path(directory).rglob('*.stl')), [])


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(STLExportTests))
    sys.exit(0 if result.wasSuccessful() else 1)
