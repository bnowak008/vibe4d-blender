import bpy
from bpy.types import Operator
from ..engine.assets import KILN_OT_organize_assets
from ..engine.build_tools import KILN_OT_build


class KILN_OT_accept_execution(Operator):
    bl_idname = "kiln.accept_execution"
    bl_label = "Accept Execution"
    bl_description = "Accept the executed code and keep changes"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        self.report({'WARNING'}, "Not implemented")
        return {'CANCELLED'}


class KILN_OT_reject_execution(Operator):
    bl_idname = "kiln.reject_execution"
    bl_label = "Reject Execution"
    bl_description = "Reject the executed code and undo changes"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        self.report({'WARNING'}, "Not implemented")
        return {'CANCELLED'}


classes = [
    KILN_OT_organize_assets,
    KILN_OT_build,
    KILN_OT_accept_execution,
    KILN_OT_reject_execution,
]


class KILN_OT_edit_selected(Operator):
    """Apply one reversible edit to a selected object in Object Mode"""
    bl_idname = "kiln.edit_selected"
    bl_label = "Kiln • Edit Selected Object"
    bl_options = {'REGISTER', 'UNDO'}

    target: bpy.props.StringProperty(name="Object")
    action: bpy.props.EnumProperty(items=[
        ("location", "Location", "Absolute local coordinates"),
        ("scale", "Scale", "Absolute local scale"),
        ("color", "Color", "New material on the active slot"),
    ])
    value: bpy.props.FloatVectorProperty(size=3)

    def execute(self, context):
        obj = context.scene.objects.get(self.target)
        if context.mode != 'OBJECT' or obj not in context.selected_objects or not obj.is_editable:
            return {'CANCELLED'}
        if self.action == "color":
            if obj.type != "MESH" or obj.data.users != 1 or not obj.data.is_editable:
                return {'CANCELLED'}
            mat = bpy.data.materials.new("Kiln • " + obj.name)
            mat.use_nodes = True
            color = (*self.value, 1.0)
            mat.diffuse_color = color
            node = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            node.inputs["Base Color"].default_value = color
            if obj.material_slots:
                obj.active_material = mat
            else:
                obj.data.materials.append(mat)
        else:
            setattr(obj, self.action, self.value)
        context.view_layer.update()
        return {'FINISHED'}


classes.append(KILN_OT_edit_selected)
