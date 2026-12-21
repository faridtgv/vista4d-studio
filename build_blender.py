import argparse
from pathlib import Path
import json
import sys
import bpy
import mathutils
import numpy as np

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("clouds", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mirror", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    clouds = args.clouds
    meta = json.loads((clouds/"sequence.json").read_text())
    calibration = clouds/"cameras.npz"
    if not calibration.exists():
        calibration = clouds.parent/"reconstruction/cameras.npz"
    cameras = np.load(calibration)
    scene = bpy.context.scene
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for col in list(bpy.data.collections):
        if not col.objects and not col.children:
            bpy.data.collections.remove(col)
    def collection(name):
        col = bpy.data.collections.new(name)
        scene.collection.children.link(col)
        return col
    environment = collection("Environment")
    dynamic = collection("Animated subjects")
    controls = collection("Camera and mirror")
    material = bpy.data.materials.new("Original video color")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "Col"
    emission = nodes.new("ShaderNodeEmission")
    out = nodes.new("ShaderNodeOutputMaterial")
    material.node_tree.links.new(attr.outputs["Color"], emission.inputs["Color"])
    material.node_tree.links.new(emission.outputs["Emission"], out.inputs["Surface"])
    plane = bpy.data.objects.new("Mirror plane - Move or rotate", None)
    controls.objects.link(plane)
    plane.empty_display_type = "ARROWS"
    plane.empty_display_size = 1.0
    plane.location.x = 0.35
    plane.show_name = True
    mirror = mirror_group(plane, args.mirror)
    focal = float(np.median(cameras["intrinsics"][:,0]))
    def points_group(name, radius):
        group = bpy.data.node_groups.new(name, "GeometryNodeTree")
        group.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        group.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        n, l = group.nodes, group.links
        source = n.new("NodeGroupInput"); source.location=(-680,240)
        mirrored = n.new("GeometryNodeGroup"); mirrored.node_tree=mirror; mirrored.location=(-450,240)
        mirrored.label="Shared mirror"
        points = n.new("GeometryNodeMeshToPoints"); points.mode="VERTICES";points.location=(-170,240)
        position=n.new("GeometryNodeInputPosition");position.location=(-680,-130)
        distance=n.new("ShaderNodeVectorMath");distance.operation="LENGTH";distance.location=(-460,-130)
        density=n.new("ShaderNodeMath");density.operation="MULTIPLY";density.inputs[1].default_value=radius/focal;density.location=(-230,-130)
        limit=n.new("ShaderNodeClamp");limit.inputs["Min"].default_value=.0015;limit.inputs["Max"].default_value=.075;limit.location=(-20,-130)
        mat=n.new("GeometryNodeSetMaterial");mat.inputs["Material"].default_value=material;mat.location=(80,240)
        out=n.new("NodeGroupOutput");out.location=(300,240)
        for a,b in [(source.outputs[0],mirrored.inputs[0]),(mirrored.outputs[0],points.inputs["Mesh"]),(position.outputs["Position"],distance.inputs[0]),(distance.outputs["Value"],density.inputs[0]),(density.outputs[0],limit.inputs["Value"]),(limit.outputs[0],points.inputs["Radius"]),(points.outputs[0],mat.inputs[0]),(mat.outputs[0],out.inputs[0])]:
            l.new(a,b)
        return group
    background_group=points_group("Environment points",1.3)
    actor_group=points_group("Person points",1.2)
    def load_ply(path, name, coll, group):
        with path.open("rb") as file:
            empty = b"element vertex 0" in file.read(512).split(b"end_header")[0]
        if empty:
            mesh = bpy.data.meshes.new(name)
            obj = bpy.data.objects.new(name, mesh)
        else:
            bpy.ops.wm.ply_import(filepath=str(path), import_colors="SRGB")
            obj = bpy.context.object
        obj.name=name
        for col in list(obj.users_collection):
            col.objects.unlink(obj)
        coll.objects.link(obj)
        obj.data.materials.append(material)
        obj.modifiers.new("Colored point cloud","NODES").node_group=group
        return obj
    static=load_ply(clouds/"static.ply","Static environment",environment,background_group)
    total=int(meta["frames"])
    for frame in range(1,total+1):
        path=clouds/"dynamic"/f"frame_{frame-1:05d}.ply"
        if not path.exists():
            raise FileNotFoundError(path)
        # Empty PLYs have a header but no vertices.
        with path.open("rb") as file:
            header=file.read(512).split(b"end_header")[0]
        if b"element vertex 0\n" in header or b"element vertex 0\r\n" in header:
            continue
        actor=load_ply(path,f"Frame {frame:03d}",dynamic,actor_group)
        for f,hidden in [(1,frame!=1),(frame,False),(frame+1,True)]:
            actor.hide_render=actor.hide_viewport=hidden
            actor.keyframe_insert("hide_render",frame=f)
            actor.keyframe_insert("hide_viewport",frame=f)
    axis=mathutils.Matrix(((1,0,0,0),(0,0,1,0),(0,-1,0,0),(0,0,0,1)))
    orientation=mathutils.Matrix(((1,0,0,0),(0,-1,0,0),(0,0,-1,0),(0,0,0,1)))
    data=bpy.data.cameras.new("Vista4D calibration")
    camera=bpy.data.objects.new("Original camera",data)
    controls.objects.link(camera)
    camera.rotation_mode="QUATERNION"
    data.sensor_fit="HORIZONTAL";data.sensor_width=36;data.clip_start=.005;data.clip_end=1000
    scene.camera=camera
    width,height=int(meta["width"]),int(meta["height"])
    assert len(cameras["cam_c2w"])==total
    for frame,(pose,intrinsics) in enumerate(zip(cameras["cam_c2w"],cameras["intrinsics"]),1):
        matrix=axis@mathutils.Matrix(pose.tolist())@orientation
        camera.location=matrix.to_translation()
        camera.rotation_quaternion=matrix.to_quaternion()
        camera.keyframe_insert("location",frame=frame);camera.keyframe_insert("rotation_quaternion",frame=frame)
        fx,fy,cx,cy=intrinsics
        data.lens=float(fx*36/width);data.shift_x=float((width/2-cx)/width);data.shift_y=float((cy-height/2)/width)
        for prop in ("lens","shift_x","shift_y"):data.keyframe_insert(prop,frame=frame)
    scene.frame_start=1;scene.frame_end=total
    scene.render.fps=round(meta["fps"]);scene.render.fps_base=scene.render.fps/float(meta["fps"])
    scene.render.resolution_x=width;scene.render.resolution_y=height;scene.render.resolution_percentage=100
    scene.render.engine="CYCLES";scene.cycles.samples=6;scene.cycles.device="CPU"
    try:
        prefs=bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type="OPTIX";prefs.refresh_devices()
        for device in prefs.devices:device.use=device.type=="OPTIX"
        if any(device.use for device in prefs.devices):scene.cycles.device="GPU"
    except Exception:pass
    scene.world.use_nodes=True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value=(.214,.214,.214,1)
    scene.view_settings.view_transform="Standard"
    scene.render.image_settings.media_type="VIDEO";scene.render.image_settings.file_format="FFMPEG"
    scene.render.ffmpeg.format="MPEG4";scene.render.ffmpeg.codec="H264";scene.render.ffmpeg.constant_rate_factor="HIGH"
    scene.render.filepath="//pointcloud_render_"
    scene.frame_set(1)
    bpy.ops.object.select_all(action="DESELECT");static.select_set(True);bpy.context.view_layer.objects.active=static
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=="VIEW_3D":
                area.spaces.active.region_3d.view_perspective="CAMERA"
                area.spaces.active.shading.type="SOLID"
                area.spaces.active.shading.color_type="VERTEX"
    args.output.parent.mkdir(parents=True,exist_ok=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output),compress=True)
    print("SAVED",args.output,flush=True)

