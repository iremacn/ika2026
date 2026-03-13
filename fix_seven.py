import sys

obj_path = '/home/yasin/Desktop/ika2026/simulation/gazebo/models/teknofest_parkur_u/meshes/ika-all-parkour-u.obj'
out_path = '/home/yasin/Desktop/ika2026/simulation/gazebo/models/teknofest_parkur_u/meshes/ika-all-parkour-u.obj.new'

with open(obj_path, 'r') as f, open(out_path, 'w') as out:
    in_text7 = False
    v_lines = []
    
    # We want to scale Text.007 vertices in X or Y to un-stretch them, or maybe it's just a material issue.
    # Wait, looking at the image, the '7' is stretched horizontally and looks very blocky.
    # Let's just find its bounding box first to see if it's really stretched.
    
    v_coords = []
    for line in f:
        if line.startswith('o '):
            if line.strip() == 'o Text.007':
                in_text7 = True
            else:
                in_text7 = False
        
        if in_text7 and line.startswith('v '):
            parts = line.split()
            x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
            v_coords.append((x, y, z))
            
    if v_coords:
        min_x = min(v[0] for v in v_coords)
        max_x = max(v[0] for v in v_coords)
        min_y = min(v[1] for v in v_coords)
        max_y = max(v[1] for v in v_coords)
        min_z = min(v[2] for v in v_coords)
        max_z = max(v[2] for v in v_coords)
        
        print("Text.007 Bounding Box:")
        print(f"X: {min_x} to {max_x} (size: {max_x - min_x})")
        print(f"Y: {min_y} to {max_y} (size: {max_y - min_y})")
        print(f"Z: {min_z} to {max_z} (size: {max_z - min_z})")
        
