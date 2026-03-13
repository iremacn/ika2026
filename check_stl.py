import sys

def check():
    path = '/home/yasin/Desktop/ika2026/simulation/gazebo/models/ika_car/meshes/8888888.STL'
    with open(path, 'rb') as f:
        f.read(80)
        n = int.from_bytes(f.read(4), 'little')
        print(f"Number of triangles: {n}")
        if n > 5000000:
            print("Too many, maybe ASCII")
            return
        
        min_v = [float('inf')]*3
        max_v = [-float('inf')]*3
        
        for _ in range(n):
            f.read(12) # normal
            for _ in range(3):
                import struct
                v = struct.unpack('<fff', f.read(12))
                for i in range(3):
                    if v[i] < min_v[i]: min_v[i] = v[i]
                    if v[i] > max_v[i]: max_v[i] = v[i]
            f.read(2) # attr
            
        print(f"Min: {min_v}")
        print(f"Max: {max_v}")
        print(f"Size: {[max_v[i]-min_v[i] for i in range(3)]}")

check()
