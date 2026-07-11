#!/usr/bin/env python3
"""
Simple web server to visualize PLY files using Three.js
"""
import http.server
import socketserver
import os
from pathlib import Path

PORT = 8888
OUTPUTS_DIR = Path(__file__).parent / "outputs" / "point_clouds"
TEST_OUTPUTS_DIR = Path(__file__).parent / "outputs_test" / "point_clouds"
DIRECTORY = OUTPUTS_DIR if OUTPUTS_DIR.exists() else TEST_OUTPUTS_DIR

class MyHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(get_html().encode())
        elif self.path.endswith('.ply'):
            # Serve PLY file
            ply_file = DIRECTORY / self.path.lstrip('/')
            if ply_file.exists():
                self.send_response(200)
                self.send_header('Content-type', 'application/octet-stream')
                self.send_header('Content-Length', ply_file.stat().st_size)
                self.end_headers()
                with open(ply_file, 'rb') as f:
                    self.wfile.write(f.read())
            else:
                self.send_response(404)
                self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

def get_html():
    ply_files = [f.name for f in DIRECTORY.glob('*.ply')]
    ply_list = '\n'.join([f'<option value="{f}">{f}</option>' for f in sorted(ply_files)])
    
    return f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Point Cloud Viewer</title>
    <style>
        body {{
            margin: 0;
            padding: 20px;
            font-family: Arial, sans-serif;
            background: #1a1a1a;
            color: #fff;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
        }}
        h1 {{
            text-align: center;
            color: #4CAF50;
        }}
        .controls {{
            background: #2a2a2a;
            padding: 20px;
            border-radius: 5px;
            margin-bottom: 20px;
        }}
        select {{
            padding: 10px;
            font-size: 16px;
            background: #333;
            color: #fff;
            border: 1px solid #4CAF50;
            border-radius: 3px;
            cursor: pointer;
            min-width: 300px;
        }}
        button {{
            padding: 10px 20px;
            margin-left: 10px;
            background: #4CAF50;
            color: white;
            border: none;
            border-radius: 3px;
            cursor: pointer;
            font-size: 16px;
        }}
        button:hover {{
            background: #45a049;
        }}
        #canvas {{
            width: 100%;
            height: 700px;
            border: 1px solid #444;
            border-radius: 5px;
            display: block;
        }}
        .info {{
            background: #2a2a2a;
            padding: 15px;
            margin-top: 20px;
            border-radius: 5px;
            font-size: 14px;
        }}
        .info p {{
            margin: 5px 0;
        }}
        .stat {{
            color: #4CAF50;
            font-weight: bold;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>✨ Point Cloud Viewer</h1>
        
        <div class="controls">
            <label for="plySelect">Select Point Cloud:</label>
            <select id="plySelect">
                <option value="">-- Load a file --</option>
                {ply_list}
            </select>
            <button onclick="loadPLY()">Load</button>
            <button onclick="resetView()">Reset View</button>
        </div>
        
        <canvas id="canvas"></canvas>
        
        <div class="info">
            <p>📊 <span class="stat" id="pointCount">0</span> points loaded</p>
            <p>🎮 Controls: Left mouse drag to rotate | Scroll to zoom | Right drag to pan</p>
            <p id="loadStatus"></p>
        </div>
    </div>

    <script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
    <script>
        let scene, camera, renderer, points;
        
        function init() {{
            const canvas = document.getElementById('canvas');
            const width = canvas.clientWidth;
            const height = canvas.clientHeight;
            
            scene = new THREE.Scene();
            scene.background = new THREE.Color(0x0a0a0a);
            
            camera = new THREE.PerspectiveCamera(75, width / height, 0.1, 1000000);
            camera.position.z = 100;
            
            renderer = new THREE.WebGLRenderer({{ canvas: canvas, antialias: true }});
            renderer.setSize(width, height);
            renderer.setPixelRatio(window.devicePixelRatio);
            
            // Lighting
            const ambientLight = new THREE.AmbientLight(0xffffff, 0.5);
            scene.add(ambientLight);
            
            const directionalLight = new THREE.DirectionalLight(0xffffff, 0.8);
            directionalLight.position.set(100, 100, 100);
            scene.add(directionalLight);
            
            // Controls (simplified)
            let isDragging = false;
            let previousMousePosition = {{ x: 0, y: 0 }};
            
            canvas.addEventListener('mousedown', (e) => {{ isDragging = true; }});
            canvas.addEventListener('mouseup', (e) => {{ isDragging = false; }});
            canvas.addEventListener('mousemove', (e) => {{
                if (!isDragging) return;
                let deltaX = e.clientX - previousMousePosition.x;
                let deltaY = e.clientY - previousMousePosition.y;
                
                if (points) {{
                    points.rotation.y += deltaX * 0.01;
                    points.rotation.x += deltaY * 0.01;
                }}
                previousMousePosition = {{ x: e.clientX, y: e.clientY }};
            }});
            
            canvas.addEventListener('wheel', (e) => {{
                e.preventDefault();
                camera.position.z += e.deltaY * 0.1;
            }});
            
            animate();
        }}
        
        function animate() {{
            requestAnimationFrame(animate);
            renderer.render(scene, camera);
        }}
        
        function parsePLY(arrayBuffer) {{
            const view = new DataView(arrayBuffer);
            let offset = 0;
            let line = '';
            let header = {{}};
            let vertexCount = 0;
            
            // Parse header
            while (offset < arrayBuffer.byteLength) {{
                let byte = view.getUint8(offset++);
                if (byte === 10) {{ // newline
                    if (line.startsWith('element vertex')) {{
                        vertexCount = parseInt(line.split(' ')[2]);
                    }}
                    if (line === 'end_header') break;
                    line = '';
                }} else {{
                    line += String.fromCharCode(byte);
                }}
            }}
            
            // Parse vertices (ASCII format assumed)
            const positions = [];
            const colors = [];
            
            while (offset < arrayBuffer.byteLength && positions.length / 3 < vertexCount) {{
                line = '';
                while (offset < arrayBuffer.byteLength) {{
                    let byte = view.getUint8(offset++);
                    if (byte === 10) break;
                    line += String.fromCharCode(byte);
                }}
                
                const parts = line.trim().split(/\s+/);
                if (parts.length >= 6) {{
                    positions.push(parseFloat(parts[0]));
                    positions.push(parseFloat(parts[1]));
                    positions.push(parseFloat(parts[2]));
                    
                    colors.push(parseInt(parts[3]) / 255);
                    colors.push(parseInt(parts[4]) / 255);
                    colors.push(parseInt(parts[5]) / 255);
                }}
            }}
            
            return {{ positions, colors, count: positions.length / 3 }};
        }}
        
        function loadPLY() {{
            const select = document.getElementById('plySelect');
            const filename = select.value;
            
            if (!filename) {{
                alert('Please select a file');
                return;
            }}
            
            document.getElementById('loadStatus').textContent = '⏳ Loading...';
            
            fetch(`/${{filename}}`)
                .then(response => response.arrayBuffer())
                .then(arrayBuffer => {{
                    const {{ positions, colors, count }} = parsePLY(arrayBuffer);
                    
                    if (points) scene.remove(points);
                    
                    const geometry = new THREE.BufferGeometry();
                    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(positions), 3));
                    geometry.setAttribute('color', new THREE.BufferAttribute(new Float32Array(colors), 3));
                    
                    const material = new THREE.PointsMaterial({{
                        size: 0.1,
                        vertexColors: true,
                        sRGBColorSpace: true
                    }});
                    
                    points = new THREE.Points(geometry, material);
                    scene.add(points);
                    
                    // Auto-fit camera
                    geometry.computeBoundingBox();
                    const bbox = geometry.boundingBox;
                    const size = bbox.getSize(new THREE.Vector3());
                    const maxDim = Math.max(size.x, size.y, size.z);
                    const fov = camera.fov * (Math.PI / 180);
                    let cameraZ = Math.abs(maxDim / 2 / Math.tan(fov / 2));
                    camera.position.z = cameraZ * 1.5;
                    
                    document.getElementById('pointCount').textContent = count.toLocaleString();
                    document.getElementById('loadStatus').textContent = '✅ Loaded successfully!';
                }})
                .catch(err => {{
                    document.getElementById('loadStatus').textContent = '❌ Error loading file: ' + err;
                }});
        }}
        
        function resetView() {{
            if (points) {{
                points.rotation.set(0, 0, 0);
                camera.position.z = 100;
            }}
        }}
        
        init();
    </script>
</body>
</html>
"""

if __name__ == '__main__':
    os.chdir(Path(__file__).parent)
    
    with socketserver.TCPServer(("", PORT), MyHTTPRequestHandler) as httpd:
        print("=" * 70)
        print("🌐 Point Cloud Viewer Server")
        print("=" * 70)
        print(f"✨ Open your browser: http://localhost:{PORT}")
        print(f"📁 Serving from: {DIRECTORY}")
        print(f"📊 PLY files found: {len(list(DIRECTORY.glob('*.ply')))}")
        print("\n🎮 Controls:")
        print("   - Left mouse drag: Rotate")
        print("   - Scroll wheel: Zoom")
        print("   - Right mouse drag: Pan")
        print("\nPress Ctrl+C to stop server")
        print("=" * 70 + "\n")
        
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n✓ Server stopped")