def mirror_group(plane, enabled):
    group=bpy.data.node_groups.new("Vista4D - Shared Mirror Geometry","GeometryNodeTree")
    group.interface.new_socket(name="Geometry",in_out="INPUT",socket_type="NodeSocketGeometry")
    group.interface.new_socket(name="Geometry",in_out="OUTPUT",socket_type="NodeSocketGeometry")
    def add(kind,label,loc):
        n=group.nodes.new(kind);n.location=loc;n.label=label;n.width=190;return n
    def connect(a,x,b,y):group.links.new(a.outputs[x],b.inputs[y])
    def mathvec(op,label,loc):
        n=add("ShaderNodeVectorMath",label,loc);n.operation=op;return n
    original=add("NodeGroupInput","Original vertices",(-950,320))
    info=add("GeometryNodeObjectInfo","Mirror plane",(-950,-80));info.transform_space="RELATIVE";info.inputs["Object"].default_value=plane
    position=add("GeometryNodeInputPosition","Position",(-950,-450))
    normal=add("FunctionNodeRotateVector","Plane normal",(-710,-100));normal.inputs["Vector"].default_value=(1,0,0)
    connect(info,"Rotation",normal,"Rotation")
    delta=mathvec("SUBTRACT","Relative position",(-710,-430));connect(position,0,delta,0);connect(info,"Location",delta,1)
    dist=mathvec("DOT_PRODUCT","Signed distance",(-470,-270));connect(delta,0,dist,0);connect(normal,0,dist,1)
    side=add("ShaderNodeMath","Keep one half",(-230,20));side.operation="LESS_THAN";side.inputs[1].default_value=0;connect(dist,"Value",side,0)
    separate=add("GeometryNodeSeparateGeometry","Cut at plane",(0,280));separate.domain="POINT";connect(original,0,separate,0);connect(side,0,separate,"Selection")
    multiply=add("ShaderNodeMath","Reflection distance",(-230,-270));multiply.operation="MULTIPLY";multiply.inputs[1].default_value=-2;connect(dist,"Value",multiply,0)
    shift=mathvec("SCALE","Reflection offset",(0,-250));connect(normal,0,shift,0);connect(multiply,0,shift,"Scale")
    clip=add("FunctionNodeInputBool","Cut at mirror plane",(-20,550));clip.boolean=True
    choose=add("GeometryNodeSwitch","Cut or whole source",(230,280));choose.input_type="GEOMETRY";connect(clip,0,choose,"Switch");connect(original,0,choose,"False");connect(separate,"Selection",choose,"True")
    reflected=add("GeometryNodeSetPosition","Reflected copy",(470,0));connect(choose,0,reflected,0);connect(shift,0,reflected,"Offset")
    join=add("GeometryNodeJoinGeometry","Join both halves",(720,280));connect(choose,0,join,0);connect(reflected,0,join,0)
    toggle=add("FunctionNodeInputBool","Enable mirror",(720,520));toggle.boolean=enabled
    switch=add("GeometryNodeSwitch","Mirror on/off",(950,280));switch.input_type="GEOMETRY";connect(toggle,0,switch,"Switch");connect(original,0,switch,"False");connect(join,0,switch,"True")
    out=add("NodeGroupOutput","Output",(1190,280));connect(switch,0,out,0)
    return group

if __name__=="__main__":
    main()
