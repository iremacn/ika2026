import sys

obj_path = '/home/yasin/Desktop/ika2026/simulation/gazebo/models/teknofest_parkur_u/meshes/ika-all-parkour-u.obj'

with open(obj_path, 'r') as f:
    in_text = False
    current_text = None
    v_coords = {}
    
    for line in f:
        if line.startswith('o '):
            if line.strip() in ['o Text.007', 'o Text.008']:
                in_text = True
                current_text = line.strip().split()[1]
                v_coords[current_text] = []
            else:
                in_text = False
                current_text = None
        
        if in_text and line.startswith('v '):
            parts = line.split()
            x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
            v_coords[current_text].append((x, y, z))
            
    for text_name, coords in v_coords.items():
        if coords:
            min_x = min(v[0] for v in coords)
            max_x = max(v[0] for v in coords)
            min_y = min(v[1] for v in coords)
            max_y = max(v[1] for v in coords)
            print(f"{text_name} Bounding Box:")
            print(f"X size: {max_x - min_x}")
            print(f"Y size: {max_y - min_y}")

